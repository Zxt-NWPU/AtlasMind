import json
import pytest

from atlas import api, domain, handbook, instruments, measurement_log, media, model
from test_agent import scripted, tool
from test_adaptive import data
from test_domain import advance, create

MIXED = "TP=37，FP=8，FN=11。讲了120个词，用时45秒。核对 F1 和语速，生成一张 Anki 卡。"
ROUTE = dict(
    intent="answer",
    instrument="classification",
    also_measure=["speech_pace", "classification"],
    reference="confusion",
    inspect_attempts=True,
    compose={"steps": ["compare_quantities", "observe"]},
)


def test_router_multi_tool(monkeypatch):
    state = create()
    t = advance(state, coach_loop=True, thinking=True, search=False)
    t.text = MIXED
    calls = scripted(
        monkeypatch,
        [
            dict(content=json.dumps(ROUTE)),
            tool(
                "draft_cards", cards=[{"front": "漏报影响什么？", "back": "影响召回率"}]
            ),
            dict(content='{"action":"teach","reply":"79.57%，160 词/分钟。"}'),
        ],
    )
    d, _ = model.decide(state, t, {})
    routed = data(calls[1])["coaching_pass"]
    assert routed["measurement"]["value"] == "79.57"
    assert routed["other_measurements"]["speech_pace"]["value"] == "160"
    assert "attempts" in routed and "reference" in routed and "plan" in routed
    assert "confusion" not in data(calls[1])["references"]
    assert "measure" not in {x["function"]["name"] for x in calls[1]["tools"]}
    domain.apply(state, t, d, {})
    row = state["history"][-1]
    public = api.history_view(state, [row], 0)[0]
    assert (
        "_readings" not in public and public["kit"]["cards"][0]["back"] == "影响召回率"
    )
    assert [r["value"] for r in public["readings"]] == ["79.57%", "160词/分钟"]
    t = advance(state, search=False)
    t.text = "这次讲了120个词，用时60秒，请与上次对照。"
    calls = scripted(
        monkeypatch,
        [
            tool("measure", method="speech_pace"),
            dict(content='{"action":"teach","reply":"对照录音看看在哪儿加了停顿。"}'),
        ],
    )
    d, _ = model.decide(state, t, {})
    domain.apply(state, t, d, {})
    newer = state["history"][-1]
    assert measurement_log.visible(state, newer, set())[0]["pair"]["previous"] == "160"
    assert "pair" not in measurement_log.visible(state, newer, {row["id"]})[0]
    state["scopes"][state["current"]] = "reset"
    assert not measurement_log.visible(state, newer, set())
    assert not measurement_log.prior(
        state, state["history"], d._readings["items"][0], "上次"
    )


@pytest.mark.parametrize(
    "name,before,after",
    [
        (
            "beat_gap",
            "目标120 BPM，点击时刻（毫秒）：0,500,1030",
            "目标90 BPM，点击时刻（毫秒）：0,500,1030",
        ),
        ("classification", "TP=37，FP=8，FN=11", "TP=37，FP=8，FN=10"),
        ("speech_pace", "讲了120个词，用时45秒", "讲了90个词，用时45秒"),
        ("contrast_ratio", "文字 #777777，背景 #FFFFFF", "文字 #777777，背景 #FAFAFA"),
        ("tuning", "目标频率440 Hz，实测频率442 Hz", "目标频率441 Hz，实测频率442 Hz"),
    ],
)
def test_reference_change(name, before, after):
    assert not measurement_log.compare(
        measurement_log.inspect(name, after), measurement_log.inspect(name, before)
    )


@pytest.mark.parametrize(
    "bad",
    [
        "TP=0，FP=0，FN=0",
        "TP=2，FP=2，FN=0.5",
        "TP=1，FP=1，FN=3，FN=6",
        "讲了12个词，用时0秒",
        "讲了120个词，用时45秒，只给提示",
    ],
)
def test_no_fake_numbers(bad):
    assert not instruments.candidates(bad)


@pytest.mark.parametrize(
    "key,word",
    [
        ("trial_flow", "失访率"),
        ("pacing", "语速"),
        ("rests", "休止符"),
        ("delayed", "延迟复测"),
        ("confusion", "漏报"),
        ("parametrize", "参数化测试"),
        ("hit_target", "误触"),
    ],
)
def test_subjects(key, word):
    assert key in handbook.recommend("", word)


def test_complete_both_before_export(monkeypatch):
    state = create()
    t = advance(state, search=False)
    t.text = "TP=40，FP=8，FN=8。讲了120个词，用时60秒。复测两个指标，明晚8点复习10分钟，导出日历。"
    calls = scripted(
        monkeypatch,
        [
            tool("measure", method="classification"),
            dict(content='{"action":"teach","reply":"已完成。"}'),
            tool("measure", method="speech_pace"),
            tool(
                "draft_schedule",
                sessions=[dict(day=1, clock="20:00", title="练习表达")],
            ),
            dict(content='{"action":"teach","reply":"两项已核对。"}'),
        ],
    )
    d, _ = model.decide(state, t, {})
    assert len(d._readings["items"]) == 2
    assert [
        "draft_schedule" in {x["function"]["name"] for x in c["tools"]} for c in calls
    ] == [False, False, False, True, False]
    assert not instruments.candidates("讲了120个词，用时60秒，另一段录音2分钟")


def test_existing_and_new_pages():
    body = '<h2>主任务</h2><small style="font-size:8px">注意分母</small><script>alert(1)</script>'
    html = media.document(body)
    assert (
        "<small" not in html and "font-size:8px" not in html and "<script" not in html
    )
    assert "<details><summary>补充说明</summary>注意分母</details>" in html
    assert "<small>" in media.document(body, "请用小字")
    assert "<small>" not in media.document(body, "不要使用小字")
    legacy = media.document(body, "使用小字")
    state = create()
    row = dict(id="a", artifact=dict(kind="html", content=legacy), user="做个页面")
    output = api.history_view(state, [row], 0)[0]
    assert (
        "<small>" not in output["artifact"]["content"]
        and row["artifact"]["content"] == legacy
    )
    with pytest.raises(ValueError):
        domain.Decision(action="teach", reply="测试", readings=[])
