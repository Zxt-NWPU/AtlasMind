"""Node-scoped practice intervals. A repeat on the same Beijing day is not a new day."""

from datetime import datetime, timedelta, timezone
from .evidence import decisions, dependencies, filtered_attempt, unavailable_sources

BEIJING = timezone(timedelta(hours=8))


def day(at):
    return datetime.fromtimestamp(at, BEIJING).date()


def attempts(state, node=None, *, newest_first=False):
    scopes = state.get("scopes", {})
    hidden = unavailable_sources(state)
    rows = reversed(state["history"]) if newest_first else state["history"]
    return (
        kept
        for row in rows
        if row.get("outcome") in ("pass", "retry", "assisted")
        and not row.get("skill_result")
        and row.get("scope")
        and row["scope"] == scopes.get(row.get("node"))
        and (node is None or node == row["node"])
        and not any(dep in hidden for dep in dependencies(row))
        and (row.get("id") not in hidden or decisions(state, row.get("id")))
        and (kept := filtered_attempt(state, row)) is not None
    )


def outcome(row):
    return (
        "assisted"
        if row["outcome"] == "pass" and (row.get("helped") or row.get("diagnostic"))
        else row["outcome"]
    )


def queue(state, now):
    if not state["plan"]:
        return []
    nodes = {n["id"]: n["title"] for n in state["plan"]["nodes"]}
    progress = {}
    for event in attempts(state):
        key = event.get("node")
        if not event.get("at") or key not in nodes:
            continue
        last, streak, _ = progress.get(key, (None, 0, None))
        date = day(event["at"])
        result = outcome(event)
        if event.get("_partial_visibility"):
            if all(mark["result"] == "met" for mark in event["marks"]):
                continue
            result = "retry"
        if result != "pass":
            streak = 0
        elif date != last or not streak:
            streak = min(3, streak + 1)
        progress[key] = date, streak, result
    items = []
    for key, (date, streak, result) in progress.items():
        if key not in state["done"] and key != state["current"]:
            continue
        delay = (1, 1, 3, 7)[streak] if result != "retry" else 0
        days = (date - day(now)).days + delay
        items.append(
            dict(
                node=key,
                title=nodes[key],
                result=result,
                days=days,
                interval=delay,
                completed=key in state["done"],
            )
        )
    return sorted(
        items,
        key=lambda item: (
            item["days"] > 0,
            item["result"] == "pass",
            item["days"],
            state["route"].index(item["node"]),
        ),
    )
