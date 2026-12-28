import pytest
from atlas import model
from atlas.domain import Decision
from atlas.node_library import conversation_links
from test_api import core as core
from test_domain import plan


@pytest.mark.parametrize("url", [
    "http://example.org", "https://a.local/video", "https://host.internal",
    "https://127.0.0.1/", "https://a:b@example.org",
    "https://example.org:4433", "https://example.org/a b",
])
def test_unsafe_urls_do_not_create_actions(url):
    decision = Decision(action="teach", reply="见 [1]", learning_links=[1, 2])
    assert not conversation_links(decision, [dict(url=url, title="资料")])


def test_explicit_selection_and_replay(core, monkeypatch):
    c, path = core
    refs = [
        dict(title="目录", url="https://www.bilibili.com/"),
        dict(title="示范", url="https://www.bilibili.com/video/BV1234567890/?p=2"),
        dict(title="摘要", url="https://example.org/read"),
    ]

    def decide(*args):
        return Decision(action="create", name="小荷", plan=plan(),
                        reply="先听第一拍。", learning_links=[2, 3]), refs

    monkeypatch.setattr(model, "decide", decide)
    response = c.post(path + "/turn", json=dict(request_id="vid", revision=0, text="找个弹唱视频"))
    assert response.status_code == 200
    for state in (response.json(), c.get(path).json()):
        row = state["history"][-1]
        assert row["learning_links"] == [
            {"source": 2, "kind": "video"}, {"source": 3, "kind": "read"}
        ]
        assert row["sources"][1]["url"] == refs[1]["url"]
        assert not state["done"]


def test_citations_and_domain_boundaries():
    a = dict(title="合成页", url="https://www.bilibili.com.example.org/video/BV1234567890")
    b = dict(title="示范", url="https://www.youtube.com/watch?v=abcde123456")
    d = Decision(action="teach", reply="见 [1]、[2] 和 [4]，代码 `a[3]`。")
    assert conversation_links(d, [a, a, b, b]) == [
        {"source": 1, "kind": "read"}, {"source": 4, "kind": "video"}
    ]
    d._probe = True
    assert not conversation_links(d, [a, b])
