"""Confirmed, coach-scoped changes to a session or its next reminder."""

import re
from datetime import datetime, date, time, timedelta

from .review import BEIJING, day


_FOCUS = re.compile(r"(?:这周|本周)(?:我)?(?:想)?先练(.{1,60})")
_REMIND = re.compile(r"明天(?:再)?提醒(?:一下)?我")
_DIGITS = {v: i for i, v in enumerate("零一二三四五六七八九")} | {"两": 2}
_NUMBER = r"[零一二两三四五六七八九十]{1,3}|[0-9]{1,3}"
_DURATION = rf"(一刻钟|(?:{_NUMBER})分钟)"
_EXPLICIT_REMINDER = re.compile(
    rf"(明晚|明天)(上午|早上|下午|晚上)?({_NUMBER})(?:点(半|整)?|:([0-5][0-9]))(?:再)?提醒(?:一下)?我"
)
_BLOCKED = re.compile(
    r"""如果|假如|假设|比如|例如|不是|不止|别改|不(?:要|用)改|他说|她说|他们说|引用|转述|[「」『』“”"<>]"""
)


def number(raw):
    if raw.isascii():
        return int(raw)
    if "十" in raw:
        tens, units = raw.split("十")
        if len(tens) <= 1 and len(units) <= 1:
            return 10 * _DIGITS.get(tens, 1) + _DIGITS.get(units, 0)
    return _DIGITS.get(raw, -1)


def allowed(text):
    return not _BLOCKED.search(text)


def focus_offer(state, query, dates, today):
    matching = []
    for match in (
        lambda n: query.casefold() in n["title"].casefold(),
        lambda n: any(
            query.casefold() in v.casefold()
            for v in (n.get("lesson") or {}).get("criteria", [])
        ),
        lambda n: (
            query.casefold()
            in ((n.get("lesson") or {}).get("objective", "")).casefold()
        ),
    ):
        matching = [n for n in state["plan"]["nodes"] if match(n)]
        if matching:
            break
    if len(matching) == 1:
        return dates | dict(
            kind="focus",
            node=matching[0]["id"],
            title=matching[0]["title"],
            ends_on=(today + timedelta(days=7 - today.isoweekday())).isoformat(),
        )
    return None


def due_at(offer):
    return datetime.combine(
        date.fromisoformat(offer["ends_on"]),
        time.fromisoformat(offer["clock"]),
        BEIJING,
    ).timestamp()


def wording(text):
    return re.sub(r"\s+", "", text).strip("。！!？?")


def proposed(state, text, now):
    """Recognize complete requests so teaching talk can still use model decisions."""
    if not state.get("plan") or not allowed(text):
        return None
    text = wording(text)
    today = day(now)
    dates = dict(starts_on=today.isoformat(), ends_on=today.isoformat())
    if match := re.fullmatch(
        rf"(?:我)?(?:(?:今天或现在)|今天|现在)?(?:我)?(?:只有|只能练|只练|只剩|有){_DURATION}",
        text,
    ):
        minutes = 15 if match[1] == "一刻钟" else number(match[1][:-2])
        if 1 <= minutes <= 120:
            return dict(kind="minutes", minutes=minutes, **dates)
    if text in ("今天没空", "我今天没空", "今天先不练", "今天不练了"):
        return dict(kind="minutes", minutes=0, **dates)
    if match := _FOCUS.fullmatch(text):
        return focus_offer(state, match[1], dates, today)
    clock = None
    if match := _EXPLICIT_REMINDER.fullmatch(text):
        when, period, raw, half, minute = match.groups()
        hour = number(raw)
        if (when == "明晚" or period in ("下午", "晚上")) and 0 < hour < 12:
            hour += 12
        if 0 <= hour < 24:
            clock = f"{hour:02d}:{int(minute or (30 if half == '半' else 0)):02d}"
    elif _REMIND.fullmatch(text) and state.get("routine"):
        clock = state["routine"]["clock"]
    if clock:
        return dates | dict(
            kind="reminder",
            clock=clock,
            ends_on=(today + timedelta(days=1)).isoformat(),
        )
    return None


def proposals(state, text, now):
    if not allowed(text):
        return []
    parts = [s for s in re.split(r"[，,；;]|并且|然后|[。]", text) if s.strip()]
    return [offer for part in parts if (offer := proposed(state, part, now))]


def from_candidates(state, text, now, candidates):
    if not state.get("plan") or not candidates or not allowed(text):
        return []
    today = day(now)
    dates = dict(starts_on=today.isoformat(), ends_on=today.isoformat())
    offers = []
    for candidate in candidates:
        quote = wording(candidate.quote)
        if not quote or candidate.quote not in text:
            continue
        offer = proposed(state, quote, now)
        if (
            not offer
            and candidate.kind == "minutes"
            and quote.startswith(("我今天", "今天我", "我现在", "现在我"))
        ):
            if match := re.search(_DURATION, quote):
                minutes = 15 if match[1] == "一刻钟" else number(match[1][:-2])
                if minutes == candidate.minutes and 1 <= minutes <= 120:
                    offer = dates | dict(kind="minutes", minutes=minutes)
        if (
            not offer
            and candidate.kind == "focus"
            and candidate.target
            and quote.startswith(("我这周", "这周我", "我本周", "本周我"))
        ):
            if candidate.target in quote:
                offer = focus_offer(state, candidate.target, dates, today)
        if (
            offer
            and offer["kind"] == candidate.kind
            and all(v["kind"] != offer["kind"] for v in offers)
        ):
            offers.append(offer)
    return offers


def clarification(state, text):
    if not state.get("plan"):
        return None
    text = wording(text)
    if _FOCUS.fullmatch(text):
        return "你想优先练路线里的哪一项？"
    if _REMIND.fullmatch(text):
        return "明天几点提醒你？"
    return None


def binding(state, offer):
    if offer["kind"] == "focus":
        return state.get("scopes", {}).get(offer["node"])
    if offer["kind"] == "reminder":
        return {
            "routine": state.get("routine"),
            "revision": state.get("_routine_revision"),
        }
    return (state.get("plan") or {}).get("goal")


def active(state, now):
    today = day(now).isoformat()
    return {
        kind: entry["offer"] | {"id": entry["id"]}
        for kind, entry in state.get("_adjustments", {}).items()
        if entry["offer"]["starts_on"] <= today <= entry["offer"]["ends_on"]
        and entry["binding"]
        and entry["binding"] == binding(state, entry["offer"])
    }


def focus_target(state, now):
    offer = active(state, now).get("focus")
    if not offer or state.get("pending"):
        return None
    nodes = {n["id"]: n for n in state["plan"]["nodes"]}
    done = set(state["done"])
    target = offer["node"]
    if target in done:
        return target
    needed = set()
    pending = [target]
    while pending:
        key = pending.pop()
        if key not in needed:
            needed.add(key)
            pending.extend(dep for dep in nodes[key]["requires"] if dep not in done)
    return next(
        (
            key
            for key in state["route"]
            if key in needed and done.issuperset(nodes[key]["requires"])
        ),
        None,
    )


def description(offer):
    if offer["kind"] == "minutes":
        return (
            f"今天只安排一个 {offer['minutes']} 分钟内的动作，确认后生效。"
            if offer["minutes"]
            else "今天暂停安排，确认后生效。"
        )
    if offer["kind"] == "focus":
        return f"到 {offer['ends_on']} 优先练「{offer['title']}」，确认后生效。"
    return f"下次来信推到明天 {offer['clock']}，确认后生效。"


def entries(state):
    for row in state["history"]:
        if "_offers" in row:
            yield from row["_offers"]
        elif row.get("adjustment_offer"):
            yield dict(
                id=row["id"],
                offer=row["adjustment_offer"],
                binding=row.get("_adjustment_binding"),
                confirmed=row.get("adjustment_confirmed", False),
                revoked=row.get("adjustment_revoked", False),
                expired=row.get("adjustment_expired", False),
            )


def status(state, entry, latest, now):
    offer = entry["offer"]
    kind = offer["kind"]
    saved = state.get("_adjustments", {}).get(kind, {})
    if entry.get("revoked"):
        return "revoked"
    if (
        entry.get("expired")
        or not entry["binding"]
        or entry["binding"] != binding(state, offer)
        or not offer["starts_on"] <= day(now).isoformat() <= offer["ends_on"]
        or (kind == "reminder" and due_at(offer) <= now)
    ):
        return "expired"
    if saved.get("id") == entry["id"]:
        return "confirmed"
    return (
        "confirmable"
        if latest == entry["id"] and not entry.get("confirmed")
        else "expired"
    )


def view_offers(state, now):
    found = list(entries(state))
    latest = {entry["offer"]["kind"]: entry["id"] for entry in found}
    return {
        entry["id"]: entry["offer"]
        | dict(
            id=entry["id"],
            status=status(state, entry, latest[entry["offer"]["kind"]], now),
            applies_to="account_today"
            if entry["offer"]["kind"] == "minutes"
            else "coach",
        )
        for entry in found
    }


def set_flag(state, key, flag):
    for row in state["history"]:
        for entry in row.get("_offers", []):
            if entry["id"] == key:
                entry[flag] = True
                return
        if row["id"] == key and row.get("adjustment_offer"):
            row["adjustment_" + flag] = True
            return


def invalidate(state, *, all_offers=False):
    for entry in entries(state):
        if all_offers or entry["binding"] != binding(state, entry["offer"]):
            set_flag(state, entry["id"], "expired")
            kind = entry["offer"]["kind"]
            if state.get("_adjustments", {}).get(kind, {}).get("id") == entry["id"]:
                del state["_adjustments"][kind]
