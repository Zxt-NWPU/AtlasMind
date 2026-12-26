from copy import deepcopy
from fastapi.testclient import TestClient
from atlas import api, catalog, drills, teaching, live_activity
from atlas.domain import Decision, Turn, Plan, install
from test_api import core as core
from test_adaptive import stream, turn, finish, data
from test_coach_continuity import clock
from test_discovery import add, other_client
from experiments.coloros import Preview


def test_lesson_activity_is_minimal_and_read_only(core, monkeypatch):
    c, _ = core
    now = clock(monkeypatch)
    p = add(c, "paper")
    url = p + "/live-activity"
    assert TestClient(api.app).get(url).status_code == 401
    assert other_client().get(url).status_code == 404
    state = turn(c, p, 0, "talk", text="来一道百分点题")
    assert c.get(url).json()["state"] == "end"
    turn(c, p, 1, "talk", lesson_action="start")
    res = c.get(url)
    assert "no-store" in res.headers["cache-control"]
    live = res.json()
    preview = Preview()
    first = preview.render(live, live["server_ms"])
    assert first["intentAction"]["actionStatus"] == 0
    assert live["activity"] not in str(first)
    assert set(live) == {
        "version",
        "revision",
        "server_ms",
        "state",
        "activity",
        "round",
        "since_ms",
        "expires_ms",
        "action",
    }
    assert live["round"] == 1 and live["action"] == "resume"
    assert live["expires_ms"] - live["server_ms"] == live_activity.TTL * 1000
    now.now += 10
    second = turn(c, p, 2, "submit", exercise_id=state["exercise"]["id"], text="10%")
    updated = c.get(url).json()
    assert updated["round"] == 2 and updated["activity"] == live["activity"]
    assert updated["expires_ms"] > live["expires_ms"]
    second_card = preview.render(updated, updated["server_ms"])
    assert second_card["intentAction"]["actionStatus"] == 1
    assert second_card["intentEntity"]["entityId"] == first["intentEntity"]["entityId"]
    turn(c, p, 3, "talk", lesson_action="pause")
    assert c.get(url).json()["state"] == "end"
    assert preview.render(c.get(url).json(), int(now.now * 1000))["intentAction"]["actionStatus"] == 2
    now.now += 86400
    turn(c, p, 4, "talk", lesson_action="resume")
    assert c.get(url).json()["since_ms"] == int(now.now * 1000)
    resumed = preview.render(c.get(url).json(), int(now.now * 1000))
    assert resumed["intentEntity"]["entityId"] != first["intentEntity"]["entityId"]
    now.now += live_activity.TTL
    assert c.get(url).json()["state"] == "end"
    assert c.get(p + "/resume").json()["exercise"] == second["exercise"]
    turn(c, p, 5, "submit", exercise_id=second["exercise"]["id"], text="10个百分点")
    assert c.get(url).json()["state"] == "end"


def test_variable_control_reused_outside_music(core, monkeypatch):
    c, p = core
    plan = dict(
        goal="定位网页渲染问题",
        stage="定位变量",
        nodes=[
            dict(
                id="inspect",
                title="诊断渲染",
                lesson=dict(
                    objective="复现一次卡顿",
                    steps=["关闭动画再对照"],
                    criteria=["记录变化前后耗时"],
                    method="isolate_variable",
                ),
            )
        ],
    )
    bodies = stream(
        monkeypatch,
        dict(action="create", name="林老师", reply="先复现", plan=plan),
        dict(action="teach", reply="保持页面不变。"),
    )
    created = turn(c, p, 0, "talk", text="我会写网页，想学定位渲染问题")
    assert "method" not in created["plan"]["nodes"][0]["lesson"]
    turn(c, p, 1, "talk", text="从哪里开始？")
    info = data(bodies[1])["teaching_skill"]
    assert info["node_method"] == "isolate_variable" and info["methods"] == ["general"]
    assert "右手" not in bodies[1]["messages"][0]["content"]


def test_do_not_restart_a_reported_contrast():
    s = catalog.starter(catalog.INDEX["uke"])
    t = Turn(
        revision=0,
        request_id="id",
        text="我只数拍不间断，右手空弦扫到第四拍接下一组会停。怎么练？",
    )
    assert not teaching.choices(s, t)
    payload = {}
    teaching.build(s, t, s["current"], payload)
    assert "不重测" in payload["teaching_skill"]["observation"]


def test_real_performance_cannot_be_graded_from_transcript(core, monkeypatch):
    c, _ = core
    p = add(c, "uke")
    ex = turn(c, p, 0)["exercise"]
    stream(monkeypatch, finish(True))
    result = turn(
        c, p, 1, "submit", text="我已经全都做到了", exercise_id=ex["id"], wrap=True
    )
    assert not result["done"] and result["history"][-1]["outcome"] == "retry"
    d = Decision(action="review", reply="完成", outcome="pass")
    assert (
        teaching.guard_performance(
            ex, d, dict(transcript="会了", mime="audio/wav")
        ).outcome
        == "retry"
    )
    assert (
        teaching.guard_performance(
            ex, d, dict(observations="视频中的下扫", mime="video/mp4")
        )
        is d
    )


def test_no_quiz_switch_when_text_requests_explanation():
    s = catalog.starter(catalog.INDEX["pitch"])
    t = Turn(revision=0, request_id="a", text="用我的项目练一次答辩")
    assert not teaching.choices(s, t)
    state = deepcopy(s)
    install(state, Plan.model_validate(s["plan"]))
    assert drills.shortcut(state, t) is None


def test_legacy_node_methods_without_provider_annotations():
    for title, expected in [
        ("设计单变量对照", "isolate_variable"),
        ("对比两次耗时", "compare_quantities"),
        ("回应质疑", "defend_claim"),
        ("休息", None),
    ]:
        assert teaching.node_method(dict(title=title)) == expected


def test_pause_does_not_taint_independent_probe(core):
    c, _ = core
    path = add(c, "paper")
    s = turn(c, path, 0, "talk", text="来一道增长率题")
    assert s["exercise"]["comparison"]["values"] == [40, 50]
    turn(c, path, 1, "talk", lesson_action="start")
    turn(c, path, 2, "talk", lesson_action="pause")
    turn(c, path, 3, "talk", lesson_action="resume")
    result = turn(c, path, 4, "submit", exercise_id=s["exercise"]["id"], text="25%")
    assert result["history"][-1]["skill_result"]["result"] == "pass"


def test_coached_by_chat_has_to_retry_without_help(core, monkeypatch):
    c, _ = core
    path = add(c, "paper")
    s = turn(c, path, 0, "talk", text="来一道增长率题")
    stream(monkeypatch, dict(action="teach", reply="注意看基数。"))
    turn(c, path, 1, "talk", text="这题给我一个思路")
    result = turn(c, path, 2, "submit", exercise_id=s["exercise"]["id"], text="25%")
    assert result["history"][-1]["skill_result"]["result"] == "assisted"
