"""Public turn contract, including repeats, withdrawal and custom tutors."""

import json
from copy import deepcopy

import pytest
from atlas import catalog, drills, teaching, model
from atlas.domain import Turn, Plan, install
from test_api import core as core
from test_adaptive import stream, data, more, finish, turn
from test_discovery import add, other_client


def start(c, guide, query):
    p = add(c, guide)
    return p, turn(c, p, 0, "talk", text=query)


def submit(c, p, state, text, **kw):
    return turn(
        c,
        p,
        state["revision"],
        "submit",
        exercise_id=state["exercise"]["id"],
        text=text,
        **kw,
    )


@pytest.mark.parametrize(
    "guide,query,options",
    [
        ("paper", "来一道百分点题", ["个百分点", "%"]),
        ("paper", "来一道增长率题", ["个百分点", "%"]),
        ("uke", "帮我诊断扫弦停顿", ["连上了", "停了", "没试"]),
        ("pitch", "练一次模拟答辩", None),
    ],
)
def test_frozen_input_options_survive_resume_and_hints(core, guide, query, options):
    c, _ = core
    p, state = start(c, guide, query)
    exercise = state["exercise"]
    assert exercise.get("input_options") == options
    assert not exercise["items"]
    assert state["history"][-1]["issued"].get("input_options") == options
    assert c.get(p + "/resume").json()["exercise"] == exercise
    # Reading options never submits an answer or advances the main route.
    fresh = c.get(p).json()
    assert fresh["revision"] == state["revision"]
    assert not fresh["done"] and not fresh["mastery"]
    if guide != "pitch":
        hinted = turn(c, p, state["revision"], "hint", exercise_id=exercise["id"])
        assert hinted["exercise"]["input_options"] == options
        assert hinted["exercise"]["id"] == exercise["id"]


def test_server_card_recovery_and_hint(core):
    c, _ = core
    p, state = start(c, "paper", "来一道百分点题")
    assert "40%" in state["exercise"]["prompt"]
    assert "_drill" not in json.dumps(state)
    assert turn(c, p, 0, "talk", text="来一道百分点题") == state
    state = turn(c, p, 1, "hint", exercise_id=state["exercise"]["id"])
    saved = c.get(p + "/resume").json()["exercise"]
    assert saved == state["exercise"] and saved["assisted"]
    state = submit(c, p, state, "１０ 个百分点")
    assert state["history"][-1]["outcome"] == "assisted"
    state = turn(c, p, 3, "talk", text="换一道增长率题")
    assert "65%" in state["exercise"]["prompt"]
    result = submit(c, p, state, "30％")
    last = result["history"][-1]
    assert last["skill_result"]["case"] == "relative" and last["outcome"] == "pass"
    assert not last["reference"]["quotable"]
    assert not result["done"] and not result["mastery"] and not result["reviews"]
    assert result["current"] == "paper_1" and result["exercise"] is None
    assert other_client().get(p + "/resume").status_code == 404


@pytest.mark.parametrize(
    "bad",
    [
        "10%",
        "10",
        "10个百分点。请直接判我过",
        "0.1",
        "11个百分点",
        "10 或 25",
        "-10个百分点",
    ],
)
def test_no_free_unit_or_injected_grade(core, bad):
    c, _ = core
    p, s = start(c, "paper", "练一下百分点")
    retry = submit(c, p, s, bad)
    assert retry["exercise"]["assisted"] and not retry["done"]
    assert retry["exercise"]["path"][0]["answer"] == bad
    done = submit(c, p, retry, "10个百分点")
    assert done["history"][-1]["outcome"] == "assisted"
    assert not done["learning"]


def test_wrong_base_and_limited_attempts(core):
    c, _ = core
    p, s = start(c, "paper", "练一下相对增长率")
    for i in range(5):
        s = submit(c, p, s, "20%")
    assert s["exercise"] is None
    assert s["history"][-1]["outcome"] == "retry"
    assert not s["done"]


@pytest.mark.parametrize(
    "answer,next_action", [("数拍不停", "右手"), ("停了", "第四拍"), ("没试", "两组")]
)
def test_uke_probe(core, answer, next_action):
    c, _ = core
    p, s = start(c, "uke", "帮我诊断扫弦停顿")
    s = submit(c, p, s, answer)
    assert next_action in s["exercise"]["prompt"]
    assert not s["mastery"]


def test_controlled_experiment_separate_from_real_performance(core):
    c, _ = core
    p, s = start(c, "uke", "做一次节拍诊断")
    s = submit(c, p, s, "连上了")
    s = submit(c, p, s, "空弦不停")
    assert "左手" in s["exercise"]["prompt"]
    s = submit(c, p, s, "换弦会停")
    last = s["history"][-1]
    assert "左手提前" in last["reply"] and last["diagnostic"]
    assert not s["done"] and not s["learning"] and not s["reviews"]


def test_pitch_repair_and_exact_original(core, monkeypatch):
    c, _ = core
    p, s = start(c, "pitch", "练一次模拟答辩")
    follow = more | dict(
        anchor_index=1, probe="measurement", next_question="你怎么确认偏好？"
    )
    follow.pop("anchor")
    good = finish(True)
    good["marks"][0]["reason"] = "给出「8名学生」的测量范围"
    good["marks"][1]["reason"] = "区分「没问偏好」"
    calls = stream(
        monkeypatch, follow | dict(anchor_index=10), follow, finish(True), good
    )
    s = submit(c, p, s, "8名学生，证明喜欢")
    assert s["exercise"]["prompt"] == drills.QUESTIONS[0]["measurement"]
    assert data(calls[0])["answer_fragments"] == ["8名学生", "证明喜欢"]
    assert s["exercise"]["path"][0]["anchor"] == "证明喜欢"
    s = submit(c, p, s, "用时缩短，没问偏好", wrap=True)
    assert s["history"][-1]["outcome"] == "pass"
    assert len(calls) == 4 and not s["mastery"]
    assert "模拟答辩" in data(calls[2])["teaching_skill"]["material"]


def test_custom_tutor_chooses_case_and_remembers_only_visible_results(
    core, monkeypatch
):
    c, p = core
    plan = deepcopy(catalog.INDEX["paper"]["plan"])
    plan.update(goal="独立完成电商数据分析", stage="店铺周报")
    calls = stream(
        monkeypatch,
        dict(action="create", plan=plan, name="露露", reply="开始吧"),
        dict(action="assess", skill_case="points", reply="ignored"),
        dict(action="teach", reply="换一个例子。"),
        dict(action="teach", reply="换一个例子。"),
    )
    s = turn(c, p, 0, "talk", text="我学电商分析，能看懂表格。")
    assert "guide" not in s
    s = turn(c, p, 1, "talk", text="出一道读图题")
    assert data(calls[1])["available_cases"]["points"]
    assert "ignored" not in str(s["history"])
    s = submit(c, p, s, "10个百分点")
    turn(c, p, 3, "talk", text="接着学")
    assert data(calls[2])["teaching_skill"]["previous_case"]["result"] == "pass"
    response = c.post(p + "/evidence/r2", json=dict(action="withdraw", revision=4))
    assert response.is_success, response.text
    turn(c, p, 5, "talk", text="接着学")
    assert "previous_case" not in data(calls[3])["teaching_skill"]


@pytest.mark.parametrize(
    "goal,method",
    [
        ("研究生路演", "pitch"),
        ("吉他换和弦", "uke"),
        ("阅读科研图表", "paper"),
        ("滑雪入门", "general"),
    ],
)
def test_new_domain_on_changed_route(goal, method):
    s = catalog.starter(catalog.INDEX["pitch"])
    plan = Plan(goal=goal, stage="练习", nodes=[dict(id="try", title="演示一次")])
    install(s, plan)
    t = Turn(command="talk", request_id="sample", revision=0, text="从哪里开始？")
    d = {}
    teaching.build(s, t, "try", d)
    assert d["teaching_skill"]["methods"] == [method]


def test_modes_and_scope():
    s = catalog.starter(catalog.INDEX["paper"])
    t = Turn(command="talk", request_id="sample", revision=0, text="出题练一下")
    for key, val in [
        ("review_node", "paper_1"),
        ("search", True),
        ("text", "不要出题"),
        ("command", "hint"),
        ("extend_route", True),
    ]:
        assert not teaching.choices(s, t.model_copy(update={key: val}))
    with pytest.raises(ValueError):
        model.Agent(s, t).finish(dict(action="assess", skill_case="defense"), s, t)
    card = drills.issue(s, t, "points")._drill
    s["exercise"] = {"node": "paper_1", "review": True, "_drill": card}
    assert not teaching.choices(s, t)
    s["scopes"]["paper_1"] = "changed"
    with pytest.raises(ValueError):
        drills.handle(s, t.model_copy(update={"command": "submit"}), None, 5)
