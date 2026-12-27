"""Public facts stay bounded and indexed failures never submit a partial turn."""

import base64
import json
from contextlib import nullcontext

import httpx
import pytest
from fastapi import HTTPException

from atlas import api, media, model, public_sources, remote_lessons
from atlas.domain import Decision, Turn, Upload
from test_api import core as core
from test_domain import create


def upload(name, content):
    return {"name": name, "data": base64.b64encode(content.encode()).decode()}


SCORE = (
    '<score-partwise><part><measure number="1" implicit="yes">'
    '<attributes><divisions>1</divisions><time><beats>4</beats><beat-type>4</beat-type>'
    '</time></attributes><note><rest/><duration>1</duration></note></measure>'
    '<measure number="2"><note><rest/><duration>3</duration></note></measure>'
    '</part></score-partwise>'
)


def test_three_public_reports_history_and_replay(core, monkeypatch):
    client, path = core
    calls = []

    def decide(_state, _turn, _profile, attachment):
        calls.append(attachment)
        assert len(attachment["attachments"]) == 3
        return Decision(action="ask", reply="合成文件已核对"), []

    monkeypatch.setattr(model, "decide", decide)
    entries = [{"title": "PRIVATE_TITLE", "type": "article-journal", "DOI": "10.1234/X", "note": "PRIVATE_NOTE"},
               {"title": "PRIVATE_OTHER", "type": "article-journal", "DOI": "doi:10.1234/x"},
               {"title": "PRIVATE_NO_DOI", "type": "article-journal"}]
    request = dict(request_id="public-files", revision=0, text="检查 Audacity 点标签和其余附件", files=[
        upload(r"C:\private\节拍.txt", "0\t0\tPRIVATE_TAG\n0.5\t0.5\tPRIVATE_TAG\n1.1\t1.1\tPRIVATE_TAG"),
        upload("基础时值.musicxml", SCORE), upload("题录.json", json.dumps(entries)),
    ])
    first = client.post(path + "/turn", json=request)
    assert first.status_code == 200, first.text
    row = first.json()["history"][-1]
    reports = [x["practice_result"] for x in row["materials"]]
    assert row["media"]["name"] == "节拍.txt"
    assert reports[0]["kind"] == "recording"
    assert reports[0]["longest_pairs"] == [{"from_point": 2, "to_point": 3}]
    assert reports[1]["checked"] == 1 and reports[1]["skipped"] == 1
    assert reports[1]["examples"] == [{"part": 1, "bar_index": 2, "expected": "4", "observed": "3"}]
    assert reports[1]["skipped_examples"][0]["bar_index"] == 1
    assert reports[2]["duplicate_examples"] == [{"first_index": 1, "duplicate_index": 2}]
    assert reports[2]["missing_examples"] == [{"index": 3}]
    for forbidden in ("PRIVATE_TAG", "PRIVATE_NOTE", "PRIVATE_TITLE", "PRIVATE_OTHER", "10.1234", "C:\\private", "excerpt", "duration"):
        assert forbidden not in json.dumps(row["materials"], ensure_ascii=False)
    assert client.get(path).json()["history"][-1]["materials"] == row["materials"]
    assert client.get(path + "/history").json()["items"][-1]["materials"] == row["materials"]
    assert client.post(path + "/turn", json=request).status_code == 200
    assert len(calls) == 1


def test_report_projection_ignores_unknown_fields_and_bounds_examples():
    dirty = {"kind": "recording", "points": 20, "longest_ms": "NaN", "note": "PRIVATE_NOTE",
             "longest_pairs": [{"from_point": i, "to_point": i + 1, "tag": "PRIVATE"} for i in range(1, 20)],
             "longest_count": 19, "longest_truncated": 11, "unknown": "PRIVATE"}
    projected = media.public_info({"name": r"C:\private\练习.txt", "excerpt": "PRIVATE", "image": "PRIVATE",
                                   "practice_tool": "recording", "practice_result": dirty})
    assert projected["name"] == "练习.txt"
    assert len(projected["practice_result"]["longest_pairs"]) == 8
    assert "longest_ms" not in projected["practice_result"]
    assert "PRIVATE" not in json.dumps(projected)
    state = create()
    legacy = {"id": "legacy", "reply": "旧记录", "media": {"name": "旧文件.txt", "practice_tool": "recording"}}
    assert "practice_result" not in api.history_view(state, [legacy], 0)[0]["media"]


def test_indexed_multi_failure_has_no_partial_turn_or_model_call(core, monkeypatch):
    client, path = core
    monkeypatch.setattr(model, "decide", lambda *_: pytest.fail("invalid files reached model"))
    request = dict(request_id="invalid-public-files", revision=0, text="检查 Audacity 点标签", files=[
        upload("可读.md", "合成普通文字"), upload(r"C:\private\坏时值.musicxml", "<bad/>"),
        upload("倒序标签.txt", "0\t0\n0.6\t0.6\n0.4\t0.4"), upload("坏题录.json", "not-json"),
    ])
    response = client.post(path + "/turn", json=request)
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail["message"] == "部分文件无法读取"
    assert [x["index"] for x in detail["file_errors"]] == [2, 3, 4]
    assert [x["code"] for x in detail["file_errors"]] == ["invalid_musicxml", "invalid_label", "invalid_bibliography"]
    assert detail["file_errors"][0]["name"] == "坏时值.musicxml"
    assert "private" not in response.text
    state = client.get(path).json()
    assert state["revision"] == 0 and not state["history"]
    assert client.get(path + "/assets/invalid-public-files").status_code == 404


def test_non_validation_http_failure_is_not_wrapped(monkeypatch):
    def unavailable(_upload):
        raise HTTPException(503, "服务暂时不可用")

    monkeypatch.setattr(media, "inspect", unavailable)
    turn = Turn(request_id="unavailable-file", revision=0, file=Upload(**upload("测试.txt", "文字")))
    with pytest.raises(HTTPException) as error:
        media.prepare(turn)
    assert error.value.status_code == 503 and error.value.detail == "服务暂时不可用"


def test_explicit_remote_source_facts_and_unknown_source_compatibility():
    directory = remote_lessons.extract("deepwiki", "pandas_group", "Available pages for pandas-dev/pandas:\n- 1 Grouping")
    assert directory[0]["kind"] == "directory_entry"
    assert directory[0]["read_status"] == "listing_only"
    excerpt = remote_lessons.extract("context7", "pandas_group", "### Group\nSource: https://github.com/pandas-dev/pandas/blob/main/doc/group.rst\nA short excerpt")
    assert excerpt[0]["kind"] == "document_excerpt" and excerpt[0]["read_status"] == "excerpt_only"
    learn = public_sources.learn_rows({"results": [{"title": "示例", "contentUrl": "https://learn.microsoft.com/example", "content": "摘录"}]})
    assert learn[0]["kind"] == "document_excerpt"
    unknown = {"title": "普通网页", "url": "https://example.org", "summary": "摘要"}
    state = create()
    public = api.history_view(state, [{"id": "source", "reply": "文字", "sources": [unknown]}], 0)[0]
    assert public["sources"] == [unknown] and "read_status" not in public["sources"][0]


def test_trusted_source_type_survives_turn_and_history(core, monkeypatch):
    client, path = core
    sources = remote_lessons.extract("deepwiki", "pandas_group", "Available pages for pandas-dev/pandas:\n- 1 Grouping")
    monkeypatch.setattr(model, "decide", lambda *_: (Decision(action="ask", reply="查看目录"), sources))
    response = client.post(path + "/turn", json={"request_id": "source-type", "revision": 0, "text": "合成目录验证"})
    assert response.status_code == 200, response.text
    assert response.json()["history"][-1]["sources"] == sources
    assert client.get(path + "/history").json()["items"][-1]["sources"][0]["read_status"] == "listing_only"


@pytest.mark.parametrize("service,key,payload", [
    ("crossref", "10.1234/example", {"message": {"DOI": "10.1234/example", "title": ["合成题录"]}}),
    ("pypi", "example-pkg", {"info": {"name": "example-pkg", "version": "1.0"}}),
])
def test_metadata_adapters_never_claim_body_read(monkeypatch, service, key, payload):
    response = httpx.Response(200, json=payload, request=httpx.Request("GET", "https://example.org"))
    monkeypatch.setattr(public_sources.httpx, "stream", lambda *_a, **_k: nullcontext(response))
    row = public_sources.rest(service, key)[0]
    assert row["kind"] == "metadata_record" and row["read_status"] == "metadata_only"


def test_completed_steps_persist_after_reload_receipt_and_replay(core, monkeypatch):
    client, path = core
    calls = []

    def decide(_state, _turn, _profile, _attachment):
        calls.append(1)
        for label in ("正在核对工具参数", "已读取 internal_tool(key=SECRET_ID)",
                      "推理原文 SECRET_REASONING", "检索「PRIVATE_QUERY」", "已核对之前的原话",
                      "已查阅「没有实际来源的标题」"):
            model.activity.get()(label)
        return Decision(action="ask", reply="合成完成"), [
            {"title": "公开出处", "url": "https://example.org/reference", "summary": "实际返回摘要"}
        ]

    monkeypatch.setattr(model, "decide", decide)
    request = {"request_id": "public-completion", "revision": 0, "text": "合成作答",
               "file": upload(r"C:\private\合成笔记.md", "合成材料")}
    response = client.post(path + "/turn", json=request)
    assert response.status_code == 200, response.text
    expected = ["已核对之前的原话", "已读取 1 份附件", "已查阅「公开出处」"]
    assert response.json()["history"][-1]["steps"] == expected
    assert client.get(path).json()["history"][-1]["steps"] == expected
    assert client.get(path + "/history").json()["items"][-1]["steps"] == expected
    assert client.get(path + "/turns/public-completion").json()["steps"] == expected
    assert client.post(path + "/turn", json=request).json()["history"][-1]["steps"] == expected
    assert len(calls) == 1
    assert all("SECRET" not in x and "PRIVATE" not in x and "正在" not in x for x in expected)

    with api.db() as con:
        state = json.loads(con.execute("SELECT state FROM coaches WHERE id=?", (path.rsplit("/", 1)[-1],)).fetchone()[0])
        stored = state["history"][-1]
        assert stored["steps"] == expected
        state["_evidence_visibility"] = {stored["id"]: {"all": True}}
        con.execute("UPDATE coaches SET state=? WHERE id=?", (api.packed(state), path.rsplit("/", 1)[-1]))
    assert "steps" not in client.get(path).json()["history"][-1]
    assert "steps" not in client.get(path + "/turns/public-completion").json()


def test_completed_steps_drop_replaced_sources_and_unapproved_legacy_labels():
    state = create()
    row = {"id": "legacy-step", "reply": "回答", "steps": [
        "已查阅「旧出处」", "正在处理", "internal id: secret", "已读取 private/secret", "已核对之前的原话"],
        "sources": [{"title": "新出处", "url": "https://example.org/new"}]}
    projected = api.history_view(state, [row], 0)[0]
    assert projected["steps"] == ["已核对之前的原话", "已查阅「新出处」"]
    row["sources"] = []
    assert api.history_view(state, [row], 0)[0]["steps"] == ["已核对之前的原话"]
