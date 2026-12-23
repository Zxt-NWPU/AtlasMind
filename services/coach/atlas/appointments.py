"""One opt-in Beijing-time schedule per coach. No model or push service in the timer."""

import asyncio
import re
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
import json
import logging
import sqlite3
import time
from uuid import uuid4
from .review import BEIJING, day
from . import session_plan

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


def cancel(con, cid):
    con.execute("DELETE FROM appointments WHERE coach=?", (cid,))
    con.execute("DELETE FROM letters WHERE coach=?", (cid,))


def change(con, cid, routine, now):
    # Preserve today's uniqueness key, even when the agreement is changed twice.
    con.execute("DELETE FROM appointments WHERE coach=?", (cid,))
    con.execute("UPDATE letters SET opened=2 WHERE coach=?", (cid,))
    if routine:
        con.execute(
            "INSERT INTO appointments VALUES(?,?)", (cid, following(routine, now))
        )


def compose(state, now):
    if any(
        row.get("outcome") == "pass"
        and row.get("at")
        and day(row["at"]) == day(now)
        and row.get("scope")
        and row["scope"] == state.get("scopes", {}).get(row.get("node"))
        for row in reversed(state["history"])
    ):
        return None
    budget = state["routine"]["minutes"]
    candidates = session_plan.options(state, now)
    if not candidates:
        return
    # Keep a short warm-up on an urgent weak point ahead of an unrelated easy task.
    top = max(candidates, key=lambda item: item["value"])
    task = session_plan.choose([[top]], budget)[0]
    title = "「" + task["title"] + "」"
    previous = next(
        (
            r
            for r in reversed(state["history"])
            if r.get("outcome")
            and r.get("node") == task["node"]
            and r.get("scope") == state["scopes"][task["node"]]
        ),
        {},
    )
    prompt = (previous.get("adjustment") or {}).get("revisit") or ""
    ready = (
        not state["exercise"]
        and not task.get("warmup")
        and len(prompt) >= 5
        and len(re.findall(r"[?？]", prompt)) == 1
        and not re.search(r"(?i)https?:|www\.|\d{7,}|@|[<>]", prompt)
    )
    if ready:
        task["question"] = prompt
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
    if task.get("warmup") and not state["exercise"]:
        text = f"今天先用 {budget} 分钟热身。" + text
    return dict(
        **task,
        text=text,
        scope=state["scopes"][task["node"]],
        exercise=(state["exercise"] or {}).get("id"),
        attempt=latest_attempt(state, task["node"]),
    )


def latest_attempt(state, key):
    return next(
        (
            r.get("id")
            for r in reversed(state["history"])
            if r.get("node") == key and r.get("outcome")
        ),
        None,
    )


def quiet(con, cid, state):
    recent = con.execute(
        "SELECT opened,body FROM letters WHERE coach=? AND opened!=2 ORDER BY localday DESC LIMIT 3",
        (cid,),
    ).fetchall()
    return (
        len(recent) == 3
        and not any(r[0] for r in recent)
        and current(state, json.loads(recent[0][1]))
    )


def deliver(con, now):
    # Each transaction re-reads state and the appointment together. Nothing touches dialogue revisions.
    if not con.execute(
        "SELECT 1 FROM appointments WHERE due<=? LIMIT 1", (now,)
    ).fetchone():
        return
    con.execute("BEGIN IMMEDIATE")
    rows = con.execute(
        "SELECT a.coach,a.due,c.state FROM appointments a LEFT JOIN coaches c ON c.id=a.coach WHERE due<=? ORDER BY due LIMIT 100",
        (now,),
    ).fetchall()
    for cid, due, raw in rows:
        state = json.loads(raw) if raw else {}
        routine = state.get("routine")
        if not routine:
            cancel(con, cid)
            continue
        # On restart skip past days but still deliver today's agreed session once.
        latest = following(
            routine,
            datetime.combine(day(now), datetime.min.time(), BEIJING).timestamp() - 1,
        )
        if (
            latest <= now
            and not quiet(con, cid, state)
            and (body := compose(state, now))
        ):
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
        con.execute(
            "UPDATE appointments SET due=? WHERE coach=?",
            (following(routine, now), cid),
        )
        con.execute(
            "DELETE FROM letters WHERE coach=? AND localday<?",
            (cid, str(day(now) - timedelta(days=30))),
        )


def current(state, body):
    key = body["node"]
    return bool(
        state.get("routine")
        and not state.get("pending")
        and state.get("scopes", {}).get(key) == body["scope"]
        and (state.get("exercise") or {}).get("id") == body["exercise"]
        and latest_attempt(state, key) == body["attempt"]
        and (key == state.get("current") or key in state["done"])
    )


def latest(con, cid, state):
    if not state.get("routine"):
        return
    row = con.execute(
        "SELECT id,created,opened,body FROM letters WHERE coach=? AND opened!=2 ORDER BY localday DESC LIMIT 1",
        (cid,),
    ).fetchone()
    if row:
        body = json.loads(row[3])
        if current(state, body):
            return dict(
                id=row[0],
                at=row[1],
                unread=not row[2],
                quiet=quiet(con, cid, state),
                **body,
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
