"""Known pre-commit media failures and bounded teaching-tool fallback."""

import base64
import io
import json
import wave

import httpx
import pytest
from fastapi import HTTPException

from atlas import dialogue, domain, media, model, skill_flow
from test_api import core as core
from test_dialogue import exchange, scripted_feedback


def upload():
    stream = io.BytesIO()
    with wave.open(stream, "wb") as writer:
        writer.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
        writer.writeframes(b"\0\0" * 800)
    return dict(name="复测.wav", data=base64.b64encode(stream.getvalue()).decode())


@pytest.mark.parametrize("failure", ["timeout", "empty", "observer"])
def test_failed_recording_keeps_state_and_can_retry_same_request(core, monkeypatch, failure):
    client, path = core
    before = client.get(path).json()
    calls = []

    def asr(request):
        if failure == "empty":
            return httpx.Response(200, json={"text": " "})
        raise httpx.ReadTimeout("synthetic provider timeout", request=request)

    monkeypatch.setattr(media.omni, "workspace", lambda: "test" if failure == "observer" else None)
    monkeypatch.setattr(model, "client", lambda: httpx.Client(
        base_url=model.BASE, transport=httpx.MockTransport(asr)))
    monkeypatch.setattr(media.omni, "observe", lambda *_: (_ for _ in ()).throw(
        HTTPException(502, "未能完成音视频分析，请稍后再试")))
    monkeypatch.setattr(model, "decide", lambda *_: pytest.fail("failed media reached teaching"))
    payload = dict(request_id="recording-retry", revision=before["revision"], text="核对这次记录",
                   files=[dict(name="说明.txt", data=base64.b64encode(b"synthetic context").decode()), upload()])
    response = client.post(path + "/turn", json=payload)
    assert response.status_code == (422 if failure == "empty" else 502)
    detail = response.json()["detail"]
    assert detail["file_errors"][0]["index"] == 2
    assert detail["file_errors"][0]["name"] == "复测.wav"
    assert "synthetic provider" not in json.dumps(detail)
    after = client.get(path).json()
    assert after["revision"] == before["revision"] and after["history"] == before["history"]
    assert client.get(path + "/assets/recording-retry").status_code == 404

    def successful(_s, _t, _p, attachment):
        calls.append(attachment)
        return domain.Decision(action="ask", reply="请核对这段文字。"), []

    monkeypatch.setattr(model, "decide", successful)
    monkeypatch.setattr(media.omni, "observe", lambda *_: "只有测试口述，未做精密测量")
    monkeypatch.setattr(model, "client", lambda: httpx.Client(base_url=model.BASE,
        transport=httpx.MockTransport(lambda _: httpx.Response(200, json={"text": "测试口述"}))))
    # Deliberate user retry, same ID and same bytes. Completed requests remain idempotent.
    for _ in range(2):
        completed = client.post(path + "/turn", json=payload)
        assert completed.status_code == 200, completed.text
    assert len(calls) == 1 and len(completed.json()["history"]) == len(before["history"]) + 1


def test_invalid_dispatch_composition_uses_validated_local_plan(monkeypatch):
    state = exchange()
    decision, calls = scripted_feedback(monkeypatch, state,
        "我算出了这次差异，请核对是否正确。",
        change=dict(kind="addition", quote="我算出了这次差异"),
        compose=dict(steps=["observe", "observe"]))
    payload = json.loads(calls[-1]["messages"][-1]["content"])
    assert payload["evidence"]["fallback"] == {
        "tool": "compose_skills", "mode": "validated_local_plan"}
    assert decision._lesson_path and len(set(decision._lesson_path["actions"])) == len(decision._lesson_path["actions"])
    assert not state["done"] and not state["exercise"] and not decision.personal


def test_dispatch_fallback_respects_exhausted_tool_budget(monkeypatch):
    run = model.Agent.run

    def last_call(self, client, call):
        if call["name"] == "compose_skills":
            self.count = 9
        return run(self, client, call)

    monkeypatch.setattr(model.Agent, "run", last_call)
    state = exchange()
    decision, calls = scripted_feedback(monkeypatch, state, "我算出了差异，请核对。",
        compose=dict(steps=["observe", "observe"]))
    context = json.loads(calls[-1]["messages"][-1]["content"])["coaching_pass"]
    assert "retry" in context and "fallback" not in context
    assert not decision._lesson_path and not state["done"]


def test_fallback_never_fabricates_explicit_combination_or_task_access():
    flow = dict(allowed=["observe"], required=None, focus="指出证据", criteria=[],
                hint_only=True, steps=[dict(action="observe")], combine_requested=True)
    assert skill_flow.fallback(flow) is None
    flow["combine_requested"] = False
    assert skill_flow.compile_steps(flow, skill_flow.fallback(flow))["steps"][0]["action"] == "observe"
    flow["steps"] = [dict(action="transfer")]
    with pytest.raises(ValueError):
        skill_flow.fallback(flow)


def test_fallback_keeps_the_checked_condition_change():
    flow = dict(allowed=["observe", "isolate_variable", "contrast", "transfer"],
        required=None, focus="固定一个比较条件", criteria=[], hint_only=False,
        steps=[dict(action="transfer")])
    assert skill_flow.fallback(flow, "condition").steps == ["isolate_variable", "contrast"]


def test_search_outage_is_data_not_a_fabricated_source(monkeypatch):
    state = exchange()
    turn = domain.Turn(revision=state["revision"], request_id="search-outage", command="talk",
                       text="搜索公开资料", search=True, coach_loop=True)
    agent = model.Agent(state, turn)
    monkeypatch.setattr(model, "search", lambda *_: (_ for _ in ()).throw(httpx.ConnectError("offline")))
    result = agent.run(None, dict(name="web_search", arguments=json.dumps(dict(query="公开主题"))))
    assert "error" in result and not agent.refs
    assert not state["done"] and not state["exercise"]


def test_change_quote_and_scope_counterexamples():
    state = exchange()
    state["name"] = "自建陶艺私教"
    state["plan"]["goal"] = "手捏杯子"
    assert dialogue.change(dialogue.Change(kind="blocked", quote="口沿仍然开裂"),
                           "我试了两次，口沿仍然开裂", {}) == "blocked"
    assert dialogue.change(dialogue.Change(kind="condition", quote="换成另一种陶泥"),
                           "我只描述原来的陶泥", {}) is None
    state["scopes"]["a"] = "new-custom-scope"
    assert not dialogue.previous(state, state["history"], "a")
