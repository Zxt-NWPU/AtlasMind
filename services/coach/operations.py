"""Stand-alone operator console. Never import this application from the learner API."""
import argparse
import json
import secrets
import socket
import sqlite3
import threading
import time
import webbrowser
from contextlib import contextmanager
from pathlib import Path
from typing import Literal
from uuid import uuid4

import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import Field

from atlas import club, service
from atlas.domain import Record


class Notice(Record):
    title: str = Field(min_length=1, max_length=40)
    body: str = Field(min_length=1, max_length=600)
    audience: Literal["all", "basic", "plus"]
    target: Literal["none", "activity", "membership", "feedback"]
    delay: int = Field(ge=0, le=720)
    days: int = Field(ge=1, le=90)


class Reply(Record):
    revision: int = Field(ge=1, strict=True)
    note: str = Field(min_length=1, max_length=500)


class Placement(Record):
    key: Literal["rhythm", "lens", "off"]


def create_app(path, secret, origin):
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    site = Path(__file__).resolve().parents[2] / "apps" / "operations"

    @contextmanager
    def connect(write=False):
        con = sqlite3.connect(path.resolve().as_uri() + "?mode=rw", uri=True)
        con.row_factory = sqlite3.Row
        try:
            with con:
                con.execute("BEGIN IMMEDIATE" if write else "BEGIN")
                yield con
        finally:
            con.close()

    @app.middleware("http")
    async def access(req: Request, call_next):
        if ("http://" + req.headers.get("host", "") != origin
                or req.headers.get("origin", origin) != origin
                or req.headers.get("sec-fetch-site") == "cross-site"
                or (req.url.path.startswith("/api/") and not secrets.compare_digest(
                    req.headers.get("authorization", "").encode(), ("Bearer " + secret).encode()))):
            return JSONResponse({"detail": "请从本机重新打开工作台"}, status_code=403)
        res = await call_next(req)
        res.headers.update({"Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
                            "Content-Security-Policy": "default-src 'self'; object-src 'none'; "
                            "base-uri 'none'; frame-ancestors 'none'; form-action 'none'"})
        return res

    @app.get("/api/summary")
    def summary():
        now = time.time()
        with connect() as con:
            summary = dict(accounts=con.execute("SELECT COUNT(*) FROM users").fetchone()[0],
                           joined=0, badges=0, active=0, redeemed=0, issued=0, waiting=0)
            for row in con.execute("SELECT state FROM club"):
                data = json.loads(row[0])
                summary["joined"] += now < data.get("start", 0) + club.DAY * 7
                summary["badges"] += len(data.get("badges", []))
                summary["active"] += now < data.get("until", 0)
                summary["issued"] += len(data.get("gifts", []))
                summary["redeemed"] += sum(bool(g.get("used")) for g in data.get("gifts", []))
            threads = [dict(row) for row in con.execute(
                """SELECT id,topic,status,updated,revision FROM support
                   ORDER BY (status='waiting') DESC,updated DESC""")]
            summary["waiting"] = sum(t["status"] == "waiting" for t in threads)
            news = [dict(row) for row in con.execute(
                """SELECT b.*, (SELECT COUNT(*) FROM bulletin_seen s WHERE s.bulletin=b.id) AS reads
                   FROM bulletin b ORDER BY starts DESC""")]
            ads = {k: dict(title=v["title"], impression=0, open=0, dismiss=0) for k,v in club.ADS.items()}
            for k, metric, n in con.execute("SELECT campaign,metric,sum(n) FROM ad_counts GROUP BY campaign,metric"):
                if k in ads and metric in ("impression","open","dismiss"):
                    ads[k][metric] = n
            return dict(totals=summary, tickets=threads, news=news, ads=ads, current=club.current(con), now=now)

    @app.post("/api/news")
    def publish(form: Notice):
        with connect(True) as con:
            key = uuid4().hex
            starts = time.time() + form.delay * 3600
            con.execute("INSERT INTO bulletin VALUES(?,?,?,?,?,?,?,0)",
                        (key, form.title, form.body, form.target, form.audience, starts, starts+form.days*club.DAY))
            return dict(id=key)

    @app.post("/api/news/{key}/withdraw")
    def withdraw(key: str):
        with connect(True) as con:
            if not con.execute("UPDATE bulletin SET withdrawn=1 WHERE id=?", (key,)).rowcount:
                raise HTTPException(404, "公告不存在")
        return dict(ok=True)

    @app.post("/api/placement")
    def ad(form: Placement):
        with connect(True) as con:
            con.execute("INSERT OR REPLACE INTO placement VALUES('square',?)", (form.key,))
        return dict(ok=True)

    @app.get("/api/tickets/{key}")
    def detail(key: str):
        with connect() as con:
            return service.ticket(con, key)

    @app.post("/api/tickets/{key}")
    def answer(key: str, form: Reply):
        with connect(True) as con:
            return service.append(con, key, service.FollowUp(**form.model_dump()), time.time())

    @app.get("/{asset:path}")
    def page(asset: str):
        if asset not in ("", "console.js", "console.css"):
            raise HTTPException(404)
        return FileResponse(site / (asset or "index.html"))

    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", type=Path, required=True)
    args = parser.parse_args()
    if not args.db.is_file():
        parser.error("请先启动学习端并登录")
    with sqlite3.connect(args.db.resolve().as_uri()+"?mode=ro",uri=True) as con:
        if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='support'").fetchone():
            parser.error("请先用新版学习端登录")
    con.close()
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        origin = "http://127.0.0.1:" + str(sock.getsockname()[1])
        secret = secrets.token_urlsafe(32)
        server = uvicorn.Server(uvicorn.Config(create_app(args.db, secret, origin), access_log=False))
        def launch():
            while not server.started and not server.should_exit:
                time.sleep(.05)
            if server.started:
                webbrowser.open(origin + "/#" + secret)
        threading.Thread(target=launch, daemon=True).start()
        server.run(sockets=[sock])
