"""Pure lesson decisions. The model owns pedagogy, the service owns progress."""

from copy import deepcopy
from typing import Annotated, Literal
from uuid import uuid4

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictInt,
    PrivateAttr,
    StringConstraints,
    model_serializer,
    model_validator,
)

from .assessment import OBJECTIVE_KINDS, objective_outcome, validate_picks

Short = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
]
Key = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9_-]{1,32}$")]
OPEN_PRACTICE_KINDS = ("explain", "roleplay", "project")


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Lesson(Record):
    method: Literal["defend_claim", "compare_quantities", "isolate_variable"] | None = (
        None
    )
    objective: str = Field(min_length=4, max_length=180)
    steps: list[Short] = Field(min_length=1, max_length=5)
    criteria: list[Short] = Field(min_length=1, max_length=4)
    criterion_ids: list[Key] | None = Field(default=None, max_length=4)
    example: str | None = Field(default=None, max_length=300)
    pitfall: str | None = Field(default=None, max_length=160)
    minutes: int = Field(default=5, ge=1, le=120)

    @model_validator(mode="after")
    def concrete(self):
        descriptions = [self.objective, *self.steps, *self.criteria]
        if len(set(descriptions)) != len(descriptions):
            raise ValueError("目标、练法、标准要分别写清，避免重复")
        if self.criterion_ids is not None and (
            len(self.criterion_ids) != len(self.criteria)
            or len(set(self.criterion_ids)) != len(self.criteria)
        ):
            raise ValueError("标准编号必须逐项对应且不能重复")
        return self

    @model_serializer(mode="wrap")
    def preserve_optional_ids(self, serialize):
        value = serialize(self)
        if self.method is None:
            value.pop("method", None)
        if self.criterion_ids is None:
            value.pop("criterion_ids", None)
        return value


class Node(Record):
    id: Key
    title: Short
    lesson: Lesson | None = None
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
        if any(len(set(n.requires)) != len(n.requires) for n in self.nodes):
            raise ValueError("先修不能重复")
        order = []
        while pending:
            key = next((k for k, v in pending.items() if v.issubset(order)), None)
            if key is None:
                raise ValueError("先修引用不存在或形成循环")
            order.append(key)
            del pending[key]
        return order


class PracticeTask(Record):
    title: Short
    prompt: str = Field(min_length=1, max_length=1800)
    criteria: list[Short] = Field(min_length=1, max_length=5)


class Challenge(PracticeTask):
    kind: Literal[
        "choice",
        "multiple",
        "order",
        "explain",
        "roleplay",
        "project",
        "diagnose",
        "scenario",
        "dialogue",
    ]
    items: list[Short] = Field(default_factory=list, max_length=10)
    criterion_ids: list[Key | None] | None = Field(default=None, max_length=5)
    answer_key: list[StrictInt] | None = Field(default=None, max_length=10)

    @model_validator(mode="after")
    def valid(self):
        if self.criterion_ids is not None:
            ids = [key for key in self.criterion_ids if key is not None]
            check(
                len(self.criterion_ids) == len(self.criteria)
                and len(ids) == len(set(ids)),
                "标准编号必须逐项对应且不能重复",
            )
        if self.kind in OBJECTIVE_KINDS and (
            len(set(self.items)) != len(self.items) or len(self.items) < 2
        ):
            raise ValueError("选项需要至少两个，且不能重复")
        if self.kind == "dialogue" and self.items:
            raise ValueError("对练仅提出当前问题")
        if self.kind == "scenario" and not (
            2 <= len(self.items) <= 4
            and len(set(self.items)) == len(self.items) == len(self.criteria)
        ):
            raise ValueError("连环追问需要 2 到 4 个不同问题，每问对应一条标准")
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


class Mark(Record):
    criterion: int = Field(ge=0, le=4)
    result: Literal["met", "partial", "missing"]
    reason: str = Field(min_length=1, max_length=200)


class Supplement(Record):
    title: Short
    lesson: Lesson


class Adjustment(Record):
    revisit: str | None = Field(default=None, max_length=160)
    strategy: Literal[
        "clarify", "scaffold", "contrast", "transfer", "reflect", "demonstrate"
    ]
    why: str = Field(min_length=2, max_length=180)
    next_step: str = Field(min_length=2, max_length=160)
    supplement: Supplement | None = None


class Routine(Record):
    days: list[Annotated[StrictInt, Field(ge=1, le=7)]] = Field(
        min_length=1, max_length=7
    )
    clock: str = Field(pattern=r"^(?:[01][0-9]|2[0-3]):[0-5][0-9]$")
    minutes: Literal[5, 10, 20, 30] = 10

    @model_validator(mode="after")
    def weekdays(self):
        if len(set(self.days)) != len(self.days):
            raise ValueError("重复的星期")
        self.days.sort()
        return self


class AdjustmentIntent(Record):
    kind: Literal["minutes", "focus", "reminder"]
    quote: str = Field(min_length=2, max_length=160)
    minutes: StrictInt | None = Field(default=None, ge=0, le=120)
    target: Short | None = None


class NodeSources(Record):
    node: Key
    sources: list[Annotated[StrictInt, Field(ge=1)]] = Field(min_length=1, max_length=3)
    focus: Short | None = None


class Decision(Record):
    learning_links: list[Annotated[StrictInt, Field(ge=1)]] = Field(
        default_factory=list, max_length=2
    )
    node_sources: list[NodeSources] = Field(default_factory=list, max_length=80)
    _materials: dict = PrivateAttr(default_factory=dict)
    _probe: bool = PrivateAttr(default=False)
    temporary: list[AdjustmentIntent] = Field(default_factory=list, max_length=3)
    project: dict | None = None
    routine: Routine | None = None
    teaching: Short | None = None
    personality: Short | None = None
    adjustment: Adjustment | None = None
    _drill: dict | None = PrivateAttr(default=None)
    _coached: bool = PrivateAttr(default=False)
    _follow: dict | None = PrivateAttr(default=None)
    marks: list[Mark] = Field(default_factory=list, max_length=5)
    _steps: list[str] = PrivateAttr(default_factory=list)
    _lesson_path: dict | None = PrivateAttr(default=None)
    _kit: dict | None = PrivateAttr(default=None)
    _readings: dict | None = PrivateAttr(default=None)
    _lab: dict | None = PrivateAttr(default=None)
    _changes: list[str] = PrivateAttr(default_factory=list)
    approach: str | None = Field(default=None, max_length=240)
    artifact: Material | None = None
    action: Literal["ask", "create", "teach", "revise", "assess", "review"]
    reply: str = Field(min_length=1, max_length=6000)
    name: Short | None = None
    avatar: int = Field(default=3, ge=0, le=11)
    plan: Plan | None = None
    exercise: Challenge | None = None
    outcome: Literal["pass", "retry", "assisted"] | None = None
    preference: Short | None = None
    personal: Short | None = None
    suggestions: list[Short] = Field(default_factory=list, max_length=3)


class Rehearsal(Record):
    attempt_id: Key | None = None
    task: PracticeTask | None = None

    @model_validator(mode="after")
    def one_source(self):
        if (self.attempt_id is None) == (self.task is None):
            raise ValueError("请选择一次历史作答或填写自定练习")
        return self


class Turn(Record):
    lesson_action: Literal["start", "pause", "resume", "stop"] | None = None
    lesson_criterion: Annotated[StrictInt, Field(ge=0, le=4)] | None = None
    planned: dict | None = None
    _planned_node: str | None = PrivateAttr(default=None)
    letter_id: Key | None = None
    reply_letter_id: Key | None = None
    practice_node: Key | None = None
    _invitation: dict | None = PrivateAttr(default=None)
    _recent_letter: dict | None = PrivateAttr(default=None)
    anchor_id: Key | None = None
    wrap: bool = False
    quote_id: Key | None = None
    files: list[Upload] = Field(default_factory=list, max_length=4)
    review_node: Key | None = None
    resource_node: Key | None = None
    extend_route: bool = False
    file: Upload | None = None
    search: bool | None = None
    thinking: bool = True
    coach_loop: bool = False
    topic_node: Key | None = None
    request_id: Key
    revision: int = Field(ge=0)
    text: str = Field(default="", max_length=8000)
    command: Literal[
        "talk",
        "submit",
        "skip",
        "undo",
        "confirm",
        "cancel",
        "inherit",
        "forget",
        "end_review",
        "interview",
        "hint",
        "end_dialogue",
        "rehearse",
    ] = "talk"
    exercise_id: Key | None = None
    hint_level: Annotated[StrictInt, Field(ge=1, le=2)] | None = None
    rehearsal: Rehearsal | None = None
    picks: list[int] = Field(default_factory=list, max_length=10)
    helped: bool = False
    responses: list[
        Annotated[
            str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1200)
        ]
    ] = Field(default_factory=list, max_length=4)

    @model_validator(mode="after")
    def validate_turn(self):
        if self.topic_node and (
            self.command != "talk"
            or self.review_node
            or self.resource_node
            or self.reply_letter_id
            or self.extend_route
            or self.lesson_action
            or self.planned
            or not self.text.strip()
        ):
            raise ValueError("请单独讨论地图节点")
        if self.lesson_action and (
            self.command != "talk"
            or self.uploads
            or self.quote_id
            or self.letter_id
            or self.reply_letter_id
            or self.review_node
            or self.resource_node
            or self.extend_route
            or self.text
            or self.exercise_id
            or self.planned
        ):
            raise ValueError("请单独操作小课")
        if self.lesson_criterion is not None and self.lesson_action != "start":
            raise ValueError("只在开始小课时选择标准")
        if self.responses and (self.command != "submit" or self.picks or self.text):
            raise ValueError("请在每一问下分别作答")
        if self.file and self.files:
            raise ValueError("请只使用一个附件列表")
        if self.hint_level is not None and self.command != "hint":
            raise ValueError("请在练习中请求提示")
        if (self.command == "rehearse") != (self.rehearsal is not None):
            raise ValueError("请指定要重复的练习")
        return self

    @property
    def uploads(self):
        return [self.file] if self.file else self.files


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


def needs_confirmation(s, plan):
    before = s["plan"]
    old = {n["id"]: n["title"] for n in before["nodes"]}
    return before["goal"] != plan.goal or not any(
        old.get(n.id) == n.title for n in plan.nodes
    )


def assessment_scope(node):
    lesson = node.get("lesson") or {}
    return (
        node["title"],
        frozenset(node.get("requires", [])),
        lesson.get("objective"),
        frozenset(criterion_ids(node).items())
        if lesson.get("criterion_ids")
        else frozenset(lesson.get("criteria", [])),
    )


def criterion_ids(node):
    lesson = node.get("lesson") or {}
    return dict(zip(lesson.get("criterion_ids") or [], lesson.get("criteria", [])))


def bind_criteria(node, exercise):
    declared = criterion_ids(node)
    exact = {title: key for key, title in declared.items()}
    supplied = exercise.get("criterion_ids") or [None] * len(exercise["criteria"])
    mapped = [
        key or exact.get(title) for key, title in zip(supplied, exercise["criteria"])
    ]
    ids = [key for key in mapped if key is not None]
    check(
        set(ids) <= declared.keys()
        and len(ids) == len(set(ids))
        and all(
            not key or title not in exact or key == exact[title]
            for key, title in zip(mapped, exercise["criteria"])
        ),
        "标准编号必须对应当前教案中的不同标准",
    )
    if ids:
        exercise["criterion_ids"] = mapped
    else:
        exercise.pop("criterion_ids", None)
    return exercise


def install(s, plan):
    carry = set()
    exercise = s["exercise"]
    before = s["plan"]
    scopes = s.setdefault("scopes", {})
    if before:
        s["_previous_library"] = s.get("_library", {})
        s["previous"] = {
            k: deepcopy(s[k]) for k in ("plan", "done", "skipped", "route", "scopes")
        }
        old = {n["id"]: n for n in before["nodes"]}
        if before["goal"] == plan.goal:
            for i in plan.route():
                n = next(n for n in plan.nodes if n.id == i)
                if (
                    i in old
                    and assessment_scope(old[i]) == assessment_scope(n.model_dump())
                    and set(n.requires).issubset(carry)
                ):
                    carry.add(i)
        for k in ("done", "skipped"):
            s[k] = [i for i in s[k] if i in carry]
    s["scopes"] = {
        n.id: scopes[n.id] if n.id in carry and n.id in scopes else uuid4().hex
        for n in plan.nodes
    }
    s.update(plan=plan.model_dump(), route=plan.route(), exercise=None, pending=None)
    s["_library"] = {
        k: v for k, v in s.get("_library", {}).items() if k in s["scopes"].values()
    }
    locate(s)
    if exercise and exercise["node"] == s["current"] and s["current"] in carry:
        s["exercise"] = exercise


def validate_extension(s, plan=None):
    check(
        s["plan"]
        and not s["exercise"]
        and not s["pending"]
        and not s["current"]
        and set(s["done"]) == set(s["route"])
        and len(s["route"]) < 80,
        "请先完成当前阶段",
    )
    if plan is None:
        return
    before = Plan.model_validate(s["plan"])
    count = len(before.nodes)
    check(
        plan.goal == before.goal
        and plan.stage != before.stage
        and plan.nodes[:count] == before.nodes,
        "拓展时请保留原目标和已完成节点，另起阶段名称",
    )
    more = plan.nodes[count:]
    check(
        1 <= len(more) <= 4 and all(n.requires and n.lesson for n in more),
        "请追加一到四步，每步都要有练法和先修",
    )
    check(
        len(set(n.title for n in plan.nodes))
        == len(set(n.title for n in before.nodes)) + len(more),
        "请换用新的练习标题",
    )


def answer(s, t, has_media=False):
    ex = s["exercise"]
    check(ex and t.exercise_id == ex["id"], "练习已变化，请返回当前练习")
    items = ex["items"]
    if ex["kind"] == "scenario":
        check(len(items) == len(t.responses), "请完成每一问")
        return "\n\n".join(
            f"{i}. {q}\n{a}" for i, (q, a) in enumerate(zip(items, t.responses), 1)
        )
    check(not t.responses, "此练习不需要逐问回答")
    if ex["kind"] in OBJECTIVE_KINDS:
        validate_picks(ex["kind"], len(items), t.picks)
        return " → ".join(items[i] for i in t.picks) + (" " + t.text if t.text else "")
    check(t.text or has_media, "请提供作品或回答")
    return t.text


def public_exercise(exercise):
    if exercise is None:
        return None
    return {
        k: v
        for k, v in exercise.items()
        if k not in ("answer_key", "suspended", "_original_id", "_drill")
    }


def practice_id(exercise):
    return exercise.get("practice_id") or exercise.get("id")


def start_rehearsal(s, request):
    check(s["plan"] and s["route"] and not s["pending"], "请先确认私教的学习路线")
    check(not s["exercise"], "请先完成或结束手上的练习")
    new_id = uuid4().hex
    target = s["current"] or s["route"][-1]
    group = new_id
    if request.task:
        task = Challenge(kind="project", **request.task.model_dump())
    else:
        original = next((r for r in s["history"] if r["id"] == request.attempt_id), {})
        ex = original.get("exercise") or {}
        check(
            original.get("outcome") and ex and ex["kind"] != "dialogue",
            "请选择这个私教下的一次固定题作答",
        )
        group = practice_id(ex)
        if original.get("node") in s["route"]:
            target = original["node"]
        task = Challenge.model_validate(
            {
                **{k: ex[k] for k in ("title", "prompt", "criteria", "kind")},
                "items": ex.get("items", []),
                "answer_key": s.get("_practice_keys", {}).get(group),
            }
        )
    s["exercise"] = dict(
        **task.model_dump(exclude_none=True),
        id=new_id,
        practice_id=group,
        node=target,
        review=True,
        rehearsal=True,
    )
    return "已准备好「" + task.title + "」。"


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
    if c == "rehearse":
        return start_rehearsal(s, t.rehearsal)
    if c == "end_review":
        ex = s["exercise"] or {}
        check(ex.get("review"), "当前没有复习或固定练习")
        if ex.get("rehearsal"):
            check(t.exercise_id == ex["id"], "练习已变化，请返回当前练习")
        s["exercise"] = None
        return (
            "已结束这次练习。"
            if ex.get("rehearsal")
            else "已结束复习，继续原来的路线。"
        )
    if c in ("skip", "undo"):
        check(not (s["exercise"] or {}).get("rehearsal"), "请先结束当前固定练习")
    if c == "forget":
        return "已清除全局学习偏好。"
    if c == "inherit":
        s["personal"] = None
        return "已恢复全局偏好。"
    if c in ("confirm", "cancel"):
        check(s["pending"], "当前没有待确认的变更")
        materials = s.pop("_pending_library", {})
        if c == "confirm":
            install(s, Plan.model_validate(s["pending"]))
            store_materials(s, materials)
        s["pending"] = None
        return (
            "已更换路线，之前的作品仍可查看。" if c == "confirm" else "保留原来的路线。"
        )
    if c == "undo":
        check(s["previous"] and not s["pending"], "当前没有可撤销的调整")
        s.update(s["previous"])
        s["_library"] = s.pop("_previous_library", {})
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


def store_materials(s, materials):
    for node_id, links in materials.items():
        scope = s["scopes"][node_id]
        library = s.setdefault("_library", {})
        seen = {r["url"] for r in links}
        library[scope] = (
            links + [r for r in library.get(scope, []) if r["url"] not in seen]
        )[:6]


def apply(s, t, d, profile, media=None):
    """Only mutate the caller's isolated working copy after validating a complete turn."""
    row = {"user": t.text, "command": t.command, "id": t.request_id}
    if t.quote_id:
        row["quote_id"] = t.quote_id
    if media:
        row["media"] = media
    if d is None:
        row["reply"] = control(s, t)
        if t.command == "forget":
            profile.pop("preference", None)
    else:
        check(not s["pending"], "请先处理路线变更")
        if t.review_node:
            check(
                d.action == "assess"
                and t.review_node in s["done"]
                and not s["exercise"],
                "请为复习节点出题",
            )
        if (s["exercise"] or {}).get("review"):
            check(d.action in ("teach", "review"), "请先结束复习")
        if t.extend_route:
            check(d.action == "revise" and d.plan, "请先拓展学习路线")
            validate_extension(s, d.plan)
            row["from_stage"] = s["plan"]["stage"]
        if t.resource_node:
            check(
                d.action == "teach" and t.resource_node in s["route"],
                "查资料只能讲解指定节点",
            )
        row.update(reply=d.reply, suggestions=d.suggestions)
        if d._probe:
            row["_probe"] = True
        if (
            d.routine
            and t.command == "talk"
            and not t.review_node
            and not t.resource_node
            and (s["plan"] or d.action == "create")
        ):
            row["routine"] = d.routine.model_dump()
        if d.approach:
            row["approach"] = d.approach
        if d._steps:
            row["steps"] = d._steps
        if d._readings and d.action == "teach":
            row["_readings"] = d._readings
        if d._kit and d.action == "teach":
            row["_kit"] = d._kit
        if d._lesson_path and d.action == "teach" and not d.routine and not d.temporary:
            row["_lesson_path"] = d._lesson_path
        if (
            d._lab
            and d.action == "teach"
            and not (d.routine or d.temporary or d.project or s.get("exercise"))
        ):
            row["lab"] = d._lab
        if d._changes:
            row["changes"] = d._changes
        if not s["plan"]:
            check(d.action in ("ask", "create"), "创建阶段只能追问或创建")
        elif t.command == "submit":
            check(d.action == "review" and d.outcome, "需要评价原作")
            ex = s["exercise"]
            row["user"] = answer(s, t, bool(media))
            row["exercise"] = public_exercise(ex)
            if ex["kind"] != "dialogue":
                group = practice_id(ex)
                row["exercise"]["practice_id"] = group
                if ex.get("answer_key") is not None:
                    s.setdefault("_practice_keys", {})[group] = ex["answer_key"]
            if t.responses:
                check(d.marks, "请逐问点评")
                row["responses"] = t.responses
            row["node"] = ex["node"]
            if ex.get("rehearsal"):
                # History can identify a repeat without admitting it to mastery or spacing.
                row["_rehearsal_scope"] = s.get("scopes", {}).get(row["node"])
            else:
                row["scope"] = s.setdefault("scopes", {}).setdefault(
                    row["node"], uuid4().hex
                )
            row["review"] = bool(ex.get("review"))
            helped = row["helped"] = bool(t.helped or ex.get("assisted"))
            outcome = "assisted" if helped and d.outcome == "pass" else d.outcome
            local = local_review(ex, t.picks, helped or d.outcome == "assisted")
            if ex.get("rehearsal") and ex["kind"] in OPEN_PRACTICE_KINDS:
                check(d.marks, "请按各项练习标准点评")
            if local:
                outcome = local.outcome
                if outcome != d.outcome:
                    row.update(reply=local.reply, suggestions=[])
            if d.marks and not local:
                criteria = ex["criteria"]
                check(
                    sorted(m.criterion for m in d.marks) == list(range(len(criteria))),
                    "请按验收标准逐条点评",
                )
                row["marks"] = [
                    dict(title=criteria[m.criterion], result=m.result, reason=m.reason)
                    for m in sorted(d.marks, key=lambda mark: mark.criterion)
                ]
                if any(m.result != "met" for m in d.marks) and outcome != "retry":
                    outcome = "retry"
                    row.update(
                        reply="还有标准需要补充，请按点评再试一次。", suggestions=[]
                    )
            row["outcome"] = outcome
            if row["outcome"] == "pass" and not row["review"]:
                from .continuity import remaining_required_criterion

                remaining = remaining_required_criterion(s, row)
                if remaining:
                    row.update(
                        review=True,
                        reply=f"这一项做到了。接下来单独练「{remaining}」。",
                        suggestions=[],
                    )
                else:
                    s["done"].append(row["node"])
                    s["skipped"] = [i for i in s["skipped"] if i != row["node"]]
                    s["previous"] = None
                    locate(s)
            if row["outcome"] == "retry" and not ex.get("rehearsal"):
                s["exercise"] = dict(ex, id=uuid4().hex)
                if ex["kind"] != "dialogue":
                    s["exercise"]["practice_id"] = row["exercise"]["practice_id"]
            else:
                s["exercise"] = None
        else:
            check(d.action in ("teach", "revise", "assess"), "当前不是提交练习")
        if d.action == "ask":
            check(not d.plan and not d.exercise, "追问时不能建图")
        if d.action == "create":
            check(d.name and d.plan, "创建需要私教名字和地图")
            row["created"] = True
            if d.personality:
                s["personality"] = d.personality
            if d.teaching:
                s["teaching"] = d.teaching
            s.update(
                name=d.name, avatar=s["avatar"] if s.get("avatar_chosen") else d.avatar
            )
            install(s, d.plan)
        if d.action == "revise":
            check(d.plan and s["plan"], "调整需要完整地图")
            if needs_confirmation(s, d.plan):
                row["proposal"] = True
                s["pending"] = d.plan.model_dump()
            else:
                install(s, d.plan)
        if d.action == "assess" or (
            d.exercise and d.action in ("create", "revise") and not s["pending"]
        ):
            target = t.review_node or s["current"]
            check(d.exercise and target, "需要当前任务与练习")
            exercise = dict(
                **d.exercise.model_dump(exclude_none=True),
                id=uuid4().hex,
                node=target,
                review=bool(t.review_node),
            )
            node = next(n for n in s["plan"]["nodes"] if n["id"] == target)
            s["exercise"] = bind_criteria(node, exercise)
            row["issued"] = public_exercise(s["exercise"])
        if s["plan"] and t.command == "talk":
            row["focus"] = (
                t.topic_node
                or t.resource_node
                or t.review_node
                or (s["exercise"] or {}).get("node")
                or s["current"]
            )
            if row["focus"]:
                row["scope"] = s.setdefault("scopes", {}).setdefault(
                    row["focus"], uuid4().hex
                )
        if d.preference and not t.resource_node:
            profile["preference"] = d.preference
        if d.action == "teach" and not t.resource_node and not t.review_node:
            if d.personality:
                s["personality"] = d.personality
            if d.teaching:
                s["teaching"] = d.teaching
        if d.personal and not t.resource_node:
            s["personal"] = d.personal
        if d._materials:
            if s["pending"]:
                s["_pending_library"] = d._materials
            else:
                store_materials(s, d._materials)
    s["history"].append(row)
    s["revision"] += 1
