"""Scoped project proposals, immutable submissions and independent transfer checks."""

import re
from datetime import timedelta
from typing import Literal

from pydantic import ConfigDict, Field, model_validator

from .domain import Key, Record, Short, check
from .evidence import unavailable_sources
from .review import day


class Criterion(Record):
    node: Key
    text: Short


class Proposal(Record):
    title: Short
    scenario: str = Field(min_length=6, max_length=480)
    deliverable: str = Field(min_length=4, max_length=240)
    minutes: int = Field(ge=2, le=60)
    nodes: list[Key] = Field(min_length=2, max_length=4)
    criteria: list[Criterion] = Field(min_length=1, max_length=4)

    @model_validator(mode="after")
    def distinct(self):
        check(len(set(self.nodes)) == len(self.nodes), "能力点不能重复")
        check(
            len({c.text for c in self.criteria}) == len(self.criteria), "标准不能重复"
        )
        check(
            all(c.node in self.nodes for c in self.criteria), "标准必须对应本实战的节点"
        )
        return self


class Start(Record):
    revision: int = Field(ge=0)
    offer: Key
    request_id: Key


class Attachment(Record):
    turn: Key
    index: int = Field(default=0, ge=0, le=3)


class Write(Record):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)
    revision: int = Field(ge=0)
    version: int = Field(ge=0)
    request_id: Key
    action: Literal["draft", "submit", "transfer", "prepare_transfer", "archive"]
    parent: Key | None = None
    text: str | None = Field(default=None, min_length=1, max_length=12000)
    helped: bool = False
    materials: list[Attachment] = Field(default_factory=list, max_length=4)

    @model_validator(mode="after")
    def content(self):
        if self.action == "prepare_transfer":
            check(
                self.parent
                and self.text is None
                and not self.helped
                and not self.materials,
                "补题仅绑定原稿",
            )
            return self
        check(
            self.action == "archive" or (self.text and self.text.strip()),
            "需要保存或提交的作品",
        )
        return self


class Correction(Record):
    revision: int = Field(ge=0)
    version: int = Field(ge=0)
    criterion: int = Field(ge=0, le=3)
    note: str = Field(min_length=1, max_length=280)


class Mark(Record):
    criterion: int = Field(ge=0, le=3)
    result: Literal["met", "partial", "missing", "unknown"]
    quote: str | None = Field(default=None, min_length=1, max_length=240)
    note: str = Field(min_length=2, max_length=200)
    material: int | None = Field(default=None, ge=0, le=3)


class Feedback(Record):
    marks: list[Mark] = Field(min_length=1, max_length=4)
    next_step: str = Field(min_length=2, max_length=220)
    transfer_question: str | None = Field(default=None, min_length=3, max_length=240)
    transfer_criterion: int | None = Field(default=None, ge=0, le=3)


class TransferPrompt(Record):
    question: str = Field(min_length=6, max_length=240)
    criterion: int = Field(ge=0, le=3)


def latest_draft(project):
    return next(
        (r for r in reversed(project["submissions"]) if r["kind"] == "draft"), None
    )


def qualifying(state, project):
    original = latest_draft(project)
    if not original or not original.get("independent") or original.get("corrections"):
        return None
    hidden = unavailable_sources(state)
    if any(item["turn"] in hidden for item in original.get("materials", [])):
        return None
    return original


def transfer_state(state, project):
    if project["status"] == "archived":
        return "archived"
    if not valid(state, project):
        return "stale"
    if project["status"] == "complete":
        return "complete" if qualifying(state, project) else "needs_revision"
    if not (original := qualifying(state, project)):
        return "needs_revision" if project["submissions"] else "awaiting_draft"
    transfer = project.get("transfer")
    return (
        "ready"
        if transfer and transfer.get("parent") == original["id"]
        else "needs_question"
    )


def pending_transfers(cid, state):
    if state.get("pending"):
        return []
    pending = []
    for project in state.get("_projects", {}).values():
        if transfer_state(state, project) != "needs_question" or blockers(
            state, project["spec"]
        ):
            continue
        pending.append(
            dict(
                coach=cid,
                project=project["id"],
                parent=latest_draft(project)["id"],
                revision=state["revision"],
                version=project["version"],
                title=project["spec"]["title"],
                status="needs_question",
                action="prepare_transfer",
            )
        )
    return pending


def valid_question(project, original, candidate):
    standard = candidate.criterion
    question = candidate.question.strip()
    stem = re.sub(r"[\W_]+", "", question.casefold())
    source = re.sub(r"[\W_]+", "", original["text"].casefold())
    scenario = re.sub(r"[\W_]+", "", project["spec"]["scenario"].casefold())
    quotes = [
        re.sub(r"[\W_]+", "", (m.get("quote") or "").casefold())
        for m in (original.get("feedback") or {}).get("marks", [])
    ]
    if (
        standard >= len(project["spec"]["criteria"])
        or len(stem) < 6
        or not question.endswith(("？", "?"))
        or len(re.findall(r"[?？]", question)) != 1
        or re.search(r"https?:|www\.|[<>@\n]|(?:参考|正确|标准)答案", question)
        or stem in source
        or stem in scenario
        or any(len(q) >= 8 and q in stem for q in quotes)
    ):
        return None
    return dict(parent=original["id"], criterion=standard, question=question)


def prepared_question(state, project):
    """Use an authored scenario only when its guide and frozen criteria still match."""
    cases = {
        "pitch": (
            "我想试一次完整答辩",
            "社区图书馆的评委质疑一个借阅工具，你会怎样说明哪一类读者在哪一步遇到什么困难？",
        ),
        "paper": (
            "我想试一次完整读图",
            "一张新图显示周末登记人数从40增至50，复核这条结论时你会怎样交代基数及时间范围？",
        ),
        "uke": (
            "我想试一次空弦和换弦对照",
            "换成三拍一组的空弦练习，试两组后你会怎样记录自己接上第一拍的动作？",
        ),
    }
    if entry := cases.get(state.get("guide")):
        seed = explicit(state, entry[0])
        if seed and project["spec"] == seed.model_dump():
            return TransferPrompt(question=entry[1], criterion=0)
    return None


def scope(state, spec):
    return {node: state.get("scopes", {}).get(node) for node in spec["nodes"]}


def blockers(state, spec):
    nodes = {n["id"]: n for n in (state.get("plan") or {}).get("nodes", [])}
    pending = [
        parent
        for node in spec["nodes"]
        for parent in nodes.get(node, {}).get("requires", [])
    ]
    missing = set()
    while pending:
        key = pending.pop()
        if key not in missing and key not in state["done"]:
            missing.add(key)
            pending.extend(nodes[key]["requires"])
    return [key for key in state["route"] if key in missing]


def valid(state, offer):
    current = scope(state, offer["spec"])
    return bool(
        not state.get("pending")
        and all(current.values())
        and current == offer["scopes"]
        and offer.get("epoch", 0) == state.get("_project_epoch", 0)
    )


def make_offer(state, proposal):
    spec = proposal.model_dump()
    scopes = scope(state, spec)
    if all(scopes.values()):
        return dict(spec=spec, scopes=scopes, epoch=state.get("_project_epoch", 0))
    return None


def explicit(state, text):
    phrase = re.sub(r"\s+", "", text).rstrip("。！!")
    seed = {
        ("pitch", "我想试一次完整答辩"): (
            "练习一次项目答辩",
            "学校评委要求你解释项目为谁解决了什么困难，并验证效果。",
            "写一段答辩陈述和一个可以复核的比较",
            ["pitch_1", "pitch_2"],
            ["明确对象和一个可观察的困难", "写出比较数据和一个样本限制"],
        ),
        ("paper", "我想试一次完整读图"): (
            "给同伴解释研究图表",
            "读书会上，同伴请你说明图中两组数据是否支持结论。",
            "写两句话解读图表，附一条证据边界",
            ["paper_1", "paper_2"],
            ["交代基数与时间范围", "给出一个反例或证据限制"],
        ),
        ("uke", "我想试一次空弦和换弦对照"): (
            "空弦和换弦对照",
            "用同一舒适速度分别扫一次空弦和换弦，听两次组间接拍。",
            "记录两次自述，能录音时可附对照材料",
            ["uke_1", "uke_2"],
            ["描述空弦接拍时观察到的动作", "比较换弦接拍并说明无法确认的部分"],
        ),
    }.get((state.get("guide"), phrase))
    if seed:
        title, scenario, deliverable, nodes, criteria = seed
        return Proposal(
            title=title,
            scenario=scenario,
            deliverable=deliverable,
            minutes=8,
            nodes=nodes,
            criteria=[Criterion(node=n, text=t) for n, t in zip(nodes, criteria)],
        )
    return None


def view(state, project, *, full=False):
    meta = {
        k: v
        for k, v in project.items()
        if k not in ("submissions", "_requests", "draft", "_start")
    }
    meta.update(
        valid=valid(state, project),
        prerequisites=blockers(state, project["spec"]),
        transfer_state=transfer_state(state, project),
    )
    if meta["transfer_state"] not in ("ready", "complete", "archived"):
        meta["transfer"] = None
    if full:
        meta["draft"] = project.get("draft")
        meta["submissions"] = project["submissions"]
    else:
        meta["submissions"] = [
            {
                k: v
                for k, v in row.items()
                if k not in ("text", "feedback", "corrections")
            }
            for row in project["submissions"]
        ]
    return meta


def prepare(state, project, request):
    check(project["status"] != "archived", "实战已归档")
    check(project["status"] != "complete" or request.action == "archive", "实战已完成")
    check(
        request.action == "archive"
        or (valid(state, project) and not blockers(state, project["spec"])),
        "路线已变化或先修未完成",
    )
    main = latest_draft(project)
    if request.action == "archive":
        return None
    check(request.parent == (main["id"] if main else None), "请选择当前原稿作为父版本")
    if request.action == "prepare_transfer":
        check(qualifying(state, project), "当前原稿须独立达标")
        return None
    if request.action == "transfer":
        check(qualifying(state, project), "当前原稿须独立达标")
        transfer = project.get("transfer")
        check(
            transfer and transfer["parent"] == request.parent,
            "需先为已达标原稿准备复验题",
        )
        check(not request.helped, "换情境复验请独立尝试")
        check(
            re.sub(r"\W+", "", request.text) != re.sub(r"\W+", "", main["text"]),
            "请使用新情境的作答",
        )
        return [transfer["criterion"]]
    return list(range(len(project["spec"]["criteria"])))


def assessed(project, request, grading, expected, now, materials=()):
    check(
        sorted(mark.criterion for mark in grading.marks) == expected,
        "点评必须逐项对应冻结标准",
    )
    for mark in grading.marks:
        source = request.text
        if mark.material is not None:
            check(mark.material < len(materials), "点评引用的材料不存在")
            source = materials[mark.material]["evidence"]
        check(
            mark.quote is None or mark.quote in source,
            "点评引用必须逐字出现在本稿或实际材料",
        )
        check(mark.result != "met" or bool(mark.quote), "达标必须有原文证据")
    met = all(mark.result == "met" for mark in grading.marks) and not request.helped
    kind = "transfer" if request.action == "transfer" else "draft"
    row = dict(
        id=request.request_id,
        parent=request.parent,
        kind=kind,
        at=now,
        text=request.text,
        materials=[m["ref"] for m in materials],
        helped=request.helped,
        independent=met,
        feedback=grading.model_dump(),
    )
    project["submissions"].append(row)
    project["draft"] = None
    if kind == "transfer":
        project["status"] = "complete" if met else "revise"
        project["next_review"] = (
            None if met else (day(now) + timedelta(days=1)).isoformat()
        )
    else:
        project["status"] = "submitted" if met else "revise"
        project["transfer"] = None
        project["next_review"] = None
        if met and grading.transfer_question and grading.transfer_criterion in expected:
            q = TransferPrompt.model_construct(
                question=grading.transfer_question, criterion=grading.transfer_criterion
            )
            project["transfer"] = valid_question(project, row, q)
    return row


def compare(project, left, right):
    rows = {r["id"]: r for r in project["submissions"]}
    if left not in rows or right not in rows:
        return None
    old, new = rows[left], rows[right]
    marks = {m["criterion"]: m for m in old["feedback"]["marks"]}
    return [
        dict(
            criterion=m["criterion"],
            standard=project["spec"]["criteria"][m["criterion"]]["text"],
            before=marks[m["criterion"]],
            after=m,
            before_helped=old["helped"],
            after_helped=new["helped"],
        )
        for m in new["feedback"]["marks"]
        if m["criterion"] in marks
    ]
