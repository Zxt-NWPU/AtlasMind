"""In-app pilot campaigns. No ad network, payment credentials or remote pixels."""
import argparse
import json
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4
from typing import Literal

from fastapi import Depends, HTTPException
from .domain import Record
from .evidence import unavailable_sources

DAY = 86400
ZONE = timezone(timedelta(hours=8))
SCHEMA = """
CREATE TABLE IF NOT EXISTS club(owner TEXT PRIMARY KEY, state TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS placement(slot TEXT PRIMARY KEY, campaign TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS ad_counts(campaign TEXT, day TEXT, metric TEXT, n INTEGER,
    PRIMARY KEY(campaign,day,metric));
"""
ADS = {
    "rhythm": dict(title="一首歌的第一拍", guide="uke", action="节拍跟练", art=1),
    "lens": dict(title="把校园拍成电影", guide="lens", action="试试构图", art=6),
}


class Action(Record):
    action: Literal["join", "claim", "trial", "impression", "open", "dismiss"]
    campaign: Literal["rhythm", "lens"] | None = None


def date(ts):
    return datetime.fromtimestamp(ts, ZONE).date()


def get(con, user):
    row = con.execute("SELECT state FROM club WHERE owner=?", (user,)).fetchone()
    return json.loads(row[0]) if row else {}


def current(con):
    row = con.execute("SELECT campaign FROM placement WHERE slot='square'").fetchone()
    return row[0] if row else "rhythm"


def statistics(states, start, now):
    days = [0] * 7
    used, complete, works = 0, 0, 0
    first = date(now) - timedelta(days=6)
    for s in states:
        hidden = unavailable_sources(s)
        practiced = False
        for r in s["history"]:
            at = r.get("at")
            if not at or at > now or r.get("id") in hidden:
                continue
            day = (date(at) - first).days
            if day >= 0 and r.get("artifact"):
                works += 1
            if not r.get("outcome") or (r.get("exercise") or {}).get("rehearsal"):
                continue
            if day >= 0:
                days[day] += 1
                practiced = True
            if start and start <= at < start + 7 * DAY and r["outcome"] in ("pass", "assisted"):
                complete += 1
        used += int(practiced)
    return complete, dict(days=days, coaches=used, works=works)


def trial_used(data):
    # Earlier versions only set "until" for the single free trial.
    return data.get("trial_used", bool(data.get("until")))


def extend(data, now, days):
    data["until"] = max(now, data.get("until", 0)) + days * DAY


def view(con, user, states, now):
    data = get(con, user)
    start = data.get("start")
    until = data.get("until", 0)
    plus = now < until
    count, report = statistics(states, start, now) if plus or start else (0, None)
    ad = current(con)
    seen = data.get("ads", {}).get(ad, {})
    can_show = not plus and ad in ADS and now >= seen.get("hide", 0)
    if seen.get("day") == str(date(now)) and seen.get("views", 0) >= 2:
        can_show = False
    return dict(
        joined=bool(start and now < start + 7 * DAY),
        deadline=str(date(start + 7 * DAY)) if start else None,
        deadline_at=start + 7 * DAY if start else None,
        count=min(3, count), claimed=bool(data.get("claimed")),
        badges=data.get("badges", []), plus=plus, trial_available=not trial_used(data),
        gifts=[dict(id=g["id"], expires=datetime.fromtimestamp(g["end"], ZONE).strftime("%m月%d日 %H:%M"),
                    redeemed=str(date(g["used"])) if g.get("used") else None,
                    expired=now >= g["end"]) for g in reversed(data.get("gifts", []))],
        until=until,
        expiry=str(date(until)) if until else None, report=report if plus else None,
        ad=dict(key=ad, **ADS[ad]) if can_show else None,
    )


def record_ad(con, data, action, key, now):
    if not key or key != current(con) or now < data.get("until", 0):
        raise HTTPException(409, "推广已结束")
    status = data.setdefault("ads", {}).setdefault(key, {})
    day = str(date(now))
    if status.get("day") != day:
        status.update(day=day, views=0, opens=0)
    if now < status.get("hide", 0):
        return
    if action == "dismiss":
        status["hide"] = now + 7 * DAY
    elif action == "impression":
        if status["views"] >= 2:
            return
        status["views"] += 1
    elif action == "open":
        if status["opens"] >= status["views"]:
            return
        status["opens"] = status["views"]
    con.execute("""INSERT INTO ad_counts VALUES(?,?,?,1)
        ON CONFLICT(campaign,day,metric) DO UPDATE SET n=n+1""", (key, day, action))


def install(app, db, owner):
    @app.post("/api/club/gift/{key}")
    def redeem(key: str, user=Depends(owner)):
        with db() as con:
            con.execute("BEGIN IMMEDIATE")
            now = time.time()
            data = get(con, user)
            gift = next((g for g in data.get("gifts", []) if g["id"] == key), None)
            if not gift:
                raise HTTPException(404, "没有找到这张体验券")
            if not gift.get("used"):
                if now >= gift["end"]:
                    raise HTTPException(409, "体验券已过期")
                gift["used"] = now
                data["trial_used"] = trial_used(data)
                extend(data, now, 3)
                con.execute("UPDATE club SET state=? WHERE owner=?", (json.dumps(data), user))
            return dict(until=data["until"])

    @app.post("/api/club")
    def change(form: Action, user=Depends(owner)):
        with db() as con:
            con.execute("BEGIN IMMEDIATE")
            now = time.time()
            data = get(con, user)
            start = data.get("start", 0)
            if form.action == "join":
                if not start or now >= start + 7 * DAY:
                    data.update(start=now, claimed=False)
            elif form.action == "claim":
                if not start or now >= start + 7 * DAY:
                    raise HTTPException(409, "活动已结束")
                if not data.get("claimed"):
                    rows = con.execute("SELECT state FROM coaches WHERE owner=?", (user,))
                    count, _ = statistics((json.loads(r[0]) for r in rows), start, now)
                    if count < 3:
                        raise HTTPException(409, "还没集齐三次练习")
                    data.setdefault("badges", []).append(str(date(now)))
                    data["claimed"] = True
                    data.setdefault("gifts", []).append(dict(id=uuid4().hex, end=now + 30 * DAY))
            elif form.action == "trial":
                if not trial_used(data):
                    extend(data, now, 7)
                    data["trial_used"] = True
            else:
                record_ad(con, data, form.action, form.campaign, now)
            con.execute("INSERT OR REPLACE INTO club VALUES(?,?)", (user, json.dumps(data)))
        return {"ok": True}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Inspect or switch local pilot placements.")
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--set", choices=[*ADS, "off"])
    args = parser.parse_args()
    uri = args.db.resolve().as_uri() + ("?mode=rw" if args.set else "?mode=ro")
    with sqlite3.connect(uri, uri=True) as conn:
        if args.set:
            conn.execute("INSERT OR REPLACE INTO placement VALUES('square',?)", (args.set,))
        print("square", current(conn))
        for item in conn.execute("SELECT * FROM ad_counts ORDER BY day DESC, campaign, metric"):
            print(*item)
