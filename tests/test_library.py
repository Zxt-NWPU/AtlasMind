import base64
import json
from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from atlas import model, omni
from atlas.api import app, db
from atlas.domain import Decision, Plan, install
from atlas.review import queue, BEIJING
from atlas.retrieval import select_passages
from test_agent import scripted
from test_api import core as core
from test_domain import create, plan, advance


def upload(name, raw):
    return dict(name=name, data=base64.b64encode(raw).decode())


def materials():
    return [
        upload("题目.txt", "音程".encode()),
        upload("回答.md", "降B".encode("gb18030")),
    ]


def decisions(s, t, profile, media):
    args = dict(
        reply="来练一次",
        exercise=dict(
            kind="choice",
            title="节拍",
            prompt="选一",
            items=["A", "B"],
            criteria=["准确"],
            answer_key=[0],
        ),
    )
    if not s["plan"]:
        return Decision(action="create", name="小曲", plan=plan(), **args), []
    return Decision(action="assess", **args), []


def passed(c, p):
    issued = c.post(
        p + "/turn", json=dict(request_id="give", revision=0, files=materials())
    ).json()
    assert "answer_key" not in str(issued)
    return c.post(
        p + "/turn",
        json=dict(
            request_id="answer",
            revision=1,
            command="submit",
            exercise_id=issued["exercise"]["id"],
            picks=[0],
        ),
    ).json()


def test_lifecycle(core, monkeypatch):
    c, p = core
    monkeypatch.setattr(model, "decide", decisions)
    assert passed(c, p)["current"] == "b"
    c.post(p + "/bookmark", json=dict(turn="give", saved=True)).raise_for_status()
    other = TestClient(app)
    token = other.post(
        "/api/auth/register", json={"name": "others", "password": "fake-test-password"}
    ).json()["token"]
    other.headers["Authorization"] = "Bearer " + token

    def manage(op, rev, client=c):
        return client.post(p + "/manage", json=dict(action=op, revision=rev))

    assert manage("trash", 2, other).status_code == 404
    assert manage("trash", 0).status_code == 409
    assert manage("purge", 2).status_code == 404
    c.post("/api/coaches")
    assert manage("pin", 2).is_success
    assert c.get("/api/coaches").json()["coaches"][0]["pinned"]
    assert manage("unpin", 3).is_success
    assert manage("trash", 4).is_success
    assert c.get(p).status_code == 404
    assert c.get(p + "/assets/give?index=1").status_code == 404
    assert c.get("/api/journal").json() == []
    assert c.get("/api/coaches").json()["bookmarks"] == []
    assert c.get("/api/coaches").json()["profile"]["evidence"] == []
    assert other.get("/api/trash").json() == []
    assert manage("restore", 5, other).status_code == 404
    assert manage("purge", 5, other).status_code == 404
    assert "history" not in c.get("/api/trash").text
    assert manage("restore", 5).is_success
    assert c.get(p).json()["done"] == ["a"]
    assert c.get(p + "/assets/give?index=1").content == "降B".encode("gb18030")
    assert len(c.get("/api/coaches").json()["bookmarks"]) == 1
    assert len(c.get("/api/coaches").json()["profile"]["evidence"]) == 1
    assert manage("trash", 6).is_success
    assert manage("purge", 5).status_code == 409
    assert manage("purge", 7).is_success
    assert manage("restore", 7).status_code == 404
    with db() as con:
        for table in ("removed_coaches", "assets", "bookmarks"):
            assert not con.execute(f"SELECT * FROM {table}").fetchall()


def test_batch(core, monkeypatch):
    c, p = core
    calls = scripted(
        monkeypatch,
        [dict(content=json.dumps(dict(action="ask", reply="你想攻克哪一步？")))],
    )
    payload = dict(request_id="abc", revision=0, files=materials())
    result = c.post(p + "/turn", json=payload).json()
    docs = json.loads(calls[0]["messages"][1]["content"])["materials"]
    assert [d["excerpt"] for d in docs] == ["音程", "降B"]
    assert "excerpt" not in str(result)
    assert len(result["history"][0]["materials"]) == 2
    assert c.post(p + "/turn", json=payload).json() == result
    assert c.get(p + "/assets/abc").content == "音程".encode()
    assert c.get(p + "/assets/abc?index=1").content == "降B".encode("gb18030")
    for index in [-1, 2, 99]:
        assert c.get(p + f"/assets/abc?index={index}").status_code == 404
    payload["files"].reverse()
    assert c.post(p + "/turn", json=payload).status_code == 409


def test_validate_all_before_observe(core, monkeypatch):
    c, p = core
    mp3 = upload("歌.mp3", b"ID3example")
    monkeypatch.setattr(omni, "observe", lambda *_: pytest.fail("sent invalid batch"))
    for files in ([mp3, upload("坏.txt", b"")], [mp3, mp3], materials() * 3):
        assert (
            c.post(
                p + "/turn", json=dict(request_id="x", revision=0, files=files)
            ).status_code
            == 422
        )
    assert (
        c.post(
            p + "/turn",
            json=dict(request_id="x", revision=0, file=mp3, files=materials()),
        ).status_code
        == 422
    )
    assert c.get(p).json()["revision"] == 0


def test_review_grading_and_exit(core, monkeypatch):
    c, p = core
    monkeypatch.setattr(model, "decide", decisions)
    assert passed(c, p)["done"] == ["a"]

    def turn(r, **kw):
        return c.post(p + "/turn", json=dict(request_id="r" + str(r), revision=r, **kw))

    assert turn(2, text="复习", review_node="b").status_code == 409
    ex = turn(2, text="复习", review_node="a").json()["exercise"]
    assert ex["review"] and ex["node"] == "a"
    assert turn(3, text="复习", review_node="a").status_code == 409
    again = turn(3, command="submit", exercise_id=ex["id"], picks=[1]).json()
    assert again["current"] == "b" and again["exercise"]["review"]
    assert c.get("/api/coaches").json()["coaches"][0]["reviews"][0]["days"] == 0
    assert turn(4, command="end_review").json()["exercise"] is None
    ex = turn(5, text="复习", review_node="a").json()["exercise"]
    result = turn(6, command="submit", exercise_id=ex["id"], picks=[0]).json()
    assert result["current"] == "b" and result["done"] == ["a"]
    assert result["history"][-1]["node"] == "a"
    assert len(c.get("/api/coaches").json()["profile"]["evidence"]) == 1


def test_intervals_and_graph_scope():
    s = create()
    s["done"] = ["a", "b", "c"]
    s["current"] = None

    def attempt(day, outcome="pass"):
        at = datetime(2026, 11, day, 23, tzinfo=BEIJING).timestamp()
        s["history"].append(
            dict(node="c", scope=s["scopes"]["c"], outcome=outcome, at=at)
        )
        return queue(s, at)[0]["days"]

    assert [attempt(i) for i in [1, 1, 2, 5, 12]] == [1, 1, 3, 7, 7]
    assert attempt(13, "assisted") == 1
    assert attempt(14, "retry") == 0
    assert attempt(15) == 1
    changed = plan()
    changed["nodes"][1]["title"] = "重练节拍"
    install(s, Plan.model_validate(changed))
    assert queue(s, 0) == []
    install(s, Plan.model_validate(plan()))
    s["done"] = ["a", "b", "c"]
    assert queue(s, 0) == []


def test_review_readonly():
    state = create()
    state["done"] = ["a"]
    t = advance(state, review_node="a")
    assert "edit_graph" not in model.Agent(state, t).available()


def test_long_document_scattered():
    body = "常规练习，" * 11000 + "压弦位置在此！" + "间奏，" * 18000 + "尾声"
    found = select_passages(body, "压弦位置", 6000)
    assert "压弦位置在此" in found and "尾声" in found and "第 1 字起" in found
    assert len(found) < 6000


def test_pdf_preview(core, monkeypatch):
    from io import BytesIO
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, NameObject, DictionaryObject

    c, p = core
    monkeypatch.setattr(
        model, "decide", lambda *_: pytest.fail("preview sent to model")
    )
    writer = PdfWriter()
    page = writer.add_blank_page(width=180, height=220)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
            NameObject("/Encoding"): NameObject("/WinAnsiEncoding"),
        }
    )
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
    )
    stream = DecodedStreamObject()
    stream.set_data(b"BT /F1 12 Tf 10 10 Td (preview) Tj ET")
    page[NameObject("/Contents")] = stream
    data = BytesIO()
    writer.write(data)
    f = upload("样例.pdf", data.getvalue())
    assert TestClient(app).post("/api/preview", json=f).status_code == 401
    # The same PDF without a font mapping must not silently become replacement characters.
    del page[NameObject("/Resources")]
    damaged = BytesIO()
    writer.write(damaged)
    assert (
        c.post(
            "/api/preview", json=upload("无字体.pdf", damaged.getvalue())
        ).status_code
        == 422
    )
    result = c.post("/api/preview", json=f)
    assert result.status_code == 200 and "preview" in result.json()["text"]
    assert c.get(p).json()["history"] == []
    assert c.post("/api/preview", json=materials()[0]).status_code == 422


def test_images_not_in_json(core, monkeypatch):
    from PIL import Image
    from io import BytesIO

    c, p = core
    calls = scripted(
        monkeypatch,
        [dict(content=json.dumps(dict(action="ask", reply="你想练什么？")))],
    )
    buf = BytesIO()
    Image.new("RGB", (10, 10), "blue").save(buf, format="PNG")
    f = upload("色卡.png", buf.getvalue())
    result = c.post(
        p + "/turn",
        json=dict(
            request_id="image",
            revision=0,
            files=[f, materials()[0], {**f, "name": "另一张.png"}],
        ),
    )
    assert result.status_code == 200
    parts = calls[0]["messages"][1]["content"]
    assert [x["type"] for x in parts] == ["text", "image_url", "image_url"]
    assert f["data"] not in parts[0]["text"] and f["data"] not in result.text
    assert c.get(p + "/assets/image?index=2").content == buf.getvalue()


@pytest.mark.parametrize("code,hint", [(401, "认证"), (403, "权限"), (429, "频繁")])
def test_qwen_diagnostic(monkeypatch, code, hint):
    import httpx
    from fastapi import HTTPException

    monkeypatch.setenv("ATLAS_QWEN_KEY", "test-omni")
    monkeypatch.setenv("ATLAS_QWEN_WORKSPACE", "ws-example")
    client = httpx.Client
    transport = httpx.MockTransport(
        lambda r: httpx.Response(code, text="internal sample")
    )
    monkeypatch.setattr(
        omni.httpx, "Client", lambda **options: client(transport=transport, **options)
    )
    with pytest.raises(HTTPException) as exc:
        omni.observe(b"example", "mp4", "test")
    assert hint in exc.value.detail and "sample" not in exc.value.detail
