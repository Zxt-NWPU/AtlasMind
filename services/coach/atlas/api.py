import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import time
from contextlib import contextmanager
from datetime import timedelta
from pathlib import Path
from threading import Lock
from typing import Literal
from uuid import uuid4
from urllib.parse import urlsplit

import httpx
from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException, Query
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from pydantic import Field, SecretStr, ValidationError

from . import (
    account_access,
    club,
    service,
    yearbook,
    node_readings,
    node_library,
    review_kit,
    measurement_log,
    adjustments,
    drills,
    teaching,
    catalog,
    portraits,
    adaptive,
    appointments,
    continuity,
    launch,
    live_activity,
    evidence,
    projects,
    receipts,
    coaching,
    study_session,
)
from . import media as files
from . import model
from .review import day
from .domain import (
    Key,
    Record,
    Routine,
    Decision,
    Challenge,
    Turn,
    Upload,
    answer,
    blank,
    local_review,
    public_exercise,
    validate_extension,
)

app = FastAPI(title="AtlasMind", version="0.1.0", lifespan=appointments.lifespan)
# One local process. Keep long model calls outside SQL write transactions.
locks = [Lock() for _ in range(128)]


def packed(x):
    return json.dumps(x, ensure_ascii=False, separators=(",", ":"))


@contextmanager
def db():
    path = Path(os.getenv("ATLAS_DB", "private/atlas.db"))
    path.parent.mkdir(exist_ok=True, parents=True)
    con = sqlite3.connect(path, timeout=10)
    con.row_factory = sqlite3.Row
    try:
        with con:
            con.executescript("""
            CREATE TABLE IF NOT EXISTS assets(coach TEXT,turn TEXT,content BLOB,PRIMARY KEY(coach,turn));
            CREATE TABLE IF NOT EXISTS users(name TEXT PRIMARY KEY,salt BLOB,secret BLOB,profile TEXT,epoch INTEGER DEFAULT 0);
            CREATE TABLE IF NOT EXISTS bookmarks(owner TEXT,coach TEXT,turn TEXT,created REAL,PRIMARY KEY(owner,coach,turn));
            CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,owner TEXT,expires REAL);
            CREATE TABLE IF NOT EXISTS coaches(id TEXT PRIMARY KEY,owner TEXT,state TEXT,updated REAL);
            CREATE TABLE IF NOT EXISTS coach_creations(
                owner TEXT NOT NULL, request_id TEXT NOT NULL, coach TEXT NOT NULL,
                PRIMARY KEY(owner,request_id)
            );
            CREATE TABLE IF NOT EXISTS portrait_drafts(coach TEXT PRIMARY KEY, ticket TEXT, image TEXT, expires REAL);
            CREATE TABLE IF NOT EXISTS likes(owner TEXT,guide TEXT,PRIMARY KEY(owner,guide));
            CREATE TABLE IF NOT EXISTS removed_coaches(id TEXT PRIMARY KEY,owner TEXT,state TEXT,updated REAL,removed REAL,evidence TEXT);
            CREATE INDEX IF NOT EXISTS owner_idx ON coaches(owner,updated);
            """)
            con.executescript(account_access.SCHEMA)
            con.executescript(club.SCHEMA)
            con.executescript(service.SCHEMA)
            con.executescript(yearbook.SCHEMA)
            con.executescript(appointments.SCHEMA)
            con.executescript(receipts.SCHEMA)
            yield con
    finally:
        con.close()


class Login(Record):
    name: str = Field(min_length=2, max_length=40)
    password: SecretStr = Field(min_length=8, max_length=128)


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def owner(authorization: str = Header(default="")):
    with db() as con:
        session = con.execute(
            "SELECT owner FROM sessions WHERE token=? AND expires>?",
            (digest(authorization.removeprefix("Bearer ")), time.time()),
        ).fetchone()
        if not session:
            raise HTTPException(401, "请重新登录")
        return session[0]


account_access.install(app, db, owner, digest)
club.install(app, db, owner)
service.install(app, db, owner)
yearbook.install(app, db, owner)


@app.post("/api/auth/{mode}")
def auth(mode: Literal["login", "register"], form: Login):
    with db() as con:
        key = digest(mode + ":" + form.name)
        account_access.attempt(con, key)
        con.execute("BEGIN IMMEDIATE")
        row = con.execute("SELECT * FROM users WHERE name=?", (form.name,)).fetchone()
        salt = row["salt"] if row else secrets.token_bytes(16)
        password = account_access.derive(form.password, salt)
        if mode == "register":
            if not form.password.get_secret_value().strip():
                raise HTTPException(422, "密码不能全是空格")
            try:
                con.execute(
                    "INSERT INTO users(name,salt,secret,profile) VALUES(?,?,?,'{}')",
                    (form.name, salt, password),
                )
            except sqlite3.IntegrityError:
                raise HTTPException(409, "昵称已使用")
        elif (
            mode != "login"
            or not row
            or not hmac.compare_digest(row["secret"], password)
        ):
            raise HTTPException(401, "昵称或密码不正确")
        account_access.success(con, key)
        con.execute("DELETE FROM sessions WHERE expires<=?", (time.time(),))
        token = secrets.token_urlsafe(32)
        con.execute(
            "INSERT INTO sessions VALUES(?,?,?)",
            (digest(token), form.name, time.time() + 30 * 86400),
        )
        return dict(token=token, name=form.name)


@app.post("/api/logout")
def logout(authorization: str = Header(default="")):
    with db() as con:
        con.execute(
            "DELETE FROM sessions WHERE token=?",
            (digest(authorization.removeprefix("Bearer ")),),
        )


@app.get("/api/config")
def config():
    return {
        **model.config(),
        "portrait_model": portraits.MODEL if portraits.credential() else None,
    }


def read(con, user, cid):
    r = con.execute(
        "SELECT state FROM coaches WHERE id=? AND owner=?", (cid, user)
    ).fetchone()
    if not r:
        raise HTTPException(404, "会话不存在")
    return json.loads(r[0])


def coach_view(state):
    public = {k: v for k, v in state.items() if not k.startswith("_")}
    if state["plan"]:
        public["node_resources"] = node_library.view(state)
        public["plan"] = {
            **state["plan"],
            "nodes": [
                {
                    **node,
                    "lesson": {
                        k: v
                        for k, v in node["lesson"].items()
                        if k not in ("criterion_ids", "method")
                    },
                }
                if node.get("lesson")
                else node
                for node in state["plan"]["nodes"]
            ],
        }
    now = time.time()
    public["history"] = history_view(state, state["history"], now)
    if lesson := study_session.view(state):
        public["lesson_session"] = lesson
    current = adjustments.active(state, time.time())
    if current:
        public["adjustments"] = current
    public["exercise"] = public_exercise(state["exercise"])
    if entries := drills.menu(state):
        public["practice_shortcuts"] = entries
        if (prior := drills.transfer_source(state)) and any(
            x["case"] == prior["skill_result"]["case"] for x in entries
        ):
            detail = prior["skill_result"]
            if not detail.get("transfer") or prior["outcome"] != "pass" or detail.get("helped"):
                public["independent_check"] = dict(source=prior["id"], case=detail["case"])
    public["learning"] = continuity.observations(state)
    public["mastery"] = evidence.mastery(state)
    public["reviews"] = continuity.reviews(state, now, public["learning"])
    return public


def completed_steps(labels, attachment_count=0, sources=()):
    """Public execution receipts, not a persisted copy of the live activity log."""
    allowed = {"已比较不同追问", "已回看节点资料", "已核对之前的原话",
               "已根据作答调整练习", "检索未完成"}
    counted = r"(?:回看了 \d{1,3} 次练习|已检查 \d{1,3} 处调整|已整理 \d{1,3} 张复习卡|已拟定 \d{1,3} 次复习|已为 \d{1,3} 个主题匹配资料)"
    result = []
    for label in labels:
        if isinstance(label, str) and (label in allowed or re.fullmatch(counted, label)):
            if label not in result:
                result.append(label)
    if attachment_count:
        result.append(f"已读取 {attachment_count} 份附件")
    for source in sources:
        if not isinstance(source, dict) or not isinstance(source.get("url"), str):
            continue
        try:
            parsed = urlsplit(source.get("url", ""))
        except ValueError:
            continue
        title = source.get("title")
        if (parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password
                or not isinstance(title, str)):
            continue
        title = " ".join(re.sub(r"[<>\x00-\x1f\x7f]", " ", title).split())[:120]
        if title:
            value = "已查阅「" + title + "」"
            if value not in result:
                result.append(value)
    return result[:24]


def visible_steps(row, hidden):
    if row.get("id") in hidden or not isinstance(row.get("steps"), list):
        return []
    # Source labels are rebuilt from currently visible sources. A removed or
    # replaced source must not leave its old title in the completed action list.
    return completed_steps(row["steps"], len(row.get("materials") or []) or int(bool(row.get("media"))),
                           row.get("sources") or [])


def history_view(state, rows, now):
    offers = adjustments.view_offers(state, now)
    hidden = evidence.unavailable_sources(state)
    result = []
    for row in rows:
        item = {k: v for k, v in row.items() if not k.startswith("_")}
        item.pop("steps", None)
        if completed := visible_steps(row, hidden):
            item["steps"] = completed
        if row.get("media"):
            item["media"] = files.public_info(row["media"])
        if isinstance(row.get("materials"), list):
            item["materials"] = [files.public_info(info) for info in row["materials"]]
        old = row.get("artifact") or {}
        if old and row.get("id") in hidden:
            item["share_blocked"] = True
        if (
            old.get("kind") == "html"
            and "<small>" in old["content"]
            and "<body>" in old["content"]
        ):
            # Re-render existing notes on read only. Never persist a new copy of the document.
            body = old["content"].partition("<body>")[2].partition("</body>")[0]
            item["artifact"] = {
                **old,
                "content": files.document(body, row.get("user") or ""),
            }
        if kit := review_kit.visible(state, row, hidden):
            item["kit"] = kit
        if readings := measurement_log.visible(state, row, hidden):
            item["readings"] = readings
        if row.get("id") and row.get("outcome"):
            item["reference"] = evidence.reference(state, row, hidden)
        if row.get("adjustment_offer"):
            keys = [entry["id"] for entry in row.get("_offers", [{"id": row["id"]}])]
            item["adjustment_offers"] = [offers[key] for key in keys]
        result.append(item)
    return result


def route_overview(state):
    """Small, ordered route slice for the map shelf. Never return learner answers."""
    route = state["route"]
    if not route:
        return []
    done, skipped = set(state["done"]), set(state.get("skipped", []))
    focus = state.get("current")
    center = route.index(focus) if focus in route else len(route) - 1
    start = max(0, min(len(route) - 7, center - 3))
    return [
        "current" if key == focus else
        "done" if key in done else
        "skipped" if key in skipped else "next"
        for key in route[start:start + 7]
    ]


@app.get("/api/coaches")
def coaches(user=Depends(owner)):
    with db() as con:
        con.execute("BEGIN")
        rows = con.execute(
            "SELECT * FROM coaches WHERE owner=? ORDER BY updated DESC", (user,)
        )
        result = []
        bookmarks = [
            dict(coach=x[0], turn=x[1])
            for x in con.execute(
                "SELECT b.coach,b.turn FROM bookmarks b JOIN coaches c ON c.id=b.coach AND c.owner=b.owner WHERE b.owner=? ORDER BY created DESC",
                (user,),
            )
        ]
        states = []
        for r in rows:
            s = json.loads(r["state"])
            states.append(s)
            letter = appointments.latest(con, r["id"], s)
            recent = letter and (letter["unread"] or letter["at"] > r["updated"])
            result.append(
                dict(
                    id=r["id"],
                    updated=max(r["updated"], letter["at"] if letter else 0),
                    letter=letter,
                    routine=s.get("routine"),
                    revision=s["revision"],
                    pinned=s.get("pinned", False),
                    reviews=continuity.reviews(s, time.time()),
                    name=s["name"],
                    guide=s.get("guide"),
                    goal=(s["plan"] or {}).get("goal"),
                    avatar=s["avatar"],
                    picture=s.get("picture"),
                    last=letter["text"]
                    if recent
                    else s["history"][-1]["reply"]
                    if s["history"]
                    else s.get("opening", "说说你想学会什么"),
                    current=next(
                        (
                            n["title"]
                            for n in (s["plan"] or {}).get("nodes", [])
                            if n["id"] == s["current"]
                        ),
                        None,
                    ),
                    stage=(s["plan"] or {}).get("stage"),
                    practice=sum(1 for x in s["history"] if x.get("outcome")),
                    works=sum(
                        1 for x in s["history"] if x.get("media") or x.get("artifact")
                    ),
                    challenge=(s["exercise"] or {}).get("title"),
                    done=len(s["done"]),
                    total=len(s["route"]),
                    overview=route_overview(s),
                )
            )
        now = time.time()
        benefits = club.view(con, user, states, now)
        return dict(
            name=user,
            club=benefits,
            learner_card=yearbook.identity(con, user),
            service_unread=service.count(con, user, now, benefits["plus"]),
            coaches=sorted(
                result, key=lambda item: (not item["pinned"], -item["updated"])
            ),
            bookmarks=bookmarks,
            likes=[
                r[0]
                for r in con.execute("SELECT guide FROM likes WHERE owner=?", (user,))
            ],
            profile=json.loads(
                con.execute(
                    "SELECT profile FROM users WHERE name=?", (user,)
                ).fetchone()[0]
            ),
        )


class Manage(Record):
    action: Literal["trash", "restore", "purge", "pin", "unpin"]
    revision: int = Field(ge=0)


@app.get("/api/trash")
def trash(user=Depends(owner)):
    with db() as con:
        result = []
        for row in con.execute(
            "SELECT * FROM removed_coaches WHERE owner=? ORDER BY removed DESC", (user,)
        ):
            s = json.loads(row["state"])
            result.append(
                dict(
                    id=row["id"],
                    revision=s["revision"],
                    name=s["name"],
                    avatar=s["avatar"],
                    picture=s.get("picture"),
                    goal=(s["plan"] or {}).get("goal"),
                    removed=row["removed"],
                )
            )
        return result


@app.post("/api/coaches/{cid}/manage")
def manage(cid: str, data: Manage, user=Depends(owner)):
    action = data.action
    archived = action in ("restore", "purge")
    table = "removed_coaches" if archived else "coaches"
    lock = locks[hash(user) % len(locks)]
    if not lock.acquire(blocking=False):
        raise HTTPException(409, "请等本轮对话完成")
    try:
        with db() as con:
            con.execute("BEGIN IMMEDIATE")
            row = con.execute(
                f"SELECT * FROM {table} WHERE id=? AND owner=?", (cid, user)
            ).fetchone()
            if not row:
                raise HTTPException(404, "会话不存在")
            s = json.loads(row["state"])
            if s["revision"] != data.revision:
                raise HTTPException(409, "会话已更新，请刷新")
            s["revision"] += 1
            if action in ("trash", "purge"):
                con.execute("DELETE FROM portrait_drafts WHERE coach=?", (cid,))
                appointments.cancel(con, cid, purge=action == "purge")
                appointments.close_review(s)
                s["_project_epoch"] = s.get("_project_epoch", 0) + 1
                if s.get("_lesson_session"):
                    s["_lesson_session"]["status"] = "stale"
                adjustments.invalidate(s, all_offers=True)
                s.pop("routine", None)
                s.pop("_adjustments", None)
            if action in ("pin", "unpin"):
                s["pinned"] = action == "pin"
                con.execute(
                    "UPDATE coaches SET state=? WHERE id=? AND owner=?",
                    (packed(s), cid, user),
                )
            elif action == "purge":
                con.execute("DELETE FROM assets WHERE coach=?", (cid,))
                con.execute("DELETE FROM requests WHERE coach=?", (cid,))
                con.execute(
                    "DELETE FROM bookmarks WHERE owner=? AND coach=?", (user, cid)
                )
                con.execute(
                    "DELETE FROM removed_coaches WHERE id=? AND owner=?", (cid, user)
                )
            else:
                profile = json.loads(
                    con.execute(
                        "SELECT profile FROM users WHERE name=?", (user,)
                    ).fetchone()[0]
                )
                evidence = profile.get("evidence", [])
                if archived:
                    con.execute(
                        "INSERT INTO coaches VALUES(?,?,?,?)",
                        (cid, user, packed(s), row["updated"]),
                    )
                    con.execute(
                        "DELETE FROM removed_coaches WHERE id=? AND owner=?",
                        (cid, user),
                    )
                    profile["evidence"] = (json.loads(row["evidence"]) + evidence)[-30:]
                else:
                    ids = {r["id"] for r in s["history"] if r.get("outcome") == "pass"}
                    owned = [
                        e
                        for e in evidence
                        if e.get("coach") == cid
                        or ("coach" not in e and e.get("source") in ids)
                    ]
                    profile["evidence"] = [e for e in evidence if e not in owned]
                    con.execute(
                        "INSERT INTO removed_coaches VALUES(?,?,?,?,?,?)",
                        (
                            cid,
                            user,
                            packed(s),
                            row["updated"],
                            time.time(),
                            packed(owned),
                        ),
                    )
                    con.execute(
                        "DELETE FROM coaches WHERE id=? AND owner=?", (cid, user)
                    )
                con.execute(
                    "UPDATE users SET profile=?,epoch=epoch+1 WHERE name=?",
                    (packed(profile), user),
                )
            return dict(revision=s["revision"])
    finally:
        lock.release()


class Preferences(Record):
    preference: str = Field(max_length=100)
    weekly: int = Field(ge=1, le=7)


@app.post("/api/preferences")
def preferences(data: Preferences, user=Depends(owner)):
    with db() as con:
        con.execute("BEGIN IMMEDIATE")
        profile = json.loads(
            con.execute("SELECT profile FROM users WHERE name=?", (user,)).fetchone()[0]
        )
        if data.preference:
            profile["preference"] = data.preference
        else:
            profile.pop("preference", None)
        profile["weekly"] = data.weekly
        con.execute(
            "UPDATE users SET profile=?, epoch=epoch+1 WHERE name=?",
            (packed(profile), user),
        )
    return profile


class Bookmark(Record):
    turn: Key
    saved: bool


@app.post("/api/coaches/{cid}/bookmark")
def bookmark(cid: str, data: Bookmark, user=Depends(owner)):
    with db() as con:
        con.execute("BEGIN IMMEDIATE")
        state = read(con, user, cid)
        if not any(row["id"] == data.turn for row in state["history"]):
            raise HTTPException(404, "消息不存在")
        if data.saved:
            con.execute(
                "INSERT OR IGNORE INTO bookmarks VALUES(?,?,?,?)",
                (user, cid, data.turn, time.time()),
            )
        else:
            con.execute(
                "DELETE FROM bookmarks WHERE owner=? AND coach=? AND turn=?",
                (user, cid, data.turn),
            )
    return {"saved": data.saved}


@app.get("/api/today")
def today(minutes: int = 10, user=Depends(owner)):
    if minutes not in (5, 10, 20, 30):
        raise HTTPException(422, "请选择可用时间")
    with db() as con:
        return launch.agenda(account_coaches(con, user), time.time(), minutes)


def account_coaches(con, user):
    return [
        (cid, json.loads(raw))
        for cid, raw in con.execute(
            "SELECT id,state FROM coaches WHERE owner=? ORDER BY updated DESC,id",
            (user,),
        )
    ]


@app.get("/api/week")
def week(minutes: int = 10, user=Depends(owner)):
    if minutes not in (5, 10, 20, 30):
        raise HTTPException(422, "请选择可用时间")
    now = time.time()
    today = day(now)
    end = (today + timedelta(days=7 - today.isoweekday())).isoformat()
    with db() as con:
        states = account_coaches(con, user)
    agenda = launch.agenda(states, now, minutes)
    selected = {(item["coach"], item["node"]) for item in agenda}
    calendar = [
        item for item in continuity.calendar(states, now) if item["date"] <= end
    ]
    state_by_id = dict(states)
    deferred = []
    for item in calendar:
        pair = item["coach"], item["node"]
        if pair in selected or item["days"] > 0:
            continue
        state = state_by_id[item["coach"]]
        reason = (
            "路线待确认"
            if state.get("pending")
            else "先继续手上的练习"
            if state.get("exercise")
            else "今天的时间已安排"
        )
        deferred.append(item | {"deferred": reason})
    transfer_reviews = [
        dict(
            coach=cid,
            project=item["id"],
            date=item.get("next_review") or today.isoformat(),
            title=item["spec"]["title"],
            criterion=item["transfer"]["criterion"],
        )
        for cid, state in states
        for item in state.get("_projects", {}).values()
        if projects.transfer_state(state, item) == "ready"
        and (item.get("next_review") or today.isoformat()) <= end
    ]
    return dict(
        starts_on=today.isoformat(),
        ends_on=end,
        today=agenda,
        known=calendar,
        deferred=deferred,
        project_reviews=transfer_reviews,
        project_pending=[
            item
            for cid, state in states
            for item in projects.pending_transfers(cid, state)
        ],
        project_practice=[
            advice | {"coach": cid}
            for cid, state in states
            if (advice := coaching.project_practice(state))
        ],
    )


@app.get("/api/device-reminders")
def device_reminders(user=Depends(owner)):
    now = time.time()
    local_day = day(now)
    items = []
    late = []
    with db() as con:
        con.execute("BEGIN")
        rows = con.execute(
            "SELECT c.id,c.state,a.due FROM coaches c LEFT JOIN appointments a ON a.coach=c.id "
            "WHERE c.owner=? AND (a.due IS NOT NULL OR json_type(c.state, '$._adjustments.reminder')='object') "
            "ORDER BY a.due IS NULL,a.due,c.id LIMIT 100",
            (user,),
        )
        for cid, raw, due in rows:
            state = json.loads(raw)
            temporary = adjustments.active(state, now).get("reminder")
            if state.get("pending") or appointments.quiet(con, cid):
                continue
            version = state.get("_routine_revision", 0)
            temporary_due = adjustments.due_at(temporary) if temporary else None
            routine = state.get("routine")
            label = temporary["id"] if temporary else "routine"
            passed = (
                temporary_due if temporary else appointments.on_day(routine, local_day)
            )
            if passed and passed <= now and day(passed) == local_day:
                late.append(
                    dict(
                        coach=cid, due=int(passed * 1000), version=f"{version}-{label}"
                    )
                )
            if due and due > now and (state.get("routine") or due == temporary_due):
                offer_id = temporary["id"] if due == temporary_due else "routine"
                items.append(
                    dict(
                        coach=cid, due=int(due * 1000), version=f"{version}-{offer_id}"
                    )
                )
    return {"account": digest("device reminder:" + user), "items": items, "late": late}


@app.get("/api/journal")
def journal(
    user=Depends(owner),
    period: str | None = Query(default=None, pattern=r"^[0-9]{4}-(0[1-9]|1[0-2])$"),
):
    now = time.time()
    with db() as con:
        events = []
        saved = {
            (c, t): at
            for c, t, at in con.execute(
                "SELECT coach,turn,created FROM bookmarks WHERE owner=?", (user,)
            )
        }
        for cid, raw in con.execute(
            "SELECT id,state FROM coaches WHERE owner=? ORDER BY updated DESC", (user,)
        ):
            state = json.loads(raw)
            hidden = evidence.unavailable_sources(state) if period else set()
            for row in reversed(state["history"]):
                star = saved.get((cid, row["id"]))
                if period:
                    day = yearbook.study_day(state, row, hidden, now)
                    if day is None or day.isoformat()[:7] != period:
                        continue
                elif row["command"] not in ("talk", "submit", "interview") and not star:
                    continue
                events.append(
                    dict(
                        coach=cid,
                        turn=row["id"],
                        node=row.get("node"),
                        scope=row.get("scope"),
                        at=row.get("at"),
                        saved=star,
                        title=(row.get("exercise") or row.get("artifact") or {}).get(
                            "title"
                        )
                        or row.get("media", {}).get("name")
                        or row["user"][:90]
                        or row["reply"][:90],
                        excerpt=row["reply"][:130],
                        outcome=row.get("outcome"),
                        skill_result=row.get("skill_result"),
                        rehearsal=bool((row.get("exercise") or {}).get("rehearsal")),
                        work=bool(row.get("media") or row.get("artifact")),
                    )
                )
    return sorted(events, key=lambda x: x["at"] or 0, reverse=True)


@app.get("/api/guides")
def guide_catalog():
    return catalog.GUIDES


class AddCoach(Record):
    guide: Key | None = None
    request_id: Key | None = None


class Like(Record):
    liked: bool


@app.post("/api/guides/{key}/like")
def like(key: Key, data: Like, user=Depends(owner)):
    if key not in catalog.INDEX:
        raise HTTPException(404, "未找到教练")
    with db() as con:
        if data.liked:
            con.execute("INSERT OR IGNORE INTO likes VALUES(?,?)", (user, key))
        else:
            con.execute("DELETE FROM likes WHERE owner=? AND guide=?", (user, key))
    return {"liked": data.liked}


class DrawPortrait(Record):
    revision: int = Field(ge=0)
    style: int = Field(default=3, ge=0, le=3)
    idea: str = Field(default="", max_length=100)


def preview_payload(value):
    # Older synchronous drafts were stored as a single data URL.
    if value.startswith("{"):
        return json.loads(value)
    return dict(status="ready", picture=value, caption="")


def paint_preview(cid, user, ticket, brief, style):
    try:
        picture, caption = portraits.draw(user, brief, style)
        payload = dict(status="ready", picture=picture, caption=caption)
    except HTTPException as err:
        payload = dict(status="failed", message=err.detail)
    with db() as con:
        # A replaced or deleted draft must not be revived by a slow render.
        con.execute(
            "UPDATE portrait_drafts SET image=?, expires=? WHERE coach=? AND ticket=? AND expires>?",
            (packed(payload), time.time() + 600, cid, ticket, time.time()),
        )


@app.post("/api/coaches/{cid}/portrait-preview", status_code=202)
def start_preview(
    cid: str, data: DrawPortrait, background: BackgroundTasks, user=Depends(owner)
):
    with db() as con:
        con.execute("BEGIN IMMEDIATE")
        state = read(con, user, cid)
        if state["revision"] != data.revision:
            raise HTTPException(409, "请刷新会话后再绘制")
        con.execute("DELETE FROM portrait_drafts WHERE expires<=?", (time.time(),))
        draft = con.execute(
            "SELECT image FROM portrait_drafts WHERE coach=?", (cid,)
        ).fetchone()
        if draft and preview_payload(draft[0])["status"] == "painting":
            return dict(status="painting")
        ticket = uuid4().hex
        con.execute(
            "INSERT OR REPLACE INTO portrait_drafts VALUES(?,?,?,?)",
            (cid, ticket, packed(dict(status="painting")), time.time() + 600),
        )
    background.add_task(
        paint_preview, cid, user, ticket, portraits.scene(state, data.idea), data.style
    )
    return dict(status="painting")


@app.get("/api/coaches/{cid}/portrait-preview")
def current_preview(cid: str, user=Depends(owner)):
    with db() as con:
        read(con, user, cid)
        draft = con.execute(
            "SELECT image,ticket FROM portrait_drafts WHERE coach=? AND expires>?",
            (cid, time.time()),
        ).fetchone()
    if not draft:
        return dict(status="idle")
    payload = preview_payload(draft[0])
    if payload["status"] == "ready":
        payload["ticket"] = draft[1]
    return payload


@app.post("/api/coaches/{cid}/draw")
def draw_portrait(cid: str, data: DrawPortrait, user=Depends(owner)):
    with db() as con:
        state = read(con, user, cid)
        if state["revision"] != data.revision:
            raise HTTPException(409, "请刷新会话后再绘制")
    picture, caption = portraits.draw(
        user, portraits.scene(state, data.idea), data.style
    )
    ticket = uuid4().hex
    with db() as con:
        con.execute("BEGIN IMMEDIATE")
        if read(con, user, cid)["revision"] != data.revision:
            raise HTTPException(409, "会话已更新，原头像已保留")
        con.execute("DELETE FROM portrait_drafts WHERE expires<=?", (time.time(),))
        con.execute(
            "INSERT OR REPLACE INTO portrait_drafts VALUES(?,?,?,?)",
            (cid, ticket, picture, time.time() + 600),
        )
    return dict(picture=picture, ticket=ticket, caption=caption)


class ChoosePortrait(Record):
    ticket: Key | None = None
    revision: int = Field(ge=0)
    avatar: int = Field(ge=0, le=11)


class NotebookEntry(Record):
    node: Key | None = None
    archive: Key | None = None
    revision: int = Field(ge=0)
    text: str = Field(max_length=2000)


@app.post("/api/coaches/{cid}/note")
def save_note(cid: str, data: NotebookEntry, user=Depends(owner)):
    with modify(user, cid, data.revision) as state:
        notes = state.setdefault("notes", {})
        if data.archive:
            if (
                data.node
                or data.text
                or data.archive in state.get("scopes", {}).values()
                or data.archive not in notes
            ):
                raise HTTPException(422, "请检查历史笔记")
            del notes[data.archive]
        else:
            write_note(state, data, notes)
    return coach_view(state)


def write_note(state, data, notes):
    item = next(
        (n for n in (state["plan"] or {}).get("nodes", []) if n["id"] == data.node),
        None,
    )
    if not item:
        raise HTTPException(404, "没有这个节点")
    scope = state.setdefault("scopes", {}).setdefault(data.node, uuid4().hex)
    if data.text:
        notes[scope] = dict(title=item["title"], text=data.text, at=time.time())
    else:
        notes.pop(scope, None)


class Enrich(Record):
    revision: int = Field(ge=0)
    node: Key


@contextmanager
def modify(user, cid, revision):
    lock = locks[hash(user) % len(locks)]
    if not lock.acquire(blocking=False):
        raise HTTPException(409, "请等当前操作完成")
    try:
        with db() as con:
            state = read(con, user, cid)
        if state["revision"] != revision:
            raise HTTPException(409, "对话已更新，请刷新")
        yield state
        with db() as con:
            con.execute("BEGIN IMMEDIATE")
            if read(con, user, cid)["revision"] != revision:
                raise HTTPException(409, "对话已更新，请刷新")
            state["revision"] += 1
            con.execute("DELETE FROM portrait_drafts WHERE coach=?", (cid,))
            con.execute(
                "UPDATE coaches SET state=? WHERE id=? AND owner=?",
                (packed(state), cid, user),
            )
    finally:
        lock.release()


@app.post("/api/coaches/{cid}/portrait")
def portrait(cid: str, data: ChoosePortrait, user=Depends(owner)):
    with modify(user, cid, data.revision) as state:
        if data.ticket:
            with db() as con:
                draft = con.execute(
                    "SELECT image FROM portrait_drafts WHERE coach=? AND ticket=? AND expires>?",
                    (cid, data.ticket, time.time()),
                ).fetchone()
            if not draft:
                raise HTTPException(409, "头像预览已过期")
            payload = preview_payload(draft[0])
            if payload["status"] != "ready":
                raise HTTPException(409, "请等待新头像绘制完成")
            state.update(picture=payload["picture"], avatar_chosen=True)
        else:
            state.pop("picture", None)
            state.update(avatar=data.avatar, avatar_chosen=True)
    return coach_view(state)


@app.post("/api/coaches/{cid}/lesson")
def enrich(cid: str, data: Enrich, user=Depends(owner)):
    with modify(user, cid, data.revision) as state:
        if state["pending"]:
            raise HTTPException(409, "请先处理路线调整")
        node = next(
            (n for n in (state["plan"] or {}).get("nodes", []) if n["id"] == data.node),
            None,
        )
        if not node:
            raise HTTPException(404, "没有这个节点")
        if node.get("lesson"):
            raise HTTPException(409, "已有练习，请刷新")
        # Older maps had no rubric. Add teaching notes without certifying prior work.
        try:
            node["lesson"] = model.describe(state, node).model_dump()
        except (httpx.HTTPError, OSError, ValueError, KeyError, TypeError, IndexError):
            raise HTTPException(502, "暂时未能生成练习，请稍后再试") from None
    return coach_view(state)


def creation_result(con, user, request_id):
    row = con.execute(
        "SELECT c.id FROM coach_creations r LEFT JOIN coaches c "
        "ON c.id=r.coach AND c.owner=r.owner WHERE r.owner=? AND r.request_id=?",
        (user, request_id),
    ).fetchone()
    if row is None:
        return None
    # A late retry must not resurrect a coach the learner has already removed.
    if row["id"] is None:
        raise HTTPException(409, "这位私教已删除")
    return {"id": row["id"]}


@app.get("/api/coach-creations/{request_id}")
def lookup_creation(request_id: Key, user=Depends(owner)):
    with db() as con:
        result = creation_result(con, user, request_id)
        if result is None:
            raise HTTPException(404, "暂未查到创建记录")
        return result


@app.post("/api/coaches")
def create(data: AddCoach | None = None, user=Depends(owner)):
    key = data.guide if data else None
    request_id = data.request_id if data else None
    if request_id and key:
        raise HTTPException(422, "内置私教按场景加入")
    if key and key not in catalog.INDEX:
        raise HTTPException(404, "未找到教练")
    with db() as con:
        con.execute("BEGIN IMMEDIATE")
        if key:
            existing = con.execute(
                "SELECT id FROM coaches WHERE owner=? AND json_extract(state,'$.guide')=? ORDER BY updated DESC LIMIT 1",
                (user, key),
            ).fetchone()
            if existing:
                return dict(id=existing[0])
        if request_id:
            prior = creation_result(con, user, request_id)
            if prior:
                return prior
        state = catalog.starter(catalog.INDEX[key]) if key else blank()
        cid = uuid4().hex
        con.execute(
            "INSERT INTO coaches VALUES(?,?,?,?)",
            (cid, user, packed(state), time.time()),
        )
        if request_id:
            con.execute(
                "INSERT INTO coach_creations(owner,request_id,coach) VALUES(?,?,?)",
                (user, request_id, cid),
            )
        return dict(id=cid)


@app.get("/api/coaches/{cid}")
def get(cid: str, user=Depends(owner)):
    with db() as con:
        con.execute("BEGIN")
        state = read(con, user, cid)
        result = coach_view(state)
        if state.get("routine") or state.get("_adjustments", {}).get("reminder"):
            result["mail"] = [
                dict(id=lid, at=at, text=json.loads(body)["text"])
                for lid, at, body in con.execute(
                    "SELECT id,created,body FROM letters WHERE coach=? AND opened!=2 ORDER BY created",
                    (cid,),
                )
            ]
        if letter := appointments.latest(con, cid, state):
            result["letter"] = letter
        return result


@app.get("/api/coaches/{cid}/live-activity")
def activity_snapshot(cid: str, user=Depends(owner)):
    with db() as con:
        state = read(con, user, cid)
    return JSONResponse(
        live_activity.snapshot(state, time.time()),
        headers={"Cache-Control": "private, no-store"},
    )


@app.get("/api/coaches/{cid}/resume")
def recover_session(cid: str, user=Depends(owner)):
    with db() as con:
        con.execute("BEGIN")
        state = read(con, user, cid)
        node = (state.get("exercise") or {}).get("node") or state["current"]
        result = study_session.recovery(state, coaching.next_practice(state, node))
        result["project_pending"] = projects.pending_transfers(cid, state)
        if letter := appointments.latest(con, cid, state):
            result["letter"] = letter
        return result


@app.post("/api/coaches/{cid}/history/{rid}/export")
def export_review(cid: str, rid: Key, body: review_kit.Export, user=Depends(owner)):
    with db() as con:
        state = read(con, user, cid)
    if state["revision"] != body.revision:
        raise HTTPException(409, "学习记录有更新，请刷新后重新选择")
    row = next((r for r in state["history"] if r.get("id") == rid), {})
    items = review_kit.visible(state, row, evidence.unavailable_sources(state))
    if not items:
        raise HTTPException(404, "这份复习已失效")
    try:
        data, ext, mime = review_kit.export(
            items, body, cid, state.get("name") or "复习"
        )
    except ValueError as problem:
        raise HTTPException(422, str(problem)) from problem
    except ImportError as problem:
        raise HTTPException(503, "暂时无法打包，请选用文本导入") from problem
    return Response(
        data,
        media_type=mime,
        headers={
            "Cache-Control": "no-store",
            "Content-Disposition": f'attachment; filename="AtlasMind.{ext}"',
        },
    )


@app.get("/api/coaches/{cid}/nodes/{node}/readings")
def node_reading_snapshot(
    cid: str, node: Key, limit: int = Query(default=3, ge=1, le=10), user=Depends(owner)
):
    with db() as con:
        state = read(con, user, cid)
    result = node_readings.snapshot(state, node, limit)
    if result is None:
        raise HTTPException(404, "会话不存在")
    return result


@app.get("/api/coaches/{cid}/history")
def history_page(
    cid: str,
    before: int | None = Query(default=None, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    user=Depends(owner),
):
    with db() as con:
        state = read(con, user, cid)
    total = len(state["history"])
    stop = total if before is None else min(before, total)
    start = max(0, stop - limit)
    return {
        "revision": state["revision"],
        "total": total,
        "before": start or None,
        "items": history_view(state, state["history"][start:stop], time.time()),
    }


class Agreement(Record):
    revision: int = Field(ge=0)
    routine: Routine | None


class Remember(Record):
    revision: int = Field(ge=0)
    remember: str = Field(max_length=360)


class TemporaryChange(Record):
    revision: int = Field(ge=0)
    offer: Key | None = None
    undo: Key | None = None
    request_id: Key | None = None


@app.post("/api/coaches/{cid}/adjustment")
def set_adjustment(cid: str, data: TemporaryChange, user=Depends(owner)):
    if bool(data.offer) == bool(data.undo):
        raise HTTPException(422, "请选择确认或撤销")
    with db() as con:
        con.execute("BEGIN IMMEDIATE")
        state = read(con, user, cid)
        fingerprint = digest(data.model_dump_json())
        if data.request_id:
            previous = state.get("_adjustment_requests", {}).get(data.request_id)
            if previous:
                if previous != fingerprint:
                    raise HTTPException(
                        409, {"code": "request_conflict", "message": "请求编号冲突"}
                    )
                return coach_view(state)
            if any(
                r["id"] == data.request_id for r in state["history"]
            ) or receipts.get(con, cid, data.request_id, time.time()):
                raise HTTPException(
                    409, {"code": "request_conflict", "message": "请求编号冲突"}
                )
        if state["revision"] != data.revision:
            raise HTTPException(409, "对话已更新，请刷新")
        now = time.time()
        saved = state.setdefault("_adjustments", {})
        if data.undo:
            kind = next((k for k, v in saved.items() if v["id"] == data.undo), None)
            if kind is None:
                raise HTTPException(409, "这项调整已变化")
            del saved[kind]
            adjustments.set_flag(state, data.undo, "revoked")
        else:
            entries = list(adjustments.entries(state))
            entry = next((item for item in entries if item["id"] == data.offer), None)
            if not entry:
                raise HTTPException(409, "找不到可确认的调整")
            offer = entry["offer"]
            kind = offer["kind"]
            latest = next(
                v["id"] for v in reversed(entries) if v["offer"]["kind"] == kind
            )
            if (
                state.get("pending")
                or adjustments.status(state, entry, latest, now) != "confirmable"
            ):
                raise HTTPException(409, "这项调整已变化，请重新提出")
            saved[kind] = dict(id=data.offer, offer=offer, binding=entry["binding"])
            adjustments.set_flag(state, data.offer, "confirmed")
            # Older clients read the original flag for the first choice.
            if row := next(
                (r for r in state["history"] if r["id"] == data.offer), None
            ):
                row["adjustment_confirmed"] = True
        if kind == "reminder":
            if data.offer:
                # Retire the previous invitation without freeing its daily delivery key.
                appointments.cancel(con, cid)
            appointments.set_due(con, cid, state, now)
        state["revision"] += 1
        if data.request_id:
            state.setdefault("_adjustment_requests", {})[data.request_id] = fingerprint
        con.execute(
            "UPDATE coaches SET state=? WHERE id=? AND owner=?",
            (packed(state), cid, user),
        )
    return coach_view(state)


@app.post("/api/coaches/{cid}/routine")
def set_agreement(cid: str, data: Agreement, user=Depends(owner)):
    with db() as con:
        con.execute("BEGIN IMMEDIATE")
        state = read(con, user, cid)
        if state["revision"] != data.revision:
            raise HTTPException(409, "对话已更新，请重新确认")
        if data.routine and not state.get("plan"):
            raise HTTPException(422, "先完成私教创建")
        routine = data.routine.model_dump() if data.routine else None
        state.update(revision=data.revision + 1, routine=routine)
        state["_routine_revision"] = data.revision + 1
        adjustments.invalidate(state)
        state.get("_adjustments", {}).pop("reminder", None)
        appointments.close_review(state)
        if state["history"] and state["history"][-1].get("routine"):
            state["history"][-1]["revisionAgreed"] = True
        appointments.change(con, cid, routine, time.time())
        con.execute(
            "UPDATE coaches SET state=? WHERE id=? AND owner=?",
            (packed(state), cid, user),
        )
    return coach_view(state)


@app.post("/api/coaches/{cid}/remember")
def remember(cid: str, data: Remember, user=Depends(owner)):
    with modify(user, cid, data.revision) as state:
        state["remember"] = data.remember.strip()
    return coach_view(state)


@app.get("/api/letters")
def unread(user=Depends(owner)):
    with db() as con:
        con.execute("BEGIN")
        results = []
        for cid, raw in con.execute(
            "SELECT c.id,c.state FROM coaches c WHERE c.owner=? AND EXISTS(SELECT 1 FROM letters l WHERE l.coach=c.id AND l.opened=0)",
            (user,),
        ):
            state = json.loads(raw)
            letter = appointments.latest(con, cid, state)
            if letter and letter["unread"]:
                results.append(dict(coach=cid, name=state["name"], letter=letter))
        return results


@app.get("/api/coaches/{cid}/letters")
def letter_history(cid: str, user=Depends(owner)):
    with db() as con:
        con.execute("BEGIN")
        state = read(con, user, cid)
        active = appointments.latest(con, cid, state)
        return [
            dict(
                id=lid,
                at=at,
                text=body["text"],
                question=body.get("question"),
                criteria=body.get("criteria"),
                replyable=bool(active and active["id"] == lid),
                **(
                    {"node": body["node"]}
                    if body.get("node") in state["scopes"]
                    else {}
                ),
                answerable=bool(
                    active and active["id"] == lid and active.get("question")
                ),
            )
            for lid, at, raw in con.execute(
                "SELECT id,created,body FROM letters WHERE coach=? ORDER BY localday DESC LIMIT 30",
                (cid,),
            )
            if (body := json.loads(raw))
        ]


@app.post("/api/coaches/{cid}/letters/{letter}/read")
def mark_read(cid: str, letter: Key, user=Depends(owner)):
    with db() as con:
        con.execute("BEGIN IMMEDIATE")
        read(con, user, cid)
        if not con.execute(
            "UPDATE letters SET opened=CASE WHEN opened IN (3,4) THEN 3 ELSE 1 END "
            "WHERE coach=? AND id=? AND opened!=2",
            (cid, letter),
        ).rowcount:
            raise HTTPException(404, "消息已更新")
    return {"read": True}


@app.get("/api/reviews")
def review_plan(user=Depends(owner)):
    with db() as con:
        states = account_coaches(con, user)
    now = time.time()
    actions = launch.review_actions(states, now, 10)
    return [
        item
        | (
            {"launch": action}
            if item["days"] <= 0
            and (action := actions.get((item["coach"], item["node"])))
            else {}
        )
        for item in continuity.calendar(states, now)
    ]


def resolved_launch(con, user, cid, state, choice, now):
    states = account_coaches(con, user)
    raw = choice.model_dump(exclude_none=True)
    if choice.origin == "letter":
        letter = appointments.latest(con, cid, state, now=now)
        budget = (state.get("routine") or {}).get("minutes", 10)
        if (
            letter
            and letter["id"] == choice.letter_id
            and choice.budget == budget
            and letter["minutes"] <= launch.available_budget(states, now, budget)[0]
        ):
            if (
                launch.selection(letter, now, choice.budget, "letter", letter["id"])
                == raw
            ):
                return letter
    else:
        for item in launch.agenda(states, now, choice.budget):
            if item["coach"] != cid:
                continue
            if choice.origin == "review" and not any(
                r["node"] == choice.node and r["days"] <= 0
                for r in continuity.reviews(state, now)
            ):
                break
            if item["launch"] | {"origin": choice.origin} == raw:
                return item
    raise HTTPException(
        409, {"code": "launch_stale", "message": "练习安排已变化，请刷新"}
    )


@app.post("/api/coaches/{cid}/launch")
def start_launch(cid: str, data: launch.Request, user=Depends(owner)):
    choice = data.launch
    if choice.kind in ("practice", "review", "letter"):
        if data.response:
            raise HTTPException(422, "请打开原题后再作答")
        result = turn(
            cid,
            Turn(
                command="interview",
                revision=data.revision,
                request_id=data.request_id,
                letter_id=choice.letter_id if choice.kind == "letter" else None,
                planned=choice.model_dump(exclude_none=True),
            ),
            user,
        )
        return result | {"response_type": "coach", "launch_kind": choice.kind}
    with db() as con:
        con.execute("BEGIN IMMEDIATE" if data.response else "BEGIN")
        state = read(con, user, cid)
        if data.request_id in state.get("_adjustment_requests", {}) or receipts.get(
            con, cid, data.request_id, time.time()
        ):
            raise HTTPException(
                409, {"code": "request_conflict", "message": "请求编号冲突"}
            )
        fingerprint = digest(data.model_dump_json())
        for row in state["history"]:
            if row["id"] == data.request_id:
                if row.get("fingerprint") != fingerprint:
                    raise HTTPException(
                        409, {"code": "request_conflict", "message": "请求编号冲突"}
                    )
                return {
                    "response_type": "action",
                    "revision": state["revision"],
                    "kind": "warmup",
                    "record": row["id"],
                    "node": row["focus"],
                    "minutes": row["minutes"],
                    "prompt": row["question"],
                }
        if data.revision != state["revision"]:
            raise HTTPException(
                409, {"code": "launch_stale", "message": "练习安排已变化，请刷新"}
            )
        now = time.time()
        item = resolved_launch(con, user, cid, state, choice, now)
        result = dict(
            response_type="action",
            kind=choice.kind,
            node=item["node"],
            minutes=item["minutes"],
            revision=state["revision"],
        )
        if data.response and choice.kind != "warmup":
            raise HTTPException(422, "请在原题作答")
        if choice.kind == "resume":
            result["exercise"] = public_exercise(state["exercise"])
        elif choice.kind == "lesson":
            target = next(n for n in state["plan"]["nodes"] if n["id"] == choice.node)
            lesson = target.get("lesson")
            result["lesson"] = (
                {k: v for k, v in lesson.items() if k != "criterion_ids"}
                if lesson
                else None
            )
        elif choice.kind == "warmup":
            result["prompt"] = launch.prompt(state, item)
            if data.response:
                state["history"].append(
                    dict(
                        id=data.request_id,
                        command="warmup",
                        focus=item["node"],
                        at=now,
                        scope=state["scopes"][item["node"]],
                        minutes=item["minutes"],
                        user=data.response,
                        reply="已记录这次试做。",
                        question=result["prompt"],
                        fingerprint=fingerprint,
                    )
                )
                state["revision"] += 1
                con.execute(
                    "UPDATE coaches SET state=?,updated=? WHERE id=? AND owner=?",
                    (packed(state), now, cid, user),
                )
                result.update(revision=state["revision"], record=data.request_id)
        return result


@app.get("/api/coaches/{cid}/evidence")
def evidence_list(
    cid: str,
    before: int | None = Query(default=None, ge=0),
    limit: int = Query(default=20, ge=1, le=50),
    user=Depends(owner),
):
    with db() as con:
        state = read(con, user, cid)
    return evidence.listing(state, before, limit)


@app.get("/api/coaches/{cid}/evidence/{source}")
def evidence_detail(cid: str, source: Key, user=Depends(owner)):
    with db() as con:
        state = read(con, user, cid)
    if not (row := evidence.assessment(state, source)):
        raise HTTPException(404, "作答不存在")
    return evidence.detail(state, row) | {
        "reference": evidence.reference(state, row, evidence.unavailable_sources(state))
    }


@app.get("/api/coaches/{cid}/evidence/{source}/reference")
def evidence_reference(
    cid: str,
    source: Key,
    node: Key,
    scope: str,
    revision: int,
    criterion: str | None = None,
    criterion_index: int | None = Query(default=None, ge=0, le=4),
    user=Depends(owner),
):
    with db() as con:
        state = read(con, user, cid)
    row = evidence.assessment(state, source)
    if state["revision"] != revision:
        raise HTTPException(409, "练习依据已更新，请刷新")
    reference = (
        evidence.reference(state, row, evidence.unavailable_sources(state))
        if row
        else {}
    )
    if (
        not row
        or row["node"] != node
        or row.get("scope") != scope
        or (
            not reference["quotable"]
            and (reference["status"] != "limited" or criterion_index is None)
        )
        or (
            criterion is not None
            and not any(
                title == criterion and mark["result"] != "met"
                for _, title, mark in continuity.marked_criteria(
                    row, next(n for n in state["plan"]["nodes"] if n["id"] == node)
                )
            )
        )
    ):
        raise HTTPException(404, "练习依据已失效")
    if criterion_index is not None:
        marks = row.get("marks", [])
        if criterion_index >= len(marks) or str(criterion_index) in evidence.decisions(
            state, source
        ):
            raise HTTPException(404, "练习依据已失效")
        if not reference["quotable"]:
            return dict(
                source=source,
                node=node,
                scope=scope,
                criterion_index=criterion_index,
                mark={k: marks[criterion_index][k] for k in ("title", "result")},
                reference=reference,
            )
    return dict(
        source=source,
        node=node,
        criterion_index=criterion_index,
        scope=scope,
        criterion=criterion,
        excerpt=(row.get("user") or (row.get("media") or {}).get("transcript") or "")[
            :240
        ],
    )


@app.post("/api/coaches/{cid}/evidence/{source}")
def change_evidence(cid: str, source: Key, data: evidence.Change, user=Depends(owner)):
    with db() as con:
        con.execute("BEGIN IMMEDIATE")
        state = read(con, user, cid)
        if state["revision"] != data.revision:
            raise HTTPException(409, "作答记录已更新")
        if not (row := evidence.assessment(state, source)):
            raise HTTPException(404, "作答不存在")
        if data.criterion is not None and not 0 <= data.criterion < len(
            row.get("marks", [])
        ):
            raise HTTPException(422, "原作答没有这项标准")
        if data.action == "correct" and not data.note:
            raise HTTPException(422, "请写下需要更正的内容")
        flags = state.setdefault("_evidence_visibility", {}).setdefault(source, {})
        key = "all" if data.criterion is None else str(data.criterion)
        flags[key] = dict(
            action=data.action, note=data.note, criterion=data.criterion, at=time.time()
        )
        state["revision"] += 1
        hidden = evidence.unavailable_sources(state)
        for node in {
            r.get("node")
            for r in state["history"]
            if r.get("id") in hidden and r.get("node")
        }:
            appointments.invalidate_node(con, cid, node)
        ex = state.get("exercise") or {}
        if ex.get("based_on") in hidden:
            state["exercise"] = ex.get("suspended")
        profile = json.loads(
            con.execute("SELECT profile FROM users WHERE name=?", (user,)).fetchone()[0]
        )
        if state["plan"]:
            reconcile_evidence(profile, cid, state)
        con.execute(
            "UPDATE users SET profile=?,epoch=epoch+1 WHERE name=?",
            (packed(profile), user),
        )
        con.execute(
            "UPDATE coaches SET state=? WHERE id=? AND owner=?",
            (packed(state), cid, user),
        )
    return {"revision": state["revision"], "evidence": evidence.detail(state, row)}


def reconcile_evidence(profile, cid, state):
    """Only count independent submissions still valid for this coach's current map."""
    nodes = {n["id"]: n for n in state["plan"]["nodes"]}
    valid = {}
    hidden = evidence.unavailable_sources(state)
    for row in state["history"]:
        key = row.get("node")
        if (
            key in state["done"]
            and row.get("outcome") == "pass"
            and row["id"] not in hidden
            and not row.get("review")
            and row.get("scope")
            and row.get("scope") == state.get("scopes", {}).get(key)
        ):
            valid[row["id"]] = dict(
                goal=state["plan"]["goal"],
                skill=nodes[key]["title"],
                source=row["id"],
                coach=cid,
            )
    items = []
    for item in profile.get("evidence", []):
        if item.get("coach") != cid:
            items.append(item)
        elif item["source"] in valid:
            items.append(valid.pop(item["source"]))
    # Restored passes precede newer records so that undo does not evict recent work.
    profile["evidence"] = (list(valid.values()) + items)[-30:]


def inference(s, t, profile, media):
    if t.command not in ("talk", "submit", "interview", "hint"):
        return None, []
    if s["pending"]:
        raise HTTPException(409, "请先决定是否采用新路线")
    try:
        if drill := drills.shortcut(s, t) or drills.handle(s, t, media, adaptive.LIMIT):
            return drill, []
    except ValueError as error:
        raise HTTPException(422, str(error)) from None
    if t._invitation:
        prompt = t._invitation
        return Decision(
            action="assess",
            reply="先凭记忆试试，卡住了再看提示。",
            exercise=Challenge(
                kind="dialogue",
                title=prompt["title"],
                prompt=prompt["question"],
                criteria=prompt["criteria"],
                criterion_ids=prompt.get("criterion_ids"),
            ),
        ), []
    if (
        t.command == "interview"
        and not t.anchor_id
        and not t.practice_node
        and (not t._planned_node or t._planned_node == s["current"])
    ):
        if probe := adaptive.first_probe(s):
            return probe, []
    if t.command == "submit":
        try:
            answer(s, t, bool(media))
        except ValueError as exc:
            raise HTTPException(422, str(exc))
        if not media and not t.search:
            review = local_review(s["exercise"], t.picks, t.helped)
            if review:
                return review, []
    elif t.command == "talk" and not t.text and not media:
        raise HTTPException(422, "说一句话或选择材料")
    try:
        return model.decide(s, t, profile, media)
    except (OSError, httpx.HTTPError, KeyError, ValueError, TypeError, IndexError):
        raise HTTPException(502, "私教未能完成回复，请稍后重试。")


progress = {}


@app.get("/api/coaches/{cid}/progress/{rid}")
def progress_view(cid: str, rid: str, user=Depends(owner)):
    return progress.get((user, cid, rid), {"activity": None, "steps": [], "count": 0})


@app.get("/api/coaches/{cid}/turns/{rid}")
def turn_receipt(cid: str, rid: Key, user=Depends(owner)):
    with db() as con:
        con.execute("BEGIN")
        state = read(con, user, cid)
        if rid in state.get("_adjustment_requests", {}) or any(
            row["id"] == rid for row in state["history"]
        ):
            result = {"status": "completed", "revision": state["revision"]}
            row = next((row for row in state["history"] if row["id"] == rid), {})
            if completed := visible_steps(row, evidence.unavailable_sources(state)):
                result["steps"] = completed
            return result
        ticket = receipts.get(con, cid, rid, time.time())
    return {
        "status": ticket["status"] if ticket else "absent",
        "revision": state["revision"],
    }


@app.post("/api/coaches/{cid}/turn")
def turn(cid: str, t: Turn, user=Depends(owner)):
    exclude = {
        k
        for k in (
            "review_node",
            "topic_node",
            "files",
            "resource_node",
            "responses",
            "extend_route",
            "anchor_id",
            "letter_id",
            "reply_letter_id",
            "practice_node",
            "planned",
            "wrap",
            "hint_level",
            "rehearsal",
        )
        if not getattr(t, k)
    }
    if not t.quote_id:
        exclude.add("quote_id")
    if t.lesson_action is None:
        exclude.add("lesson_action")
    if t.lesson_criterion is None:
        exclude.add("lesson_criterion")
    if t.thinking:
        exclude.add("thinking")
    if not t.coach_loop:
        exclude.add("coach_loop")
    planned = None
    if t.planned:
        try:
            planned = launch.Selection.model_validate(t.planned)
        except ValidationError:
            raise HTTPException(422, "请选择可启动的练习") from None
        if (
            t.command != "interview"
            or planned.kind not in ("practice", "review", "letter")
            or t.practice_node
            or t.anchor_id
            or t.review_node
            or t.resource_node
            or t.extend_route
            or t.reply_letter_id
            or t.quote_id
            or t.letter_id != (planned.letter_id if planned.kind == "letter" else None)
        ):
            raise HTTPException(422, "请单独启动这项练习")
    fingerprint = digest(t.model_dump_json(exclude=exclude))
    lock = locks[hash(user) % len(locks)]
    if not lock.acquire(blocking=False):
        raise HTTPException(409, "有一轮对话还在进行，请稍后刷新")
    reserved = False
    try:
        with db() as con:
            s = read(con, user, cid)
            if t.request_id in s.get("_adjustment_requests", {}):
                raise HTTPException(
                    409, {"code": "request_conflict", "message": "请求编号冲突"}
                )
            row = con.execute(
                "SELECT profile,epoch FROM users WHERE name=?", (user,)
            ).fetchone()
            profile = json.loads(row["profile"])
            for past in s["history"]:
                if past["id"] == t.request_id:
                    if past.get("fingerprint") != fingerprint:
                        raise HTTPException(409, "请求编号冲突")
                    return coach_view(s)
            if s["revision"] != t.revision:
                raise HTTPException(409, "会话已更新，请刷新")
            if planned:
                resolved_launch(con, user, cid, s, planned, time.time())
                t._planned_node = planned.node
            if t.practice_node and (
                t.command != "interview"
                or t.anchor_id
                or t.letter_id
                or t.practice_node != adjustments.focus_target(s, time.time())
            ):
                raise HTTPException(409, "优先练习已变化，请刷新")
            if t.reply_letter_id and (
                t.command != "talk"
                or t.quote_id
                or t.letter_id
                or t.resource_node
                or t.review_node
                or t.extend_route
            ):
                raise HTTPException(422, "请单独回复来信")
            if t.command == "talk":
                t._recent_letter = appointments.latest(con, cid, s)
            if t.reply_letter_id and (
                not t._recent_letter or t._recent_letter["id"] != t.reply_letter_id
            ):
                raise HTTPException(409, "这封来信已失效")
            if t.letter_id:
                invitation = appointments.latest(con, cid, s, with_criteria=True)
                if (
                    not invitation
                    or invitation["id"] != t.letter_id
                    or not invitation.get("question")
                ):
                    raise HTTPException(409, "复习安排已变化，请查看最新来信")
                t._invitation = invitation
        try:
            adaptive.validate(s, t)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        if t.extend_route:
            if t.command != "talk" or t.resource_node or t.review_node:
                raise HTTPException(422, "请单独拓展下一阶段")
            try:
                validate_extension(s)
            except ValueError as e:
                raise HTTPException(409, str(e)) from None
        if t.resource_node and (
            t.command != "talk"
            or t.resource_node not in s["route"]
            or t.review_node
            or not t.search
            or s["pending"]
        ):
            raise HTTPException(422, "请选择有效节点并开启联网")
        if t.review_node and (
            t.command != "talk"
            or t.review_node not in s["done"]
            or s["pending"]
            or s["exercise"]
        ):
            raise HTTPException(409, "请先完成当前练习或路线调整")
        if t.uploads and (t.command not in ("talk", "submit") or s["pending"]):
            raise HTTPException(422, "此操作不能附加材料")
        if t.command == "submit":
            if t.uploads and (s.get("exercise") or {}).get("case_kind") in (
                "rhythm",
                "points",
                "relative",
            ):
                raise HTTPException(422, "这道短练请用文字或快捷选项回答")
            try:
                answer(s, t, bool(t.uploads))
            except ValueError as exc:
                raise HTTPException(422, str(exc))
        if t.quote_id and (
            t.command != "talk"
            or t.quote_id in evidence.unavailable_sources(s)
            or not any(r["id"] == t.quote_id for r in s["history"])
        ):
            raise HTTPException(422, "引用的消息不存在")
        if t.topic_node and (t.topic_node not in s["route"] or s.get("pending")):
            raise HTTPException(422, "请选择当前路线里的节点")
        key = (user, cid, t.request_id)
        if t.command in ("talk", "submit", "interview", "hint") and not t._invitation:
            with db() as con:
                con.execute("BEGIN IMMEDIATE")
                if read(con, user, cid)["revision"] != t.revision:
                    raise HTTPException(409, "会话已更新，请刷新")
                if not receipts.claim(con, cid, t.request_id, fingerprint, time.time()):
                    ticket = receipts.get(con, cid, t.request_id, time.time())
                    detail = (
                        "running"
                        if not ticket
                        else ticket["status"]
                        if ticket["fingerprint"] == fingerprint
                        else "conflict"
                    )
                    raise HTTPException(
                        409,
                        "请先读取原请求状态",
                        headers={"X-Atlas-Request-Status": detail},
                    )
                reserved = True

        started = time.monotonic()
        steps = []
        count = 0

        def report(label, found=None):
            nonlocal count
            if found is not None:
                count = found
            if not steps or steps[-1] != label:
                steps.append(label)
            progress[key] = dict(activity=label, steps=steps.copy(), count=count)

        token = model.activity.set(report)
        offers = []
        project_offer = None
        clarification = None
        lesson_action = None
        previous_exercise = s["exercise"]
        try:
            if t.uploads:
                report("正在阅读材料")
            try:
                batch = files.prepare(t)
            except HTTPException:
                # No teaching call, history, asset or state has been committed.
                # A known preparation failure is safe to retry manually, even
                # when the observer returned 502. Do not leave an unknown turn.
                if reserved:
                    with db() as con:
                        receipts.finish(con, cid, t.request_id)
                    reserved = False
                raise
            materials = [info for info, _ in batch]
            public = [files.public_info(info) for info in materials]
            media = (
                {"attachments": materials}
                if len(batch) > 1
                else (materials[0] if batch else None)
            )
            plain = (
                t.command == "talk"
                and not media
                and not s["pending"]
                and not any(
                    (
                        t.reply_letter_id,
                        t.quote_id,
                        t.topic_node,
                        t.review_node,
                        t.resource_node,
                        t.extend_route,
                    )
                )
            )
            lesson_action = study_session.requested(t, plain)
            if plain and not lesson_action:
                offers = adjustments.proposals(s, t.text, time.time())
                if not offers:
                    clarification = adjustments.clarification(s, t.text)
                if (
                    not offers
                    and not clarification
                    and (proposal := projects.explicit(s, t.text))
                ):
                    project_offer = projects.make_offer(s, proposal)
            if lesson_action:
                try:
                    reply = study_session.control(
                        s, lesson_action, time.time(), t.lesson_criterion
                    )
                except ValueError as exc:
                    raise HTTPException(422, str(exc)) from None
                decision, refs = Decision(action="teach", reply=reply), []
            elif offers:
                decision, refs = (
                    Decision(
                        action="teach",
                        reply="\n".join(map(adjustments.description, offers)),
                    ),
                    [],
                )
            elif clarification:
                decision, refs = Decision(action="teach", reply=clarification), []
            elif project_offer:
                decision, refs = (
                    Decision(
                        action="teach", reply="可以试一次完整的小实战。原练习会保留。"
                    ),
                    [],
                )
            else:
                decision, refs = inference(s, t, profile, media)
                if decision and plain:
                    offers = adjustments.from_candidates(
                        s, t.text, time.time(), decision.temporary
                    )
                    if offers:
                        decision = Decision(
                            action="teach",
                            reply="\n".join(map(adjustments.description, offers)),
                        )
                    elif not adjustments.allowed(t.text):
                        decision.routine = None
                    if decision.action == "teach" and decision.project and not offers:
                        try:
                            project_offer = projects.make_offer(
                                s, projects.Proposal.model_validate(decision.project)
                            )
                        except ValidationError:
                            pass
            if t.reply_letter_id and decision.action != "teach":
                raise HTTPException(422, "回复只能继续原来信的讨论")
        finally:
            model.activity.reset(token)
            progress.pop(key, None)
        try:
            if t.command == "submit":
                decision = teaching.guard_performance(
                    previous_exercise, decision, media
                )
            previous_plan = s["plan"]
            adaptive.commit(
                s,
                t,
                decision,
                profile,
                public[0] if public else None,
            )
            drills.record(
                s,
                previous_exercise,
                decision,
                coached=not (lesson_action or offers or clarification or project_offer),
            )
            if len(public) > 1:
                s["history"][-1]["materials"] = public
            if decision and decision.artifact:
                doc = decision.artifact.model_dump()
                if doc["kind"] == "html":
                    doc["content"] = files.document(doc["content"], t.text)
                s["history"][-1]["artifact"] = doc
        except ValueError as exc:
            raise HTTPException(422, str(exc))
        event = s["history"][-1]
        event["at"] = time.time()
        if lesson_action:
            event["lesson_action"] = lesson_action
        else:
            study_session.advance(s, previous_exercise, t.command, event)
        if offers:
            event["adjustment_offer"] = offers[0]
            event["_offers"] = [
                dict(
                    id=event["id"] if index == 0 else uuid4().hex,
                    offer=offer,
                    binding=adjustments.binding(s, offer),
                )
                for index, offer in enumerate(offers)
            ]
        if t.reply_letter_id:
            event["reply_letter_id"] = t.reply_letter_id
        if project_offer:
            event["project_offer"] = project_offer
        if steps:
            event["duration_ms"] = int(1000 * (time.monotonic() - started))
            event["deep"] = t.thinking
            event["searched"] = any(x.startswith("检索「") for x in steps)
        event["sources"] = refs
        if refs and (links := node_library.conversation_links(decision, refs)):
            event["learning_links"] = links
        if completed := completed_steps(steps, len(batch), refs):
            event["steps"] = completed
        s["history"][-1]["fingerprint"] = fingerprint
        if s["plan"] is not previous_plan and previous_plan:
            adjustments.invalidate(s)
            reconcile_evidence(profile, cid, s)
        if (
            t.command == "submit"
            and event.get("outcome") == "pass"
            and not event.get("review")
        ):
            node = next(
                n for n in s["plan"]["nodes"] if n["id"] == s["history"][-1]["node"]
            )
            profile["evidence"] = (
                profile.get("evidence", [])
                + [
                    dict(
                        goal=s["plan"]["goal"],
                        skill=node["title"],
                        source=t.request_id,
                        coach=cid,
                    )
                ]
            )[-30:]
        with db() as con:
            con.execute("BEGIN IMMEDIATE")
            prior = read(con, user, cid)
            if prior["revision"] != t.revision:
                raise HTTPException(409, "会话已更新，请刷新")
            if planned:
                resolved_launch(con, user, cid, prior, planned, time.time())
            if t.practice_node and t.practice_node != adjustments.focus_target(
                prior, time.time()
            ):
                raise HTTPException(409, "优先练习已变化，请刷新")
            letter_id = t.letter_id or t.reply_letter_id
            if letter_id:
                latest = appointments.latest(con, cid, prior)
                if not latest or latest["id"] != letter_id:
                    raise HTTPException(409, "来信已更新，请刷新")
            if not con.execute(
                "UPDATE users SET profile=?,epoch=epoch+1 WHERE name=? AND epoch=?",
                (packed(profile), user, row["epoch"]),
            ).rowcount:
                raise HTTPException(409, "学习档案有更新，请刷新")
            for index, (_, raw) in enumerate(batch):
                con.execute(
                    "INSERT INTO assets VALUES(?,?,?)",
                    (cid, asset_id(t.request_id, index), raw),
                )
            con.execute(
                "UPDATE coaches SET state=?,updated=? WHERE id=? AND owner=?",
                (packed(s), time.time(), cid, user),
            )
            appointments.expire(con, cid, s, consumed=t.letter_id)
            if reserved:
                receipts.finish(con, cid, t.request_id)
            letter = appointments.latest(con, cid, s)
        result = coach_view(s)
        if letter:
            result["letter"] = letter
        return result
    except Exception as exc:
        if reserved:
            with db() as con:
                con.execute("BEGIN IMMEDIATE")
                receipts.failed(con, cid, t.request_id, exc)
        raise
    finally:
        lock.release()


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    return JSONResponse(
        status_code=422, content={"detail": "请检查输入内容、文件大小或账号格式"}
    )


@app.post("/api/preview")
def preview(data: Upload, user=Depends(owner)):
    if not data.name.lower().endswith(".pdf"):
        raise HTTPException(422, "仅支持 PDF")
    info, _ = files.inspect(data)
    return {"text": info["excerpt"][:12000], "truncated": len(info["excerpt"]) > 12000}


def asset_id(rid, index):
    return f"{rid}:{index}" if index else rid


@app.get("/api/coaches/{cid}/assets/{rid}")
def asset(cid: str, rid: Key, index: int = 0, user=Depends(owner)):
    with db() as con:
        con.execute("BEGIN")
        s = read(con, user, cid)
        item = next(
            (r for r in s["history"] if r["id"] == rid and r.get("media")), None
        )
        items = item.get("materials", [item["media"]]) if item else []
        if not 0 <= index < len(items):
            raise HTTPException(404, "没有附件")
        raw = con.execute(
            "SELECT content FROM assets WHERE coach=? AND turn=?",
            (cid, asset_id(rid, index)),
        ).fetchone()[0]
        return Response(
            raw,
            media_type=items[index]["mime"],
            headers={
                "Content-Disposition": "attachment",
                "X-Content-Type-Options": "nosniff",
                "Cache-Control": "no-store",
            },
        )


@app.post("/api/coaches/{cid}/speech/{rid}")
def speak(cid: str, rid: str, user=Depends(owner)):
    with db() as con:
        s = read(con, user, cid)
    item = next((r for r in s["history"] if r["id"] == rid), None)
    if not item:
        raise HTTPException(404, "没有这条消息")
    try:
        return Response(
            files.speech(item["reply"], s["avatar"]), media_type="audio/wav"
        )
    except (ValueError, httpx.HTTPError, OSError):
        raise HTTPException(502, "暂时无法朗读")


def mount_project_routes():
    from .portfolio import router

    from .reading import router as reading_router

    app.include_router(router)
    app.include_router(reading_router)


mount_project_routes()
