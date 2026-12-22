import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from threading import Lock
from uuid import uuid4

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from pydantic import Field, SecretStr

from . import media as files
from . import model
from .domain import Record, Turn, answer, apply, blank, local_review, public_exercise

app = FastAPI(title="AtlasMind", version="0.1.0")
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
            CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,owner TEXT,expires REAL);
            CREATE TABLE IF NOT EXISTS coaches(id TEXT PRIMARY KEY,owner TEXT,state TEXT,updated REAL);
            CREATE INDEX IF NOT EXISTS owner_idx ON coaches(owner,updated);
            """)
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


@app.post("/api/auth/{mode}")
def auth(mode: str, form: Login):
    with db() as con:
        row = con.execute("SELECT * FROM users WHERE name=?", (form.name,)).fetchone()
        salt = row["salt"] if row else secrets.token_bytes(16)
        password = hashlib.scrypt(
            form.password.get_secret_value().encode(),
            salt=salt,
            n=2**15,
            r=8,
            p=1,
            maxmem=64 * 1024 * 1024,
        )
        if mode == "register":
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
    return model.config()


def read(con, user, cid):
    r = con.execute(
        "SELECT state FROM coaches WHERE id=? AND owner=?", (cid, user)
    ).fetchone()
    if not r:
        raise HTTPException(404, "会话不存在")
    return json.loads(r[0])


def coach_view(state):
    return {**state, "exercise": public_exercise(state["exercise"])}


@app.get("/api/coaches")
def coaches(user=Depends(owner)):
    with db() as con:
        rows = con.execute(
            "SELECT * FROM coaches WHERE owner=? ORDER BY updated DESC", (user,)
        )
        result = []
        for r in rows:
            s = json.loads(r["state"])
            result.append(
                dict(
                    id=r["id"],
                    updated=r["updated"],
                    name=s["name"],
                    goal=(s["plan"] or {}).get("goal"),
                    avatar=s["avatar"],
                    last=s["history"][-1]["reply"]
                    if s["history"]
                    else "说说你想学会什么",
                    done=len(s["done"]),
                    total=len(s["route"]),
                )
            )
        return dict(
            name=user,
            coaches=result,
            profile=json.loads(
                con.execute(
                    "SELECT profile FROM users WHERE name=?", (user,)
                ).fetchone()[0]
            ),
        )


@app.post("/api/coaches")
def create(user=Depends(owner)):
    with db() as con:
        cid = uuid4().hex
        con.execute(
            "INSERT INTO coaches VALUES(?,?,?,?)",
            (cid, user, packed(blank()), time.time()),
        )
        return dict(id=cid)


@app.get("/api/coaches/{cid}")
def get(cid: str, user=Depends(owner)):
    with db() as con:
        return coach_view(read(con, user, cid))


def inference(s, t, profile, media):
    if t.command not in ("talk", "submit"):
        return None, []
    if s["pending"]:
        raise HTTPException(409, "请先决定是否采用新路线")
    if t.command == "submit":
        try:
            answer(s, t, bool(media))
        except ValueError as exc:
            raise HTTPException(422, str(exc))
        if not media and not t.search:
            review = local_review(s["exercise"], t.picks, t.helped)
            if review:
                return review, []
    elif not t.text and not media:
        raise HTTPException(422, "说一句话或选择材料")
    try:
        return model.decide(s, t, profile, media)
    except (OSError, httpx.HTTPError, KeyError, ValueError, TypeError, IndexError):
        raise HTTPException(502, "私教未能完成回复，请检查模型服务或稍后重试。")


@app.post("/api/coaches/{cid}/turn")
def turn(cid: str, t: Turn, user=Depends(owner)):
    lock = locks[hash(user) % len(locks)]
    if not lock.acquire(blocking=False):
        raise HTTPException(409, "有一轮对话还在进行，请稍后刷新")
    try:
        with db() as con:
            s = read(con, user, cid)
            row = con.execute(
                "SELECT profile,epoch FROM users WHERE name=?", (user,)
            ).fetchone()
            profile = json.loads(row["profile"])
            for past in s["history"]:
                if past["id"] == t.request_id:
                    if past.get("fingerprint") != digest(t.model_dump_json()):
                        raise HTTPException(409, "请求编号冲突")
                    return coach_view(s)
            if s["revision"] != t.revision:
                raise HTTPException(409, "会话已更新，请刷新")
        if t.file and (t.command not in ("talk", "submit") or s["pending"]):
            raise HTTPException(422, "此操作不能附加材料")
        if t.command == "submit":
            try:
                answer(s, t, bool(t.file))
            except ValueError as exc:
                raise HTTPException(422, str(exc))
        media, raw = files.inspect(t)
        decision, refs = inference(s, t, profile, media)
        try:
            apply(
                s,
                t,
                decision,
                profile,
                {
                    k: v
                    for k, v in (media or {}).items()
                    if k not in ("image", "excerpt")
                },
            )
            if decision and decision.artifact:
                doc = decision.artifact.model_dump()
                if doc["kind"] == "html":
                    doc["content"] = files.document(doc["content"])
                s["history"][-1]["artifact"] = doc
        except ValueError as exc:
            raise HTTPException(422, str(exc))
        s["history"][-1]["sources"] = refs
        s["history"][-1]["fingerprint"] = digest(t.model_dump_json())
        if t.command == "submit" and s["history"][-1]["outcome"] == "pass":
            node = next(
                n for n in s["plan"]["nodes"] if n["id"] == s["history"][-1]["node"]
            )
            profile["evidence"] = (
                profile.get("evidence", [])
                + [
                    dict(
                        goal=s["plan"]["goal"], skill=node["title"], source=t.request_id
                    )
                ]
            )[-30:]
        with db() as con:
            if not con.execute(
                "UPDATE users SET profile=?,epoch=epoch+1 WHERE name=? AND epoch=?",
                (packed(profile), user, row["epoch"]),
            ).rowcount:
                raise HTTPException(409, "学习档案有更新，请刷新")
            if raw:
                con.execute(
                    "INSERT INTO assets VALUES(?,?,?)", (cid, t.request_id, raw)
                )
            con.execute(
                "UPDATE coaches SET state=?,updated=? WHERE id=? AND owner=?",
                (packed(s), time.time(), cid, user),
            )
        return coach_view(s)
    finally:
        lock.release()


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    return JSONResponse(
        status_code=422, content={"detail": "请检查输入内容、文件大小或账号格式"}
    )


@app.get("/api/coaches/{cid}/assets/{rid}")
def asset(cid: str, rid: str, user=Depends(owner)):
    with db() as con:
        s = read(con, user, cid)
        item = next(
            (r for r in s["history"] if r["id"] == rid and r.get("media")), None
        )
        if not item:
            raise HTTPException(404, "没有附件")
        raw = con.execute(
            "SELECT content FROM assets WHERE coach=? AND turn=?", (cid, rid)
        ).fetchone()[0]
        return Response(
            raw,
            media_type=item["media"]["mime"],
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
