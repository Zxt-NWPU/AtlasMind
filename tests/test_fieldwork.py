"""The same engine is used in planner-selected, direct-tool, and MCP paths."""

import json

import pytest
from atlas import api, domain, fieldwork, instruments, model, practice_files, retest
from test_agent import scripted, tool
from test_domain import advance, create
from test_adaptive import data

TUNING = (
    "第一次：目标频率440 Hz，实测频率442 Hz。\n第二次：目标频率440 Hz，实测频率439 Hz。"
)
MIXED = "第一次：TP=37，FP=8，FN=11。讲了120个词，用时45秒。\n第二次：TP=40，FP=8，FN=8。讲了120个词，用时60秒。"
FINAL = dict(content='{"action":"teach","reply":"请回传新记录。"}')


def route(**kw):
    return dict(content=json.dumps(dict(intent="practice", **kw)))


def test_inline_and_followup(monkeypatch):
    s = create()
    t = advance(s, coach_loop=True, search=False)
    t.text = TUNING + "我应该怎么练？"
    calls = scripted(monkeypatch, [route(retest=dict(source="tuning")), FINAL])
    d, _ = model.decide(s, t, {})
    planned = data(calls[1])["coaching_pass"]
    assert "方向相反" in planned["fieldwork"]["observation"]
    assert planned["measurement"]["pair"]["previous"] == "7.85"
    assert planned["measurement"]["pair"]["current"] == "-3.94"
    assert planned["measurement"]["pair"]["delta"] == "-11.79"
    assert d._lesson_path["actions"][0] == "contrast"
    assert "edit_graph" not in {x["function"]["name"] for x in calls[1]["tools"]}
    domain.apply(s, t, d, {})
    first = s["history"][-1]
    assert first["_readings"]["retest"] == "tuning"
    rendered = api.history_view(s, [first], 0)[0]
    assert rendered["readings"][0]["pair"]["previous"] == "7.85"
    assert "_readings" not in rendered
    t = advance(s, search=False)
    t.text = "目标频率440 Hz，实测频率440 Hz。"
    calls = scripted(
        monkeypatch,
        [tool("measure", method="tuning"), tool("plan_retest", source="tuning"), FINAL],
    )
    d, _ = model.decide(s, t, {})
    pair = json.loads(calls[1]["messages"][-1]["content"])["pair"]
    assert (pair["previous"], pair["current"]) == ("-3.94", "0")
    assert d._lesson_path["actions"][0] == "teach_back"
    assert not s["done"] and not s["exercise"]
    assert retest.follow_method(s, s["history"], "b", t.text) is None
    assert retest.follow_method(s, s["history"][:-1], "a", t.text) is None
    s["scopes"]["a"] = "changed"
    assert retest.follow_method(s, s["history"], "a", t.text) is None


@pytest.mark.parametrize(
    "text",
    [
        TUNING.replace("440 Hz", "441 Hz", 1),
        TUNING + "第三次：目标440 Hz，实测441 Hz。",
        TUNING + "我说错了",
        TUNING + "不要算，先给提示",
        TUNING.replace("第二次", "第一次"),
        TUNING.replace("第二次", "这次"),
        TUNING.replace("439 Hz", "439 秒"),
        MIXED.replace("120个词", "100个词", 1),
        MIXED.replace("FN=11", "FN=10"),
        MIXED.replace("FN=11", "FN=10，FN=11"),
        MIXED + "换了另一个设备",
        "第一次：讲了120个词，用时30秒。\n第二次：讲了120个词，用时0秒。",
        "上次：试用100人，愿意付费20人，实际付费5人。这次：试用101人，愿意付费20人，实际付费6人。",
    ],
)
def test_incompatible_records_do_not_publish_a_partial_pair(text):
    with pytest.raises(ValueError):
        retest.trial_results(text)


def test_different_beat_counts_do_not_share_a_maximum():
    with pytest.raises(ValueError):
        retest.trial_results(
            "第一次：目标120BPM，点击时刻（毫秒）：0,500,1000。第二次：目标120BPM，点击时刻（毫秒）：0,500,1000,1530。"
        )


@pytest.mark.parametrize("key", sorted(instruments.REGISTRY))
def test_shared_workshop(key):
    example = instruments.REGISTRY[key].example
    task = fieldwork.for_client(example, fieldwork.Request(source=key))
    assert task["url"].startswith("https://") and task["task"] and task["boundary"]
    assert task["skills"][0]["name"] == task["steps"][0]
    assert task["comparison"] is None
    if key != "paired_gain":
        result = retest.trial_results(f"第一次：{example}\n第二次：{example}")
        assert result[key]["delta"] == "0"


def test_mixed_metrics_then_both_files(monkeypatch):
    state = create()
    t = advance(state, coach_loop=True, search=False)
    t.text = MIXED + "两项都核对，请制作一张 Anki 卡并安排明晚8点复习10分钟，导出日历。"
    calls = scripted(
        monkeypatch,
        [
            route(
                instrument="classification",
                retest=dict(source="speech_pace", approach="scaffold"),
            ),
            tool(
                "draft_cards",
                cards=[dict(front="怎样定位停顿？", back="先找出听不清的一句。")],
            ),
            tool(
                "draft_schedule",
                sessions=[
                    dict(title="复听同一段录音", day=1, clock="20:00", minutes=10)
                ],
            ),
            FINAL,
        ],
    )
    d, _ = model.decide(state, t, {})
    payload = data(calls[1])["coaching_pass"]
    assert payload["measurement"]["pair"]["delta_unit"] == "个百分点"
    assert payload["other_measurements"]["speech_pace"]["pair"]["delta"] == "-40"
    assert payload["fieldwork"]["plan"]["steps"][0]["action"] == "scaffold"
    assert len(d._readings["items"]) == 2
    assert set(d._kit["items"]) == {"sessions", "cards"}
    assert d._readings["retest"] == "speech_pace"


def test_explicit_node_does_not_pollute_current(monkeypatch):
    state = create()
    t = advance(state, search=False, topic_node="b")
    t.text = "目标440 Hz，实测442 Hz，带我练习"
    scripted(
        monkeypatch,
        [tool("measure", method="tuning"), tool("plan_retest", source="tuning"), FINAL],
    )
    d, _ = model.decide(state, t, {})
    assert state["current"] == "a"
    for marker in [d._readings, d._lesson_path]:
        assert marker["node"] == "b" and marker["scope"] == state["scopes"]["b"]


@pytest.mark.parametrize(
    "key,report,expected",
    [
        (
            "recording",
            practice_files.label_report("0\t0\n0.5\t0.5\n1.2\t1.2"),
            "第 2 个",
        ),
        (
            "bibliography",
            practice_files.bibliography(
                json.dumps(
                    [dict(title="私密题名", type="article", DOI="10.1234/alpha")] * 2
                )
            ),
            "重复",
        ),
        (
            "bibliography",
            practice_files.bibliography('[{"title":"私密题名","type":"article"}]'),
            "未识别",
        ),
        ("meter", dict(checked=0, differences=0, note="时值"), "没有可核对"),
        (
            "meter",
            dict(
                checked=1,
                differences=1,
                examples=[dict(part=1, bar_index=3, expected="4", observed="3")],
                note="时值",
            ),
            "第 3 小节",
        ),
    ],
)
def test_file_only_from_existing_report(monkeypatch, key, report, expected):
    state = create()
    t = advance(state, coach_loop=True, search=False)
    t.text = "请根据附件安排一次小练习。"
    calls = scripted(monkeypatch, [route(retest=dict(source="file_1")), FINAL])
    d, _ = model.decide(
        state,
        t,
        {},
        attachment=dict(name="sample", practice_tool=key, excerpt=json.dumps(report)),
    )
    assert "私密题名" not in calls[0]["messages"][1]["content"]
    task = data(calls[1])["coaching_pass"]["fieldwork"]
    assert expected in task["observation"]
    assert "私密题名" not in str(task) and d._lesson_path and not d._readings


def test_reject_synthetic_measurement_and_prompt_override(monkeypatch):
    state = create()
    t = advance(state, search=False)
    t.text = "目标440 Hz，实测442 Hz。"
    calls = scripted(
        monkeypatch,
        [
            tool("plan_retest", source="tuning"),
            tool("measure", method="tuning"),
            tool("plan_retest", source="tuning", value=9),
            tool("plan_retest", source="file_1"),
            tool("plan_retest", source="tuning"),
            FINAL,
        ],
    )
    d, _ = model.decide(state, t, {})
    for i in [1, 3, 4]:
        assert "error" in json.loads(calls[i]["messages"][-1]["content"])
    assert d._readings["items"][0]["result"]["value"] == "7.85"
    assert "plan_retest" not in {x["function"]["name"] for x in calls[0]["tools"]}
