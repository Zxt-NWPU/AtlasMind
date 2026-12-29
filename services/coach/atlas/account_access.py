"""Owner-only account controls for the single-device service."""
import hashlib
import hmac
import secrets
import time
from typing import Literal

from fastapi import Depends, Header, HTTPException
from fastapi.responses import JSONResponse
from pydantic import Field, SecretStr

from .domain import Record

SCHEMA = """
CREATE TABLE IF NOT EXISTS recovery(owner TEXT PRIMARY KEY, verifier TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS auth_budget(subject TEXT PRIMARY KEY, attempts INTEGER, until REAL);
CREATE INDEX IF NOT EXISTS sessions_owner ON sessions(owner);
"""


class Manage(Record):
    action: Literal["password", "signout", "recovery"]
    password: SecretStr = Field(min_length=8, max_length=128)
    replacement: SecretStr | None = Field(default=None, min_length=8, max_length=128)


class Reset(Record):
    name: str = Field(min_length=2, max_length=40)
    code: SecretStr = Field(min_length=1, max_length=128)
    replacement: SecretStr = Field(min_length=8, max_length=128)


def derive(password, salt):
    return hashlib.scrypt(password.get_secret_value().encode(), salt=salt,
                          n=2**15, r=8, p=1, maxmem=64 * 1024 * 1024)


def attempt(con, subject):
    # Reserve before doing expensive work. Failures survive the request rollback.
    now = time.time()
    con.execute("DELETE FROM auth_budget WHERE until <= ?", (now,))
    cur = con.execute(
        """INSERT INTO auth_budget VALUES(?,1,?)
           ON CONFLICT(subject) DO UPDATE SET attempts=attempts+1 WHERE attempts<8""",
        (subject, now + 60),
    )
    con.commit()
    if not cur.rowcount:
        raise HTTPException(429, "尝试次数过多，请一分钟后再试")


def success(con, subject):
    con.execute("DELETE FROM auth_budget WHERE subject=?", (subject,))


def change(con, user, replacement, row):
    if not replacement or not replacement.get_secret_value().strip():
        raise HTTPException(422, "请输入新密码")
    if hmac.compare_digest(row["secret"], derive(replacement, row["salt"])):
        raise HTTPException(422, "请换一个新密码")
    salt = secrets.token_bytes(16)
    con.execute("UPDATE users SET salt=?, secret=? WHERE name=?",
                (salt, derive(replacement, salt), user))
    con.execute("DELETE FROM sessions WHERE owner=?", (user,))
    con.execute("DELETE FROM recovery WHERE owner=?", (user,))


def install(app, db, owner, digest):
    @app.get("/api/account/access")
    def status(user=Depends(owner)):
        with db() as con:
            count = con.execute("SELECT count(*) FROM sessions WHERE owner=? AND expires>?",
                                (user, time.time())).fetchone()[0]
            saved = con.execute("SELECT 1 FROM recovery WHERE owner=?", (user,)).fetchone()
        return dict(others=max(0, count - 1), recovery=bool(saved))

    @app.post("/api/account/access")
    def manage(form: Manage, user=Depends(owner), authorization: str = Header(default="")):
        current = digest(authorization.removeprefix("Bearer "))
        with db() as con:
            key = digest("access:" + user)
            attempt(con, key)
            con.execute("BEGIN IMMEDIATE")
            row = con.execute(
                """SELECT salt,secret FROM users JOIN sessions ON users.name=sessions.owner
                   WHERE name=? AND token=? AND expires>?""",
                (user, current, time.time()),
            ).fetchone()
            if not row:
                raise HTTPException(401, "请重新登录")
            if not hmac.compare_digest(row["secret"], derive(form.password, row["salt"])):
                raise HTTPException(403, "当前密码不正确")
            success(con, key)
            if form.action == "password":
                change(con, user, form.replacement, row)
            elif form.action == "recovery":
                code = secrets.token_hex(16)
                con.execute("INSERT OR REPLACE INTO recovery VALUES(?,?)", (user, digest(code)))
                return JSONResponse({"code": code}, headers={"Cache-Control": "no-store"})
            else:
                con.execute("DELETE FROM sessions WHERE owner=? AND token<>?", (user, current))
        return {"ok": True}

    @app.post("/api/account/reset")
    def reset(form: Reset):
        with db() as con:
            key = digest("reset:" + form.name)
            attempt(con, key)
            con.execute("BEGIN IMMEDIATE")
            row = con.execute(
                "SELECT verifier,salt,secret FROM recovery JOIN users ON owner=name WHERE name=?",
                (form.name,),
            ).fetchone()
            code = form.code.get_secret_value().strip().lower().replace("-", "")
            if not row or not hmac.compare_digest(row["verifier"], digest(code)):
                raise HTTPException(403, "昵称或恢复码不正确")
            change(con, form.name, form.replacement, row)
            success(con, key)
            success(con, digest("login:" + form.name))
        return {"ok": True}
