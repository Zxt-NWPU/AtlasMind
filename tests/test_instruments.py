import os
import json
import sys
import asyncio
from decimal import Decimal
from pathlib import Path
import pytest
from atlas import instruments as tools, model
from experiments.coach_bench.run import CASES, prompt, grade
from test_agent import scripted, tool
from test_adaptive import data
from test_domain import create, advance


@pytest.mark.parametrize("case", CASES, ids=[r[0] for r in CASES])
def test_calculation_matches_independent_answer(case):
    text = prompt(case)
    (chosen,) = tools.candidates(text)
    result = tools.measure(chosen, text)
    assert Decimal(result["value"]) == Decimal(case[3]) and result["unit"] == case[4]
    assert grade(case, result["value"] + result["unit"])["value"]


@pytest.mark.parametrize(
    "text",
    [
        "试用0人，愿意付费0人，实际付费0人",
        "试用 10 人，愿意付费 5 人，实际付费 11 人",
        "实验组从50分到55分，更正为65分，对照组从50分到51分",
        "目标120BPM，点击时刻（毫秒）：0,230,230",
        "目标120BPM，点击时刻（毫秒）：0,230,330,450.3",
        "目标120BPM，点击时刻（毫秒）：0,230,310,-1",
        "实际付费7人",
        "试用 8 人，愿意付费 5 人，实际付费 3 人次。",
        "试用 8 人，愿意付费 5 人，实际付费 3 人。暂时不要直接告诉我结果。",
        "试用10人，愿意付费8人，实际付费5人。试用20人，愿意付费10人，实际付费6人。",
        "实验组从12分钟到14分钟，对照组从13分钟到14分钟",
    ],
)
def test_no_ambiguous_tool(text):
    assert not tools.candidates(text)


def test_no_write_no_invented_numbers(monkeypatch):
    s = create()
    t = advance(s, coach_loop=True, search=False)
    t.text = prompt(CASES[6])
    calls = scripted(
        monkeypatch,
        [
            dict(content='{"intent":"answer","instrument":"beat_gap"}'),
            dict(content='{"action":"teach","reply":"81 毫秒。"}'),
        ],
    )
    before = json.dumps(s)
    d, _ = model.decide(s, t, {})
    assert data(calls[1])["coaching_pass"]["measurement"]["gaps"] == [
        dict(start=3, end=4, direction="长")
    ]
    assert "measure" not in {x["function"]["name"] for x in calls[1]["tools"]}
    assert "81毫秒" in str(d._steps)
    assert json.dumps(s) == before
    t.text += "只给提示，别给答案"
    calls = scripted(
        monkeypatch,
        [
            dict(content='{"intent":"explain","instrument":"beat_gap"}'),
            dict(content='{"action":"teach","reply":"看看相邻时间差。"}'),
        ],
    )
    model.decide(s, t, {})
    assert "measurement" not in data(calls[1])["coaching_pass"]
    assert "measure" not in {x["function"]["name"] for x in calls[1]["tools"]}


def test_tool_can_be_chosen_after_planning(monkeypatch):
    s = create()
    t = advance(s, search=False)
    t.text = prompt(CASES[3])
    calls = scripted(
        monkeypatch,
        [
            tool("measure", method="conversion", paid=22),
            tool("measure", method="conversion"),
            dict(content='{"action":"teach","reply":"8.75%"}'),
        ],
    )
    model.decide(s, t, {})
    assert "error" in json.loads(calls[1]["messages"][-1]["content"])
    assert json.loads(calls[2]["messages"][-1]["content"])["numerator"] == 7


def test_mcp_transport():
    pytest.importorskip("mcp")
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    repo = Path(__file__).resolve().parents[1]

    async def test():
        params = StdioServerParameters(
            command=sys.executable,
            args=[str(repo / "services/teaching_mcp/server.py")],
            env={
                "PYTHONPATH": str(repo / "services/coach"),
                "PYTHONUTF8": "1",
                "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""),
            },
        )
        async with (
            stdio_client(params) as (read, write),
            ClientSession(read, write) as session,
        ):
            await session.initialize()
            assert {item.name for item in (await session.list_tools()).tools} == set(
                tools.REGISTRY
            ) | {
                "lesson_method",
                "practice_report",
                "public_reference",
                "anki_deck",
                "calendar_events",
                "inspect_record",
                "compare_readings",
                "match_resources",
                "select_probe",
                "compare_trials",
                "plan_retest",
            }
            prompts = {p.name for p in (await session.list_prompts()).prompts}
            assert {"coach_review", "review_changes", "follow_up"} == prompts
            links = await session.call_tool(
                "match_resources", dict(topics=["休止后的再进入"])
            )
            assert not links.isError and "www.w3.org" in str(links.content)
            probe = await session.call_tool(
                "select_probe",
                dict(
                    causes=["节拍", "换弦"],
                    questions=[
                        dict(question="单弦也会停吗？", yes=[0.9, 0.1]),
                        dict(question="喜欢这首曲子吗？", yes=[0.5, 0.5]),
                    ],
                ),
            )
            assert not probe.isError and "单弦也会停吗" in str(probe.content)
            frequencies = (
                "第一次：目标440 Hz，实测442 Hz。第二次：目标440 Hz，实测439 Hz。"
            )
            compared = await session.call_tool(
                "compare_trials", dict(record=frequencies)
            )
            assert not compared.isError and "-11.79" in str(compared.content)
            found = await session.call_tool("inspect_record", dict(record=frequencies))
            assert not found.isError and "compare_trials" in str(found.content)
            plan = await session.call_tool(
                "plan_retest", dict(record=frequencies, source="tuning")
            )
            assert not plan.isError and "方向相反" in str(plan.content)
            labels = await session.call_tool(
                "plan_retest",
                dict(source="audacity", record="0\t0\n0.5\t0.5\n1.2\t1.2"),
            )
            assert not labels.isError and "第 2 个" in str(labels.content)
            record = "TP=37，FP=8，FN=11。讲了120个词，用时45秒"
            report = await session.call_tool("inspect_record", dict(record=record))
            assert (
                not report.isError
                and "speech_pace" in str(report.content)
                and "classification" in str(report.content)
            )
            pair = await session.call_tool(
                "compare_readings",
                dict(
                    method="speech_pace",
                    previous=record,
                    current="讲了120个词，用时60秒",
                ),
            )
            assert not pair.isError and "160" in str(pair.content)
            refused = await session.call_tool(
                "compare_readings",
                dict(
                    method="speech_pace",
                    previous=record,
                    current="讲了90个词，用时60秒",
                ),
            )
            assert refused.isError
            result = await session.call_tool(
                "anki_deck", {"cards": [{"front": "边界？", "back": "空列表"}]}
            )
            assert not result.isError and "空列表" in str(result.content)
            result = await session.call_tool(
                "calendar_events",
                {"sessions": [{"title": "换例", "day": 1, "clock": "19:00"}]},
            )
            assert not result.isError and "BEGIN:VEVENT" in str(result.content)
            result = await session.call_tool("lesson_method", {"topic": "钢琴调音"})
            assert not result.isError and "调音" in str(result.content)
            result = await session.call_tool(
                "practice_report",
                {"kind": "audacity", "content": "0\t0\ta\n0.45\t0.45\tb\n1\t1\tc"},
            )
            assert not result.isError and "550" in str(result.content)
            assert (await session.list_prompts()).prompts
            assert (await session.list_resources()).resources
            directory = await session.read_resource("atlasmind://teaching/remote")
            topics = json.loads(directory.contents[0].text)
            assert set(topics) == {"deepwiki", "context7", "cloudflare"}
            assert (
                topics["context7"]["topics"]["pandas_group"]["request"]["libraryId"]
                == "/pandas-dev/pandas"
            )
            for key, item in tools.REGISTRY.items():
                result = await session.call_tool(key, {"record": item.example})
                assert not result.isError
                assert json.loads(result.content[0].text) == tools.measure(
                    key, item.example
                )
            assert (
                await session.call_tool("conversion", {"record": "没有数据"})
            ).isError

    asyncio.run(test())
