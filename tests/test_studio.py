import base64
import json
import threading

import httpx
import pytest
from atlas import model, omni
from atlas.api import app
from atlas.domain import Decision, Turn, blank
from fastapi.testclient import TestClient
from test_agent import scripted
from test_api import core as core


def test_intent_and_tools(monkeypatch):
    s = blank()
    s["history"] = [dict(user="我想精通尤克里里", reply="你要练哪种中文能力？")]
    calls = scripted(
        monkeypatch,
        [
            dict(
                content='{"action":"ask","reply":"现在能弹什么？","approach":"先确认演奏基础"}'
            )
            for _ in range(2)
        ],
    )
    t = Turn(request_id="next", revision=0, text="弹唱")
    model.decide(s, t, {})
    assert "中文能力私教" not in calls[0]["messages"][0]["content"]
    assert (
        json.loads(calls[0]["messages"][1]["content"])["learner_intent"][0]
        == "我想精通尤克里里"
    )
    assert any(tool["function"]["name"] == "web_search" for tool in calls[0]["tools"])
    t.search = False
    t.thinking = False
    model.decide(s, t, {})
    assert not any(
        tool["function"]["name"] == "web_search" for tool in calls[1]["tools"]
    )
    assert calls[1]["thinking"]["type"] == "disabled"


def test_isolated_live_progress_and_log(core, monkeypatch):
    c, p = core
    gate = threading.Event()
    release = threading.Event()

    def decide(*a):
        model.activity.get()("正在查找资料")
        model.activity.get()("检索「调音」", 1)
        gate.set()
        assert release.wait(8)
        return Decision(action="ask", reply="你有琴吗？", approach="确认练习条件"), [
            dict(title="调音", url="https://example.com/", summary="测试")
        ]

    monkeypatch.setattr(model, "decide", decide)
    other = TestClient(app)
    other.headers["Authorization"] = (
        "Bearer "
        + other.post(
            "/api/auth/register", json=dict(name="用户乙", password="only-test")
        ).json()["token"]
    )
    response = []
    worker = threading.Thread(
        target=lambda: response.append(
            c.post(p + "/turn", json=dict(request_id="foo", revision=0, text="调音"))
        )
    )
    worker.start()
    try:
        assert gate.wait(5)
        assert c.get(p + "/progress/foo").json()["count"] == 1
        assert other.get(p + "/progress/foo").json()["steps"] == []
    finally:
        release.set()
        worker.join(8)
    row = response[0].json()["history"][0]
    assert row["at"] > 0 and row["duration_ms"] >= 0 and row["approach"]
    assert not c.get(p + "/progress/foo").json()["steps"]
    for who, code in [(c, 200), (c, 200), (other, 404)]:
        assert (
            who.post(p + "/bookmark", json=dict(turn="foo", saved=True)).status_code
            == code
        )
    assert len(c.get("/api/coaches").json()["bookmarks"]) == 1
    assert c.get("/api/journal").json()[0]["saved"]
    assert other.get("/api/journal").json() == []
    assert c.post(p + "/bookmark", json=dict(turn="foo", saved=False)).is_success
    assert not c.get("/api/journal").json()[0]["saved"]
    assert c.post(
        "/api/preferences", json=dict(preference="先示范", weekly=3)
    ).is_success
    assert c.get("/api/coaches").json()["profile"]["weekly"] == 3
    assert "weekly" not in other.get("/api/coaches").json()["profile"]


@pytest.mark.parametrize("fmt", ["wav", "mp4", "mp3"])
def test_omni_transport(monkeypatch, fmt):
    monkeypatch.setenv("ATLAS_QWEN_KEY", "test-omni")
    monkeypatch.setenv("ATLAS_QWEN_WORKSPACE", "ws-example")
    raw = b"sample"

    def handler(r):
        assert r.url.host == "ws-example.cn-beijing.maas.aliyuncs.com"
        assert r.headers["authorization"] == "Bearer test-omni"
        payload = json.loads(r.content)
        part = payload["messages"][0]["content"][1]
        url = part["video_url"]["url"] if fmt == "mp4" else part["input_audio"]["data"]
        assert base64.b64decode(url.partition(",")[2]) == raw
        stream = [
            {"delta": {"reasoning_content": "private"}},
            {"delta": {"content": "第一拍"}},
            {"delta": {"content": "稳定"}, "finish_reason": "stop"},
        ]
        return httpx.Response(
            200,
            text="".join(
                "data: " + json.dumps({"choices": [x]}) + "\n\n" for x in stream
            )
            + "data: [DONE]\n",
        )

    real = httpx.Client
    monkeypatch.setattr(
        omni.httpx,
        "Client",
        lambda **kwargs: real(transport=httpx.MockTransport(handler), **kwargs),
    )
    assert "video" in model.config()["inputs"]
    assert omni.observe(raw, fmt, "节奏") == "第一拍稳定"
    monkeypatch.setenv("ATLAS_QWEN_WORKSPACE", "foo.com/")
    assert not model.config()["omni"]


def test_search_language(monkeypatch):
    requests = []

    def handler(request):
        requests.append(json.loads(request.content)["query"])
        return httpx.Response(200, json={"results": []})

    with httpx.Client(
        base_url=model.BASE, transport=httpx.MockTransport(handler)
    ) as client:
        model.search(client, "尤克里里 基础教程")
        model.search(client, "ukulele lang:it")
        model.search(client, "ukulele")
    assert requests == [
        "尤克里里 基础教程 lang:zh",
        "ukulele lang:it",
        "ukulele lang:zh,en",
    ]


def test_omni_upload(core, monkeypatch):
    c, p = core
    raw = b"\0\0\0\x14ftypisom\0\0\0\x14mdat"
    payload = dict(
        request_id="video",
        revision=0,
        text="手型对吗？",
        file=dict(name="练习.mp4", data=base64.b64encode(raw).decode()),
    )
    monkeypatch.delenv("ATLAS_QWEN_KEY", raising=False)
    assert c.post(p + "/turn", json=payload).status_code == 422
    monkeypatch.setenv("ATLAS_QWEN_KEY", "test-omni")
    monkeypatch.setenv("ATLAS_QWEN_WORKSPACE", "ws-example")

    def observe(data, fmt, question):
        assert data == raw and fmt == "mp4" and question == "手型对吗？"
        return "右手靠近音孔"

    monkeypatch.setattr(omni, "observe", observe)

    def decide(s, t, profile, media):
        assert media["observations"] == "右手靠近音孔"
        return Decision(action="ask", reply="换弦时手腕紧吗？"), []

    monkeypatch.setattr(model, "decide", decide)
    row = c.post(p + "/turn", json=payload).json()["history"][0]
    assert row["media"]["mime"] == "video/mp4"
    assert c.get(p + "/assets/video").content == raw


def test_no_phantom_plan(monkeypatch):
    from test_domain import detailed_plan

    calls = scripted(
        monkeypatch,
        [
            dict(content='{"action":"ask","reply":"已经为你准备了七步学习路线。"}'),
            dict(
                content=json.dumps(
                    dict(
                        action="create",
                        name="乐乐",
                        reply="先调弦。",
                        plan=detailed_plan(),
                    )
                )
            ),
        ],
    )
    decision, _ = model.decide(
        blank(), Turn(request_id="plan", revision=0, text="零基础，想学弹唱"), {}
    )
    assert len(calls) == 2
    assert "create" in calls[1]["messages"][-1]["content"]
    assert decision.plan and decision.action == "create"
