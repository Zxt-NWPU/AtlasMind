import json
import pytest
from atlas import model, portraits, adaptive
from test_api import core as core
from test_discovery import add, other_client
from test_agent import scripted
from test_library import decisions

opening = dict(title="答辩", question="你服务谁？", reason="先说出具体的听众")
adjustment = dict(strategy="clarify", why="范围太广", next_step="说到一个人的动作")
more = dict(
    action="continue",
    feedback="试着缩小范围",
    adjustment=adjustment,
    anchor="大家",
    next_question="你认识的哪一位？",
)
bridge = dict(
    title="分清事实与感受",
    lesson=dict(
        objective="用事实描述遇到的困难",
        steps=["去掉不便等形容词，描述他的动作"],
        criteria=["一句话包含一个看得到的动作"],
        minutes=3,
    ),
)


def finish(ok=False, step=None):
    return dict(
        action="finish",
        feedback="这次明确了人群",
        adjustment=dict(adjustment, strategy="scaffold", supplement=step),
        marks=[
            dict(
                criterion=i,
                result="met" if ok or not i else "missing",
                reason="提到过新手" if not i else "暂时没有动作",
            )
            for i in [0, 1]
        ],
    )


def stream(monkeypatch, *values):
    return scripted(
        monkeypatch, [dict(content=json.dumps(v, ensure_ascii=False)) for v in values]
    )


def turn(c, p, num, command="interview", **kwargs):
    r = c.post(
        p + "/turn",
        json=dict(revision=num, request_id="r" + str(num), command=command, **kwargs),
    )
    assert r.status_code == 200, r.text[:250]
    return r.json()


def data(body):
    return json.loads(body["messages"][1]["content"])


def test_dynamic_supplement_and_undo(core, monkeypatch):
    c, _ = core
    p = add(c)
    before = c.get(p).json()
    bodies = stream(monkeypatch, opening, more, finish(step=bridge))
    first = turn(c, p, 0)["exercise"]
    args = dict(exercise_id=first["id"], text="大家都要")
    second = turn(c, p, 1, "submit", **args)
    assert turn(c, p, 1, "submit", **args) == second
    assert not second["done"] and "outcome" not in second["history"][-1]
    assert second["exercise"]["id"] != first["id"]
    assert data(bodies[1])["answer"] == "大家都要"
    assert (
        c.post(
            p + "/turn",
            json=dict(revision=2, request_id="old", command="submit", **args),
        ).status_code
        == 422
    )
    assert len(bodies) == 2
    result = turn(
        c,
        p,
        2,
        "submit",
        text="刚弹琴的新手",
        exercise_id=second["exercise"]["id"],
        wrap=True,
    )
    convo = data(bodies[2])
    assert (
        convo["dialogue"][0]["answer"] == "大家都要"
        and convo["question"] == more["next_question"]
    )
    assert convo["answer"] == "刚弹琴的新手"
    row = result["history"][-1]
    key = row["bridge"]["id"]
    assert result["current"] == key and key.startswith("fix_")
    assert row["outcome"] == "retry" and not result["exercise"]
    assert result["route"] == [key, *before["route"]]
    assert result["plan"]["nodes"][1]["requires"] == [key]
    assert result["plan"]["nodes"][2:] == before["plan"]["nodes"][1:]
    assert not adaptive.can_add(result, key)
    restored = turn(c, p, 3, "undo")
    for field in ["plan", "route", "current", "scopes", "done"]:
        assert restored[field] == before[field]


@pytest.mark.parametrize("helped", [True, False])
def test_help_and_transfer(core, monkeypatch, helped):
    c, _ = core
    p = add(c)
    stream(monkeypatch, opening, more, finish(True, bridge))
    ex = turn(c, p, 0)["exercise"]
    ex = turn(c, p, 1, "submit", exercise_id=ex["id"], text="大家", helped=helped)[
        "exercise"
    ]
    state = turn(c, p, 2, "submit", exercise_id=ex["id"], text="新手在找指法")
    assert state["history"][-1]["outcome"] == ("assisted" if helped else "pass")
    assert bool(state["done"]) != helped
    assert len(state["route"]) == 3
    if not helped:
        bodies = stream(monkeypatch, opening, finish(step=bridge))
        review = turn(c, p, 3, anchor_id="r2")["exercise"]
        assert review["review"] and review["node"] == ex["node"]
        assert data(bodies[0])["last_attempt"]["response"] == "新手在找指法"
        reviewed = turn(c, p, 4, "submit", exercise_id=review["id"], text="不是很确定")
        assert (
            reviewed["done"] == state["done"]
            and reviewed["current"] == state["current"]
        )
        assert reviewed["plan"] == state["plan"]


@pytest.mark.parametrize(
    "bad",
    [
        dict(anchor="猜的"),
        dict(next_question="你 服务 谁?"),
        dict(marks=finish()["marks"]),
        dict(next_question="说出是谁"),
        dict(action="finish", marks=[]),
    ],
)
def test_invalid_follow_does_not_change_state(core, monkeypatch, bad):
    c, _ = core
    p = add(c)
    wrong = dict(more, **bad)
    calls = stream(monkeypatch, opening, wrong, wrong)
    state = turn(c, p, 0)
    r = c.post(
        p + "/turn",
        json=dict(
            revision=1,
            request_id="bad",
            command="submit",
            exercise_id=state["exercise"]["id"],
            text="大家",
        ),
    )
    assert r.status_code == 502
    assert len(calls) == 3
    assert c.get(p).json() == state


def test_round_limit_repairs_to_review(core, monkeypatch):
    c, _ = core
    p = add(c)
    bodies = stream(
        monkeypatch,
        opening,
        *[dict(more, next_question=f"新问题第{i}个？") for i in range(5)],
        finish(),
    )
    s = turn(c, p, 0)
    for i in range(5):
        s = turn(
            c,
            p,
            i + 1,
            "submit",
            exercise_id=s["exercise"]["id"],
            text="大家说" + str(i),
        )
    assert s["exercise"] is None and not s["done"]
    assert len(bodies) == 7 and len(s["history"][-1]["exercise"]["path"]) == 4
    assert "必须 finish" in bodies[-2]["messages"][0]["content"]


@pytest.mark.parametrize("quit_early", [True, False])
def test_diagnose_keeps_original_private(core, monkeypatch, quit_early):
    c, _ = core
    p = add(c)
    with monkeypatch.context() as m:
        m.setattr(model, "decide", decisions)
        question = turn(c, p, 0, "talk", text="给我出题")["exercise"]
    failed = turn(c, p, 1, "submit", exercise_id=question["id"], picks=[1])
    bodies = stream(monkeypatch, opening, finish(True))
    payload = dict(command="interview", request_id="diag", revision=2, anchor_id="r1")
    assert other_client().post(p + "/turn", json=payload).status_code == 404
    assert c.post(p + "/turn", json=dict(payload, anchor_id="r0")).status_code == 422
    diag = turn(c, p, 2, anchor_id="r1")
    for obj in [bodies, diag]:
        assert "suspended" not in json.dumps(obj) and "answer_key" not in json.dumps(
            obj
        )
    assert data(bodies[0])["last_attempt"]["response"]
    command = "end_dialogue" if quit_early else "submit"
    result = turn(
        c,
        p,
        3,
        command,
        exercise_id=diag["exercise"]["id"],
        text="" if quit_early else "新手找指法",
    )
    assert result["exercise"] == failed["exercise"] and not result["done"]
    assert turn(c, p, 4, "submit", exercise_id=result["exercise"]["id"], picks=[0])[
        "done"
    ]


def test_art_direction_from_scene(core, monkeypatch):
    c, _ = core
    s = c.get(add(c, "uke")).json()
    s.update(
        personal="分段跟拍 1234567",
        history=[dict(user="私密")],
        notes=dict(x="私密"),
        name="私密",
    )
    concept = dict(
        caption="节拍精灵带你一拍一拍练",
        character="bouncy forest sprite",
        expression="calm and focused",
        medium="block print",
        motif="metronome leaf",
        colors="pine green",
    )
    calls = stream(monkeypatch, dict(concept, motif="https://bad"), concept)
    design = portraits.design(portraits.scene(s, "树叶 hi@example.org"), 3)
    brief = data(calls[0])["brief"]
    assert (
        brief["teaching"] == s["teaching"] and brief["personality"] == s["personality"]
    )
    assert brief["task"] == s["plan"]["nodes"][0]["title"]
    assert all(v not in str(brief) for v in ["私密", "1234567", "example.org"])
    assert len(calls) == 2 and all(
        k in design.prompt(3) for k in ["sprite", "block print", "metronome leaf"]
    )
    assert "sprite" in design.prompt(0) and "block print" not in design.prompt(0)


@pytest.mark.parametrize("original,undo", [(True, True), (True, False), (False, False)])
def test_return_from_prep(core, monkeypatch, original, undo):
    c, _ = core
    p = add(c)
    stream(monkeypatch, opening, more, finish(step=bridge))
    start = 0
    anchor = None
    if original:
        with monkeypatch.context() as m:
            m.setattr(model, "decide", decisions)
            q = turn(c, p, 0, "talk", text="挑战")["exercise"]
        turn(c, p, 1, "submit", exercise_id=q["id"], picks=[1])
        start = 2
        anchor = "r1"
    drill = turn(c, p, start, anchor_id=anchor)["exercise"]
    follow = turn(c, p, start + 1, "submit", exercise_id=drill["id"], text="大家")
    step = turn(
        c, p, start + 2, "submit", exercise_id=follow["exercise"]["id"], text="新手"
    )
    assert "_resumes" not in json.dumps(step) and "answer_key" not in json.dumps(step)
    if undo:
        result = turn(c, p, start + 3, "undo")
    else:
        with monkeypatch.context() as m:
            m.setattr(model, "decide", decisions)
            prep = turn(c, p, start + 3, "talk", text="补练")["exercise"]
        result = turn(c, p, start + 4, "submit", exercise_id=prep["id"], picks=[0])
        assert result["done"] == [step["current"]]
    assert result["current"] == result["history"][-1]["resumed"] == drill["node"]
    assert result["exercise"]["prompt"] == (q if original else drill)["prompt"]
    assert not result["exercise"].get("path")
    assert result["exercise"]["id"] != drill["id"]
    assert "answer_key" not in json.dumps(result)
    if original:
        assert (
            drill["node"]
            in turn(
                c,
                p,
                result["revision"],
                "submit",
                exercise_id=result["exercise"]["id"],
                picks=[0],
            )["done"]
        )


def test_background_preview_refresh_and_change(core, monkeypatch):
    c, _ = core
    p = add(c)
    other = other_client()
    preview = p + "/portrait-preview"

    def paint(owner, brief, style):
        assert c.get(preview).json() == dict(status="painting")
        assert c.post(preview, json=dict(revision=0)).json()["status"] == "painting"
        assert brief["idea"] == "贝壳" and style == 3
        return "image", "贝壳船长"

    monkeypatch.setattr(portraits, "draw", paint)
    assert c.get(preview).json() == dict(status="idle")
    assert c.post(preview, json=dict(revision=0, idea="贝壳")).status_code == 202
    assert other.get(preview).status_code == 404
    result = c.get(preview).json()
    assert result["caption"] == "贝壳船长"
    with monkeypatch.context() as m:
        m.setattr(model, "decide", decisions)
        turn(c, p, 0, "talk", text="开始学习")
    assert c.get(preview).json() == result
    assert (
        c.post(
            p + "/portrait", json=dict(revision=1, avatar=1, ticket=result["ticket"])
        ).json()["picture"]
        == "image"
    )
    assert c.get(preview).json()["status"] == "idle"


def test_late_painting_cannot_replace_new_choice(core, monkeypatch):
    c, _ = core
    p = add(c)

    def late(*args):
        assert c.post(p + "/portrait", json=dict(revision=0, avatar=7)).is_success
        return "image", "晚到的图"

    monkeypatch.setattr(portraits, "draw", late)
    c.post(p + "/portrait-preview", json=dict(revision=0))
    assert c.get(p + "/portrait-preview").json()["status"] == "idle"
    assert c.get(p).json()["avatar"] == 7


def test_two_clues_bound_to_question_and_across_rounds(core, monkeypatch):
    c, _ = core
    p = add(c)
    clue = "先想一位用过它的朋友。"
    detail = "先说他的身份，再想起他在哪一步停住。"
    bodies = stream(
        monkeypatch, opening, {"clue": clue}, {"clue": detail}, more, finish(True)
    )
    ex = turn(c, p, 0)["exercise"]
    assert (
        c.post(
            p + "/turn",
            json=dict(
                revision=1, request_id="wrong", command="hint", exercise_id="old"
            ),
        ).status_code
        == 422
    )
    assisted = turn(c, p, 1, "hint", exercise_id=ex["id"])
    assert assisted["exercise"]["hint"] == clue
    assert data(bodies[1])["question"] == opening["question"]
    assert (
        c.post(
            p + "/turn",
            json=dict(
                revision=2, request_id="twice", command="hint", exercise_id=ex["id"]
            ),
        ).status_code
        == 422
    )
    args = {"exercise_id": ex["id"], "hint_level": 2}
    expanded = turn(c, p, 2, "hint", **args)
    assert turn(c, p, 2, "hint", **args) == expanded
    assert expanded["exercise"]["hint_detail"] == detail
    assert expanded["exercise"]["prompt"] == ex["prompt"]
    assert data(bodies[2])["previous_hint"] == clue
    assert (
        c.post(
            p + "/turn",
            json=dict(revision=3, request_id="extra", command="hint", **args),
        ).status_code
        == 422
    )
    follow = turn(c, p, 3, "submit", text="大家", exercise_id=ex["id"])["exercise"]
    assert follow["assisted"] and "hint" not in follow and "hint_detail" not in follow
    assert data(bodies[3])["hint"] == clue
    assert data(bodies[3])["hint_detail"] == detail
    end = turn(c, p, 4, "submit", text="新手找指法", exercise_id=follow["id"])
    assert not end["done"] and end["history"][-1]["outcome"] == "assisted"
    assert data(bodies[4])["dialogue"][0]["hint"] == clue
    assert data(bodies[4])["dialogue"][0]["hint_detail"] == detail


def test_repeat_custom_practice_with_hints_and_originals(core, monkeypatch):
    c, _ = core
    p = add(c, "uke")
    other = add(c, "paper")
    task = {
        "title": "副歌前四小节",
        "prompt": "以每分钟六十拍练习副歌前四小节。",
        "criteria": ["换弦时拍子不断"],
    }
    assessment = {
        "action": "review",
        "reply": "第二拍的换弦要更早准备。",
        "approach": "根据本次练习核对换弦。",
        "outcome": "retry",
        "marks": [{"criterion": 0, "result": "partial", "reason": "换弦时停了一拍"}],
    }
    bodies = stream(
        monkeypatch,
        assessment,
        {"clue": "只留意换弦的前一拍。"},
        {"clue": "先空扫一下，再保持右手匀速慢练两次。"},
        dict(
            assessment,
            reply="这一次两次换弦之间拍子保持连续。",
            outcome="pass",
            marks=[{"criterion": 0, "result": "met", "reason": "按时衔接两个和弦"}],
        ),
    )
    before = c.get(p).json()
    x = turn(c, p, 0, "rehearse", rehearsal={"task": task})["exercise"]
    assert x["rehearsal"] and not bodies
    assert (
        c.post(
            p + "/turn",
            json={
                "revision": 1,
                "request_id": "early",
                "command": "hint",
                "exercise_id": x["id"],
                "hint_level": 2,
            },
        ).status_code
        == 422
    )
    first = turn(
        c,
        p,
        1,
        "submit",
        exercise_id=x["id"],
        text="第二拍换弦时停了一拍。",
        file={"name": "first.txt", "data": "Zmlyc3Q="},
    )
    assert first["history"][-1]["media"]["name"] == "first.txt"
    assert first["exercise"] is None
    assert (
        c.post(
            other + "/turn",
            json={
                "revision": 0,
                "request_id": "wrong-coach",
                "command": "rehearse",
                "rehearsal": {"attempt_id": "r1"},
            },
        ).status_code
        == 422
    )
    again = turn(c, p, 2, "rehearse", rehearsal={"attempt_id": "r1"})["exercise"]
    assert again["id"] != x["id"] and again["practice_id"] == x["practice_id"]
    assert all(again[k] == v for k, v in task.items())
    first_hint = turn(c, p, 3, "hint", exercise_id=again["id"], hint_level=1)
    assert c.get(p).json()["exercise"] == first_hint["exercise"]
    assert data(bodies[1])["last_attempt"]["response"] == "第二拍换弦时停了一拍。"
    turn(c, p, 4, "hint", exercise_id=again["id"], hint_level=2)
    end = turn(c, p, 5, "submit", exercise_id=again["id"], text="两次换弦都没停拍。")
    row = end["history"][-1]
    assert row["outcome"] == "assisted" and row["helped"]
    assert row["marks"][0]["result"] == "met"
    assert row["exercise"]["hint_detail"] == "先空扫一下，再保持右手匀速慢练两次。"
    for key in ("done", "route", "current", "reviews", "learning"):
        assert end[key] == before[key]
    assert not c.get("/api/coaches").json()["profile"].get("evidence")
    assert c.get(other).json()["history"] == []
    assert c.get(p + "/assets/r1").content == b"first"


@pytest.mark.parametrize("minutes,title", [(6, "换个角度"), (2, "一句话说清痛点")])
def test_unsuitable_prep_keeps_feedback(core, monkeypatch, minutes, title):
    c, _ = core
    p = add(c)
    step = dict(bridge, title=title, lesson=dict(bridge["lesson"], minutes=minutes))
    stream(monkeypatch, opening, finish(step=step))
    state = turn(c, p, 0)
    result = turn(
        c,
        p,
        1,
        "submit",
        exercise_id=state["exercise"]["id"],
        text="不太清楚",
        wrap=True,
    )
    assert result["plan"] == state["plan"]
    assert result["history"][-1]["adjustment"]["strategy"] == "scaffold"
    assert "bridge" not in result["history"][-1]


def test_private_preview_error_and_retry(core, monkeypatch):
    from fastapi import HTTPException

    c, _ = core
    p = add(c)

    def fail(*args):
        raise HTTPException(502, "稍后再试")

    monkeypatch.setattr(portraits, "draw", fail)
    preview = p + "/portrait-preview"
    assert c.post(preview, json=dict(revision=0)).is_success
    assert c.get(preview).json() == dict(status="failed", message="稍后再试")
    assert c.get(p).json()["revision"] == 0
    monkeypatch.setattr(portraits, "draw", lambda *_: ("image", "船长"))
    c.post(preview, json=dict(revision=0))
    assert c.get(preview).json()["status"] == "ready"
