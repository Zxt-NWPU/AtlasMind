from atlas.media import document
from atlas.domain import Decision
from atlas import model
from test_api import core as core
import base64


def test_untrusted():
    text = document(
        "<meta http-equiv=refresh><script>alert(1)</script><img src=x onerror=alert(2)><details onclick=x><summary>自测</summary>翻开</details>"
    )
    assert (
        "<script" not in text
        and "onclick" not in text
        and "<img" not in text
        and "refresh" not in text
    )
    assert "<details><summary>自测</summary>翻开</details>" in text


def test_file(core, monkeypatch):
    c, p = core

    def decide(s, t, profile, attachment):
        assert attachment["excerpt"] == "这是真实的回答"
        return Decision(
            action="ask",
            reply="想再试试吗",
            artifact=dict(kind="html", title="卡片", content="<b>问题</b>"),
        ), []

    monkeypatch.setattr(model, "decide", decide)
    raw = "这是真实的回答".encode()
    f = dict(name="note.txt", data=base64.b64encode(raw).decode())
    t = dict(request_id="file", revision=0, file=f)
    r = c.post(p + "/turn", json=t)
    assert (
        r.status_code == 200
        and "Content-Security-Policy" in r.json()["history"][0]["artifact"]["content"]
    )
    assert c.get(p + "/assets/file").content == raw
    c.post("/api/logout")
    assert c.get(p + "/assets/file").status_code == 401


def test_refuse(core):
    c, p = core
    for name in ["photo.png", "abc.exe", "empty.wav"]:
        t = dict(request_id="n", revision=0, file=dict(name=name, data="eA=="))
        assert c.post(p + "/turn", json=t).status_code == 422
    assert c.get(p).json()["revision"] == 0
