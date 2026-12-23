"""Choose a feasible session with at most one immediate action per coach."""

from .review import day
from .continuity import reviews


def options(state, now):
    if not state["plan"] or state.get("pending"):
        return []
    exercise = state.get("exercise")
    nodes = {n["id"]: n for n in state["plan"]["nodes"]}
    current = state["current"]
    studied = any(
        day(r["at"]) == day(now)
        for r in reversed(state["history"])
        if r.get("at") and r.get("outcome")
    )
    due = reviews(state, now)
    items = []

    def add(key, reason, value):
        n = nodes[key]
        lesson = n.get("lesson") or {}
        minutes = lesson.get("minutes", 5)
        review = next((r for r in due if r["node"] == key), {})
        focus = review.get("focus")
        if focus and review.get("repeats", 0) >= 2 and not exercise:
            minutes = min(minutes, 5)
            reason = "只练一个难点"
        if focus:
            value += min(review["repeats"], 3) * 7
        items.append(
            dict(
                node=key,
                title=n["title"],
                minutes=minutes,
                reason=reason,
                focus=focus,
                targeted=reason == "只练一个难点",
                review=key in state["done"],
                value=value + (3 if state.get("pinned") else 0) + (0 if studied else 6),
                task=exercise["title"]
                if exercise
                else focus or lesson.get("steps", [n["title"]])[0],
            )
        )

    if exercise:
        add(exercise["node"], "接着完成", 100)
        return items
    for item in due:
        if item["days"] <= 0:
            score = {"retry": 90, "assisted": 74, "pass": 55}[item["result"]]
            add(
                item["node"],
                {"retry": "再练一次", "assisted": "独立再试", "pass": "到期复习"}[
                    item["result"]
                ],
                score + min(12, -item["days"]),
            )
    if current and not any(item["node"] == current for item in items):
        add(
            current,
            "补练" if current.startswith("fix_") else "下一步",
            92 if current.startswith("fix_") else 45,
        )
    return items


def choose(groups, minutes):
    # Grouped knapsack. Never include the same coach twice or schedule a blocked successor.
    best = {0: (0, [])}
    partial = None
    for group in groups:
        updated = best.copy()
        for item in group:
            if partial is None or item["value"] > partial["value"]:
                partial = item
            for cost, (score, items) in best.items():
                total = cost + item["minutes"]
                if (
                    total > minutes
                    or score + item["value"] <= updated.get(total, (-1, None))[0]
                ):
                    continue
                updated[total] = (score + item["value"], items + [item])
        best = updated
    selected = max(best.values(), key=lambda x: x[0])[1]
    if not selected and partial:
        selected = [
            {**partial, "minutes": minutes, "reason": "短时热身", "warmup": True}
        ]
    return [
        {k: v for k, v in item.items() if k != "value"}
        for item in sorted(selected, key=lambda item: -item["value"])
    ]
