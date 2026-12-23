"""Choose a feasible session with at most one immediate action per coach."""

from .review import attempts, day
from .continuity import basis, reviews
from .adjustments import focus_target


def options(state, now):
    if not state["plan"] or state.get("pending"):
        return []
    exercise = state.get("exercise")
    nodes = {n["id"]: n for n in state["plan"]["nodes"]}
    current = state["current"]
    localday = day(now)
    studied = any(
        day(r["at"]) == localday
        for r in attempts(state, newest_first=True)
        if r.get("at")
    )
    due = reviews(state, now)
    due_by_node = {item["node"]: item for item in due}
    items = []
    preferred = focus_target(state, now)
    done = set(state["done"])

    def add(key, reason, value, priority=0, *, launch=False):
        n = nodes[key]
        lesson = n.get("lesson") or {}
        minutes = lesson.get("minutes", 5)
        review = due_by_node.get(key, {})
        focus = review.get("focus")
        if focus and review.get("repeats", 0) >= 2 and not exercise and not priority:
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
                basis=basis("resume")
                if exercise
                else review.get("basis") or basis("next"),
                priority=priority,
                value=value + (3 if state.get("pinned") else 0) + (0 if studied else 6),
                task=exercise["title"]
                if exercise
                else focus or lesson.get("steps", [n["title"]])[0],
            )
        )
        if launch:
            items[-1]["practice_node"] = key

    if exercise:
        add(exercise["node"], "接着完成", 100, priority=3)
        return items
    if current and current.startswith("fix_"):
        add(current, "补练", 92, priority=2)
    if preferred in done:
        add(preferred, "本周重点", 90, priority=1)
    elif preferred and not any(x["node"] == preferred for x in items):
        add(preferred, "本周重点", 92, priority=2, launch=preferred != current)
    for item in due:
        if item["days"] <= 0 and not any(x["node"] == item["node"] for x in items):
            score = {"retry": 90, "assisted": 74, "pass": 55}[item["result"]]
            if item["repeats"] >= 2:
                score = max(score, 91)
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


def rank(item):
    return item.get("priority", 0), item["value"]


def choose(groups, minutes, *, single=False):
    # Grouped knapsack. Never include the same coach twice or schedule a blocked successor.
    best = {0: (0, 0, 0, 0, [])}
    first = max((item for group in groups for item in group), key=rank, default=None)
    if first and first["minutes"] > minutes and (first.get("priority") or single):
        return public([short_action(first, minutes)])
    if single:
        return public([first]) if first else []
    for group in groups:
        updated = best.copy()
        for item in group:
            for cost, (*score, items) in best.items():
                total = cost + item["minutes"]
                if total > minutes:
                    continue
                score = [*score[:3], score[3] + item["value"]]
                if priority := item.get("priority"):
                    score[3 - priority] += 1
                if tuple(score) > updated.get(total, (-1, 0, 0, 0, []))[:4]:
                    updated[total] = (*score, items + [item])
        best = updated
    selected = max(best.values(), key=lambda x: x[:4])[-1]
    if not selected and first:
        selected = [short_action(first, minutes)]
    return public(selected)


def short_action(item, minutes):
    resume = item.get("basis", {}).get("reason") == "resume"
    return {
        **item,
        "minutes": minutes,
        "reason": item["reason"] if resume else "短时热身",
        "task": "回到原题，先写下一步"
        if resume
        else "只试一次「" + item.get("task", "当前动作") + "」，记下卡点",
        "targeted": False,
        "warmup": True,
    }


def public(items):
    return [
        {k: v for k, v in item.items() if k not in ("value", "priority")}
        for item in sorted(items, key=rank, reverse=True)
    ]
