"""Presentation-only identity and calendar summaries, isolated from the tutor prompt."""

import json
import time
from datetime import timedelta
from typing import Literal

from fastapi import Depends, HTTPException, Query, Response
from pydantic import Field

from .club import date
from .domain import Record
from .evidence import unavailable_sources, valid_scope

SCHEMA = """
CREATE TABLE IF NOT EXISTS learner_card(
    owner TEXT PRIMARY KEY, display TEXT NOT NULL, motto TEXT NOT NULL,
    emblem TEXT NOT NULL, theme TEXT NOT NULL, revision INTEGER NOT NULL);
"""


class Identity(Record):
    display: str = Field(default="", max_length=20)
    motto: str = Field(default="", max_length=36)
    emblem: Literal["letter", "peak", "planet", "plane", "beacon"] = "letter"
    theme: Literal["dawn", "sunset", "night"] = "dawn"
    revision: int = Field(default=0, ge=0, strict=True)


def identity(con, user):
    row = con.execute(
        "SELECT display,motto,emblem,theme,revision FROM learner_card WHERE owner=?",
        (user,),
    ).fetchone()
    return dict(row) if row else Identity().model_dump()


def study_day(state, row, hidden, now):
    """Use the same local calendar and exclusions for totals and drill-down."""
    at = row.get("at")
    if not at or at > now or row.get("id") in hidden:
        return None
    if (row.get("exercise") or {}).get("rehearsal"):
        return None
    if row.get("outcome") and not valid_scope(state, row):
        return None
    dialog = row.get("command") in ("talk", "interview") and (
        row.get("user") or row.get("media")
    )
    if row.get("outcome") or row.get("artifact") or dialog:
        return date(at)
    return None


def personal_report(states, year, now):
    # Count dated actions, never turn a past result into a current skill credential.
    years = {date(now).year, year}
    days = set()
    coaches = set()
    months = [dict(days=0, practice=0, works=0, assisted=0) for _ in range(12)]
    for cid, state in states:
        hidden = unavailable_sources(state)
        for row in state["history"]:
            day = study_day(state, row, hidden, now)
            if not day:
                continue
            practice = bool(row.get("outcome"))
            work = bool(row.get("artifact"))
            years.add(day.year)
            if day.year != year:
                continue
            coaches.add(cid)
            month = months[day.month - 1]
            if day not in days:
                days.add(day)
                month["days"] += 1
            if work:
                month["works"] += 1
            if practice:
                month["practice"] += 1
                if (
                    row["outcome"] == "assisted"
                    or row.get("helped")
                    or (row.get("skill_result") or {}).get("helped")
                ):
                    month["assisted"] += 1
    streak = longest = 0
    previous = None
    for day in sorted(days):
        streak = streak + 1 if previous and day - previous == timedelta(days=1) else 1
        longest = max(longest, streak)
        previous = day
    totals = {k: sum(m[k] for m in months) for k in months[0]}
    return dict(
        year=year,
        years=sorted(years, reverse=True),
        months=months,
        **totals,
        coaches=len(coaches),
        longest=longest,
        first=str(min(days)) if days else None,
        last=str(max(days)) if days else None,
    )


def install(app, db, owner):
    @app.post("/api/learner-card")
    def update(form: Identity, user=Depends(owner)):
        with db() as con:
            con.execute("BEGIN IMMEDIATE")
            if identity(con, user)["revision"] != form.revision:
                raise HTTPException(409, "资料已在别处修改，请返回「我的」刷新")
            con.execute(
                "INSERT OR REPLACE INTO learner_card VALUES(?,?,?,?,?,?)",
                (
                    user,
                    form.display,
                    form.motto,
                    form.emblem,
                    form.theme,
                    form.revision + 1,
                ),
            )
            return identity(con, user)

    @app.get("/api/yearbook")
    def yearbook(
        response: Response,
        year: int | None = Query(default=None, ge=1970),
        user=Depends(owner),
    ):
        now = time.time()
        year = year or date(now).year
        if year > date(now).year:
            raise HTTPException(422, "请选择已开始的年份")
        response.headers["Cache-Control"] = "no-store"
        with db() as con:
            rows = con.execute("SELECT id,state FROM coaches WHERE owner=?", (user,))
            return personal_report(
                ((cid, json.loads(raw)) for cid, raw in rows), year, now
            )
