"""One opt-in Beijing-time schedule per coach. No model or push service in the timer."""

import asyncio
import re
from contextlib import asynccontextmanager
from datetime import datetime, time as clock_time, timedelta
import json
import logging
import sqlite3
import time
from uuid import uuid4
from .review import BEIJING, attempts, day, outcome
from . import adjustments, coaching, session_plan

SCHEMA = """
CREATE TABLE IF NOT EXISTS appointments(coach TEXT PRIMARY KEY, due REAL NOT NULL);
CREATE INDEX IF NOT EXISTS due_idx ON appointments(due);
CREATE TABLE IF NOT EXISTS letters(
 coach TEXT NOT NULL, localday TEXT NOT NULL, id TEXT UNIQUE NOT NULL,
 created REAL NOT NULL, opened INTEGER DEFAULT 0, body TEXT NOT NULL,
 PRIMARY KEY(coach,localday));
"""


def following(routine, now):
    today = datetime.fromtimestamp(now, BEIJING)
    hour, minute = map(int, routine["clock"].split(":"))
    for offset in range(8):
        d = (today + timedelta(days=offset)).replace(
            hour=hour, minute=minute, second=0, microsecond=0
        )
        if d.isoweekday() in routine["days"] and d.timestamp() > now:
            return d.timestamp()
    raise ValueError("需要选择星期")


def on_day(routine, local_day):
    if routine and local_day.isoweekday() in routine["days"]:
        return datetime.combine(
            local_day, clock_time.fromisoformat(routine["clock"]), BEIJING
        ).timestamp()
    return None


def cancel(con, cid, *, purge=False):
    con.execute("DELETE FROM appointments WHERE coach=?", (cid,))
    if purge:
        con.execute("DELETE FROM letters WHERE coach=?", (cid,))
    else:
        con.execute("UPDATE letters SET opened=2 WHERE coach=?", (cid,))


def close_review(state):
    if (state.get("exercise") or {}).get("letter"):
        state["exercise"] = None


def change(con, cid, routine, now):
    # Preserve today's uniqueness key, even when the agreement is changed twice.
    cancel(con, cid)
    if routine:
        con.execute(
            "INSERT INTO appointments VALUES(?,?)", (cid, following(routine, now))
        )


def set_due(con, cid, state, now):
    offer = adjustments.active(state, now).get("reminder")
    routine = state.get("routine")
    if offer and adjustments.due_at(offer) > now:
        due = adjustments.due_at(offer)
    elif routine:
        due = following(routine, now)
    else:
        con.execute("DELETE FROM appointments WHERE coach=?", (cid,))
        return
    con.execute(
        "INSERT INTO appointments VALUES(?,?) ON CONFLICT(coach) DO UPDATE SET due=excluded.due",
        (cid, due),
    )


def compose(state, now, minutes=None):
    if any(
        outcome(row) == "pass" and row.get("at") and day(row["at"]) == day(now)
        for row in attempts(state)
    ):
        return None
    budget = (
        (state.get("routine") or {}).get("minutes", 10) if minutes is None else minutes
    )
    time_limit = adjustments.active(state, now).get("minutes")
    if time_limit:
        budget = min(budget, time_limit["minutes"])
    candidates = session_plan.options(state, now)
    if not candidates or not budget:
        return
    # Keep a short warm-up on an urgent weak point ahead of an unrelated easy task.
    task = session_plan.choose([candidates], budget, single=True)[0]
    title = "「" + task["title"] + "」"
    scoped = list(attempts(state, task["node"]))
    source = task["basis"].get("source")
    previous = next(
        (r for r in reversed(scoped) if not source or r.get("id") == source),
        {},
    )
    prompt = (previous.get("adjustment") or {}).get("revisit") or ""
    original = previous.get("exercise") or {}
    ready = (
        not state["exercise"]
        and not task.get("warmup")
        and original.get("criteria")
        and len(prompt) >= 5
        and len(re.findall(r"[?？]", prompt)) == 1
        and not re.search(r"(?i)https?:|www\.|\d{7,}|@|[<>]", prompt)
    )
    if ready:
        task["question"] = prompt
        task["criteria"] = original["criteria"]
        if original.get("criterion_ids"):
            task["criterion_ids"] = original["criterion_ids"]
        text = prompt
    elif state["exercise"]:
        if task.get("focus"):
            text = "再试一次" + title + "吧。这次只盯住一点，" + task["focus"] + "。"
        else:
            text = "上次的「" + state["exercise"]["title"] + "」，要接着练吗？"
    elif task.get("focus"):
        text = "今天再试试" + title + "，这次留意「" + task["focus"] + "」。"
    elif task["reason"] == "独立再试":
        text = "上次用过提示。今天换个例子，独立试试" + title + "？"
    elif task["review"]:
        text = "还记得" + title + "吗？先别翻笔记，试着讲给我听。"
    elif task["reason"] == "补练":
        text = "我们先练" + title + "，再回到上次那一题。"
    else:
        text = (
            "今天练" + title + "。" + task["task"]
            if task["task"] != task["title"]
            else "今天来练" + title + "吧。"
        )
    project = None
    if not ready and not state["exercise"] and not task.get("warmup"):
        project = coaching.project_practice(state, task["node"])
        if project:
            text = "上次作品里，先核对「" + project["standard"] + "」这一项。"
    if task.get("warmup") and not state["exercise"]:
        text = f"今天先用 {budget} 分钟热身。" + text
    return dict(
        **task,
        text=text,
        scope=state["scopes"][task["node"]],
        exercise=(state["exercise"] or {}).get("id"),
        attempt=latest_attempt(state, task["node"]),
        **(
            {
                "project_practice": {
                    k: project[k] for k in ("project", "version", "source", "criterion")
                }
            }
            if project
            else {}
        ),
    )


def latest_attempt(state, key):
    return next(
        (r["id"] for r in reversed(list(attempts(state, key))) if r.get("id")), None
    )


def quiet(con, cid):
    recent = con.execute(
        "SELECT opened FROM letters WHERE coach=? AND opened!=2 ORDER BY localday DESC LIMIT 3",
        (cid,),
    ).fetchall()
    return len(recent) == 3 and all(r[0] in (0, 4) for r in recent)


def deliver(con, now):
    # Each transaction re-reads state and the appointment together. Nothing touches dialogue revisions.
    if not con.execute(
        "SELECT 1 FROM appointments WHERE due<=? LIMIT 1", (now,)
    ).fetchone():
        return
    con.execute("BEGIN IMMEDIATE")
    rows = con.execute(
        "SELECT a.coach,c.owner,c.state FROM appointments a LEFT JOIN coaches c ON c.id=a.coach WHERE due<=? ORDER BY due LIMIT 100",
        (now,),
    ).fetchall()
    from .launch import available_budget

    accounts = {}
    for cid, owner, raw in rows:
        state = json.loads(raw) if raw else {}
        routine = state.get("routine")
        snooze = adjustments.active(state, now).get("reminder")
        if not routine and not snooze:
            con.execute("DELETE FROM appointments WHERE coach=?", (cid,))
            continue
        # On restart skip past days but still deliver today's agreed session once.
        ordinary = on_day(routine, day(now))
        latest = adjustments.due_at(snooze) if snooze else ordinary
        if latest and day(latest) == day(now) and latest <= now and not quiet(con, cid):
            if owner not in accounts:
                accounts[owner] = [
                    (key, json.loads(stored))
                    for key, stored in con.execute(
                        "SELECT id,state FROM coaches WHERE owner=?", (owner,)
                    )
                ]
            budget, _ = available_budget(
                accounts[owner], now, (routine or {}).get("minutes", 10)
            )
            body = compose(state, now, budget)
        else:
            body = None
        if body:
            if not routine:
                body["one_off"] = snooze["id"]
            con.execute(
                "INSERT OR IGNORE INTO letters(coach,localday,id,created,body) VALUES(?,?,?,?,?)",
                (
                    cid,
                    str(day(now)),
                    uuid4().hex,
                    now,
                    json.dumps(body, ensure_ascii=False),
                ),
            )
        set_due(con, cid, state, now)
        con.execute(
            "DELETE FROM letters WHERE coach=? AND localday<?",
            (cid, str(day(now) - timedelta(days=30))),
        )


def current(state, body, now=None):
    key = body["node"]
    project = body.get("project_practice")
    if project:
        advice = coaching.project_practice(state, key)
        if not advice or any(advice[k] != value for k, value in project.items()):
            return False
    return bool(
        (
            state.get("routine")
            or (
                body.get("one_off")
                and state.get("_adjustments", {}).get("reminder", {}).get("id")
                == body["one_off"]
            )
        )
        and not state.get("pending")
        and (not body.get("question") or body.get("criteria"))
        and state.get("scopes", {}).get(key) == body["scope"]
        and (state.get("exercise") or {}).get("id") == body["exercise"]
        and latest_attempt(state, key) == body["attempt"]
        and (
            key == state.get("current")
            or key in state["done"]
            or (
                body.get("practice_node") == key
                and adjustments.focus_target(state, time.time() if now is None else now)
                == key
            )
        )
    )


def latest(con, cid, state, *, with_criteria=False, now=None):
    row = last_visible(con, cid)
    if row and row[2] in (0, 1):
        body = json.loads(row[3])
        if current(state, body, now):
            from .launch import selection

            action = {}
            if body.get("basis"):
                action["launch"] = selection(
                    body,
                    time.time() if now is None else now,
                    (state.get("routine") or {}).get("minutes", 10),
                    "letter",
                    row[0],
                )
            return dict(
                id=row[0],
                at=row[1],
                unread=not row[2],
                quiet=quiet(con, cid),
                **action,
                **{
                    k: v
                    for k, v in body.items()
                    if with_criteria or k not in ("criteria", "criterion_ids")
                },
            )


def last_visible(con, cid):
    return con.execute(
        "SELECT id,created,opened,body FROM letters WHERE coach=? AND opened!=2 ORDER BY localday DESC LIMIT 1",
        (cid,),
    ).fetchone()


def expire(con, cid, state, *, consumed=None):
    row = last_visible(con, cid)
    if (
        row
        and row[2] in (0, 1)
        and (row[0] == consumed or not current(state, json.loads(row[3])))
    ):
        # Preserve unread status for the ignored-letter streak unless the user answered.
        status = 3 if row[0] == consumed or row[2] else 4
        con.execute("UPDATE letters SET opened=? WHERE id=?", (status, row[0]))


def invalidate_node(con, cid, node):
    row = last_visible(con, cid)
    if row and row[2] in (0, 1) and json.loads(row[3]).get("node") == node:
        con.execute(
            "UPDATE letters SET opened=? WHERE id=?", (3 if row[2] else 4, row[0])
        )


def tick(db):
    with db() as con:
        deliver(con, time.time())


@asynccontextmanager
async def lifespan(app):
    from .api import db

    stop = asyncio.Event()

    async def watch():
        while not stop.is_set():
            try:
                await asyncio.to_thread(tick, db)
            except (sqlite3.Error, OSError, ValueError, KeyError) as exc:
                logging.warning("Reminder tick failed (%s)", type(exc).__name__)
            try:
                await asyncio.wait_for(stop.wait(), timeout=15)
            except asyncio.TimeoutError:
                pass

    worker = asyncio.create_task(watch())
    try:
        yield
    finally:
        stop.set()
        await worker
