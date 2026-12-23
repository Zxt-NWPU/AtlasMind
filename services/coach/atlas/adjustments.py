"""Confirmed, coach-scoped changes to a session or its next reminder."""

import re
from datetime import timedelta

from .review import day


_FOCUS = re.compile(r"(?:这周|本周)(?:我)?(?:想)?先练(.{1,60})")
_REMIND = re.compile(r"明天(?:再)?提醒(?:一下)?我")


def wording(text):
    return re.sub(r"\s+", "", text).strip("。！!？?")


def proposed(state, text, now):
    """Recognize complete requests so teaching talk can still use model decisions."""
    if not state.get("plan"):
        return None
    text = wording(text)
    today = day(now)
    dates = dict(starts_on=today.isoformat(), ends_on=today.isoformat())
    if match := re.fullmatch(
        r"(?:我)?今天(?:我)?(?:只有|只能练|只练|只剩|有)([一二两三四五六七八九十]|[0-9]{1,3})分钟",
        text,
    ):
        raw = match[1]
        minutes = (
            int(raw)
            if raw.isascii()
            else {
                **{v: i for i, v in enumerate("零一二三四五六七八九十")},
                "两": 2,
            }[raw]
        )
        if 1 <= minutes <= 120:
            return dict(kind="minutes", minutes=minutes, **dates)
    if match := _FOCUS.fullmatch(text):
        query = match[1]
        nodes = state["plan"]["nodes"]
        exact = [n for n in nodes if query.casefold() in n["title"].casefold()]
        criteria = [
            n
            for n in nodes
            if any(
                query.casefold() in c.casefold()
                for c in (n.get("lesson") or {}).get("criteria", [])
            )
        ]
        matching = (
            exact
            or criteria
            or [
                n
                for n in nodes
                if query.casefold()
                in ((n.get("lesson") or {}).get("objective", "")).casefold()
            ]
        )
        if len(matching) == 1:
            node = matching[0]
            dates["ends_on"] = (
                today + timedelta(days=7 - today.isoweekday())
            ).isoformat()
            return dict(kind="focus", node=node["id"], title=node["title"], **dates)
    if _REMIND.fullmatch(text) and state.get("routine"):
        dates["ends_on"] = (today + timedelta(days=1)).isoformat()
        return dict(kind="reminder", clock=state["routine"]["clock"], **dates)
    return None


def clarification(state, text):
    if not state.get("plan"):
        return None
    text = wording(text)
    if _FOCUS.fullmatch(text):
        return "你想优先练路线里的哪一项？"
    if _REMIND.fullmatch(text):
        return "你想先约在每周哪天的几点收到来信？"
    return None


def binding(state, offer):
    if offer["kind"] == "focus":
        return state.get("scopes", {}).get(offer["node"])
    if offer["kind"] == "reminder":
        if state.get("routine"):
            return {
                "routine": state["routine"],
                "revision": state.get("_routine_revision"),
            }
        return None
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
        return f"今天只安排一个 {offer['minutes']} 分钟内的动作，确认后生效。"
    if offer["kind"] == "focus":
        return f"到 {offer['ends_on']} 优先练「{offer['title']}」，确认后生效。"
    return f"下次来信推到明天 {offer['clock']}，确认后生效。"
