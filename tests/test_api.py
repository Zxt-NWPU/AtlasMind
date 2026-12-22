import pytest
from fastapi.testclient import TestClient
from atlas.api import app
from atlas import model
from atlas.domain import Decision
from test_domain import plan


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


def test_search(core, monkeypatch):
    import httpx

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
                            "title": "示例",
                            "url": "https://example.com/",
                            "summary": "测试",
                        },
                        {"url": "javascript:alert(1)"},
                    ]
                },
            )
        if b"example.com" in r.content:
            return msg('{"action":"ask","reply":"先说说你的目标 [1]"}')
        return msg('{"search":"乐理"}')

    monkeypatch.setattr(
        model,
        "client",
        lambda: httpx.Client(
            base_url="https://api.deepseek.com", transport=httpx.MockTransport(handler)
        ),
    )
    r = c.post(p + "/turn", json=dict(request_id="a", revision=0, text="想学乐理"))
    assert len(r.json()["history"][0]["sources"]) == 1
