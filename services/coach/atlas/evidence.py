"""Visibility of learning evidence. The original submission stays in history."""

from .domain import Record
from pydantic import Field
from typing import Literal


class Change(Record):
    revision: int = Field(ge=0)
    action: Literal["correct", "withdraw"]
    criterion: int | None = Field(default=None, ge=0, le=4)
    note: str | None = Field(default=None, min_length=1, max_length=280)


def decisions(state, source):
    return state.get("_evidence_visibility", {}).get(source, {})


def is_affected(state, source):
    return bool(decisions(state, source))


def filtered_attempt(state, row):
    flags = decisions(state, row.get("id"))
    if not flags:
        return row
    if "all" in flags:
        return None
    marks = [
        mark | {"_criterion_index": i, "reason": "此标准保留原判断"}
        for i, mark in enumerate(row.get("marks", []))
        if str(i) not in flags
    ]
    if not marks:
        return None
    return row | dict(
        _partial_visibility=True,
        marks=marks,
        user="",
        reply="",
        media=None,
        adjustment=None,
    )


def teaching_history(state):
    hidden = unavailable_sources(state)
    return [row for row in state["history"] if row.get("id") not in hidden]


def unavailable_sources(state):
    hidden = set(state.get("_evidence_visibility", {}))
    for row in state["history"]:
        if (
            row.get("outcome") and row.get("scope") and not valid_scope(state, row)
        ) or any(link in hidden for link in dependencies(row)):
            hidden.add(row.get("id"))
    hidden.discard(None)
    return hidden


def dependencies(row):
    return (
        row.get("quote_id"),
        row.get("_transfer_from"),
        row.get("based_on"),
        (row.get("exercise") or {}).get("based_on"),
    )


def reference(state, row, hidden):
    flags = decisions(state, row["id"])
    status = (
        "withdrawn"
        if "all" in flags
        else "limited"
        if flags
        else "stale"
        if row["id"] in hidden or not valid_scope(state, row)
        else "active"
    )
    return {
        "status": status,
        "quotable": status == "active"
        and not row.get("skill_result")
        and not (row.get("exercise") or {}).get("rehearsal"),
    }


def mastery(state):
    from .review import attempts, outcome

    sources = {}
    for row in attempts(state, newest_first=True):
        if (
            outcome(row) == "pass"
            and not row.get("_partial_visibility")
            and not (row.get("exercise") or {}).get("rehearsal")
        ):
            sources.setdefault(row["node"], row.get("id"))
    return {
        key: dict(status="proven", source=sources[key])
        if sources.get(key)
        else {"status": "recheck"}
        for key in state["done"]
    }


def valid_scope(state, row):
    return bool(
        row.get("scope") and row["scope"] == state["scopes"].get(row.get("node"))
    )


def summarize(state, row):
    flags = decisions(state, row["id"])
    return dict(
        source=row["id"],
        node=row["node"],
        scope=row.get("scope"),
        at=row.get("at"),
        result=row["outcome"],
        helped=bool(row.get("helped")),
        valid=valid_scope(state, row) and "all" not in flags,
        criteria=[
            dict(
                index=i,
                title=mark["title"],
                result=mark["result"],
                status=(flags.get("all") or flags.get(str(i), {})).get(
                    "action", "active"
                ),
            )
            for i, mark in enumerate(row.get("marks", []))
        ],
        status=flags.get("all", {}).get("action", "active"),
    )


def assessment(state, source):
    return next(
        (
            row
            for row in reversed(state["history"])
            if row["id"] == source and row.get("outcome") and row.get("node")
        ),
        None,
    )


def detail(state, row):
    return summarize(state, row) | dict(
        exercise=row.get("exercise"),
        response=row.get("user"),
        responses=row.get("responses"),
        media=row.get("media"),
        feedback=row.get("reply"),
        marks=row.get("marks", []),
        changes=list(decisions(state, row["id"]).values()),
    )


def listing(state, before, limit):
    stop = (
        len(state["history"]) if before is None else min(before, len(state["history"]))
    )
    items = []
    for index in range(stop - 1, -1, -1):
        row = state["history"][index]
        if not row.get("outcome") or not row.get("node"):
            continue
        if len(items) == limit:
            return {"items": items, "before": index + 1, "revision": state["revision"]}
        items.append(summarize(state, row))
    return {"items": items, "before": None, "revision": state["revision"]}
