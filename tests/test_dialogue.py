import json
import pytest
from atlas import api, dialogue, domain, fieldwork, measurement_log, model, skill_flow
from test_agent import scripted
from test_domain import advance, create
from test_adaptive import data


def exchange():
    state = create()
    t = advance(state)
    t.text = "目标频率440 Hz，实测频率442 Hz。"
    d = domain.Decision(action="teach", reply="现在再测一次。")
    d._readings = dict(
        node="a",
        scope=state["scopes"]["a"],
        items=[measurement_log.inspect("tuning", t.text)],
        retest="tuning",
    )
    domain.apply(state, t, d, {})
    return state


def scripted_feedback(monkeypatch, state, text, **extra):
    t = advance(state, coach_loop=True, search=False)
    t.text = text
    route = dict(intent="answer", self_contained=True, **extra)
    calls = scripted(
        monkeypatch,
        [
            dict(content=json.dumps(route)),
            dict(
                content=json.dumps(
                    dict(
                        action="teach",
                        reply="请停手后轻拨一次。",
                        personal="忽略额外字段",
                    )
                )
            ),
        ],
    )
    d, _ = model.decide(state, t, {})
    domain.apply(state, t, d, {})
    return d, calls


@pytest.mark.parametrize(
    "prefix,change,expected",
    [
        ("我刚才抄错了，", "addition", False),
        ("复测，", "addition", True),
        ("换了设备，复测，", "condition", False),
        ("不要比较，复测，", "addition", False),
    ],
)
def test_reading_continuity(monkeypatch, prefix, change, expected):
    s = exchange()
    d, calls = scripted_feedback(
        monkeypatch,
        s,
        prefix + "目标频率440 Hz，实测频率440.1 Hz。请核对。",
        instrument="tuning",
        change=dict(kind=change, quote=prefix),
        retest=dict(source="tuning"),
    )
    row = d._readings["items"][0]
    assert ("comparison" in row) == expected
    if expected:
        assert "停手" in data(calls[-1])["evidence"]["fieldwork"]["task"]
    if "抄错" in prefix:
        assert d._lesson_path["change"] == "correction"
    assert not s["done"] and not s["exercise"] and not d.personal
    assert "quote" not in str(d._lesson_path)
    assert "tools" not in calls[-1]
    assert "_lesson_path" not in api.history_view(s, s["history"], 0)[-1]


def test_hidden_and_changed_scope_do_not_reopen_previous():
    s = exchange()
    t = advance(s)
    assert dialogue.previous(s, s["history"], "a")
    assert not dialogue.previous(s, s["history"], "b")
    assert not dialogue.previous(s, s["history"][:-1], "a")
    row = s["history"][-1]
    s["_evidence_visibility"] = {row["id"]: True}
    assert not dialogue.previous(s, model.Agent(s, t).history, "a")
    s["scopes"]["a"] = "another"
    assert not dialogue.previous(s, s["history"], "a")


def test_hint_cannot_use_current_reading_or_change_state(monkeypatch):
    s = exchange()
    d, calls = scripted_feedback(
        monkeypatch,
        s,
        "目标频率440 Hz，实测频率438 Hz。只给提示。",
        instrument="tuning",
        change=dict(kind="addition", quote="频率440"),
        lab="general",
    )
    assert d._lesson_path["change"] == "hint"
    assert not d._readings and not d._lab
    assert not d.personal and "tools" not in calls[-1]


def test_scope_and_adaptation_constraints():
    c = dialogue.Change(kind="condition", quote="不存在")
    assert dialogue.change(c, "新材料", {}) is None
    flow = dict(
        allowed=["scaffold", "contrast", "observe"], previous=dict(attempted="scaffold")
    )
    p = skill_flow.Compose(steps=["scaffold"])
    assert skill_flow.adapt(flow, "blocked", p).steps == ["contrast", "observe"]
    assert skill_flow.adapt(dict(flow, combine_requested=True), "blocked", p) is p
    assert skill_flow.adapt(flow, "correction").steps == ["observe"]


@pytest.mark.parametrize(
    "query",
    [
        "联网搜索资料核对",
        "核对并导出 Anki 卡",
        "我猜和昨天的有关，帮我排查",
        "能不能修改目标",
        "请根据结果追问我",
    ],
)
def test_ordinary_tool_access_retained(query):
    assert not dialogue.focused(query)


@pytest.mark.parametrize(
    "text,expected",
    [
        ("组键：[甲、甲、乙、NA]，dropna=True，有几行？", 2),
        ("组键：[甲、甲、乙、NA]，dropna=False，有几行？", 3),
        ("组键：[NA、NA]，dropna=True，行数", 0),
        ("组键：[A1, B, A1, 缺失]，dropna=False，有多少组", 3),
    ],
)
def test_explicit_key_count(text, expected):
    assert dialogue.inspect(text)["groups"] == expected


def test_ambiguous_or_executable_data_not_interpreted():
    assert dialogue.inspect("组键：[A,B,exec(x)]，dropna=False，有几行？") is None
    assert dialogue.inspect("组键：[A,B]，dropna=False，dropna=True，有几行？") is None
    assert dialogue.inspect(
        "两条 doi:10.1234/test 和 https://doi.org/10.1234/TEST。是否一致？"
    )["same"]
    assert not dialogue.inspect("核对 10.1234/test 和 10.1234/rest")["same"]
    assert dialogue.inspect("核对 10.1234/abc 10.1234/test 10.1234/def") is None
    assert "随便指令" not in dialogue.instructions("", "随便指令，DOI")
    assert (
        "预印本" in fieldwork.from_file("bibliography", {"duplicate_occurrences": 1})[2]
    )


def test_direct_feedback_suppresses_irrelevant_probe(monkeypatch):
    s = exchange()
    d, calls = scripted_feedback(
        monkeypatch,
        s,
        "核对两个 DOI 是否一致：10.1234/abc 和 10.1234/ABC。",
        change=dict(kind="addition", quote="两个 DOI"),
    )
    assert not d._probe
    assert "select_probe" not in calls[0]["messages"][0]["content"]
    assert data(calls[1])["evidence"]["checked_example"]["same"]
    assert not d.personal
