import json
import os
from pathlib import Path
import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

import operations
from atlas import club
from atlas.api import app
from test_api import core as core

NEWS = dict(title="试用提醒", body="领取集章奖励", audience="all", days=3, delay=0, target="activity")
NOTE = dict(request="a"*32, topic="复验判分", note="反馈里的原话 <img> 🪕")


@pytest.fixture
def staff(core):
    desk = TestClient(operations.create_app(Path(os.environ["ATLAS_DB"]), "test-key", "http://testserver"))
    desk.headers["Authorization"] = "Bearer test-key"
    return desk


def another():
    c = TestClient(app)
    res = c.post("/api/auth/register", json=dict(name="另一位", password="synthetic-test"))
    c.headers["Authorization"] = "Bearer " + res.json()["token"]
    return c


def test_operator_not_exposed_to_learners(core, staff):
    c, _ = core
    assert c.get("/api/summary").status_code == 404
    assert c.post("/api/news", json=NEWS).status_code == 404
    assert TestClient(app).get("/api/service").status_code == 401
    for h in ({"Origin":"https://unrelated.test"}, {"Host":"other"}, {"Authorization":""},
              {"Authorization":c.headers["Authorization"]}):
        assert staff.get("/api/summary", headers=h).status_code == 403
    assert staff.post("/api/news", json={**NEWS,"target":"https://example.org"}).status_code == 422
    assert staff.post("/api/placement", json={"key":"other"}).status_code == 422
    assert staff.get("/api/summary").headers["cache-control"] == "no-store"


def test_audience_window_seen_isolation_and_withdrawal(core, staff, monkeypatch):
    c, _ = core
    other = another()
    now = club.time.time()
    monkeypatch.setattr(club.time, "time", lambda: now)
    key = staff.post("/api/news", json={**NEWS,"audience":"plus","delay":2}).json()["id"]
    c.post("/api/club", json={"action":"trial"})
    assert not c.get("/api/service").json()["news"]
    now += 7200
    assert c.get("/api/coaches").json()["service_unread"] == 1
    assert not other.get("/api/service").json()["news"]
    for viewer in (other,c,c):
        assert viewer.post("/api/service/seen", json={"bulletins":[key]}).json()["unread"] == 0
    assert staff.get("/api/summary").json()["news"][0]["reads"] == 1
    other.post("/api/club", json={"action":"trial"})
    assert other.get("/api/service").json()["unread"] == 1
    staff.post("/api/news/"+key+"/withdraw")
    assert not other.get("/api/service").json()["news"]
    staff.post("/api/news", json=NEWS)
    now += 3*club.DAY
    assert not c.get("/api/service").json()["news"]


def test_feedback_private_retry_and_revision_fence(core, staff):
    c, _ = core
    other = another()
    post = "/api/service/tickets"
    t = c.post(post, json=NOTE).json()
    assert c.post(post, json=NOTE).json()["id"] == t["id"]
    assert c.post(post, json={**NOTE,"note":"不同内容"}).status_code == 409
    assert c.post(post, json={**NOTE,"note":" "}).status_code == 422
    assert c.post(post, json={**NOTE,"owner":"另一位"}).status_code == 422
    url = post+"/"+t["id"]
    admin = "/api/tickets/"+t["id"]
    assert other.get(url).status_code == 404
    assert other.post(url,json=dict(note="wrong",revision=1)).status_code == 404
    assert "demo" not in staff.get(admin).text
    assert NOTE["note"] not in staff.get("/api/summary").text
    assert staff.get(admin).json()["posts"][0]["body"] == NOTE["note"]
    assert c.post(url,json=dict(solve=True,revision=1)).status_code == 409
    staff.post(admin,json=dict(note="请补充",revision=1)).raise_for_status()
    assert staff.post(admin,json=dict(note="重复",revision=1)).status_code == 409
    # An old thread view cannot clear a reply delivered on a newer revision.
    assert c.post("/api/service/seen",json={"tickets":{t["id"]:1}}).json()["unread"] == 1
    assert other.post("/api/service/seen",json={"tickets":{t["id"]:2}}).json()["unread"] == 0
    assert c.get("/api/service").json()["unread"] == 1
    assert c.post(url,json=dict(note="补充",revision=2)).json()["status"] == "waiting"
    assert staff.get("/api/summary").json()["totals"]["waiting"] == 1
    staff.post(admin,json=dict(note="已修复",revision=3)).raise_for_status()
    assert c.post(url,json=dict(solve=True,revision=4)).json()["status"] == "closed"
    assert staff.post(admin,json=dict(note="不能续写",revision=5)).status_code == 409
    assert len(c.get(url).json()["posts"]) == 4


def test_quota_does_not_break_retry_and_pages(core,staff):
    c,_ = core
    for n in range(10):
        c.post("/api/service/tickets",json={**NOTE,"request":str(n)*32}).raise_for_status()
    assert c.post("/api/service/tickets",json=NOTE).status_code == 429
    c.post("/api/service/tickets",json={**NOTE,"request":"0"*32}).raise_for_status()
    for n in range(26):
        staff.post("/api/news",json={**NEWS,"title":"公告"+str(n)}).raise_for_status()
    first=c.get("/api/service").json()
    assert first["more_news"] and len(first["news"]) == 25
    assert len(c.get("/api/service?page=1").json()["news"]) == 1
    assert c.post("/api/service/seen",json={"bulletins":[r["id"] for r in first["news"]]}).json()["unread"] == 1


def test_gift_expiry_concurrent_use_and_trial_order(core,staff,monkeypatch):
    c,_ = core
    now = club.time.time()
    monkeypatch.setattr(club.time,"time",lambda:now)
    with sqlite3.connect(os.environ["ATLAS_DB"]) as con:
        con.execute("INSERT INTO club VALUES (?,?)",("demo",json.dumps(dict(gifts=[
            dict(id="old",end=now), dict(id="new",end=now+3600)
        ]))))
    assert c.post("/api/club/gift/old").status_code == 409
    assert another().post("/api/club/gift/new").status_code == 404
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(lambda _: c.post("/api/club/gift/new").json()["until"], range(3)))
    assert results == [now+3*club.DAY]*3
    assert c.get("/api/coaches").json()["club"]["trial_available"]
    c.post("/api/club",json=dict(action="trial")).raise_for_status()
    assert c.get("/api/coaches").json()["club"]["until"] == now+10*club.DAY
    assert staff.get("/api/summary").json()["totals"]["redeemed"] == 1


def test_old_trial_cannot_restart(core):
    c,_ = core
    with sqlite3.connect(os.environ["ATLAS_DB"]) as con:
        con.execute("INSERT INTO club VALUES (?,?)",("demo",json.dumps(dict(until=1))))
    c.post("/api/club",json=dict(action="trial")).raise_for_status()
    assert not c.get("/api/coaches").json()["club"]["plus"]
