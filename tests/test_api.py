import base64
import json

import httpx
import pytest
from atlas import model
from atlas.api import app
from atlas.domain import Decision, Turn, blank
from fastapi.testclient import TestClient
from test_domain import detailed_plan, plan


@pytest.fixture
def core(tmp_path, monkeypatch):
    monkeypatch.setenv("ATLAS_DB", str(tmp_path / "db"))
    c = TestClient(app)
    auth = c.post(
        "/api/auth/register", json={"name": "demo", "password": "a-safe-example"}
    )
    c.headers["Authorization"] = "Bearer " + auth.json()["token"]
    path = "/api/coaches/" + c.post("/api/coaches").json()["id"]
    return c, path


def test_account(core):
    c, p = core
    other = TestClient(app)
    assert other.get(p).status_code == 401
    token = other.post(
        "/api/auth/register", json={"name": "other", "password": "a-safe-example"}
    ).json()["token"]
    other.headers["Authorization"] = "Bearer " + token
    assert other.get(p).status_code == 404
    c.post("/api/logout")
    assert c.get(p).status_code == 401
    assert (
        c.post(
            "/api/auth/login", json={"name": "demo", "password": "a-safe-example"}
        ).status_code
        == 200
    )


def test_replay(core, monkeypatch):
    c, p = core
    calls = []

    def decide(*args):
        calls.append(1)
        return Decision(action="create", reply="走吧", plan=plan(), name="小夏"), []

    monkeypatch.setattr(model, "decide", decide)
    data = dict(request_id="id", revision=0, text="我想弹唱")
    for _ in range(2):
        r = c.post(p + "/turn", json=data)
        assert r.status_code == 200 and r.json()["revision"] == 1
    assert c.post(p + "/turn", json=dict(data, text="篡改")).status_code == 409
    assert c.post(p + "/turn", json=dict(data, request_id="id2")).status_code == 409
    assert len(calls) == 1 and c.get(p).json()["name"] == "小夏"


def test_failure(core, monkeypatch):
    c, p = core

    def fail(*args):
        raise ValueError()

    monkeypatch.setattr(model, "decide", fail)
    assert (
        c.post(
            p + "/turn", json=dict(request_id="a", revision=0, text="你好")
        ).status_code
        == 502
    )
    assert not c.get(p).json()["history"]


@pytest.mark.parametrize(
    ("kind", "key", "correct", "incorrect"),
    [
        ("choice", [1], [1], [0]),
        ("diagnose", [2], [2], [1]),
        ("multiple", [0, 2], [2, 0], [0]),
        ("order", [1, 0, 2], [1, 0, 2], [0, 1, 2]),
    ],
)
def test_objective_review_runs_locally_and_keeps_key_private(
    core, monkeypatch, kind, key, correct, incorrect
):
    c, p = core
    decision_calls = []

    def decide(s, t, *_):
        decision_calls.append(t.command)
        assert t.command == "talk", "Objective submission reached DeepSeek"
        if not s["plan"]:
            return Decision(
                action="create", reply="开始练习", plan=plan(), name="小夏"
            ), []
        return Decision(
            action="assess",
            reply="试一下",
            exercise={
                "kind": kind,
                "title": "测试题",
                "prompt": "请选择",
                "items": ["甲", "乙", "丙"],
                "criteria": ["符合题意"],
                "answer_key": key,
            },
        ), []

    monkeypatch.setattr(model, "decide", decide)

    def send(req_id, revision, **data):
        r = c.post(p + "/turn", json=dict(request_id=req_id, revision=revision, **data))
        assert r.status_code == 200, r.text
        assert "answer_key" not in r.text
        return r.json()

    send("create", 0, text="练节拍")
    issue = send("issue", 1, text="出题")
    assert "answer_key" not in c.get(p).text
    exercise_id = issue["exercise"]["id"]
    invalid = c.post(
        p + "/turn",
        json={
            "request_id": "invalid",
            "revision": 2,
            "command": "submit",
            "exercise_id": exercise_id,
            "picks": [-1],
        },
    )
    assert invalid.status_code == 422
    retry = send("wrong", 2, command="submit", exercise_id=exercise_id, picks=incorrect)
    assert retry["history"][-1]["outcome"] == "retry" and retry["done"] == []
    assert retry["exercise"]["id"] != exercise_id
    assert (
        send("wrong", 2, command="submit", exercise_id=exercise_id, picks=incorrect)
        == retry
    )
    assisted = send(
        "assisted",
        3,
        command="submit",
        exercise_id=retry["exercise"]["id"],
        picks=correct,
        helped=True,
    )
    assert assisted["history"][-1]["outcome"] == "assisted" and assisted["done"] == []
    assert c.get("/api/coaches").json()["profile"].get("evidence", []) == []

    issue = send("issue-again", 4, text="再试一次")
    passed = send(
        "correct",
        5,
        command="submit",
        exercise_id=issue["exercise"]["id"],
        picks=correct,
        text="这是补充理由",
    )
    assert passed["history"][-1]["outcome"] == "pass"
    assert passed["history"][-1]["user"].endswith("这是补充理由")
    assert passed["done"] == ["a"] and passed["current"] == "b"
    repeat = send(
        "repeat",
        6,
        command="rehearse",
        rehearsal={"attempt_id": "correct"},
    )
    assert "_practice_keys" not in repeat
    for field in ("kind", "title", "prompt", "items", "criteria", "practice_id"):
        assert repeat["exercise"][field] == passed["history"][-1]["exercise"][field]
    result = send(
        "repeat-answer",
        7,
        command="submit",
        exercise_id=repeat["exercise"]["id"],
        picks=correct,
    )
    assert result["history"][-1]["outcome"] == "pass"
    assert result["history"][-1]["exercise"]["rehearsal"]
    for field in ("done", "current", "reviews", "learning"):
        assert result[field] == passed[field]
    assert len(c.get("/api/coaches").json()["profile"]["evidence"]) == 1
    assert decision_calls == ["talk", "talk", "talk"]


@pytest.mark.parametrize("kind", ["choice", "explain"])
def test_exercise_without_key_uses_existing_review(core, monkeypatch, kind):
    c, p = core
    decisions = iter(
        [
            Decision(action="create", reply="开始练习", plan=plan(), name="小夏"),
            Decision(
                action="assess",
                reply="试一下",
                exercise={
                    "kind": kind,
                    "title": "测一测",
                    "prompt": "作答",
                    "items": ["甲", "乙"],
                    "criteria": ["符合题意"],
                },
            ),
            Decision(action="review", reply="这是私教的点评", outcome="pass"),
        ]
    )
    monkeypatch.setattr(model, "decide", lambda *_: (next(decisions), []))
    c.post(p + "/turn", json={"request_id": "c", "revision": 0, "text": "练节拍"})
    issue = c.post(
        p + "/turn", json={"request_id": "e", "revision": 1, "text": "出题"}
    ).json()
    r = c.post(
        p + "/turn",
        json={
            "request_id": "a",
            "revision": 2,
            "command": "submit",
            "exercise_id": issue["exercise"]["id"],
            "picks": [0] if kind == "choice" else [],
            "text": "我的解释",
        },
    )
    assert r.status_code == 200
    assert r.json()["history"][-1]["reply"] == "这是私教的点评"


def test_attachment_feedback_uses_the_local_grade(core, monkeypatch):
    c, p = core

    def handler(r):
        data = json.loads(json.loads(r.content)["messages"][-1]["content"])
        if data["command"] == "submit":
            assert "answer_key" not in data["exercise"]
            assert data["objective_result"] == "retry"
            assert data["material"]["excerpt"] == "我的补充材料"
            verdict = {"action": "review", "reply": "答对了", "outcome": "pass"}
        else:
            verdict = {
                "action": "create",
                "reply": "开始练习",
                "plan": detailed_plan(),
                "name": "小夏",
                "exercise": {
                    "kind": "choice",
                    "title": "测试题",
                    "prompt": "请选择",
                    "items": ["甲", "乙"],
                    "criteria": ["符合题意"],
                    "answer_key": [1],
                },
            }
        return httpx.Response(
            200, json={"choices": [{"message": {"content": json.dumps(verdict)}}]}
        )

    monkeypatch.setattr(
        model,
        "client",
        lambda: httpx.Client(
            base_url="https://api.deepseek.com", transport=httpx.MockTransport(handler)
        ),
    )
    issue = c.post(
        p + "/turn", json={"request_id": "c", "revision": 0, "text": "练节拍"}
    ).json()
    r = c.post(
        p + "/turn",
        json={
            "request_id": "s",
            "revision": 1,
            "command": "submit",
            "exercise_id": issue["exercise"]["id"],
            "picks": [0],
            "file": {
                "name": "reply.txt",
                "data": base64.b64encode("我的补充材料".encode()).decode(),
            },
        },
    )
    assert r.status_code == 200, r.text
    assert r.json()["history"][-1]["outcome"] == "retry"
    assert r.json()["history"][-1]["reply"].startswith("这次选项不符合题意")
    assert r.json()["done"] == []


def test_model_receives_related_old_history_and_recent_turns(monkeypatch):

    s = blank()
    s["history"] = [{"user": "换和弦时节拍总会停", "reply": "先放慢和弦切换速度"}] + [
        {"user": f"练指法{i}", "reply": "把手指放松"} for i in range(14)
    ]

    def handler(r):
        data = json.loads(json.loads(r.content)["messages"][-1]["content"])
        assert len(data["history"]) == 10
        assert data["history"][0]["user"] == "换和弦时节拍总会停"
        assert data["history"][0]["older_context"]
        assert data["history"][-6:] == s["history"][-6:]
        return httpx.Response(
            200,
            json={
                "choices": [
                    {"message": {"content": '{"action":"ask","reply":"想先试试吗？"}'}}
                ]
            },
        )

    monkeypatch.setattr(
        model,
        "client",
        lambda: httpx.Client(
            base_url="https://api.deepseek.com", transport=httpx.MockTransport(handler)
        ),
    )
    model.decide(s, Turn(request_id="mem", revision=0, text="我还想练换和弦"), {})


def test_search(core, monkeypatch):
    c, p = core

    def handler(r):
        def msg(content):
            return httpx.Response(
                200, json={"choices": [{"message": {"content": content}}]}
            )

        if r.url.path.endswith("search"):
            return httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "title": "练习计划",
                            "url": "https://example.com/general",
                        },
                        {
                            "title": "基础乐理",
                            "url": "https://example.com/",
                            "summary": "测试",
                        },
                        {"title": "重复乐理结果", "url": "https://example.com/"},
                        {"url": "javascript:alert(1)"},
                    ]
                },
            )
        if b"example.com" in r.content:
            return msg('{"action":"ask","reply":"你的目标是什么？ [1]"}')
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "tool_calls": [
                                {
                                    "id": "call1",
                                    "type": "function",
                                    "function": {
                                        "name": "web_search",
                                        "arguments": json.dumps({"query": "乐理"}),
                                    },
                                }
                            ],
                        }
                    }
                ]
            },
        )

    monkeypatch.setattr(
        model,
        "client",
        lambda: httpx.Client(
            base_url="https://api.deepseek.com", transport=httpx.MockTransport(handler)
        ),
    )
    r = c.post(p + "/turn", json=dict(request_id="a", revision=0, text="想学乐理"))
    assert [ref["title"] for ref in r.json()["history"][0]["sources"]] == [
        "基础乐理",
        "练习计划",
    ]
