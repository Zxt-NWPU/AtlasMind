import json
from copy import deepcopy
import pytest
from fastapi.testclient import TestClient
from atlas import catalog, coaching, model, portraits, session_plan
from atlas.api import app
from atlas.domain import Decision, Plan, apply, install
from atlas.graph import Edit, Workspace
from test_agent import scripted, tool
from test_api import core as core
from test_domain import advance, create, detailed_plan, plan


def other_client():
    c = TestClient(app)
    c.headers["Authorization"] = (
        "Bearer "
        + c.post(
            "/api/auth/register", json=dict(name="另一个人", password="a-safe-example")
        ).json()["token"]
    )
    return c


def add(c, guide="pitch"):
    return "/api/coaches/" + c.post("/api/coaches", json={"guide": guide}).json()["id"]


def test_directory_and_trash(core):
    c, _ = core
    catalog_data = c.get("/api/guides").json()
    assert len(catalog_data) == 6
    assert len(set(g["avatar"] for g in catalog_data)) == 6
    for guide in catalog_data:
        quiz = guide["quiz"]
        assert quiz["choices"][quiz["best"]]
        assert all(n["lesson"]["criteria"] for n in guide["plan"]["nodes"])
    p = add(c)
    assert add(c) == p
    assert c.post("/api/coaches", json={"guide": "unknown"}).status_code == 404
    assert c.get(p).json()["history"] == []
    assert c.post("/api/guides/uke/like", json={"liked": True}).is_success
    assert c.get("/api/coaches").json()["likes"] == ["uke"]
    other = other_client()
    assert other.get("/api/coaches").json()["likes"] == []
    assert other.get(p).status_code == 404
    assert c.post(p + "/manage", json=dict(action="trash", revision=0)).is_success
    assert c.get("/api/today").json() == []
    assert c.post(p + "/manage", json=dict(action="restore", revision=1)).is_success
    assert add(c) == p
    c.post("/api/guides/uke/like", json={"liked": False})
    assert c.get("/api/coaches").json()["likes"] == []


def test_instance_independent(core, monkeypatch):
    c, _ = core
    p = add(c, "uke")
    state = c.get(p).json()
    bodies = scripted(
        monkeypatch,
        [
            tool("read_graph", id="uke_1"),
            tool(
                "edit_graph",
                detail=[
                    dict(
                        id="uke_1",
                        lesson=dict(
                            objective="连续扫弦三十秒",
                            steps=["听节拍下扫"],
                            criteria=["节奏不掉拍"],
                        ),
                    )
                ],
            ),
            dict(content=json.dumps(dict(action="revise", reply="调整好了"))),
        ],
    )
    updated = c.post(
        p + "/turn",
        json=dict(request_id="modify", revision=0, text="请改成三十秒", search=False),
    ).json()
    first = json.loads(bodies[0]["messages"][1]["content"])
    assert first["teaching_style"] == state["teaching"]
    assert first["opening_question"] == state["opening"]
    assert "lesson" in first["plan"]["nodes"][0]
    assert "lesson" not in first["plan"]["nodes"][1]
    assert updated["plan"]["nodes"][0]["lesson"]["objective"] == "连续扫弦三十秒"
    assert updated["plan"]["nodes"][1:] == state["plan"]["nodes"][1:]
    assert updated["scopes"]["uke_2"] != state["scopes"]["uke_2"]
    assert state["plan"] == catalog.INDEX["uke"]["plan"]
    undone = c.post(
        p + "/turn", json=dict(request_id="undo", revision=1, command="undo")
    ).json()
    assert undone["plan"] == state["plan"] and undone["scopes"] == state["scopes"]


def test_protect_scope():
    s = catalog.starter(catalog.INDEX["data"])
    key = s["current"]
    s["done"] = [key]
    scopes = s["scopes"].copy()
    p = deepcopy(s["plan"])
    p["nodes"][0]["lesson"]["steps"] = ["先对照三行原始表格。"]
    install(s, Plan.model_validate(p))
    assert s["scopes"] == scopes and s["done"] == [key]
    p["nodes"][0]["lesson"]["criteria"] = ["对照原表纠正重复计数"]
    install(s, Plan.model_validate(p))
    assert s["done"] == [] and all(s["scopes"][k] != v for k, v in scopes.items())


def test_describe_legacy(core, monkeypatch):
    c, p = core
    monkeypatch.setattr(
        model,
        "decide",
        lambda *_: (
            Decision(action="create", reply="来练", name="演奏", plan=plan()),
            [],
        ),
    )
    c.post(
        p + "/turn", json=dict(request_id="start", revision=0, text="试一试")
    ).raise_for_status()
    lesson = dict(
        objective="听出强拍和弱拍", steps=["击掌四拍"], criteria=["突出第一拍"]
    )
    calls = scripted(
        monkeypatch, [dict(content="{}"), dict(content=json.dumps(lesson))]
    )
    data = dict(node="a", revision=1)
    assert other_client().post(p + "/lesson", json=data).status_code == 404
    assert c.post(p + "/lesson", json=dict(node="other", revision=1)).status_code == 404
    updated = c.post(p + "/lesson", json=data).json()
    assert updated["plan"]["nodes"][1]["lesson"]["steps"] == lesson["steps"]
    assert updated["revision"] == 2 and len(updated["history"]) == 1
    assert len(calls) == 2 and "tools" not in calls[0]
    for revision in (1, 2):
        assert (
            c.post(p + "/lesson", json=dict(node="a", revision=revision)).status_code
            == 409
        )


def test_creation_repairs_missing_details(monkeypatch):
    from atlas.domain import blank, Turn

    calls = scripted(
        monkeypatch,
        [
            dict(
                content=json.dumps(
                    dict(action="create", name="练琴", plan=p, reply="弹琴")
                )
            )
            for p in (plan(), detailed_plan())
        ],
    )
    d, _ = model.decide(blank(), Turn(text="练琴", request_id="a", revision=0), {})
    assert len(calls) == 2 and all(n.lesson for n in d.plan.nodes)
    assert "lesson" in calls[1]["messages"][-1]["content"]


def test_marks_block_premature_pass():
    s = create()
    d = Decision(
        action="assess",
        reply="试一试",
        exercise=dict(
            kind="project",
            title="节奏练习",
            criteria=["均匀", "重拍明确"],
            prompt="请提交",
        ),
    )
    apply(s, advance(s), d, {})
    feedback = Decision(
        action="review",
        reply="全部通过",
        outcome="pass",
        marks=[
            dict(criterion=1, result="missing", reason="没有重拍"),
            dict(criterion=0, result="met", reason="均匀"),
        ],
    )
    for _ in range(2):
        apply(s, advance(s, "submit"), feedback, {})
    assert s["done"] == [] and s["history"][-1]["outcome"] == "retry"
    assert s["history"][-1]["marks"][0]["title"] == "均匀"
    assert s["history"][-1]["reply"] != "全部通过"
    t = advance(s)
    ctx = model.Agent(s, t).run(
        None, tool("read_attempts", id="a")["tool_calls"][0]["function"]
    )
    assert "连续" in ctx["suggested_strategy"] and ctx["recent_first"][0]["gaps"] == [
        "重拍明确"
    ]
    s["scopes"]["a"] = "different"
    assert not coaching.attempts(s, "a")


def test_edit_validation():
    s = create()
    agent = model.Agent(s, advance(s))
    with pytest.raises(ValueError, match="lesson"):
        agent.run(
            None,
            tool("edit_graph", add=[dict(id="d", title="节拍")])["tool_calls"][0][
                "function"
            ],
        )
    work = Workspace(s)
    with pytest.raises(ValueError):
        work.edit(
            Edit(
                detail=[
                    dict(
                        id="x",
                        lesson=dict(
                            objective="练习击掌", steps=["击掌"], criteria=["跟拍稳定"]
                        ),
                    )
                ]
            )
        )
    assert s["plan"] == work.plan.model_dump()


def test_budget_selection(core):
    c, _ = core
    assert c.get("/api/today?minutes=4").status_code == 422
    for key in catalog.INDEX:
        add(c, key)
    result = c.get("/api/today?minutes=10").json()
    assert sum(x["minutes"] for x in result) <= 10
    assert len(result) == 3 and len(set(x["coach"] for x in result)) == 3
    assert not other_client().get("/api/today").json()
    state = catalog.starter(catalog.INDEX["uke"])
    state["pending"] = state["plan"]
    assert session_plan.options(state, 100) == []
    warm = session_plan.choose([[dict(value=88, minutes=15, node="a")]], 5)
    assert warm[0]["warmup"] and warm[0]["minutes"] == 5
    groups = [
        [dict(value=15, minutes=4, node="a"), dict(value=9, minutes=2, node="b")],
        [dict(value=12, minutes=3, node="c")],
    ]
    assert {x["node"] for x in session_plan.choose(groups, 5)} == {"b", "c"}


def test_paint_preview_and_ownership(core, monkeypatch):
    c, p = core
    other = other_client()
    calls = []

    def paint(user, brief, style):
        calls.append((brief, style))
        return "data:image/webp;base64,ZXhhbXBsZQ==", "尝试新的形象"

    monkeypatch.setattr(portraits, "draw", paint)
    args = dict(style=2, revision=0)
    assert other.post(p + "/draw", json=args).status_code == 404
    assert c.post(p + "/draw", json={**args, "prompt": "injected"}).status_code == 422
    art = c.post(p + "/draw", json=args).json()
    assert calls == [({}, 2)] and art["caption"] == "尝试新的形象"
    assert not c.get(p).json().get("picture")
    save = dict(avatar=3, revision=0, ticket=art["ticket"])
    assert other.post(p + "/portrait", json=save).status_code == 404
    assert c.post(add(c) + "/portrait", json=save).status_code == 409
    assert c.post(p + "/portrait", json=save).json()["picture"] == art["picture"]
    assert c.post(p + "/portrait", json={**save, "revision": 1}).status_code == 409
    assert (
        not c.post(p + "/portrait", json=dict(avatar=8, revision=1))
        .json()
        .get("picture")
    )
    for url in ["https://example.org/image", "http://localhost/a", "file:///etc/file"]:
        with pytest.raises(ValueError):
            portraits.thumbnail(url)


def test_portrait_generator_no_private_input(monkeypatch):
    import httpx

    monkeypatch.setenv("ATLAS_MODELSCOPE_TOKEN", "dummy")
    monkeypatch.setattr(portraits, "thumbnail", lambda url: "webp")
    monkeypatch.setattr(portraits.time, "sleep", lambda _: None)

    def handler(request):
        assert request.url.host == "api-inference.modelscope.cn"
        if request.method == "POST":
            body = json.loads(request.content)
            assert "ukulele" in body["prompt"] and "user-secret" not in body["prompt"]
            return httpx.Response(200, json={"task_id": "abc"})
        return httpx.Response(
            200, json={"task_status": "SUCCEED", "output_images": ["dummy"]}
        )

    real = httpx.Client
    monkeypatch.setattr(
        portraits.httpx,
        "Client",
        lambda **kw: real(transport=httpx.MockTransport(handler), **kw),
    )
    art = portraits.ArtDirection(
        caption="跳动的节拍",
        character="an otter",
        expression="happy",
        motif="ukulele",
        medium="watercolor",
        colors="mint",
    )
    monkeypatch.setattr(portraits, "design", lambda *_: art)
    brief = portraits.scene(catalog.starter(catalog.INDEX["uke"]))
    assert portraits.draw("user-secret", brief, 0) == ("webp", art.caption)
    from fastapi import HTTPException

    with pytest.raises(HTTPException) as e:
        portraits.draw("user-secret", brief, 0)
    assert e.value.status_code == 429
    portraits.last.clear()


def test_notes_versions_and_readonly_resources(core, monkeypatch):
    c, _ = core
    p = add(c, "uke")
    note = dict(node="uke_2", revision=0, text="笔记保密🎼<b>拍</b>")
    assert other_client().post(p + "/note", json=note).status_code == 404
    assert c.post(p + "/note", json={**note, "node": "unknown"}).status_code == 404
    s = c.post(p + "/note", json=note).json()
    scope = s["scopes"]["uke_2"]
    assert s["notes"][scope]["text"] == note["text"]
    assert c.post(p + "/note", json=note).status_code == 409
    assert (
        c.post(p + "/note", json=dict(archive=scope, revision=1, text="")).status_code
        == 422
    )
    ask = dict(
        request_id="find",
        revision=1,
        text="找学习资料",
        resource_node="uke_2",
        search=True,
    )
    for k, v in [("resource_node", "missing"), ("search", False), ("command", "skip")]:
        assert c.post(p + "/turn", json={**ask, k: v}).status_code == 422
    ref = dict(url="https://example.org", title="跟拍", summary="练到换弦")
    monkeypatch.setattr(model, "search", lambda c, q: [ref])
    lessons = scripted(
        monkeypatch,
        [
            tool("web_search", query="换弦"),
            dict(
                content=json.dumps(
                    dict(action="teach", reply="练一练[1]", personal="隐私")
                )
            ),
        ],
    )
    data = c.post(p + "/turn", json=ask).json()
    assert "笔记保密" not in json.dumps(lessons, ensure_ascii=False)
    assert "edit_graph" not in {t["function"]["name"] for t in lessons[0]["tools"]}
    assert data["current"] == "uke_1" and not data["personal"]
    row = data["history"][-1]
    assert row["focus"] == "uke_2" and row["sources"] == [ref] and row["scope"] == scope
    assert c.post(p + "/turn", json=ask).json() == data
    assert (
        c.post(p + "/turn", json={**ask, "resource_node": "uke_1"}).status_code == 409
    )
    plan = deepcopy(data["plan"])
    plan["nodes"][1]["lesson"]["criteria"] = ["以四十五拍连续下扫"]
    monkeypatch.setattr(
        model,
        "decide",
        lambda *_: (Decision(action="revise", plan=plan, reply="好了"), []),
    )
    newer = c.post(
        p + "/turn", json=dict(request_id="redo", revision=2, text="调整练法")
    ).json()
    assert newer["scopes"]["uke_2"] != scope and scope in newer["notes"]
    assert not c.post(
        p + "/note", json=dict(archive=scope, revision=3, text="")
    ).json()["notes"]


def test_reset_evidence_and_undo(core, monkeypatch):
    from test_library import decisions, passed

    c, _ = core
    p = add(c, "pitch")
    with monkeypatch.context() as patch:
        patch.setattr(model, "decide", decisions)
        state = passed(c, p)
    assert state["done"] == ["pitch_1"]
    plan = deepcopy(state["plan"])
    plan["nodes"][0]["lesson"]["criteria"] = ["提供一个可复查的数字"]
    script = scripted(
        monkeypatch,
        [
            tool(
                "edit_graph",
                detail=[dict(id="pitch_1", lesson=plan["nodes"][0]["lesson"])],
            ),
            dict(content=json.dumps(dict(action="revise", reply="更新标准"))),
        ],
    )
    updated = c.post(
        p + "/turn",
        json=dict(request_id="change", revision=2, text="第一步标准变更", search=False),
    ).json()
    ctx = json.loads(script[0]["messages"][1]["content"])
    assert set(ctx["profile"]["evidence"][0]) == {"skill", "goal"}
    assert (
        not updated["done"] and not c.get("/api/coaches").json()["profile"]["evidence"]
    )
    undone = c.post(
        p + "/turn", json=dict(request_id="restore", revision=3, command="undo")
    ).json()
    assert undone["done"] == ["pitch_1"]
    assert c.get("/api/coaches").json()["profile"]["evidence"][0]["source"] == "answer"


def test_scenario_rounds(core, monkeypatch):
    from atlas.domain import Challenge

    c, _ = core
    p = add(c)
    exercise = dict(
        kind="scenario",
        title="交叉提问",
        prompt="面对评委",
        items=["演示给谁看", "遇到了什么问题"],
        criteria=["描述人群", "说清卡点"],
    )
    for bad in (
        {"items": ["重复", "重复"]},
        {"criteria": ["一项"]},
        {"answer_key": [1]},
    ):
        with pytest.raises(ValueError):
            Challenge(**{**exercise, **bad})
    with monkeypatch.context() as patch:
        patch.setattr(
            model,
            "decide",
            lambda *_: (Decision(action="assess", exercise=exercise, reply="准备"), []),
        )
        x = c.post(
            p + "/turn", json=dict(revision=0, request_id="start", text="答辩")
        ).json()["exercise"]
    data = dict(
        command="submit",
        exercise_id=x["id"],
        request_id="submission",
        revision=1,
        responses=["中文 🎼", "不会快速换弦"],
    )
    for bad in (
        {"responses": []},
        {"responses": ["ok"]},
        {"responses": ["ok", "  "]},
        {"text": "第三问"},
        {"exercise_id": "stale"},
        {"picks": [0]},
    ):
        assert c.post(p + "/turn", json={**data, **bad}).status_code == 422

    marks = [
        dict(criterion=0, result="missing", reason="未说明人群"),
        dict(criterion=1, result="met", reason="说明了换弦问题"),
    ]
    calls = scripted(
        monkeypatch,
        [
            dict(
                content=json.dumps(
                    dict(action="review", outcome="retry", reply="先说明用户", marks=m)
                )
            )
            for m in ([], marks)
        ],
    )
    res = c.post(p + "/turn", json=data).json()
    assert len(calls) == 2
    rounds = json.loads(calls[0]["messages"][1]["content"])["rounds"]
    assert rounds[0] == dict(
        question="演示给谁看", response="中文 🎼", criterion="描述人群"
    )
    assert res["exercise"]["id"] != x["id"] and not res["done"]
    assert res["history"][-1]["responses"] == data["responses"]
    assert c.post(p + "/turn", json=data).json() == res
    assert (
        c.post(p + "/turn", json={**data, "responses": ["a", "b"]}).status_code == 409
    )


def test_readonly_repair_after_staging(monkeypatch):
    s = catalog.starter(catalog.INDEX["pitch"])
    calls = scripted(
        monkeypatch,
        [
            dict(content=json.dumps(dict(action="revise", reply="已修改"))),
            tool("edit_graph", stage="攻克评委提问"),
            dict(content='{"action":"revise","reply":}'),
            dict(content=json.dumps(dict(action="revise", reply="调整了阶段。"))),
        ],
    )
    t = advance(s)
    d, _ = model.decide(s, t, {})
    assert len(calls) == 4 and "tools" not in calls[-1]
    assert "攻克评委提问" in calls[-1]["messages"][-1]["content"]
    assert s["plan"]["stage"] == "项目答辩"
    apply(s, t, d, {})
    assert s["plan"]["stage"] == "攻克评委提问"


def test_malformed_staged_fails_closed(monkeypatch):
    s = catalog.starter(catalog.INDEX["pitch"])
    before = deepcopy(s)
    calls = scripted(
        monkeypatch,
        [tool("edit_graph", stage="答辩"), dict(content="{"), dict(content="{")],
    )
    with pytest.raises(ValueError):
        model.decide(s, advance(s), {})
    assert s == before and len(calls) == 3


def test_extend_route_only_appends(core, monkeypatch):
    from test_library import decisions

    c, _ = core
    p = add(c, "pitch")
    prompt = dict(
        request_id="next", text="请拓展", extend_route=True, revision=0, search=False
    )
    assert c.post(p + "/turn", json=prompt).status_code == 409
    with monkeypatch.context() as patch:
        patch.setattr(model, "decide", decisions)
        for i in range(3):
            res = c.post(
                p + "/turn",
                json=dict(revision=i * 2, text="请出题", request_id=f"ask{i}"),
            ).json()
            done = c.post(
                p + "/turn",
                json=dict(
                    revision=i * 2 + 1,
                    command="submit",
                    picks=[0],
                    request_id=f"submit{i}",
                    exercise_id=res["exercise"]["id"],
                ),
            ).json()
    assert not done["current"]
    new = dict(
        id="timer",
        title="一分钟回应质疑",
        requires=["pitch_3"],
        lesson=dict(
            objective="回应评委质疑并说明下一步计划",
            steps=["限时录音"],
            criteria=["表明验证方法"],
        ),
    )
    prompt.update(revision=6)
    for edit in [
        dict(remove=["pitch_1"]),
        dict(stage="复盘", add=[dict(**{**new, "requires": []})]),
        dict(goal="换目标"),
    ]:
        scripted(
            monkeypatch,
            [
                tool("edit_graph", **edit),
                dict(content='{"action":"revise","reply":"完成"}'),
            ],
        )
        assert c.post(p + "/turn", json=prompt).status_code == 502
        assert c.get(p).json() == done
    bodies = scripted(
        monkeypatch,
        [
            tool("edit_graph", stage="现场答辩", add=[new]),
            dict(content='{"action":"revise","reply":"先限时一分钟"}'),
        ],
    )
    res = c.post(p + "/turn", json=prompt).json()
    assert len(json.loads(bodies[0]["messages"][1]["content"])["recent_practice"]) == 3
    assert res["current"] == "timer" and res["done"] == done["done"]
    assert res["plan"]["nodes"][:-1] == done["plan"]["nodes"]
    assert res["history"][-1]["from_stage"] == "项目答辩"
    assert (
        c.post(
            p + "/turn", json=dict(revision=7, request_id="undo", command="undo")
        ).json()["plan"]
        == done["plan"]
    )
