import sqlite3
import os

from atlas import club
from test_api import core as core
from test_teaching_engine import start, submit, turn


def test_trial_is_account_scoped_and_never_renews(core, monkeypatch):
    c, _ = core
    now = club.time.time()
    monkeypatch.setattr(club.time, "time", lambda: now)
    get = lambda: c.get("/api/coaches").json()["club"]
    assert get()["trial_available"] and not get()["report"]
    c.post("/api/club", json={"action":"trial"}).raise_for_status()
    info = get()
    assert info["plus"] and not info["ad"] and not any(info["report"]["days"])
    now += club.DAY
    c.post("/api/club", json={"action":"trial"}).raise_for_status()
    assert info["expiry"] == get()["expiry"]
    other = c.post("/api/auth/register", json={"name":"小鱼", "password":"demo-other"}).json()
    another = c.get("/api/coaches", headers={"Authorization":"Bearer "+other["token"]}).json()
    assert another["club"]["trial_available"]
    now += 6*club.DAY
    assert not get()["plus"] and not get()["trial_available"] and get()["ad"]
    assert c.post("/api/club", json={"action":"trial","until":9999999999}).status_code == 422


def test_campaign_budget_and_kill_switch(core):
    c, _ = core
    def send(action):
        return c.post("/api/club", json=dict(action=action,campaign="rhythm"))
    for _ in range(4):
        send("impression").raise_for_status()
    assert not c.get("/api/coaches").json()["club"]["ad"]
    send("open").raise_for_status()
    send("open").raise_for_status()
    send("dismiss").raise_for_status()
    with sqlite3.connect(os.environ["ATLAS_DB"]) as db:
        assert dict(db.execute("SELECT metric,n FROM ad_counts")) == dict(impression=2,open=1,dismiss=1)
        db.execute("INSERT INTO placement VALUES('square','off')")
    assert send("open").status_code == 409
    assert not c.get("/api/coaches").json()["club"]["ad"]


def test_badge_uses_actual_new_completed_cases(core):
    c, _ = core
    path, state = start(c,"paper","来一道百分点题")
    state = submit(c,path,state,"10个百分点")
    send = lambda action: c.post("/api/club",json=dict(action=action))
    info = lambda: c.get("/api/coaches").json()["club"]
    send("join").raise_for_status()
    assert not info()["count"]
    assert send("claim").status_code == 409
    for value in [15,4,15]:
        state=turn(c,path,state["revision"],"talk",text="换一道百分点题")
        state=submit(c,path,state,str(value)+"个百分点")
    send("join").raise_for_status()
    assert info()["count"] == 3
    for _ in range(2):
        send("claim").raise_for_status()
    assert len(info()["badges"])==1 and info()["claimed"]
