"""Recompute a selected study action from current account state."""

from typing import Literal

from pydantic import Field

from . import adjustments, session_plan
from .domain import Key, Record
from .review import day

Budget = Literal[5, 10, 20, 30]


class Selection(Record):
    kind: Literal["resume", "warmup", "practice", "review", "lesson", "letter"]
    node: Key
    minutes: int = Field(ge=1, le=120)
    budget: Budget
    day: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    origin: Literal["today", "review", "letter"]
    letter_id: Key | None = None


class Request(Record):
    revision: int = Field(ge=0)
    request_id: Key
    launch: Selection
    response: str | None = Field(default=None, min_length=1, max_length=1000)


def available_budget(states, now, budget):
    limits = [
        offer["minutes"]
        for _, state in states
        if (offer := adjustments.active(state, now).get("minutes"))
    ]
    return min([budget, *limits]), bool(limits)


def selection(item, now, budget, origin="today", letter_id=None):
    if letter_id and item.get("question"):
        kind = "letter"
    elif item.get("warmup"):
        kind = "warmup"
    elif item["basis"]["reason"] == "resume":
        kind = "resume"
    elif item["review"]:
        kind = "review"
    elif (
        item.get("practice_node")
        or item.get("targeted")
        or item["basis"]["reason"] != "next"
    ):
        kind = "practice"
    else:
        kind = "lesson"
    return Selection(
        kind=kind,
        node=item["node"],
        minutes=item["minutes"],
        budget=budget,
        day=day(now).isoformat(),
        origin=origin,
        letter_id=letter_id,
    ).model_dump(exclude_none=True)


def agenda(states, now, budget):
    minutes, limited = available_budget(states, now, budget)
    if not minutes:
        return []
    groups = [
        [
            item | dict(coach=cid, name=state["name"], revision=state["revision"])
            for item in session_plan.options(state, now)
        ]
        for cid, state in states
    ]
    return [
        item | {"launch": selection(item, now, budget)}
        for item in session_plan.choose(groups, minutes, single=limited)
    ]


def review_actions(states, now, budget):
    # A review plan can launch only an action currently executable on the same agenda.
    return {
        (item["coach"], item["node"]): item["launch"] | {"origin": "review"}
        for item in agenda(states, now, budget)
    }


def prompt(state, item):
    if state.get("exercise"):
        return "保留原题。只写下准备先做的第一步，或指出卡住的位置。"
    if item["node"] == "uke_1" and state.get("guide") == "uke":
        return "空弦跟四拍下扫，再接下一组第一拍。只记你在哪一拍停了。"
    if item.get("focus"):
        return f"只举一个例子说明「{item['focus']}」，记下还说不清的一处。"
    node = next(n for n in state["plan"]["nodes"] if n["id"] == item["node"])
    first = ((node.get("lesson") or {}).get("steps") or [node["title"]])[0]
    return f"从「{first}」只试第一个动作，记下一处实际结果。"
