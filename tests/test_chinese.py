import base64
from uuid import uuid4

import pytest
from atlas import model
from atlas.domain import Decision
from atlas.retrieval import terms
from test_api import core as core


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "gbk", "gb18030", "utf-16"])
def test_notes(core, monkeypatch, encoding):
    c, p = core
    text = "记录，节拍\r\n第一小节，四拍。"
    if encoding != "gbk":
        text += "\n𠮷，樂 🎶"
    raw = text.encode(encoding)

    def decide(s, t, profile, attachment):
        assert attachment["excerpt"] == text
        return Decision(
            action="ask",
            reply="再试一次？",
            artifact=dict(
                title="复习卡《乐理》", kind="html", content="<b>" + text + "</b>"
            ),
        ), []

    monkeypatch.setattr(model, "decide", decide)
    payload = dict(
        request_id="doc",
        revision=0,
        file=dict(name="和弦《练习》.csv", data=base64.b64encode(raw).decode()),
    )
    assert c.post(p + "/turn", json=payload).is_success
    row = c.get(p).json()["history"][0]
    assert row["media"]["name"] == payload["file"]["name"]
    assert text in row["artifact"]["content"]
    assert c.get(p + "/assets/doc").content == raw


def test_quote_scoped(core, monkeypatch):
    c, p = core
    monkeypatch.setattr(
        model,
        "decide",
        lambda *args: (Decision(action="ask", reply="你听到了什么？"), []),
    )
    rid = uuid4().hex
    assert c.post(
        p + "/turn", json=dict(request_id=rid, revision=0, text="节拍")
    ).is_success
    other = "/api/coaches/" + c.post("/api/coaches").json()["id"]
    data = dict(request_id="q", revision=0, text="接着说", quote_id=rid)
    assert c.post(other + "/turn", json=data).status_code == 422
    assert not c.get(other).json()["history"]
    assert (
        c.post(p + "/turn", json=dict(data, revision=1)).json()["history"][-1][
            "quote_id"
        ]
        == rid
    )


def test_terms():
    assert list(terms("𠮷野家 ＣＳＶ")) == ["𠮷野", "野家", "csv"]
