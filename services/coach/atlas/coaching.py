"""Focus the teaching prompt on scoped practice without inferring mastery from chat."""

from . import evidence, projects
from .continuity import recall
from .review import attempts as scoped_attempts, outcome


def attempts(state, node):
    rows = []
    for r in scoped_attempts(state, node, newest_first=True):
        rows.append(
            dict(
                result=outcome(r),
                strategy=r.get("adjustment"),
                task=(r.get("exercise") or {}).get("prompt", "")[:280],
                response=r["user"][:340],
                feedback=r["reply"][:320],
                gaps=[m["title"] for m in r.get("marks", []) if m["result"] != "met"],
            )
        )
        if len(rows) == 3:
            break
    return rows


def guidance(state, node):
    rows = attempts(state, node)
    memory = recall(state, node)
    record = next((r for r in memory["practice"] if r["node"] == node), None)
    if len(rows) >= 2 and all(r["result"] == "retry" for r in rows[:2]):
        suggestion = "连续两次未通过，先辨别是误读题意、先修缺口还是执行困难，再选最短补练。不要照抄上轮讲解。"
    elif rows and rows[0]["result"] == "assisted":
        suggestion = "上次借助了提示，先给一个相似但未见过的情境，让学习者独立完成。"
    elif rows and rows[0]["result"] == "retry":
        suggestion = "针对上次具体遗漏，给最小提示，不要泄露答案。"
    elif record and record["gaps"]:
        suggestion = "还有未解决的标准，先验证这一项，证据不足时只追问一个具体动作。"
    elif rows and rows[0]["result"] == "pass":
        suggestion = "上次已通过，换场景检验迁移，避免原题复述。"
    else:
        suggestion = "从已有信息开始，不推断用户已经掌握。"
    if rows and rows[0].get("strategy"):
        suggestion += "结合上次安排：" + rows[0]["strategy"]["next_step"]
    parent = next(
        (
            r
            for r in scoped_attempts(state, newest_first=True)
            if (r.get("bridge") or {}).get("id") == node and r.get("adjustment")
        ),
        None,
    )
    if parent:
        suggestion += "这是针对上次作答的补练。只练缺口：" + parent["adjustment"]["why"]
    return dict(
        node=node,
        recent_first=rows,
        suggested_strategy=suggestion,
        memory=memory,
        next_practice=next_practice(state, node),
    )


def snapshot(s, target):
    plan = s["plan"]
    # Omit unrelated long lessons. The read_graph tool still has the full local graph.
    if not plan:
        return None
    return {
        **plan,
        "nodes": [
            n if n["id"] == target else {k: v for k, v in n.items() if k != "lesson"}
            for n in plan["nodes"]
        ],
    }


def observation(state, node):
    return next(
        (
            {"kind": "self_report", "response": row["user"][:400]}
            for row in reversed(state["history"])
            if row.get("command") == "warmup"
            and row.get("focus") == node
            and row.get("scope") == state["scopes"].get(node)
        ),
        None,
    )


def project_practice(state, node=None):
    if state.get("pending"):
        return None
    hidden = evidence.unavailable_sources(state)
    choices = []
    for item in state.get("_projects", {}).values():
        if item["status"] in ("archived", "complete") or not projects.valid(
            state, item
        ):
            continue
        if not item["submissions"]:
            continue
        row = item["submissions"][-1]
        if any(ref["turn"] in hidden for ref in row.get("materials", [])):
            continue
        for mark in row["feedback"]["marks"]:
            criterion = mark["criterion"]
            standard = item["spec"]["criteria"][criterion]
            if node is not None and standard["node"] != node:
                continue
            correction = row.get("corrections", {}).get(str(criterion))
            if mark["result"] == "met" and not correction and not row["helped"]:
                continue
            value = dict(
                kind="project",
                project=item["id"],
                version=item["version"],
                source=row["id"],
                node=standard["node"],
                criterion=criterion,
                standard=standard["text"],
                strategy="clarify"
                if correction
                else "independent_retry"
                if row["helped"]
                else "contrast",
            )
            if correction:
                value["user_correction"] = correction
            elif quote := mark.get("quote"):
                ref = mark.get("material")
                location = row.get("materials", [])[ref] if ref is not None else None
                if location:
                    value["evidence"] = dict(quote=quote, material=location)
                elif (offset := row["text"].find(quote)) >= 0:
                    value["evidence"] = dict(quote=quote, offset=offset)
            choices.append((row["at"], value))
            break
    return max(choices, key=lambda x: x[0])[1] if choices else None


def next_practice(state, node):
    if not node or state.get("pending"):
        return None
    prior = next(scoped_attempts(state, node, newest_first=True), None)
    if suggestion := project_practice(state, node):
        return suggestion
    if not prior or not prior.get("id"):
        return {"kind": "observe", "node": node}
    result = outcome(prior)
    marks = prior.get("marks", [])
    missing = next(
        ((i, mark) for i, mark in enumerate(marks) if mark["result"] != "met"), None
    )
    strategy = {
        "pass": "new_context",
        "assisted": "independent_retry",
        "retry": "contrast",
    }[result]
    info = dict(kind="practice", source=prior["id"], node=node, strategy=strategy)
    if missing:
        i, mark = missing
        info.update(criterion=mark.get("_criterion_index", i), standard=mark["title"])
    return info
