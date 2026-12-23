"""Node-scoped practice intervals. A repeat on the same Beijing day is not a new day."""

from datetime import datetime, timedelta, timezone

BEIJING = timezone(timedelta(hours=8))


def day(at):
    return datetime.fromtimestamp(at, BEIJING).date()


def queue(state, now):
    if not state["plan"]:
        return []
    scopes = state.get("scopes", {})
    nodes = {n["id"]: n["title"] for n in state["plan"]["nodes"]}
    progress = {}
    for event in state["history"]:
        key = event.get("node")
        if (
            not event.get("outcome")
            or not event.get("at")
            or key not in nodes
            or not event.get("scope")
            or event["scope"] != scopes.get(key)
        ):
            continue
        last, streak, _ = progress.get(key, (None, 0, None))
        date = day(event["at"])
        result = event["outcome"]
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
