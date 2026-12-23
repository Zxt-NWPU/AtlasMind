"""A disposable graph workspace, scoped to one coach turn."""

from pydantic import Field

from .domain import (
    Key,
    Lesson,
    Node,
    Plan,
    Record,
    Short,
    check,
    install,
    needs_confirmation,
)


class Inspect(Record):
    id: Key | None = None


class Dependencies(Record):
    id: Key
    requires: list[Key] = Field(max_length=12)


class Rename(Record):
    id: Key
    title: Short


class Detail(Record):
    id: Key
    lesson: Lesson


class Edit(Record):
    detail: list[Detail] = Field(default_factory=list, max_length=12)
    add: list[Node] = Field(default_factory=list, max_length=12)
    rename: list[Rename] = Field(default_factory=list, max_length=12)
    set_requires: list[Dependencies] = Field(default_factory=list, max_length=12)
    remove: list[Key] = Field(default_factory=list, max_length=12)
    stage: Short | None = None
    goal: Short | None = None


def difference(before, after):
    old = {n["id"]: n for n in before["nodes"]}
    new = {n.id: n.model_dump() for n in after.nodes}
    changes = []
    if before["goal"] != after.goal:
        changes.append("长期目标改为「" + after.goal + "」")
    if before["stage"] != after.stage:
        changes.append("阶段目标改为「" + after.stage + "」")
    for key, n in new.items():
        if key not in old:
            changes.append("新增「" + n["title"] + "」")
        else:
            if old[key]["title"] != n["title"]:
                changes.append(
                    "「" + old[key]["title"] + "」改为「" + n["title"] + "」"
                )
            if old[key].get("lesson") != n.get("lesson"):
                changes.append("更新练习「" + n["title"] + "」")
            if set(old[key]["requires"]) != set(n["requires"]):
                changes.append("调整「" + n["title"] + "」的先修")
    for key, n in old.items():
        if key not in new:
            changes.append("移除「" + n["title"] + "」")
    return changes


class Workspace:
    def __init__(self, state):
        self.state = state
        self.plan = Plan.model_validate(state["plan"])
        self.current = state["current"]

    def inspect(self, args):
        focus = args.id or self.current
        nodes = {n.id: n for n in self.plan.nodes}
        if not focus:
            return self.plan.model_dump()
        check(focus in nodes, "未找到这个节点")
        downstream = {focus}
        direct = []
        for key in self.plan.route():
            if focus in nodes[key].requires:
                direct.append(key)
            if downstream.intersection(nodes[key].requires):
                downstream.add(key)
        return dict(
            node=nodes[focus].model_dump(),
            current=self.current,
            parents=[nodes[key].model_dump() for key in nodes[focus].requires],
            children=[nodes[key].model_dump() for key in direct],
            affected=[key for key in nodes if key in downstream and key != focus],
        )

    def edit(self, patch):
        # Work from fresh dicts. Rejected batches must leave earlier batches intact.
        nodes = {n.id: n.model_dump() for n in self.plan.nodes}
        for n in patch.add:
            check(n.id not in nodes, "新增节点编号已存在")
            nodes[n.id] = n.model_dump()
        for item in [*patch.rename, *patch.set_requires, *patch.detail]:
            check(
                item.id in nodes and item.id not in patch.remove,
                "编辑的节点不存在或已被删除",
            )
            if isinstance(item, Rename) and item.title != nodes[item.id]["title"]:
                nodes[item.id]["lesson"] = None
            nodes[item.id].update(item.model_dump())
        for key in patch.remove:
            check(key in nodes, "要删除的节点不存在")
            del nodes[key]
        candidate = Plan(
            goal=patch.goal or self.plan.goal,
            stage=patch.stage or self.plan.stage,
            nodes=list(nodes.values()),
        )
        # Prioritize new prerequisites at the position of their earliest dependent.
        # Reuse the previous topological order to avoid jumping to a parallel branch.
        order = self.plan.route()
        rank = {key: i for i, key in enumerate(order)}
        for key in reversed(candidate.route()):
            for parent in nodes[key]["requires"]:
                rank[parent] = min(
                    rank.get(parent, len(order)), rank.get(key, len(order))
                )
        if patch.set_requires:
            candidate.nodes.sort(key=lambda n: rank.get(n.id, len(order)))
        changes = difference(self.plan.model_dump(), candidate)
        check(changes, "没有有效变更")
        preview = dict(self.state)
        install(preview, candidate)
        self.plan = candidate
        self.current = preview["current"]
        return dict(
            changes=changes,
            current=self.current,
            route=candidate.route(),
            needs_confirmation=needs_confirmation(self.state, candidate),
        )
