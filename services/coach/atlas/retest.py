"""Evidence-bound measurement adapters shared by the coach and stdio MCP."""

from dataclasses import dataclass
from decimal import Decimal
import re
from unicodedata import normalize

from . import instruments, measurement_log, dialogue
from .domain import check


@dataclass(frozen=True)
class Pair:
    entries: dict
    issue: str = ""


_LABEL = re.compile(
    r"(?:^|[。;，,\n])\s*(第[一二三四五六七八九十\d]+次|上次|这次|上回|本次|复测|初测)\s*:"
)
_ORDERS = {
    ("第一次", "第二次"),
    ("第1次", "第2次"),
    ("上次", "这次"),
    ("上次", "本次"),
    ("上回", "这次"),
    ("初测", "复测"),
}
_UNCERTAIN = re.compile(
    r"更正|改为|作废|撤回|说错|不是|忽略|不要比较|不比较|别比较|换了|不同(?:任务|段落|曲目|样本|设备|阈值)|(?:另|再)一(?:段|组|次)"
)


def paired(text):
    """Don't guess boundaries, reverse order, or pair a fragment with older history."""
    if instruments.suppressed(text):
        return None
    body = normalize("NFKC", text)
    marks = list(_LABEL.finditer(body))
    if len(marks) < 2:
        return None
    if not any(
        re.search(item.pattern, body, re.I) for item in instruments.REGISTRY.values()
    ):
        return None
    if (
        tuple(m[1] for m in marks) not in _ORDERS
        or dialogue.no_comparison(body)
        or _UNCERTAIN.search(body)
        or re.search(r"\d|#[a-fA-F0-9]", body[: marks[0].start()])
    ):
        return Pair({}, "请明确本轮要比较的两次记录及其先后顺序。")
    a = body[marks[0].end() : marks[1].start()]
    b = body[marks[1].end() :]
    left, right = instruments.candidates(a), instruments.candidates(b)
    if not left or left.keys() != right.keys() or len(left) > 3:
        return Pair({}, "请用相同指标和单位补全两次记录。")
    entries = {}
    for key in left:
        old = measurement_log.inspect(key, a)
        new = measurement_log.inspect(key, b)
        pair = measurement_log.compare(new, old)
        if not pair:
            return Pair(
                {}, "两次基准不一致或不支持对照，请确认" + left[key] + "的条件。"
            )
        new["comparison"] = dict(source=None, pair=pair)
        entries[key] = new
    return Pair(entries)


def follow_method(state, history, node, text):
    """Only bind an implicit response to the immediately preceding visible task."""
    if (
        not history
        or history[-1] is not state["history"][-1]
        or _UNCERTAIN.search(text)
        or dialogue.no_comparison(text)
    ):
        return None
    log = history[-1].get("_readings") or {}
    if (
        not node
        or not log.get("scope")
        or log["node"] != node
        or state.get("scopes", {}).get(node) != log["scope"]
    ):
        return None
    return log.get("retest")


def comparison(entry):
    """Report direction in the displayed units without inventing a mastery score."""
    pair = (entry.get("comparison") or {}).get("pair")
    if not pair:
        return None
    delta = Decimal(pair["current"]) - Decimal(pair["previous"])
    return dict(
        **pair,
        delta=instruments.num(delta),
        delta_unit="个百分点" if pair["unit"] == "%" else pair["unit"],
    )


def trial_results(text):
    trial = paired(text)
    check(trial is not None, "需要带第一次和第二次标签的两组记录")
    check(not trial.issue, trial.issue)
    return {key: comparison(entry) for key, entry in trial.entries.items()}
