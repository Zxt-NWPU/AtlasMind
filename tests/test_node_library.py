import json

import pytest

from atlas import api, domain, model, node_library, probes
from test_agent import scripted, tool
from test_domain import advance, create


def test_every_starter_has_scoped_readings():
    from atlas import catalog

    for course in catalog.GUIDES:
        state = catalog.starter(course)
        assert set(node_library.view(state)) == set(state["route"])
        assert state["_library"] == {} and "_library" not in api.coach_view(state)
        state["plan"]["nodes"][1]["lesson"]["objective"] = "另一项学习任务"
        assert list(node_library.view(state)) == state["route"][:1]


def test_planner_can_choose_public_records_before_map(monkeypatch):
    from atlas import public_sources

    observed = []

    def lookup(key, value):
        observed.append((key, value))
        return [dict(title=key, url="https://example.org/" + key, summary="题录")]

    monkeypatch.setattr(public_sources, "lookup", lookup)
    state = domain.blank()
    t = advance(state, coach_loop=True)
    t.text = "请用 PyPI httpx 和 Crossref DOI 10.1038/nature12373 练习读取公开数据"
    calls = scripted(
        monkeypatch,
        [
            dict(
                content=json.dumps(
                    dict(intent="explore", public_catalogues=["pypi", "crossref"])
                )
            ),
            dict(content=json.dumps(initial())),
        ],
    )
    d, refs = model.decide(state, t, {})
    assert observed == [("pypi", "httpx"), ("crossref", "10.1038/nature12373")]
    assert len(refs) == 2 and len(calls) == 2
    assert d._materials["rhythm"][0]["url"] == refs[0]["url"]


def initial():
    return dict(
        action="create",
        name="小禾",
        reply="先试着把手松开。",
        plan=dict(
            goal="稳定弹奏",
            stage="找准节拍",
            nodes=[
                dict(
                    id="rhythm",
                    title="休止后的再进入",
                    lesson=dict(
                        objective="在空拍后准确起音",
                        steps=["用手轻拍四次"],
                        criteria=["休止一拍后准时进入"],
                    ),
                ),
                dict(
                    id="repeat",
                    title="两次录音对比",
                    requires=["rhythm"],
                    lesson=dict(
                        objective="比较两次录音",
                        steps=["找出每次起音的时间"],
                        criteria=["说出相差的毫秒数"],
                    ),
                ),
            ],
        ),
        node_sources=[dict(node="rhythm", sources=[1], focus="找出第一个休止符。")],
    )


def call(name, **kwargs):
    return tool(name, **kwargs)["tool_calls"][0]["function"]


def test_create_offline_and_recall_combination(monkeypatch):
    state = domain.blank()
    turn = advance(state, search=False)
    calls = scripted(
        monkeypatch,
        [
            tool("match_resources", topics=["休止后的再进入"]),
            dict(content=json.dumps(initial())),
        ],
    )
    d, refs = model.decide(state, turn, {})
    assert len(refs) == 1 and "web_search" not in {
        t["function"]["name"] for t in calls[0]["tools"]
    }
    domain.apply(state, turn, d, {})
    saved = api.coach_view(state)
    assert saved["node_resources"]["rhythm"][0]["host"] == "www.w3.org"
    assert "_library" not in saved and "repeat" not in saved["node_resources"]
    turn = advance(state, search=False, coach_loop=True, topic_node="rhythm")
    turn.text = "跟着资料练一步"
    calls = scripted(
        monkeypatch,
        [
            dict(
                content=json.dumps(
                    dict(
                        intent="explain", inspect_materials=True, inspect_attempts=True
                    )
                )
            ),
            tool("read_attempts", id="rhythm"),
            dict(content=json.dumps(dict(action="teach", reply="先找一个空拍。"))),
        ],
    )
    d, refs = model.decide(state, turn, {})
    routing = json.loads(calls[1]["messages"][1]["content"])["coaching_pass"]
    assert routing["materials"]["readings"] == saved["node_resources"]["rhythm"]
    assert "attempts" in routing and not refs
    assert d._steps.count("回看了 0 次练习") == 1
    domain.apply(state, turn, d, {})
    assert not state["done"] and state["history"][-1]["focus"] == "rhythm"


@pytest.mark.parametrize(
    "url",
    [
        "javascript:bad",
        "http://example.org",
        "https://localhost",
        "https://host.internal",
        "https://u@example.org",
        "https://127.0.0.1",
        "https://a.example:992",
        "https://a.org\\@b.org",
        "https://[bad",
        "https://a.org\n",
    ],
)
def test_link_guard(url):
    assert node_library.material(dict(title="不加入", url=url)) is None


@pytest.mark.parametrize(
    "binding",
    [
        dict(node="other", sources=[1]),
        dict(node="rhythm", sources=[2]),
        dict(node="rhythm", sources=[1, 1]),
        dict(node="rhythm", sources=[True]),
        dict(node="rhythm", sources=[1], url="https://example.org"),
        dict(node="rhythm", sources=[1], focus="请看 https://example.org"),
    ],
)
def test_unknown_or_injected_source(binding):
    state = domain.blank()
    t = advance(state)
    agent = model.Agent(state, t)
    agent.run(None, call("match_resources", topics=["休止符"]))
    with pytest.raises(ValueError):
        agent.finish(dict(initial(), node_sources=[binding]), state, t)
    assert state == domain.blank()


def test_confirmation_cancel_undo_and_scope():
    state = create()
    first = advance(state, resource_node="b", search=True)
    agent = model.Agent(state, first)
    agent.refs = [dict(title="听辨练习", url="https://example.org/b")]
    agent.searches = 1
    d, _ = agent.finish(dict(action="teach", reply="听一遍"), state, first)
    domain.apply(state, first, d, {})
    before = node_library.view(state)
    assert set(before) == {"b"}
    for cmd in ("cancel", "confirm"):
        t = advance(state)
        agent = model.Agent(state, t)
        agent.run(None, call("edit_graph", goal="新的目标"))
        agent.run(None, call("match_resources", topics=["休止符"]))
        d, _ = agent.finish(
            dict(
                action="revise",
                reply="更换目标吗？",
                node_sources=[dict(node="a", sources=[1])],
            ),
            state,
            t,
        )
        domain.apply(state, t, d, {})
        assert node_library.view(state) == before and state["pending"]
        domain.apply(state, advance(state, cmd), None, {})
        assert "_pending_library" not in state
        if cmd == "cancel":
            assert node_library.view(state) == before
    assert set(node_library.view(state)) == {"a"}
    domain.apply(state, advance(state, "undo"), None, {})
    assert node_library.view(state) == before
    new = domain.Plan.model_validate(state["plan"])
    new.nodes[-1].title = "低音辨认"
    domain.install(state, new)
    assert not node_library.view(state)


def test_probes_skip_prior_ambiguous_and_long():
    state = create()
    state["history"][-1]["reply"] = "想一想。单弦也会停吗？"
    agent = model.Agent(state, advance(state))
    probe = call(
        "select_probe",
        causes=["节拍", "指法"],
        questions=[
            dict(question="单弦也会停吗?", yes=[0, 1]),
            dict(question="喜欢练习吗？", yes=[0.3, 0.3]),
            dict(question="连续练两分钟也会停吗？", yes=[0.1, 0.9], seconds=120),
            dict(question="只做右手动作也会停吗？", yes=[0.1, 0.9], seconds=10),
        ],
    )
    assert agent.run(None, probe)["question"] == "只做右手动作也会停吗？"
    assert "select_probe" not in agent.available()
    t = advance(state)
    decision, _ = agent.finish(
        dict(action="teach", reply="提前猜测原因。", suggestions=["诱导用户选这个"]),
        state,
        t,
    )
    domain.apply(state, t, decision, {})
    expected = "只做右手动作也会停吗？"
    assert decision.reply == expected and not decision.suggestions
    assert probes.pending(state, state["history"], "a") == expected
    assert probes.pending(state, state["history"], "b") is None
    assert "_probe" not in api.coach_view(state)["history"][-1]
    assert "指法" not in str(state["history"][-1])
    assert probes.pending(state, state["history"][:-1], "a") is None
    options = json.loads(probe["arguments"])
    options["questions"][0]["yes"] = [True, False]
    with pytest.raises(ValueError):
        probes.Options(**options)


def test_router_can_choose_probe_then_follow_actual_answer(monkeypatch):
    state = create()
    route = dict(
        intent="probe",
        probe=dict(
            causes=["手速", "节拍"],
            questions=[
                dict(question="降低速度后换弦还会停吗？", yes=[0.2, 0.9]),
                dict(question="练了很久吗？", yes=[0.5, 0.5]),
            ],
        ),
    )
    calls = scripted(
        monkeypatch,
        [
            dict(content=json.dumps(route)),
            dict(content=json.dumps(dict(action="teach", reply="先猜是手速。"))),
            dict(content=json.dumps(dict(intent="explain"))),
            dict(
                content=json.dumps(
                    dict(action="teach", reply="保持慢速，再只加一个动作。")
                )
            ),
        ],
    )
    for message in ["先问我一句区分原因", "降速后就不停了"]:
        t = advance(state, coach_loop=True, search=False)
        t.text = message
        d, _ = model.decide(state, t, {})
        domain.apply(state, t, d, {})
    assert state["history"][-2]["reply"] == "降低速度后换弦还会停吗？"
    follow = json.loads(calls[3]["messages"][1]["content"])
    assert follow["last_probe"] == state["history"][-2]["reply"]
    assert follow["message"] == "降速后就不停了"
    assert state["done"] == []


def test_topic_matching_and_domain_scoped_manuals():
    refs = [dict(title="同主题的二次转载", url="https://example.org/blog", summary="a")]
    result = node_library.match(
        node_library.Topics(topics=["pandas 分组统计", "休止符", "分组统计"]), refs
    )
    assert result[0]["sources"][0]["number"] == 2
    assert "pandas.pydata.org" in refs[1]["url"]
    assert result[1]["sources"][0]["number"] == 3
    assert not any("pydata" in x["url"] for x in result[2]["sources"])
    data = initial()
    data["plan"]["goal"] = "pandas 分析"
    data["plan"]["nodes"][0]["title"] = "分组统计"
    t = advance(domain.blank())
    t.text = "只要官方资料"
    materials = node_library.resolve(domain.Decision(**data), t, refs)
    assert materials["rhythm"][0]["host"] == "pandas.pydata.org"
