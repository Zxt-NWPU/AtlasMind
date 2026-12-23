from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from types import SimpleNamespace
import json
import os
import subprocess
import sys
import time

import httpx

from atlas import api, appointments, continuity, model, session_plan
from atlas.domain import Challenge, Decision, Plan, install
from test_adaptive import data, finish, more, opening, stream, turn
from test_api import core as core
from test_discovery import add, other_client
from test_domain import create, plan
from test_rhythm import due, monday, routine, schedule, tick


def clock(monkeypatch, timestamp=monday):
    reading = SimpleNamespace(now=timestamp)
    monkeypatch.setattr(
        api, "time", SimpleNamespace(time=lambda: reading.now, monotonic=time.monotonic)
    )
    return reading


def change(c, path, revision, **choice):
    response = c.post(path + "/adjustment", json=dict(revision=revision, **choice))
    assert response.is_success, response.text
    return response.json()


def save_state(path, edit):
    with api.db() as con:
        cid = path.split("/")[-1]
        raw = con.execute("SELECT state FROM coaches WHERE id=?", (cid,)).fetchone()[0]
        state = json.loads(raw)
        edit(state)
        con.execute("UPDATE coaches SET state=? WHERE id=?", (api.packed(state), cid))


def test_first_sweep_starts_with_observation(core, monkeypatch):
    c, _ = core
    uke = add(c, "uke")
    pitch = add(c, "pitch")
    next_question = "如果不换和弦，第四拍后也会停吗？"
    follow = {
        **more,
        "anchor": "第四拍后会停一下",
        "next_question": next_question,
        "feedback": "你注意到了第四拍和下一拍之间的停顿。",
    }
    calls = stream(monkeypatch, follow, opening)
    first = turn(c, uke, 0)
    exercise = first["exercise"]
    assert not calls and not first["learning"]
    assert (
        "60" not in exercise["prompt"] and "上次" not in first["history"][-1]["reply"]
    )
    assert "第一拍" in exercise["prompt"]
    answer = "换和弦时第四拍后会停一下"
    continued = turn(c, uke, 1, "submit", exercise_id=exercise["id"], text=answer)
    prompt = data(calls[0])
    assert prompt["answer"] == answer and prompt["dialogue"] == []
    assert "last_attempt" not in prompt and not prompt["has_target_attempt"]
    assert (
        continued["exercise"]["prompt"] == next_question and not continued["learning"]
    )
    turn(c, pitch, 0)
    assert "第四拍" not in json.dumps(data(calls[1]), ensure_ascii=False)
    assert data(calls[1])["training"]["recent_first"] == []


def test_api_basis_tracks_reworded_standard_and_real_source(core, monkeypatch):
    c, _ = core
    path = add(c, "pitch")
    reading = clock(monkeypatch)

    def decide(state, t, *_):
        if t.command == "interview":
            wording = "指出可看见的卡点" if state["revision"] else "描述可观察的困难"
            audience_only = state["revision"] == 4
            return Decision(
                action="assess",
                reply="先回答问题。",
                exercise=Challenge(
                    kind="dialogue",
                    title="答辩",
                    prompt="谁在什么地方遇到了困难？",
                    criteria=["说清具体对象和场景"]
                    if audience_only
                    else [wording, "说清具体对象和场景"],
                    criterion_ids=["target_audience"]
                    if audience_only
                    else ["observable_difficulty", "target_audience"],
                ),
            ), []
        marks = [
            dict(
                criterion=0,
                result="met" if "找不到" in t.text else "missing",
                reason="检查具体动作",
            ),
            dict(
                criterion=1,
                result="missing" if t.text == "大家都需要" else "met",
                reason="检查对象",
            ),
        ]
        if state["exercise"]["criterion_ids"] == ["target_audience"]:
            marks = [dict(criterion=0, result="met", reason="说清目标人群")]
        return Decision(
            action="review",
            reply="按作答核对。",
            outcome="pass"
            if all(mark["result"] == "met" for mark in marks)
            else "retry",
            marks=marks,
        ), []

    monkeypatch.setattr(model, "decide", decide)
    for rev, text in enumerate(("大家都需要", "大家都需要", "借书的新生"), 0):
        ex = turn(c, path, 2 * rev)["exercise"]
        state = turn(
            c, path, 2 * rev + 1, "submit", text=text, exercise_id=ex["id"], wrap=True
        )
    assert not state["done"] and state["current"] == "pitch_1"
    assert state["history"][-1]["review"]
    reading.now += 86400
    basis = c.get("/api/reviews").json()[0]["basis"]
    assert basis == {
        "reason": "repeat_gap",
        "source": "r3",
        "criterion": "描述可观察的困难",
        "count": 2,
    }
    assert c.get("/api/today").json()[0]["basis"] == basis
    record = next(row for row in state["history"] if row["id"] == basis["source"])
    assert (
        record["user"] == "大家都需要" and record["scope"] == state["scopes"]["pitch_1"]
    )
    assert "大家都需要" not in c.get("/api/today").text
    assert not other_client().get("/api/reviews").json()
    ex = turn(c, path, 6)["exercise"]
    done = turn(
        c,
        path,
        7,
        "submit",
        text="新生在入口找不到借阅证",
        exercise_id=ex["id"],
        wrap=True,
    )
    assert not done["learning"]["pitch_1"]["gaps"]
    assert done["done"] == ["pitch_1"]
    assert c.get("/api/reviews").json()[0]["basis"]["reason"] == "due"


def test_preference_confirmation_expiry_undo_and_scope(core, monkeypatch):
    c, _ = core
    path = add(c, "uke")
    reading = clock(monkeypatch)
    schedule(c, path)
    goal = c.get(path).json()["plan"]["goal"]
    offer = turn(c, path, 1, "talk", text="今天只有五分钟")
    assert offer["history"][-1]["adjustment_offer"]["minutes"] == 5
    assert "adjustments" not in offer
    confirmed = change(c, path, 2, offer="r1")
    assert confirmed["adjustments"]["minutes"]["ends_on"] == "2026-12-21"
    plan_items = c.get("/api/today?minutes=30").json()
    assert len(plan_items) == 1 and plan_items[0]["minutes"] <= 5
    assert (
        not confirmed["done"]
        and confirmed["plan"]["goal"] == goal
        and confirmed["routine"] == routine
    )
    assert (
        c.post(path + "/adjustment", json=dict(revision=2, offer="r1")).status_code
        == 409
    )
    assert (
        other_client()
        .post(path + "/adjustment", json=dict(revision=3, undo="r1"))
        .status_code
        == 404
    )
    reading.now += 86400
    assert "adjustments" not in c.get(path).json()
    assert change(c, path, 3, undo="r1")["routine"] == routine
    with monkeypatch.context() as patch:
        patch.setattr(
            model,
            "decide",
            lambda *_: (_ for _ in ()).throw(AssertionError("local adjustment")),
        )
        offer = turn(c, path, 4, "talk", text="这周先练换弦")
        assert offer["history"][-1]["adjustment_offer"]["node"] == "uke_2"
        change(c, path, 5, offer="r4")
        assert c.get("/api/today").json()[0]["node"] == "uke_1"
        ex = turn(c, path, 6)["exercise"]
    assert c.get("/api/today").json()[0]["basis"] == {"reason": "resume"}
    assert c.get(path).json()["exercise"]["id"] == ex["id"]
    save_state(path, lambda s: s.update(pending=plan("另一个目标")))
    assert c.get("/api/today").json() == []
    reading.now += 6 * 86400
    assert "adjustments" not in c.get(path).json()


def test_parallel_focus_launch_preserves_dependencies_and_main_path(core, monkeypatch):
    c, path = core
    clock(monkeypatch)

    def setup(state):
        custom = plan()
        nodes = {node["id"]: node for node in custom["nodes"]}
        nodes["b"].update(title="读图")
        nodes["c"].update(title="对照数据", requires=["b"])
        install(state, Plan.model_validate(custom))

    save_state(path, setup)
    before = c.get(path).json()
    target = next(n for n in before["plan"]["nodes"] if n["title"] == "读图")["id"]
    blocked = next(n for n in before["plan"]["nodes"] if n["title"] == "对照数据")["id"]
    turn(c, path, 0, "talk", text="这周先练对照数据")
    change(c, path, 1, offer="r0")
    today = c.get("/api/today").json()[0]
    assert today["practice_node"] == today["node"] == target
    bad = dict(
        revision=2, request_id="blocked", command="interview", practice_node=blocked
    )
    assert c.post(path + "/turn", json=bad).status_code == 409
    calls = stream(
        monkeypatch,
        opening,
        {
            **finish(True),
            "marks": [dict(criterion=0, result="met", reason="给出了步骤")],
        },
    )
    ex = turn(c, path, 2, practice_node=target)["exercise"]
    assert ex["node"] == target and data(calls[0])["teaching_target"]["id"] == target
    result = turn(
        c, path, 3, "submit", text="先看纵轴与单位", exercise_id=ex["id"], wrap=True
    )
    assert result["current"] == before["current"] and result["done"] == [target]


def test_one_reminder_across_midnight_and_new_process(core, monkeypatch):
    c, _ = core
    path = add(c, "uke")
    reading = clock(monkeypatch, monday - 1)
    schedule(c, path, booking=dict(routine, clock="00:01"))
    original = due()
    reading.now = original - 120
    turn(c, path, 1, "talk", text="明天再提醒我")
    change(c, path, 2, offer="r1")
    assert due() == original
    tick(original - 1)
    assert c.get("/api/letters").json() == []
    env = dict(os.environ, PYTHONPATH="services/coach")
    subprocess.run(
        [
            sys.executable,
            "-c",
            "from atlas.api import db; from atlas.appointments import deliver; "
            "from contextlib import ExitStack; s=ExitStack(); c=s.enter_context(db()); "
            "deliver(c, float(__import__('sys').argv[1])); s.close()",
            str(original),
        ],
        env=env,
        check=True,
        timeout=15,
    )
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(tick, [original] * 2))
    assert len(c.get(path + "/letters").json()) == 1
    assert c.get(path).json()["routine"] == dict(routine, clock="00:01")
    assert due() == appointments.following(dict(routine, clock="00:01"), original)


def test_frozen_letter_reply_and_retry_on_network_failure(core, monkeypatch):
    c, _ = core
    path = add(c, "pitch")
    reading = clock(monkeypatch)
    end = finish()
    end["adjustment"]["revisit"] = "谁会找不到图书馆入口？"
    calls = stream(monkeypatch, opening, end)
    ex = turn(c, path, 0)["exercise"]
    state = turn(
        c, path, 1, "submit", exercise_id=ex["id"], text="大家都需要", wrap=True
    )
    schedule(c, path, 2)
    reading.now = due()
    tick(reading.now)
    letter = c.get(path + "/letters").json()[0]
    assert letter["answerable"] and letter["criteria"] == ex["criteria"]
    assert not other_client().get(path + "/letters").is_success

    def offline(state, req, *_):
        assert req._recent_letter["question"] == letter["question"]
        raise httpx.ConnectError("offline")

    payload = dict(
        revision=3,
        request_id="reply",
        command="talk",
        text="怎么回答？",
        reply_letter_id=letter["id"],
    )
    with monkeypatch.context() as patch:
        patch.setattr(model, "decide", offline)
        assert c.post(path + "/turn", json=payload).status_code == 502
    assert c.get(path).json()["revision"] == 3
    with monkeypatch.context() as patch:
        patch.setattr(
            model,
            "decide",
            lambda *_: (Decision(action="teach", reply="观察入口处的动作。"), []),
        )
        assert c.post(path + "/turn", json=payload).is_success
        assert c.post(path + "/turn", json=payload).is_success
    assert c.get(path).json()["history"][-1]["reply_letter_id"] == letter["id"]
    request = dict(
        revision=4, request_id="open", command="interview", letter_id=letter["id"]
    )
    with ThreadPoolExecutor(2) as pool:
        results = list(
            pool.map(lambda _: c.post(path + "/turn", json=request), range(2))
        )
    assert any(r.is_success for r in results) and all(
        r.status_code in (200, 409) for r in results
    )
    assert len(calls) == 2
    active = c.get(path).json()["exercise"]
    assert (
        active["review"]
        and active["prompt"] == letter["question"]
        and active["criteria"] == ex["criteria"]
    )
    assert not c.get(path + "/letters").json()[0]["answerable"]
    grading = stream(monkeypatch, finish(True))
    submission = dict(
        revision=5,
        request_id="answer",
        command="submit",
        exercise_id=active["id"],
        text="新生找不到入口",
        wrap=True,
    )
    with ThreadPoolExecutor(2) as pool:
        answers = list(
            pool.map(lambda _: c.post(path + "/turn", json=submission), range(2))
        )
    result = next(r.json() for r in answers if r.is_success)
    assert len(grading) == 1 and all(r.status_code in (200, 409) for r in answers)
    assert c.post(path + "/turn", json=submission).is_success and len(grading) == 1
    assert result["done"] == state["done"] and result["current"] == state["current"]
    assert (
        c.post(
            path + "/turn", json=dict(request, revision=6, request_id="again")
        ).status_code
        == 409
    )


def test_reminder_snooze_skips_regular_day_and_can_be_undone(core, monkeypatch):
    c, _ = core
    path = add(c, "uke")
    reading = clock(monkeypatch, monday - 60)
    schedule(c, path)
    turn(c, path, 1, "talk", text="明天再提醒我")
    change(c, path, 2, offer="r1")
    assert due() == monday + 86400
    tick(monday)
    assert c.get(path + "/letters").json() == []
    assert change(c, path, 3, undo="r1")["routine"] == routine and due() == monday
    turn(c, path, 4, "talk", text="明天再提醒我")
    change(c, path, 5, offer="r4")
    reading.now = monday + 86400
    tick(reading.now)
    assert len(c.get(path + "/letters").json()) == 1
    assert due() == monday + 2 * 86400


def test_edited_and_restored_letter_remains_read_only(core, monkeypatch):
    c, _ = core
    path = add(c, "pitch")
    reading = clock(monkeypatch)
    end = finish()
    end["adjustment"]["revisit"] = "谁会找不到图书馆入口？"
    stream(monkeypatch, opening, end)
    ex = turn(c, path, 0)["exercise"]
    turn(c, path, 1, "submit", exercise_id=ex["id"], text="大家都需要", wrap=True)
    schedule(c, path, 2)
    reading.now = due()
    tick(reading.now)
    letter = c.get(path + "/letters").json()[0]
    assert letter["answerable"]

    def revise(state, *_):
        altered = deepcopy(state["plan"])
        altered["nodes"][0]["title"] = "写清使用者的困难"
        return Decision(action="revise", reply="已更新练习。", plan=altered), []

    monkeypatch.setattr(model, "decide", revise)
    turn(c, path, 3, "talk", text="改一下第一步")
    turn(c, path, 4, "undo")
    assert not c.get(path + "/letters").json()[0]["answerable"]
    assert c.post(path + "/manage", json=dict(revision=5, action="trash")).is_success
    assert not c.get(path + "/letters").is_success
    assert c.post(path + "/manage", json=dict(revision=6, action="restore")).is_success
    assert c.get(path + "/letters").json()[0]["id"] == letter["id"]
    assert not c.get(path).json().get("routine")


def test_closing_agreement_expires_an_open_letter_question(core, monkeypatch):
    c, _ = core
    path = add(c, "pitch")
    reading = clock(monkeypatch)
    end = finish()
    end["adjustment"]["revisit"] = "谁会找不到图书馆入口？"
    stream(monkeypatch, opening, end)
    ex = turn(c, path, 0)["exercise"]
    turn(c, path, 1, "submit", exercise_id=ex["id"], text="大家都需要", wrap=True)
    schedule(c, path, 2)
    reading.now = due()
    tick(reading.now)
    letter = c.get(path + "/letters").json()[0]
    active = turn(c, path, 3, letter_id=letter["id"])["exercise"]
    assert not schedule(c, path, 4, None)["exercise"]
    assert (
        c.post(
            path + "/turn",
            json=dict(
                command="submit",
                revision=5,
                request_id="closed",
                exercise_id=active["id"],
                text="读者找不到入口",
            ),
        ).status_code
        == 422
    )
    assert not c.get(path + "/letters").json()[0]["answerable"]


def test_missing_source_and_no_id_remain_compatible():
    s = create()
    s["history"].append(
        dict(node="a", scope=s["scopes"]["a"], outcome="retry", at=monday)
    )
    assert continuity.reviews(s, monday)[0]["basis"] == {"reason": "due"}
    assert session_plan.options(s, monday)[0]["basis"] == {"reason": "due"}


def test_no_evidence_and_helped_runs_do_not_advance(core, monkeypatch):
    c, _ = core
    path = add(c, "pitch")
    stream(
        monkeypatch,
        opening,
        finish(True),
        opening,
        {"clue": "想一个在入口等待的人。"},
        finish(True),
    )
    ex = turn(c, path, 0)["exercise"]
    unknown = turn(
        c, path, 1, "submit", exercise_id=ex["id"], text="我不知道。", wrap=True
    )
    assert unknown["history"][-1]["outcome"] == "retry" and unknown["done"] == []
    assert all(m["result"] == "missing" for m in unknown["history"][-1]["marks"])
    ex = turn(c, path, 2)["exercise"]
    turn(c, path, 3, "hint", exercise_id=ex["id"])
    state = turn(
        c,
        path,
        4,
        "submit",
        exercise_id=ex["id"],
        text="新生在门口找不到入口",
        wrap=True,
    )
    assert state["history"][-1]["outcome"] == "assisted" and state["done"] == []
    assert state["learning"]["pitch_1"]["gaps"]
