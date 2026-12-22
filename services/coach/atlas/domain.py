"""Pure lesson decisions. The model owns pedagogy, the service owns progress."""

from copy import deepcopy
from typing import Annotated, Literal
from uuid import uuid4

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictInt,
    StringConstraints,
    model_validator,
)

from .assessment import OBJECTIVE_KINDS, objective_outcome, validate_picks

Short = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
]
Key = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9_-]{1,32}$")]


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Node(Record):
    id: Key
    title: Short
    requires: list[Key] = Field(default_factory=list, max_length=12)


class Plan(Record):
    goal: Short
    stage: Short
    nodes: list[Node] = Field(min_length=1, max_length=80)

    @model_validator(mode="after")
    def valid(self):
        self.route()
        return self

    def route(self):
        # Model order is the tie-breaker among currently available actions.
        pending = {n.id: set(n.requires) for n in self.nodes}
        if len(pending) != len(self.nodes):
            raise ValueError("节点编号重复")
        order = []
        while pending:
            key = next((k for k, v in pending.items() if v.issubset(order)), None)
            if key is None:
                raise ValueError("先修引用不存在或形成循环")
            order.append(key)
            del pending[key]
        return order


class Challenge(Record):
    kind: Literal[
        "choice", "multiple", "order", "explain", "roleplay", "project", "diagnose"
    ]
    title: Short
    prompt: str = Field(min_length=1, max_length=1800)
    items: list[Short] = Field(default_factory=list, max_length=10)
    criteria: list[Short] = Field(min_length=1, max_length=5)
    answer_key: list[StrictInt] | None = Field(default=None, max_length=10)

    @model_validator(mode="after")
    def valid(self):
        if self.kind in OBJECTIVE_KINDS and (
            len(set(self.items)) != len(self.items) or len(self.items) < 2
        ):
            raise ValueError("选项需要至少两个，且不能重复")
        if self.answer_key is not None:
            if self.kind not in OBJECTIVE_KINDS:
                raise ValueError("开放题不能设置固定选项答案")
            validate_picks(self.kind, len(self.items), self.answer_key)
        return self


class Material(Record):
    title: Short
    kind: Literal["html", "txt"]
    content: str = Field(min_length=1, max_length=30000)


class Upload(Record):
    name: Short
    data: str = Field(max_length=11184812)


class Decision(Record):
    artifact: Material | None = None
    action: Literal["ask", "create", "teach", "revise", "assess", "review"]
    reply: str = Field(min_length=1, max_length=6000)
    name: Short | None = None
    avatar: int = Field(default=3, ge=0, le=3)
    plan: Plan | None = None
    exercise: Challenge | None = None
    outcome: Literal["pass", "retry", "assisted"] | None = None
    preference: Short | None = None
    personal: Short | None = None
    suggestions: list[Short] = Field(default_factory=list, max_length=3)


class Turn(Record):
    file: Upload | None = None
    search: bool = False
    request_id: Key
    revision: int = Field(ge=0)
    text: str = Field(default="", max_length=8000)
    command: Literal[
        "talk", "submit", "skip", "undo", "confirm", "cancel", "inherit", "forget"
    ] = "talk"
    exercise_id: Key | None = None
    picks: list[int] = Field(default_factory=list, max_length=10)
    helped: bool = False


def blank():
    return dict(
        revision=0,
        name=None,
        avatar=3,
        plan=None,
        route=[],
        done=[],
        skipped=[],
        current=None,
        history=[],
        exercise=None,
        pending=None,
        previous=None,
        personal=None,
    )


def check(condition, reason):
    if not condition:
        raise ValueError(reason)


def locate(s):
    if not s["plan"]:
        return
    deps = {n["id"]: n["requires"] for n in s["plan"]["nodes"]}
    available = [
        i for i in s["route"] if i not in s["done"] and set(deps[i]).issubset(s["done"])
    ]
    s["current"] = next(
        (i for i in available if i not in s["skipped"]),
        available[0] if available else None,
    )


def install(s, plan):
    before = s["plan"]
    if before:
        s["previous"] = {
            k: deepcopy(s[k]) for k in ("plan", "done", "skipped", "route")
        }
        old = {n["id"]: n for n in before["nodes"]}
        carry = set()
        if before["goal"] == plan.goal:
            for i in plan.route():
                n = next(n for n in plan.nodes if n.id == i)
                if old.get(i) == n.model_dump() and set(n.requires).issubset(carry):
                    carry.add(i)
        for k in ("done", "skipped"):
            s[k] = [i for i in s[k] if i in carry]
    s.update(plan=plan.model_dump(), route=plan.route(), exercise=None, pending=None)
    locate(s)


def answer(s, t, has_media=False):
    ex = s["exercise"]
    check(ex and t.exercise_id == ex["id"], "练习已变化，请返回当前练习")
    items = ex["items"]
    if ex["kind"] in OBJECTIVE_KINDS:
        validate_picks(ex["kind"], len(items), t.picks)
        return " → ".join(items[i] for i in t.picks) + (" " + t.text if t.text else "")
    check(t.text or has_media, "请提供作品或回答")
    return t.text


def public_exercise(exercise):
    if exercise is None:
        return None
    return {k: v for k, v in exercise.items() if k != "answer_key"}


def local_review(exercise, picks, helped):
    outcome = objective_outcome(exercise, picks, helped=helped)
    if outcome is None:
        return None
    if outcome == "pass":
        reply = "答对了。这次练习已记录。"
    elif outcome == "assisted":
        reply = "答对了。这次借助了提示，可以再尝试一次独立挑战。"
    else:
        reply = {
            "choice": "这次选项不符合题意。再看看题目给出的条件。",
            "multiple": "本次选择还不完整或包含多余选项。请逐项核对题目条件。",
            "order": "这次顺序不对。先找出哪些步骤需要等前一步完成。",
            "diagnose": "选中的环节不是本题的错误所在。可以逐步核对条件和结果。",
        }[exercise["kind"]]
    return Decision(action="review", reply=reply, outcome=outcome)


def control(s, t):
    c = t.command
    if c == "forget":
        return "已清除全局学习偏好。"
    if c == "inherit":
        s["personal"] = None
        return "已恢复全局偏好。"
    if c in ("confirm", "cancel"):
        check(s["pending"], "当前没有待确认的变更")
        if c == "confirm":
            install(s, Plan.model_validate(s["pending"]))
        s["pending"] = None
        return (
            "已更换路线，之前的作品仍可查看。" if c == "confirm" else "保留原来的路线。"
        )
    if c == "undo":
        check(s["previous"] and not s["pending"], "当前没有可撤销的调整")
        s.update(s["previous"])
        s.update(previous=None, exercise=None)
        locate(s)
        return "恢复到了调整前的路线。"
    if c == "skip":
        check(s["current"] and not s["pending"], "当前没有可跳过的任务")
        prev = deepcopy(s["skipped"])
        old = s["current"]
        if old not in s["skipped"]:
            s["skipped"].append(old)
        locate(s)
        check(s["current"] != old, "其他任务都需要这一步，可以让私教换个练法。")
        s.update(previous={"skipped": prev}, exercise=None)
        return "先试另一项，跳过的任务会保留。"
    raise ValueError("未知操作")


def apply(s, t, d, profile, media=None):
    """Only mutate the caller's isolated working copy after validating a complete turn."""
    row = {"user": t.text, "command": t.command, "id": t.request_id}
    if media:
        row["media"] = media
    if d is None:
        row["reply"] = control(s, t)
        if t.command == "forget":
            profile.pop("preference", None)
    else:
        check(not s["pending"], "请先处理路线变更")
        row.update(reply=d.reply, suggestions=d.suggestions)
        if not s["plan"]:
            check(d.action in ("ask", "create"), "创建阶段只能追问或创建")
        elif t.command == "submit":
            check(d.action == "review" and d.outcome, "需要评价原作")
            row["user"] = answer(s, t, bool(media))
            row["exercise"] = public_exercise(s["exercise"])
            row["node"] = s["current"]
            row["helped"] = t.helped
            outcome = "assisted" if t.helped and d.outcome == "pass" else d.outcome
            local = local_review(
                s["exercise"], t.picks, t.helped or d.outcome == "assisted"
            )
            if local:
                outcome = local.outcome
                if outcome != d.outcome:
                    row.update(reply=local.reply, suggestions=[])
            row["outcome"] = outcome
            if row["outcome"] == "pass":
                s["done"].append(s["current"])
                s["skipped"] = [i for i in s["skipped"] if i != s["current"]]
                s["previous"] = None
                locate(s)
            if row["outcome"] == "retry":
                s["exercise"] = dict(s["exercise"], id=uuid4().hex)
            else:
                s["exercise"] = None
        else:
            check(d.action in ("teach", "revise", "assess"), "当前不是提交练习")
        if d.action == "ask":
            check(not d.plan and not d.exercise, "追问时不能建图")
        if d.action == "create":
            check(d.name and d.plan, "创建需要私教名字和地图")
            s.update(name=d.name, avatar=d.avatar)
            install(s, d.plan)
        if d.action == "revise":
            check(d.plan and s["plan"], "调整需要完整地图")
            old = s["plan"]
            if old["goal"] != d.plan.goal or not set(s["route"]).intersection(
                d.plan.route()
            ):
                s["pending"] = d.plan.model_dump()
            else:
                install(s, d.plan)
        if d.action == "assess" or (d.exercise and d.action == "create"):
            check(d.exercise and s["current"], "需要当前任务与练习")
            s["exercise"] = dict(
                **d.exercise.model_dump(exclude_none=True),
                id=uuid4().hex,
                node=s["current"],
            )
            row["issued"] = public_exercise(s["exercise"])
        if d.preference:
            profile["preference"] = d.preference
        if d.personal:
            s["personal"] = d.personal
    s["history"].append(row)
    s["revision"] += 1
