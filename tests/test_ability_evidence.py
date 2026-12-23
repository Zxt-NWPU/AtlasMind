from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest

from atlas import model, coaching
from atlas.domain import Decision
from test_adaptive import opening, finish, more, stream, turn, data
from test_api import core as core
from test_coach_continuity import clock
from test_discovery import add, other_client
from test_rhythm import due, schedule, tick


def observed(c, path, monkeypatch):
    feedback = finish()
    feedback["adjustment"]["revisit"] = "图书馆里谁遇到了什么困难？"
    stream(monkeypatch, opening, feedback)
    exercise = turn(c, path, 0)["exercise"]
    turn(
        c, path, 1, "submit", text="从另一项开始", exercise_id=exercise["id"], wrap=True
    )


def test_read_fix_and_exclude_without_erasing_original(core, monkeypatch):
    c, _ = core
    path = add(c)
    reading = clock(monkeypatch)
    observed(c, path, monkeypatch)
    brief = c.get(path + "/evidence?limit=1").json()
    assert brief["items"][0]["source"] == "r1" and "response" not in brief["items"][0]
    detail = c.get(path + "/evidence/r1").json()
    assert detail["response"] == "从另一项开始"
    assert other_client().get(path + "/evidence/r1").status_code == 404
    schedule(c, path, 2)
    reading.now = due()
    tick(reading.now)
    assert c.get(path + "/letters").json()[0]["answerable"]
    result = c.post(
        path + "/evidence/r1",
        json=dict(revision=3, action="correct", note="我说的是另一项"),
    )
    assert result.is_success and result.json()["evidence"]["status"] == "correct"
    state = c.get(path).json()
    assert not state["learning"] and not state["reviews"]
    assert c.get(path + "/evidence/r1").json()["response"] == detail["response"]
    assert not c.get(path + "/letters").json()[0]["answerable"]
    bodies = stream(monkeypatch, opening)
    turn(c, path, 4)
    assert not data(bodies[0])["training"]["recent_first"]


def test_redaction_during_inference_declines_old_write(core, monkeypatch):
    c, _ = core
    path = add(c)
    observed(c, path, monkeypatch)
    start, resume = Event(), Event()

    def infer(state, *_):
        assert coaching.attempts(state, state["current"])
        start.set()
        assert resume.wait(15)
        return Decision(action="teach", reply="过期点评"), []

    monkeypatch.setattr(model, "decide", infer)
    with ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(
            c.post,
            path + "/turn",
            json=dict(revision=2, request_id="delayed", text="再说说上次的表现"),
        )
        try:
            assert start.wait(10)
            changed = c.post(
                path + "/evidence/r1", json=dict(revision=2, action="withdraw")
            )
            assert changed.is_success
        finally:
            resume.set()
        assert pending.result(15).status_code == 409
    assert all(r["id"] != "delayed" for r in c.get(path).json()["history"])


@pytest.mark.parametrize("guide", ["pitch", "data", "paper"])
def test_generic_first_drill_does_not_repeat_provider_guess(core, monkeypatch, guide):
    c, _ = core
    path = add(c, guide)
    fake = dict(
        title="开场", question="你上次在哪里停了？", reason="上次练习中你没做完"
    )
    bodies = stream(monkeypatch, fake)
    state = turn(c, path, 0)
    row = state["history"][-1]
    assert "上次" not in row["reply"] and "上次" not in state["exercise"]["prompt"]
    assert not state["learning"] and not data(bodies[0])["has_target_attempt"]


def test_uke_self_report_changes_the_next_test(core, monkeypatch):
    c, _ = core
    path = add(c, "uke")
    ex = turn(c, path, 0)["exercise"]
    first = more | dict(anchor="第四拍后会停", next_question="不换和弦也会停吗？")
    second = more | dict(
        anchor="空弦也会停", next_question="只数拍时第四拍能接回第一拍吗？"
    )
    calls = stream(monkeypatch, first, second)
    next_ex = turn(
        c, path, 1, "submit", exercise_id=ex["id"], text="换和弦时第四拍后会停"
    )["exercise"]
    state = turn(c, path, 2, "submit", exercise_id=next_ex["id"], text="空弦也会停")
    assert state["exercise"]["prompt"] == second["next_question"]
    assert data(calls[1])["evidence_kinds"]["answer"] == "self_report"
    assert not state["learning"]
