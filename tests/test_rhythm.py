from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
import json
import pytest
from atlas import appointments, continuity, session_plan, model
from atlas.review import BEIJING
from atlas.api import db
from atlas.domain import Decision, Plan, install
from test_api import core as core
from test_domain import create, plan
from test_discovery import add, other_client
from test_adaptive import turn, stream, opening, finish, data

routine = dict(clock="20:00", days=[1, 3, 5], minutes=10)
monday = datetime(2026, 12, 21, 20, 0, tzinfo=BEIJING).timestamp()


def tick(now):
    with db() as con:
        appointments.deliver(con, now)


def schedule(c, p, rev=0, booking=routine):
    r = c.post(p + "/routine", json=dict(revision=rev, routine=booking))
    assert r.status_code == 200, r.text
    return r.json()


def due():
    with db() as con:
        return con.execute("select due from appointments").fetchone()[0]


def test_calendar_boundaries():
    assert appointments.following(routine, monday - 1) == monday
    assert appointments.following(routine, monday) == monday + 2 * 86400
    assert appointments.following(routine, monday + 4 * 86400) == monday + 7 * 86400
    assert (
        appointments.following(dict(clock="00:00", days=[2]), monday)
        == monday + 4 * 3600
    )


@pytest.mark.parametrize(
    "change",
    [
        dict(clock="24:00"),
        dict(days=[1, 1]),
        dict(days=[]),
        dict(days=[0]),
        dict(days=[True]),
        dict(days=[8]),
        dict(minutes=99),
    ],
)
def test_reject_bad_agreements(core, change):
    c, _ = core
    p = add(c)
    assert (
        c.post(
            p + "/routine", json=dict(revision=0, routine=dict(routine, **change))
        ).status_code
        == 422
    )
    assert c.get(p).json()["revision"] == 0


def test_confirmed_only_and_repeated_delivery(core, monkeypatch):
    c, _ = core
    p = add(c)
    monkeypatch.setattr(
        model,
        "decide",
        lambda *_: (
            Decision(action="teach", reply="确认一下练习时间", routine=routine),
            [],
        ),
    )
    s = turn(c, p, 0, "talk", text="每周一三五晚上八点来找我")
    assert s["history"][-1]["routine"] == routine and not s.get("routine")
    assert c.get("/api/letters").json() == []
    assert (
        c.post(p + "/routine", json=dict(revision=0, routine=routine)).status_code
        == 409
    )
    s = schedule(c, p, 1)
    now = due()
    tick(now - 1)
    assert c.get("/api/letters").json() == []
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(tick, [now] * 3))
    inbox = c.get("/api/letters").json()
    assert len(inbox) == 1 and inbox[0]["coach"] == p.split("/")[-1]
    letter = inbox[0]["letter"]
    assert letter["at"] == now and letter["unread"]
    state = c.get(p).json()
    assert state["letter"] == letter and state["revision"] == s["revision"]
    assert c.get("/api/coaches").json()["coaches"][0]["last"] == letter["text"]
    other = other_client()
    assert other.get("/api/letters").json() == []
    path = p + "/letters/" + letter["id"] + "/read"
    assert other.post(path).status_code == 404
    assert c.post(path).is_success and c.get("/api/letters").json() == []
    assert len(c.get(p).json()["mail"]) == 1
    tick(due())
    assert len(c.get(p).json()["mail"]) == 2
    schedule(c, p, 2, None)
    assert not c.get("/api/letters").json()
    assert not c.get(p).json().get("routine")
    with db() as con:
        assert con.execute("SELECT COUNT(*) FROM appointments").fetchone()[0] == 0


def test_skip_missed_dates_and_no_silent_reactivation(core):
    c, p0 = core
    assert (
        c.post(p0 + "/routine", json=dict(revision=0, routine=routine)).status_code
        == 422
    )
    p = add(c)
    schedule(c, p)
    now = due()
    tick(now + 86400 * 8)
    assert not c.get("/api/letters").json()
    tick(now + 86400 * 14 + 5)
    assert len(c.get(p).json()["mail"]) == 1
    assert c.post(p + "/manage", json=dict(revision=1, action="trash")).is_success
    assert c.get("/api/letters").json() == []
    assert c.post(p + "/manage", json=dict(revision=2, action="restore")).is_success
    assert not c.get(p).json().get("routine")
    tick(now + 86400 * 21)
    assert not c.get("/api/letters").json()


def test_recurring_gaps_survive_history_and_unrelated_success():
    s = create()

    def attempt(result, title="节奏稳定"):
        s["history"].append(
            dict(
                id=str(len(s["history"])),
                node="a",
                scope=s["scopes"]["a"],
                outcome=result,
                user="一二三",
                reply="慢一点",
                at=monday,
                marks=[
                    dict(
                        title=title,
                        result="missing" if result == "retry" else "met",
                        reason="抢拍",
                    )
                ],
            )
        )

    attempt("retry")
    attempt("retry")
    s["history"].extend(dict(user="随便聊聊", reply="好") for i in range(120))
    attempt("pass", "拍号正确")
    s.update(done=["a"], current="b", routine=routine)
    rec = continuity.recall(s, "c")["practice"][0]
    assert rec["gaps"][0]["last_response"] == "一二三"
    assert rec["tries"] == 3 and rec["gaps"][0]["count"] == 2
    letter = appointments.compose(s, monday + 86400)
    assert "节奏稳定" in letter["text"] and letter["review"] and letter["node"] == "a"
    assert session_plan.options(s, monday + 86400)[0]["targeted"]
    assert session_plan.options(s, monday + 86400)[0]["focus"] == "节奏稳定"
    attempt("pass")
    assert not appointments.current(s, letter)
    rec = continuity.recall(s, "c")["practice"][0]
    assert not rec["gaps"] and rec["resolved"] == ["节奏稳定"]
    changed = plan()
    changed["nodes"][1]["title"] = "新的节拍"
    install(s, Plan.model_validate(changed))
    assert not continuity.observations(s)


def test_memory_through_real_inference_path(core, monkeypatch):
    c, _ = core
    p = add(c)
    other = other_client()
    note = "不使用行话，先让家人听一遍"
    req = dict(revision=0, remember=note)
    assert other.post(p + "/remember", json=req).status_code == 404
    assert c.post(p + "/remember", json=req).is_success
    assert c.post(p + "/remember", json=req).status_code == 409
    assert note not in json.dumps(c.get(add(c, "uke")).json(), ensure_ascii=False)
    calls = stream(monkeypatch, opening, finish(), opening)
    ex = turn(c, p, 1)["exercise"]
    assert data(calls[0])["training"]["memory"]["remember"] == note
    after = turn(c, p, 2, "submit", text="给大家的", exercise_id=ex["id"], wrap=True)
    key = after["current"]
    assert after["learning"][key]["gaps"][0]["source"] == "r2"
    slots = c.get("/api/reviews").json()
    assert slots[0]["focus"] and slots[0]["days"] == 0
    assert other.get("/api/reviews").json() == []
    assert c.post(p + "/remember", json=dict(revision=3, remember="")).is_success
    turn(c, p, 4)
    memory = data(calls[-1])["training"]["memory"]
    assert (
        memory["remember"] == ""
        and memory["practice"][0]["gaps"][0]["title"] == slots[0]["focus"]
    )


def test_model_question_is_delivered_to_correct_review(core, monkeypatch):
    c, _ = core
    p = add(c)
    question = "换成社区图书馆，你能指出谁在哪里卡住了吗？"
    end = finish(True)
    end["adjustment"]["revisit"] = question
    calls = stream(monkeypatch, opening, end, finish(True))
    ex = turn(c, p, 0)["exercise"]
    state = turn(
        c,
        p,
        1,
        "submit",
        exercise_id=ex["id"],
        text="新手关掉视频就不会换弦。",
        wrap=True,
    )
    assert state["history"][-1]["adjustment"]["revisit"] == question
    schedule(c, p, 2)
    tick(due() + 86400 * 7)
    letter = c.get(p).json()["letter"]
    assert letter["question"] == question and letter["review"]
    assert (
        c.post(
            p + "/turn",
            json=dict(
                command="interview", request_id="wrong", letter_id="fake", revision=3
            ),
        ).status_code
        == 409
    )
    live = turn(c, p, 3, letter_id=letter["id"])["exercise"]
    assert live["prompt"] == question and live["review"] and live["node"] == ex["node"]
    assert len(calls) == 2
    result = turn(
        c,
        p,
        4,
        "submit",
        exercise_id=live["id"],
        text="老年人找不到借阅证入口",
        wrap=True,
    )
    assert result["done"] == state["done"] and result["current"] == state["current"]
    assert "letter" not in c.get(p).json()
    assert (
        c.post(
            p + "/turn",
            json=dict(
                command="interview",
                request_id="stale",
                letter_id=letter["id"],
                revision=5,
            ),
        ).status_code
        == 409
    )


def test_conversation_can_reply_to_letter(core, monkeypatch):
    c, _ = core
    p = add(c, "uke")
    schedule(c, p)
    tick(due())
    question = c.get(p).json()["letter"]

    def answer(state, t, *_):
        assert t._recent_letter["text"] == question["text"]
        return Decision(action="teach", reply="先轻轻压住弦"), []

    monkeypatch.setattr(model, "decide", answer)
    response = turn(c, p, 1, "talk", text="你说的第一步怎么做")
    assert response["letter"] == question
    assert not response["done"]


def test_schedule_update_does_not_repeat_today(core):
    c, _ = core
    p = add(c)
    schedule(c, p)
    now = due()
    tick(now)
    schedule(c, p, 1, dict(routine, clock="20:15"))
    tick(now + 900)
    with db() as con:
        assert con.execute("SELECT count(*) FROM letters").fetchone()[0] == 1


def test_wait_for_confirmation_and_completed_route():
    state = create()
    state["routine"] = routine
    state["pending"] = plan("新目标")
    assert appointments.compose(state, monday) is None
    state.update(pending=None, current=None, done=state["route"])
    assert appointments.compose(state, monday) is None


def test_stop_nagging_until_read(core):
    c, _ = core
    p = add(c)
    schedule(c, p)
    assert len(c.get("/api/device-reminders").json()["items"]) == 1
    for _ in range(5):
        tick(due())
    s = c.get(p).json()
    assert len(s["mail"]) == 3 and s["letter"]["quiet"]
    assert c.get("/api/device-reminders").json()["items"] == []
    assert c.post(p + "/letters/" + s["letter"]["id"] + "/read").is_success
    assert len(c.get("/api/device-reminders").json()["items"]) == 1
    tick(due())
    assert len(c.get(p).json()["mail"]) == 4


def test_do_not_send_after_practice_today():
    s = create()
    s["routine"] = routine
    s["history"].append(
        dict(
            node="a",
            scope=s["scopes"]["a"],
            id="passed",
            at=monday - 60,
            outcome="pass",
        )
    )
    s.update(done=["a"], current="b")
    assert appointments.compose(s, monday) is None
    assert appointments.compose(s, monday + 86400)["node"] == "a"
