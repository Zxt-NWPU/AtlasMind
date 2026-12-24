import os
import subprocess
import sys

import httpx

from atlas import api, model
from atlas.domain import Decision
from test_api import core as core
from test_coach_continuity import change, clock
from test_discovery import add, other_client
from test_rhythm import due, monday, schedule, tick
from test_adaptive import turn


def test_week_and_device_use_private_schedule(core, monkeypatch):
    c, _ = core
    path = add(c, "uke")
    clock(monkeypatch, monday - 60)
    schedule(c, path)
    data = c.get("/api/device-reminders").json()
    assert data["items"][0]["due"] == int(monday * 1000)
    assert data["items"][0]["coach"] == path.split("/")[-1]
    assert set(data["items"][0]) == {"coach", "due", "version"}
    other = other_client().get("/api/device-reminders").json()
    assert other["items"] == [] and other["account"] != data["account"]
    week = c.get("/api/week?minutes=10").json()
    assert week["today"] == c.get("/api/today?minutes=10").json()
    assert week["ends_on"] == "2026-12-27" and not week["known"]
    schedule(c, path, 1, None)
    assert c.get("/api/device-reminders").json()["items"] == []


def test_read_timeout_receipt_does_not_request_model_twice(core, monkeypatch):
    c, path = core
    calls = []

    def fail(*_):
        calls.append(1)
        raise httpx.ReadTimeout("synthetic timeout after sending")

    monkeypatch.setattr(model, "decide", fail)
    request = dict(revision=0, request_id="timeout", text="继续")
    assert c.post(path + "/turn", json=request).status_code == 502
    assert c.get(path + "/turns/timeout").json()["status"] == "unknown"
    assert c.post(path + "/turn", json=request).status_code == 409
    assert other_client().get(path + "/turns/timeout").status_code == 404
    assert len(calls) == 1 and c.get(path).json()["history"] == []


def test_process_exit_and_completed_receipt(core, monkeypatch):
    c, path = core
    coach = path.split("/")[-1]
    payload = dict(revision=0, request_id="old", text="继续")
    child = """from atlas.api import db
from atlas import receipts
import os,sys,time
with db() as connection:
    assert receipts.claim(connection,sys.argv[1],"old","synthetic",time.time()-3600)
os._exit(0)
"""
    subprocess.run(
        [sys.executable, "-c", child, coach],
        env=dict(os.environ, PYTHONPATH="services/coach"),
        check=True,
        timeout=15,
    )
    assert c.get(path + "/turns/old").json()["status"] == "unknown"
    assert c.post(path + "/turn", json=payload).status_code == 409
    monkeypatch.setattr(
        model, "decide", lambda *_: (Decision(action="ask", reply="你想练什么？"), [])
    )
    success = payload | {"request_id": "new"}
    assert c.post(path + "/turn", json=success).is_success
    assert c.post(path + "/turn", json=success).is_success
    assert c.get(path + "/turns/new").json() == {"status": "completed", "revision": 1}
    with api.db() as con:
        assert con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_expired_single_reminder_can_finish_an_already_scheduled_native_alarm(
    core, monkeypatch
):
    client, _ = core
    path = add(client, "uke")
    reading = clock(monkeypatch, monday - 60)
    suggestion = turn(client, path, 0, "talk", text="明晚八点再提醒我")
    offer = suggestion["history"][-1]["adjustment_offers"][0]
    change(client, path, 1, offer=offer["id"])
    before = client.get("/api/device-reminders").json()
    assert len(before["items"]) == 1 and before["late"] == []
    reading.now = due() + 120
    tick(reading.now)
    after = client.get("/api/device-reminders").json()
    assert after["items"] == [] and after["late"] == before["items"]
    assert other_client().get("/api/device-reminders").json()["late"] == []
    reading.now += 86400
    assert client.get("/api/device-reminders").json()["late"] == []


def test_regular_reminder_remains_authorized_during_and_after_rollover(
    core, monkeypatch
):
    client, _ = core
    path = add(client, "uke")
    reading = clock(monkeypatch, monday - 60)
    schedule(client, path)
    before = client.get("/api/device-reminders").json()
    assert len(before["items"]) == 1 and not before["late"]
    reading.now = due() + 120
    crossing = client.get("/api/device-reminders").json()
    assert crossing["late"] == before["items"] and not crossing["items"]
    tick(reading.now)
    after = client.get("/api/device-reminders").json()
    assert (
        after["late"] == before["items"]
        and after["items"][0]["due"] > before["items"][0]["due"]
    )
    schedule(client, path, 1, None)
    assert client.get("/api/device-reminders").json()["late"] == []
