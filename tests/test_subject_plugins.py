import base64
import json
from collections import Counter

import pytest
from fastapi import HTTPException

from atlas import (
    domain,
    handbook,
    instruments,
    media,
    model,
    practice_files,
    public_sources,
    skill_flow,
)
from test_agent import scripted, tool
from test_domain import create, advance
from test_adaptive import data
from test_api import core as core


def test_handbook():
    assert len(handbook.CARDS) == 45
    counts = Counter(c.field for c in handbook.CARDS.values())
    assert counts["音乐"] == 10 and len(counts) == 7
    for key, c in handbook.CARDS.items():
        assert c.url.startswith("https://") and c.method in skill_flow.ACTIONS
        assert handbook.open_card(key, "transfer")["action"] == c.transfer
        assert (
            c.evidence
            and c.practice
            and "不给当前答案" in handbook.open_card(key, "hint")["action"]
        )


@pytest.mark.parametrize(
    "msg,key",
    [
        ("钢琴左右手不协调", "coordination"),
        ("调音器显示的音分怎么看", "tuning"),
        ("三和弦转位", "triad"),
        ("怎么核对参考文献 DOI", "bibliography"),
        ("单元测试边界条件怎么找", "testing"),
        ("汇报如何改写", "explain"),
        ("隔天复习计划", "spacing"),
        ("怎么看森林图", "effect"),
        ("如何用 C# 异步 await", "await"),
    ],
)
def test_relevance(msg, key):
    assert handbook.recommend("创业答辩", msg)[0] == key


def test_scope_change_and_composition(monkeypatch):
    state = create()
    t = advance(state, search=False)
    t.text = "我在练钢琴左右手合奏，请给个练法和参考资料"
    calls = scripted(
        monkeypatch,
        [
            tool("read_reference", key="coordination"),
            tool("compose_skills", steps=["isolate_variable", "observe"]),
            dict(content='{"action":"teach","reply":"先分别弹，再试同一位置。[1]"}'),
        ],
    )
    d, refs = model.decide(state, t, {})
    assert "右手动作" not in calls[0]["messages"][0]["content"]
    assert "uke" not in data(calls[0])["teaching_skill"]["methods"]
    assert refs[0]["url"] == handbook.PULSE
    assert d._lesson_path["actions"] == ["isolate_variable", "observe"]
    domain.apply(state, t, d, {})
    assert skill_flow.previous_plan(state, state["current"], [])["remaining"] == [
        "observe"
    ]
    state["scopes"][state["current"]] = "new"
    assert skill_flow.previous_plan(state, state["current"], []) is None


def test_reference_is_bound(monkeypatch):
    state = create()
    t = advance(state, search=False)
    t.text = "来看看我的调音器读数"
    events = scripted(
        monkeypatch,
        [
            tool("read_reference", key="learn"),
            tool("read_reference", key="tuning", url="https://example.com/"),
            dict(content='{"action":"teach","reply":"请给一个基准频率。"}'),
        ],
    )
    d, refs = model.decide(state, t, {})
    for call in events[1:]:
        assert "error" in json.loads(call["messages"][-1]["content"])
    assert not refs and not d._steps


@pytest.mark.parametrize(
    "msg,key,arg",
    [
        ("请只查微软文档 C# async await 我的草稿是私人信息", "learn", "csharp_async"),
        ("请只查 Crossref DOI 10.1038/nature12373", "crossref", "10.1038/nature12373"),
        ("请只查PyPI：httpx的发行版", "pypi", "httpx"),
    ],
)
def test_exclusive_queries(monkeypatch, msg, key, arg):
    seen = []

    def fake(k, q):
        seen.append((k, q))
        return [dict(url="https://example.org/source", title="文档", summary="摘要")]

    monkeypatch.setattr(public_sources, "lookup", fake)
    state = create()
    t = advance(state)
    t.text = msg
    calls = scripted(
        monkeypatch, [dict(content='{"action":"teach","reply":"核对资料[1]。"}')]
    )
    _, refs = model.decide(state, t, {})
    assert seen == [(key, arg)] and refs[0]["title"] == "文档"
    assert "requested_source" in data(calls[0])
    assert {"web_search", "read_reference"}.isdisjoint(
        x["function"]["name"] for x in calls[0]["tools"]
    )


def test_failure_never_invents_citation(monkeypatch):
    monkeypatch.setattr(public_sources, "lookup", lambda *args: [])
    state = create()
    t = advance(state)
    t.text = "请只查微软文档 Excel 透视表"
    calls = scripted(
        monkeypatch, [dict(content='{"action":"teach","reply":"暂时无法核对。"}')]
    )
    d, refs = model.decide(state, t, {})
    assert not refs and data(calls[0])["requested_source"]["error"]
    assert "暂未查到" in d._steps[0]
    assert not public_sources.offers("不联网，查 PyPI httpx")
    assert not public_sources.offers("核对 DOI 10.1200/abc 和 10.1300/def")
    assert not public_sources.learn_rows(
        {
            "results": [
                dict(
                    title="x", contentUrl="https://learn.microsoft.com.other.invalid/a"
                )
            ]
        }
    )
    assert public_sources.lookup("learn", "not_allowed") == []


@pytest.mark.parametrize(
    "record,value",
    [
        ("目标440 Hz，实测442 Hz。", "7.85"),
        ("目标440 Hz，实测220 Hz。", "-1200"),
        ("优化前耗时120毫秒，优化后耗时90毫秒。", "25"),
        ("优化前20ms，优化后30ms。", "-50"),
    ],
)
def test_measurements(record, value):
    (key,) = instruments.candidates(record)
    assert instruments.measure(key, record)["value"] == value


def record(name, body):
    return domain.Upload(name=name, data=base64.b64encode(body.encode()).decode())


SCORE = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE score-partwise PUBLIC "-//Recordare//DTD MusicXML 4.0 Partwise//EN" "http://www.musicxml.org/dtds/partwise.dtd">
<score-partwise><part id="P1">
<measure number="1"><attributes><divisions>2</divisions><time><beats>4</beats><beat-type>4</beat-type></time></attributes>
<note><rest/><duration>8</duration></note><backup><duration>8</duration></backup><note><rest/><duration>8</duration></note>
</measure>
<measure number="2"><note><rest/><duration>4</duration></note></measure>
<measure number="3" implicit="yes"><note><rest/><duration>1</duration></note></measure>
</part></score-partwise>"""


def test_musicxml_summary(core, monkeypatch):
    client, url = core

    def inspect(s, t, p, attachment):
        report = json.loads(attachment["excerpt"])
        assert (report["checked"], report["skipped"], report["differences"]) == (
            2,
            1,
            1,
        )
        assert report["examples"] == [
            dict(part=1, bar_index=2, expected="4", observed="2")
        ]
        assert "DOCTYPE" not in str(attachment)
        return domain.Decision(action="ask", reply="第二小节是否有意缩短？"), []

    monkeypatch.setattr(model, "decide", inspect)
    response = client.post(
        url + "/turn",
        json=dict(
            revision=0,
            request_id="mus",
            file=record("练习.musicxml", SCORE).model_dump(),
        ),
    )
    assert response.status_code == 200, response.text
    assert client.get(url + "/assets/mus").content == SCORE.encode()


def test_zotero_no_note_leak():
    text = json.dumps(
        [
            dict(type="book", title="A", note="PRIVATE", DOI="10.1234/ABC"),
            dict(type="book", title="B", DOI="https://doi.org/10.1234/abc"),
            dict(type="book", title="C"),
        ]
    )
    report = practice_files.bibliography(text)
    assert report["duplicate_occurrences"] == 1 and report["unresolved"] == 1
    assert "PRIVATE" not in media.inspect(record("文献.json", text))[0]["excerpt"]


def test_audacity():
    t = advance(create())
    t.text = "请核对 Audacity 点标签"
    t.files = [record("拍点.txt", "0\t0\t私人\n0.5\t0.5\tb\n1.08\t1.08\tc")]
    info, _ = media.prepare(t)[0]
    assert "私人" not in info["excerpt"]
    assert json.loads(info["excerpt"])["longest_after"] == [2]
    with pytest.raises(ValueError):
        practice_files.label_report("0\t0.5\ta")


@pytest.mark.parametrize(
    "name,text",
    [
        ("a.musicxml", "<!DOCTYPE x [<!ENTITY x 'test'>]><x/>"),
        ("a.musicxml", "<bad/>"),
        ("b.json", "{}"),
        ("b.json", "bad"),
    ],
)
def test_reject_bad_files(name, text):
    with pytest.raises(HTTPException) as e:
        media.inspect(record(name, text))
    assert e.value.status_code == 422
