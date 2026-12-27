"""Show verified readings from the current turn. A comparison never changes mastery."""

import re
from unicodedata import normalize

from . import instruments, dialogue
from .domain import check


def inspect(key, text):
    result = instruments.measure(key, text)
    item = instruments.REGISTRY[key]
    hit = re.search(item.pattern, normalize("NFKC", text), re.I)
    check(hit is not None, "缺少当前原始输入")
    return dict(key=key, title=item.title, record=hit[0], result=result)


def compare(current, older):
    # Comparing different targets, tempos or reference colors is misleading.
    key = current["key"]
    if older["key"] != key or older["result"]["unit"] != current["result"]["unit"]:
        return None
    pattern = instruments.REGISTRY[key].pattern

    def groups(entry):
        m = re.fullmatch(pattern, entry["record"], re.I)
        return m.groups() if m else ()

    a, b = groups(older), groups(current)
    if not a or not b:
        return None
    if key in ("tuning", "beat_gap", "runtime", "conversion") and float(a[0]) != float(
        b[0]
    ):
        return None
    if key == "contrast_ratio" and a[1].lower() != b[1].lower():
        return None
    if key == "classification" and int(a[0]) + int(a[2]) != int(b[0]) + int(b[2]):
        return None
    if key == "speech_pace" and int(a[0]) != int(b[0]):
        return None
    if key == "beat_gap" and len(re.split("[,、]", a[1])) != len(
        re.split("[,、]", b[1])
    ):
        return None
    if key == "paired_gain":
        return None
    return dict(
        previous=older["result"]["value"],
        current=current["result"]["value"],
        unit=current["result"]["unit"],
        previous_record=older["record"],
        caution="仅并列两次读数，先核对条件是否一致。不能推断掌握、因果或整体改善。",
    )


def prior(state, history, current, text, *, target=None, follow=False):
    if dialogue.no_comparison(text):
        return None
    if not follow and not re.search(
        "上次|前一次|之前|复测|重测|再测|前后对照|上回|可比|两次能比", text
    ):
        return None
    node = target or state.get("current")
    scope = state.get("scopes", {}).get(node)
    if not scope:
        return None
    for row in reversed(history[-1:] if follow else history[-100:]):
        log = row.get("_readings") or {}
        if log.get("scope") != scope or log.get("node") != node:
            continue
        for older in log["items"]:
            if older["key"] == current["key"]:
                pair = compare(current, older)
                return dict(pair=pair, source=row["id"]) if pair else None
    return None


def visible(state, row, hidden):
    log = row.get("_readings")
    if (
        not log
        or row["id"] in hidden
        or not log.get("scope")
        or state.get("scopes", {}).get(log["node"]) != log["scope"]
    ):
        return []
    output = []
    for entry in log["items"]:
        result = entry["result"]
        item = dict(
            title=entry["title"],
            record=entry["record"],
            value=result["value"] + result["unit"],
            method=result["method"],
            boundary=result["boundary"],
        )
        match = entry.get("comparison")
        if match and match["source"] not in hidden:
            item["pair"] = match["pair"]
        output.append(item)
    return output
