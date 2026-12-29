"""Account inbox and support threads. Operator writes live in a separate process."""
import time
from typing import Literal
from uuid import uuid4

from fastapi import Depends, HTTPException, Response
from pydantic import Field

from . import club
from .domain import Record

SCHEMA = """
CREATE TABLE IF NOT EXISTS bulletin(
 id TEXT PRIMARY KEY, title TEXT NOT NULL, body TEXT NOT NULL, target TEXT NOT NULL,
 audience TEXT NOT NULL, starts REAL NOT NULL, ends REAL NOT NULL, withdrawn INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS bulletin_seen(
 owner TEXT, bulletin TEXT, seen REAL, PRIMARY KEY(owner,bulletin)
);
CREATE TABLE IF NOT EXISTS support(
 id TEXT PRIMARY KEY, owner TEXT NOT NULL, request TEXT NOT NULL, topic TEXT NOT NULL,
 status TEXT NOT NULL, updated REAL NOT NULL, revision INTEGER NOT NULL, unread INTEGER NOT NULL,
 UNIQUE(owner,request)
);
CREATE INDEX IF NOT EXISTS support_owner ON support(owner, updated);
CREATE TABLE IF NOT EXISTS support_post(
 ticket TEXT NOT NULL, seq INTEGER NOT NULL, staff INTEGER NOT NULL, body TEXT NOT NULL,
 at REAL NOT NULL, PRIMARY KEY(ticket,seq)
);
"""

TOPICS = Literal["登录与账号", "私教回复", "学习资料", "复验判分", "知识地图", "界面卡顿", "会员与活动", "其他"]


class Feedback(Record):
    request: str = Field(pattern=r"^[a-zA-Z0-9_-]{16,64}$")
    topic: TOPICS
    note: str = Field(min_length=1, max_length=500)


class FollowUp(Record):
    revision: int = Field(ge=1, strict=True)
    note: str | None = Field(default=None, min_length=1, max_length=500)
    solve: bool = Field(default=False, strict=True)


class Seen(Record):
    bulletins: list[str] = Field(default_factory=list, max_length=100)
    tickets: dict[str, int] = Field(default_factory=dict, max_length=100)


def audience(con, user, now):
    return "plus" if club.get(con, user).get("until", 0) > now else "basic"


VISIBLE = """FROM bulletin b LEFT JOIN bulletin_seen r ON r.bulletin=b.id AND r.owner=?
    WHERE b.withdrawn=0 AND b.starts<=? AND b.ends>? AND b.audience IN ('all',?)"""


def count(con, user, now, plus):
    alerts = con.execute("SELECT COUNT(*) " + VISIBLE + " AND r.seen IS NULL",
                         (user, now, now, "plus" if plus else "basic")).fetchone()[0]
    return alerts + con.execute(
        "SELECT COUNT(*) FROM support WHERE owner=? AND unread=1", (user,)
    ).fetchone()[0]


def ticket(con, key, user=None):
    row = con.execute("SELECT id,topic,status,revision,unread,updated FROM support "
                      "WHERE id=? AND (? IS NULL OR owner=?)", (key, user, user)).fetchone()
    if not row:
        raise HTTPException(404, "找不到这条反馈")
    posts = con.execute("SELECT staff,body,at FROM support_post WHERE ticket=? ORDER BY seq", (key,))
    return dict(row, posts=[dict(p) for p in posts])


def append(con, key, form, now, user=None):
    current = ticket(con, key, user)
    staff = user is None
    if current["revision"] != form.revision or current["status"] == "closed":
        raise HTTPException(409, "反馈已更新，请重新打开")
    if form.solve:
        if staff or form.note or current["status"] != "answered":
            raise HTTPException(409, "暂时无法确认解决")
        status = "closed"
    else:
        if not form.note:
            raise HTTPException(422, "请输入内容")
        if not staff and current["status"] != "answered":
            raise HTTPException(409, "请等待回复")
        if len(current["posts"]) >= 80:
            raise HTTPException(409, "请另开一条反馈")
        con.execute("INSERT INTO support_post VALUES(?,?,?,?,?)",
                    (key, form.revision + 1, staff, form.note, now))
        status = "answered" if staff else "waiting"
    con.execute("UPDATE support SET status=?,updated=?,unread=?,revision=revision+1 WHERE id=?",
                (status, now, staff, key))
    return ticket(con, key, user)


def install(app, db, owner):
    @app.get("/api/service")
    def inbox(response: Response, user=Depends(owner), page: int = 0):
        response.headers["Cache-Control"] = "no-store"
        if page < 0 or page > 100000:
            raise HTTPException(422, "页码不正确")
        with db() as con:
            con.execute("BEGIN")
            now = time.time()
            group = audience(con, user, now)
            news = con.execute("SELECT b.id,b.title,b.body,b.target,b.starts,r.seen IS NULL AS unread "
                               + VISIBLE + " ORDER BY b.starts DESC,b.id LIMIT 26 OFFSET ?",
                               (user, now, now, group, page * 25)).fetchall()
            threads = con.execute("SELECT id,topic,status,updated,revision,unread FROM support "
                                  "WHERE owner=? ORDER BY updated DESC,id LIMIT 26 OFFSET ?",
                                  (user, page * 25)).fetchall()
            return dict(news=[dict(r) for r in news[:25]], tickets=[dict(r) for r in threads[:25]],
                        more_news=len(news)>25, more_tickets=len(threads)>25,
                        unread=count(con, user, now, group == "plus"))

    @app.post("/api/service/seen")
    def seen(form: Seen, user=Depends(owner)):
        with db() as con:
            con.execute("BEGIN IMMEDIATE")
            now = time.time()
            group = audience(con, user, now)
            for key in form.bulletins:
                con.execute("INSERT OR IGNORE INTO bulletin_seen SELECT ?,b.id,? " + VISIBLE +
                            " AND b.id=?", (user, now, user, now, now, group, key))
            con.executemany("UPDATE support SET unread=0 WHERE owner=? AND id=? AND revision=?",
                            ((user, key, rev) for key, rev in form.tickets.items()))
            return dict(unread=count(con, user, now, group == "plus"))

    @app.post("/api/service/tickets")
    def create(form: Feedback, user=Depends(owner)):
        with db() as con:
            con.execute("BEGIN IMMEDIATE")
            old = con.execute("SELECT id FROM support WHERE owner=? AND request=?",
                              (user, form.request)).fetchone()
            if old:
                t = ticket(con, old[0], user)
                if t["topic"] != form.topic or t["posts"][0]["body"] != form.note:
                    raise HTTPException(409, "内容已变更，请查看反馈记录")
                return t
            now = time.time()
            n = con.execute("SELECT COUNT(*) FROM support s JOIN support_post p ON p.ticket=s.id "
                            "WHERE s.owner=? AND p.seq=1 AND p.at>?", (user, now-club.DAY)).fetchone()[0]
            if n >= 10:
                raise HTTPException(429, "反馈较多，请稍后再试")
            key = uuid4().hex
            con.execute("INSERT INTO support VALUES(?,?,?,?,?,?,1,0)",
                        (key, user, form.request, form.topic, "waiting", now))
            con.execute("INSERT INTO support_post VALUES(?,1,0,?,?)", (key, form.note, now))
            return ticket(con, key, user)

    @app.get("/api/service/tickets/{key}")
    def detail(key: str, response: Response, user=Depends(owner)):
        response.headers["Cache-Control"] = "no-store"
        with db() as con:
            con.execute("BEGIN")
            return ticket(con, key, user)

    @app.post("/api/service/tickets/{key}")
    def update(key: str, form: FollowUp, user=Depends(owner)):
        with db() as con:
            con.execute("BEGIN IMMEDIATE")
            return append(con, key, form, time.time(), user)
