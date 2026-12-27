"""Small local fixtures for file positions and model input projections."""

import base64
import json
import socket

import pytest
from fastapi import HTTPException

from atlas import api, media, model, practice_files
from atlas.domain import Decision, Turn, Upload
from test_adaptive import data
from test_agent import scripted
from test_domain import advance, create, plan
from test_fieldwork import FINAL, route
from test_api import core as api_core


def musicxml(inside):
    return "<score-partwise><part>" + inside + "</part></score-partwise>"


def bar(number, duration=2, implicit=""):
    return f'<measure number="{number}" {implicit}><note><rest/><duration>{duration}</duration></note></measure>'


def test_musicxml_positions_reasons_and_limits():
    source = musicxml(
        '<measure number="1"><attributes><divisions>1</divisions>'
        '<time><beats>4</beats><beat-type>4</beat-type></time></attributes></measure>'
        + bar(2, 1, 'implicit="yes"')
        + '<measure number="3"><attributes><time><beats>common</beats><beat-type>4</beat-type></time></attributes></measure>'
        + '<measure number="4"><attributes><time><beats>4</beats></time></attributes></measure>'
        + '<measure number="5"><attributes><time><beats>4</beats><beat-type>bad</beat-type></time></attributes></measure>'
        + '<measure number="6"><attributes><divisions>1</divisions><time><beats>4</beats><beat-type>4</beat-type></time></attributes>'
        + '<note><rest/></note></measure>'
        + '<measure number="7"><attributes><divisions>bad</divisions><time><beats>4</beats><beat-type>4</beat-type></time></attributes>'
        + '<note><rest/><duration>4</duration></note></measure>'
        + '<measure number="8"><attributes><divisions>1</divisions><time><beats>4</beats><beat-type>4</beat-type></time></attributes>'
        + '<note><rest/><duration>bad</duration></note></measure>'
        + bar(9, 1, 'implicit="yes"')
        + bar(10, 1, 'implicit="yes"')
        + bar(11, 1, 'implicit="yes"')
    )
    report = practice_files.score_report(source)
    assert report["skipped"] == report["skipped_examples_total"] == 11
    assert report["skipped_examples"] == [
        {"part": 1, "bar_index": 1, "reason": "没有可核对的时值"},
        {"part": 1, "bar_index": 2, "reason": "弱起小节，按不完整小节跳过"},
        {"part": 1, "bar_index": 3, "reason": "拍号格式无法判定"},
        {"part": 1, "bar_index": 4, "reason": "拍号信息不足，无法核对"},
        {"part": 1, "bar_index": 5, "reason": "拍号格式无法判定"},
        {"part": 1, "bar_index": 6, "reason": "缺少拍号时值，无法判定"},
        {"part": 1, "bar_index": 7, "reason": "时值单位格式无法判定"},
        {"part": 1, "bar_index": 8, "reason": "时值格式无法判定"},
    ]
    assert all("pitch" not in row and "音符" not in row for row in report["skipped_examples"])
    assert len(report["skipped_examples"]) == 8 and report["skipped_examples_truncated"] == 3

    first = (
        '<measure number="1"><attributes><divisions>1</divisions>'
        '<time><beats>4</beats><beat-type>4</beat-type></time></attributes>'
        '<note><rest/><duration>1</duration></note></measure>'
    )
    report = practice_files.score_report(musicxml(first + "".join(bar(i) for i in range(2, 14))))
    assert report["differences"] == report["examples_total"] == 13
    assert len(report["examples"]) == 8 and report["examples_truncated"] == 5
    assert report["examples"][0] == {"part": 1, "bar_index": 1, "expected": "4", "observed": "1"}


def test_audacity_zero_decimal_ties_regions_and_order():
    report = practice_files.label_report(
        "0\t0\tprivate-tag\n0.50\t0.50\tprivate-tag\n1.00\t1.00\tprivate-tag\n1.50\t1.50\tprivate-tag"
    )
    assert report["points"] == 4 and report["longest_ms"] == "500.00"
    assert report["longest_pairs"] == [
        {"from_point": 1, "to_point": 2},
        {"from_point": 2, "to_point": 3},
        {"from_point": 3, "to_point": 4},
    ]
    assert report["longest_count"] == 3 and report["longest_truncated"] == 0
    assert "private-tag" not in json.dumps(report)
    many = practice_files.label_report("\n".join(f"{i}\t{i}" for i in range(20)))
    assert many["longest_count"] == 19 and len(many["longest_pairs"]) == 8
    assert many["longest_truncated"] == 11
    for bad in ("0\t0.5\t区域", "0\t0\n0.5\t0.5\n0.4\t0.4", "0\t0\n0\t0\n1\t1"):
        with pytest.raises(ValueError):
            practice_files.label_report(bad)


def test_zotero_normalization_positions_and_cap():
    entries = [
        {"type": "article-journal", "title": "合成 A", "DOI": "DOI: 10.1234/AbC", "note": "PRIVATE_NOTE"},
        {"type": "article-journal", "title": "合成 B", "DOI": "https://dx.doi.org/10.1234/abc"},
        {"type": "article-journal", "title": "同题不同 DOI", "DOI": "10.1234/other"},
        {"type": "article-journal", "title": "缺 DOI"},
        {"type": "article-journal", "title": "格式未识别", "DOI": "javascript:secret"},
    ] + [
        {"type": "article-journal", "title": f"条目 {i}", "DOI": f"10.1234/item{i}"}
        for i in range(6, 16)
    ]
    report = practice_files.bibliography(json.dumps(entries, ensure_ascii=False))
    assert report["duplicate_examples"] == [{"first_index": 1, "duplicate_index": 2}]
    assert report["duplicate_occurrences"] == report["duplicate_examples_total"] == 1
    assert report["missing_doi"] == 1 and report["missing_examples"] == [{"index": 4}]
    assert report["invalid_doi"] == 1 and report["invalid_examples"] == [{"index": 5}]
    assert report["unresolved"] == 2
    assert len(report["examples"]) == 8 and report["examples_truncated"] == 7
    assert "PRIVATE_NOTE" not in json.dumps(report)
    assert "javascript:" not in json.dumps(report)


def test_attachment_projection_contains_only_checked_excerpt(monkeypatch):
    raw = "0\t0\n0.4\t0.4\n1.0\t1.0\n1.6\t1.6".encode()
    item = Upload(name=r"C:\private\合成练习.txt", data=base64.b64encode(raw).decode())
    turn = Turn(request_id="file-evidence-model", revision=0,
                text="请检查这份 Audacity 点标签。", file=item)
    attachment, stored = media.prepare(turn)[0]
    assert stored == raw and attachment["name"] == "合成练习.txt"
    captured = []
    calls = scripted(monkeypatch, [route(retest=dict(source="file_1")), FINAL])
    state = create()
    turn = advance(state, coach_loop=True, search=False)
    turn.text = "请按这份合成标记练习。"
    model.decide(state, turn, {}, attachment=attachment)
    payload = data(calls[1])["coaching_pass"]
    captured.append(payload["fieldwork"]["observation"])
    assert "第 2 个标记之后" in captured[0]
    request_data = json.loads(calls[1]["messages"][-1]["content"])
    assert request_data["material"]["name"] == "合成练习.txt"
    assert "C:\\private" not in json.dumps(request_data, ensure_ascii=False)
    assert request_data["field_files"]["file_1"]["kind"] == "recording"
    assert "longest_pairs" in request_data["material"]["excerpt"]
    assert "private" not in json.dumps(payload).lower()
    assert "file path" not in json.dumps(payload).lower()


def test_media_report_has_no_tag_or_path_and_legacy_files_remain_local(monkeypatch):
    monkeypatch.setattr(socket, "create_connection", lambda *_a, **_k: pytest.fail("file parsing used network"))
    raw = "0\t0\tsecret-tag\n0.5\t0.5\tsecret-tag\n1.0\t1.0\tsecret-tag".encode()
    item = Upload(name=r"C:\private\练习.txt", data=base64.b64encode(raw).decode())
    from atlas.domain import Turn

    info, stored = media.prepare(Turn(request_id="file-evidence", revision=0,
                                     text="查看 Audacity 点标签", file=item))[0]
    assert info["name"] == "练习.txt" and stored == raw
    assert "C:\\private" not in json.dumps(info, ensure_ascii=False)
    report = json.loads(info["excerpt"])
    assert report["longest_pairs"] == [{"from_point": 1, "to_point": 2}, {"from_point": 2, "to_point": 3}]
    assert "secret-tag" not in info["excerpt"] and "C:\\private" not in info["excerpt"]
    for name, content in (("练习.musicxml", b"<bad/>"), ("题录.json", b"not json"), ("空白.json", b"[]")):
        upload = Upload(name=name, data=base64.b64encode(content).decode())
        with pytest.raises(HTTPException) as error:
            media.inspect(upload)
        assert error.value.status_code == 422
    long = "<score-partwise>" + " " * 1_500_001 + "</score-partwise>"
    with pytest.raises(ValueError):
        practice_files.score_report(long)


def test_real_turn_history_exposes_only_bounded_report_not_raw_excerpt(api_core, monkeypatch):
    client, path = api_core
    raw = "0\t0\n0.5\t0.5\n1.0\t1.0".encode()
    file = {"name": "合成节拍.txt", "data": base64.b64encode(raw).decode()}
    captured = []

    def decide(state, _turn, _profile, attachment):
        if not state["plan"]:
            return Decision(action="create", reply="合成计划已建", plan=plan(), name="合成私教"), []
        report = json.loads(attachment["excerpt"])
        assert report["longest_pairs"] == [{"from_point": 1, "to_point": 2}, {"from_point": 2, "to_point": 3}]
        assert "C:\\private" not in json.dumps(attachment, ensure_ascii=False)
        captured.append(attachment)
        return Decision(action="teach", reply="合成解析完成"), [
            {"title": "示例目录","url": "https://example.org/catalog", "summary": "仅目录"}
        ]

    monkeypatch.setattr(model, "decide", decide)
    created = client.post(path + "/turn", json={
        "request_id": "history-report-plan",
        "revision": 0,
        "text": "我想练习弹唱",
    })
    assert created.status_code == 200, created.text
    response = client.post(path + "/turn", json={
        "request_id": "history-report-projection",
        "revision": created.json()["revision"],
        "text": "查看 Audacity 点标签",
        "file": file,
    })
    assert response.status_code == 200, response.text
    history = response.json()["history"][-1]
    assert history["media"]["name"] == "合成节拍.txt"
    assert history["media"]["practice_tool"] == "recording"
    assert "excerpt" not in history["media"]
    assert history["media"]["practice_result"]["longest_pairs"] == [
        {"from_point": 1, "to_point": 2}, {"from_point": 2, "to_point": 3}
    ]
    assert history["sources"] == [{"title": "示例目录", "url": "https://example.org/catalog", "summary": "仅目录"}]
    assert "kind" not in history["sources"][0] and "read_status" not in history["sources"][0]
    assert "practice_result" in response.text
    assert captured


def test_turn_422_identifies_failed_attachment_without_submitting(api_core, monkeypatch):
    client, path = api_core
    calls = []
    monkeypatch.setattr(model, "decide", lambda *_: calls.append("unexpected model call"))
    bad = "0\t0\n0.6\t0.6\n0.4\t0.4".encode()
    response = client.post(path + "/turn", json={
        "request_id": "invalid-label-index",
        "revision": 0,
        "text": "查看 Audacity 点标签",
        "file": {"name": "节拍.txt", "data": base64.b64encode(bad).decode()},
    })
    assert response.status_code == 422
    errors = response.json()["detail"]["file_errors"]
    assert errors == [{"index": 1, "name": "节拍.txt", "code": "invalid_label",
                       "message": "需要严格递增的点标签，不能包含区间"}]
    assert not calls
