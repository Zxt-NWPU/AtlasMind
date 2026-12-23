import pytest

from atlas import model
from atlas.domain import Decision
from test_adaptive import turn
from test_api import core as core
from test_coach_continuity import change, clock, save_state
from test_discovery import add, other_client
from test_rhythm import due, monday, routine, schedule, tick


def launch(c, path, item, rid="first", **extra):
    return c.post(
        path + "/launch",
        json=dict(
            revision=item["revision"], request_id=rid, launch=item["launch"], **extra
        ),
    )


def test_one_minute_from_thirty_and_record_survives(core, monkeypatch):
    c, _ = core
    path = add(c, "uke")
    reading = clock(monkeypatch)
    monkeypatch.setattr(
        model, "decide", lambda *_: pytest.fail("warm-up must be local")
    )
    offered = turn(c, path, 0, "talk", text="我只有一分钟")
    offer = offered["history"][-1]["adjustment_offers"][0]
    assert offer["status"] == "confirmable" and offer["applies_to"] == "account_today"
    change(c, path, 1, offer="r0")
    item = c.get("/api/today?minutes=30").json()[0]
    assert item["minutes"] == 1 and item["warmup"] and item["launch"]["budget"] == 30
    ready = launch(c, path, item).json()
    assert ready["minutes"] == 1 and "空弦" in ready["prompt"]
    assert (
        other_client()
        .post(
            path + "/launch",
            json=dict(revision=2, request_id="first", launch=item["launch"]),
        )
        .status_code
        == 404
    )
    fake = item | {"launch": item["launch"] | {"minutes": 30}}
    assert launch(c, path, fake).status_code == 409
    saved = launch(c, path, item, response="第二组第一拍停了")
    assert saved.is_success and saved.json()["record"] == "first"
    assert launch(c, path, item, response="第二组第一拍停了").is_success
    state = c.get(path).json()
    assert state["done"] == [] and state["history"][-1]["command"] == "warmup"
    assert state["history"][-1]["minutes"] == 1 and state["exercise"] is None
    stale = c.get("/api/today?minutes=30").json()[0]
    reading.now += 86400
    assert launch(c, path, stale, rid="late").status_code == 409
    assert c.get("/api/today?minutes=30").json()[0]["minutes"] > 1


def test_active_question_before_due_focus_and_one_minute(core, monkeypatch):
    c, _ = core
    path = add(c, "uke")
    clock(monkeypatch)
    ex = turn(c, path, 0)["exercise"]
    turn(c, path, 1, "talk", text="今天只有一分钟，这周先练换弦")
    offers = c.get(path).json()["history"][-1]["adjustment_offers"]
    assert [o["kind"] for o in offers] == ["minutes", "focus"]
    change(c, path, 2, offer=offers[0]["id"])
    change(c, path, 3, offer=offers[1]["id"])
    item = c.get("/api/today?minutes=30").json()[0]
    assert item["node"] == ex["node"] and item["launch"]["kind"] == "warmup"
    assert "保留原题" in launch(c, path, item).json()["prompt"]
    launch(c, path, item, response="先看手的位置")
    assert c.get(path).json()["exercise"]["id"] == ex["id"]
    revised = change(c, path, 5, undo=offers[0]["id"])
    assert revised["history"][1]["adjustment_offers"][0]["status"] == "revoked"


@pytest.mark.parametrize(
    "text",
    [
        "不是只有五分钟",
        "他说今天只有五分钟",
        "如果明天没空怎么办",
        "别改原来的时间",
    ],
)
def test_reported_hypothetical_and_negative_text(core, monkeypatch, text):
    c, _ = core
    path = add(c, "uke")
    clock(monkeypatch)
    monkeypatch.setattr(
        model,
        "decide",
        lambda *_: (
            Decision(
                action="teach",
                reply="我知道了",
                temporary=[
                    dict(kind="minutes", quote=text, minutes=5),
                ],
            ),
            [],
        ),
    )
    assert "adjustment_offer" not in turn(c, path, 0, "talk", text=text)["history"][-1]


@pytest.mark.parametrize(
    "text, minutes",
    [
        ("今天只有十五分钟", 15),
        ("一刻钟", 15),
        ("只剩 3 分钟", 3),
    ],
)
def test_duration_phrasings(core, monkeypatch, text, minutes):
    c, _ = core
    path = add(c, "uke")
    clock(monkeypatch)
    if text == "一刻钟":
        text = "今天只有" + text
    assert (
        turn(c, path, 0, "talk", text=text)["history"][-1]["adjustment_offer"][
            "minutes"
        ]
        == minutes
    )


def test_model_candidate_reuses_turn_and_must_quote_original(core, monkeypatch):
    c, _ = core
    path = add(c, "uke")
    clock(monkeypatch)
    text = "我今天手头只挤得出三分钟"
    calls = []

    def decide(*_):
        calls.append(True)
        return Decision(
            action="teach",
            reply="可以",
            temporary=[dict(kind="minutes", quote=text, minutes=3)],
        ), []

    monkeypatch.setattr(model, "decide", decide)
    result = turn(c, path, 0, "talk", text=text)
    assert len(calls) == 1 and result["history"][-1]["adjustment_offer"]["minutes"] == 3
    result = turn(c, path, 1, "talk", text="聊聊练习")
    assert "adjustment_offer" not in result["history"][-1]


def test_one_off_reminder_without_routine_and_cross_day(core, monkeypatch):
    c, _ = core
    path = add(c, "uke")
    reading = clock(monkeypatch, monday - 60)
    state = turn(c, path, 0, "talk", text="今天没空，明晚八点再提醒我")
    pause, reminder = state["history"][-1]["adjustment_offers"]
    assert pause["minutes"] == 0 and reminder["clock"] == "20:00"
    change(c, path, 1, offer=pause["id"])
    change(c, path, 2, offer=reminder["id"])
    assert c.get("/api/today?minutes=30").json() == []
    reading.now = monday + 86400
    assert due() == reading.now
    tick(reading.now)
    tick(reading.now)
    letter = c.get(path + "/letters").json()[0]
    assert (
        letter["replyable"] and letter["node"] == "uke_1" and not letter["answerable"]
    )
    assert c.get("/api/letters").json()[0]["letter"]["id"] == letter["id"]
    assert not c.get(path).json().get("routine")


def test_scope_invalidation_does_not_revive_after_restore(core, monkeypatch):
    c, _ = core
    path = add(c, "uke")
    clock(monkeypatch)
    turn(c, path, 0, "talk", text="这周先练换弦")
    assert c.post(path + "/manage", json=dict(action="trash", revision=1)).is_success
    assert c.post(path + "/manage", json=dict(action="restore", revision=2)).is_success
    assert (
        c.get(path).json()["history"][0]["adjustment_offers"][0]["status"] == "expired"
    )
    assert (
        c.post(path + "/adjustment", json=dict(revision=3, offer="r0")).status_code
        == 409
    )


def test_plan_and_letter_share_confirmed_account_time(core, monkeypatch):
    c, _ = core
    path = add(c, "uke")
    other = add(c, "pitch")
    reading = clock(monkeypatch, monday - 60)
    schedule(c, path, booking=routine)
    turn(c, other, 0, "talk", text="今天只有一分钟")
    change(c, other, 1, offer="r0")
    reading.now = monday
    tick(monday)
    letter = c.get(path).json()["letter"]
    assert letter["launch"]["kind"] == "warmup" and letter["minutes"] == 1
    save_state(path, lambda s: s.update(pending=s["plan"]))
    assert not c.get(path).json().get("letter")
