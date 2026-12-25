import json
from types import SimpleNamespace
import pytest
from atlas import skill_flow as flow
from test_agent import scripted, tool
from test_adaptive import turn, data
from test_discovery import add
from test_api import core as core


def test_agent_composes_once(core, monkeypatch):
    c, _ = core
    path = add(c, "pitch")
    calls = scripted(
        monkeypatch,
        [
            tool("compose_skills", steps=["compare_quantities", "defend_claim"]),
            dict(
                role="assistant",
                content=json.dumps(
                    dict(action="teach", reply="这两次分别调查了多少人？")
                ),
            ),
        ],
    )
    turn(
        c,
        path,
        0,
        "talk",
        text="支持率从40%升到60%，所以证明大家都喜欢。",
        search=False,
    )
    proposal = data(calls[0])["teaching_skill"]["flow"]
    assert [a["action"] for a in proposal["steps"]][:2] == [
        "compare_quantities",
        "defend_claim",
    ]
    assert any(t["function"]["name"] == "compose_skills" for t in calls[0]["tools"])
    assert not any(t["function"]["name"] == "compose_skills" for t in calls[1]["tools"])
    assert "分母" in calls[1]["messages"][-1]["content"]


def test_continue_only_with_current_utterance(core, monkeypatch):
    c, _ = core
    p = add(c, "pitch")

    def teach(reply):
        return dict(
            role="assistant", content=json.dumps(dict(action="teach", reply=reply))
        )

    calls = scripted(
        monkeypatch,
        [
            tool("compose_skills", steps=["compare_quantities", "defend_claim"]),
            teach("两组各有多少人？"),
            tool(
                "compose_skills",
                signal="ready",
                quote="各有五人",
                steps=["defend_claim", "teach_back"],
            ),
            teach("五人的观察能推到所有学生吗？"),
            tool(
                "compose_skills",
                signal="stuck",
                quote="卡住了",
                steps=["contrast", "scaffold"],
            ),
            teach("先对比全校学生和参加测试的学生。"),
        ],
    )
    for i, text in enumerate(
        ["样本支持率提高了。", "各有五人。", "我卡住了，能换个方法吗？"]
    ):
        s = turn(c, p, i, "talk", text=text, search=False)
        assert "_lesson_path" not in str(s)
        assert not s["done"] and not s["mastery"]
    assert data(calls[2])["teaching_skill"]["flow"]["previous"]["remaining"] == [
        "defend_claim"
    ]
    assert (
        data(calls[4])["teaching_skill"]["flow"]["previous"]["attempted"]
        == "defend_claim"
    )


@pytest.mark.parametrize(
    "text,quote,signal,step",
    [
        ("五人", "六人", "ready", "defend_claim"),
        ("我懂了", "我懂了", "ready", "defend_claim"),
        ("只有五人", "只有五人", "ready", "transfer"),
        ("不知道", "不知道", "stuck", "compare_quantities"),
    ],
)
def test_unsubstantiated_progress(text, quote, signal, step):
    policy = plan([])
    policy["previous"] = dict(
        attempted="compare_quantities", remaining=["defend_claim"], focus=None
    )
    with pytest.raises(ValueError):
        flow.compile_steps(
            policy, flow.Compose(steps=[step], signal=signal, quote=quote), text
        )


def test_invalidation_and_actual_repetition():
    row = dict(id="x", _lesson_path=dict(node="n", scope="s", actions=["teach_back"]))
    state = dict(scopes={"n": "s"}, history=[row])
    assert flow.previous_plan(state, "n", [])
    assert not flow.previous_plan(state, "m", [])
    assert not flow.previous_plan(dict(state, scopes={"n": "new"}), "n", [])
    assert not flow.previous_plan(dict(state, _evidence_visibility={"x": {}}), "n", [])
    assert not flow.previous_plan(dict(state, history=[row, dict(id="b")]), "n", [])
    ex = dict(path=[dict(answer="两组不同。", strategy="contrast")])
    assert flow.compare_attempt(ex, "两组不同")["next_actions"][0] == "scaffold"
    assert not flow.compare_attempt(ex, "两组来自不同学校")["repeated"]


def plan(results, command="talk", text="继续", scope="v1"):
    state = dict(
        scopes={"x": scope},
        history=[
            dict(
                id=str(i),
                scope="v1",
                node="x",
                outcome=result,
                marks=[dict(title="单位", result="missing")],
            )
            for i, result in enumerate(results)
        ],
    )
    return flow.prepare(
        state,
        SimpleNamespace(command=command, text=text, hint_level=2),
        dict(id="x", lesson=dict(criteria=["读数", "单位"])),
        dict(methods=["paper"]),
        {},
    )


def test_situation_overrides_prior():
    retry = plan(["retry", "retry"])
    assert retry["focus"] == "单位"
    assert retry["steps"][0]["action"] == "contrast"
    assert plan(["retry", "retry"], scope="v2")["reason"] == "baseline"
    assert plan(["retry", "assisted"])["reason"] == "independent_retry"
    assert plan(["assisted"], text="先解释")["steps"][0]["action"] == "scaffold"
    assert plan(["pass"], command="hint")["required"] == "scaffold"
    assert plan(["pass"], command="submit")["required"] == "verify"


@pytest.mark.parametrize(
    "steps,criterion",
    [
        (["transfer", "observe"], None),
        (["contrast", "contrast"], 0),
        (["verify"], 1),
        (["observe"], 2),
    ],
)
def test_unsupported_plan(steps, criterion):
    with pytest.raises(ValueError):
        flow.compile_steps(plan([]), flow.Compose(steps=steps, criterion=criterion))


def test_hint_takes_priority_over_calculator():
    hint = plan([], text="我算出从30%到40%是增加10%，卡住了，能用其他数字给点提示吗？")
    assert hint["hint_only"] and "quantity_check" not in hint
    assert "isolate_variable" not in hint["allowed"]
    compare = plan([], text="从30%到40%，增加10%对吗？")
    assert compare["quantity_check"]["delta_points"] == "10"
    assert compare["quantity_check"]["relative_percent"] == "33.3333"
    assert flow.quantity_check("0％升至10％")["relative_percent"] is None
    assert flow.quantity_check("25.5%降至20%")["delta_points"] == "-5.5"
    assert flow.quantity_check("3%到4% 和 1%到2%") is None
    assert flow.quantity_check("-3%到4%") is None
    assert flow.quantity_check("40%的人认为能减少60%") is None


def test_same_origin_not_same_participants():
    ctx = plan([], text="两组各问了五人，都来自同一寝室。")
    assert ctx["sample_limits"]
    flow.validate_comparison(ctx, "这两组是否为同一批人？")
    for line in ("也就是同一批人。", "合计十人。"):
        with pytest.raises(ValueError):
            flow.validate_comparison(ctx, line)
    assert not flow.sample_limits("两组没有重叠。")
    assert plan([], text="先核对数据，再质疑证据。")["combine_requested"]
    assert "combine_requested" not in plan([], text="先休息然后再聊吧。")
