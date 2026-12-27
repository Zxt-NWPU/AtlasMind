"""Offline checks for real remote adapters. The online probe uses only fixed topics."""

import pytest
from atlas import model, public_sources, remote_lessons
from test_domain import advance, create
from test_agent import scripted
from test_adaptive import data


def test_teaching_citations_do_not_mutate_map():
    state = create()
    t = advance(state)
    agent = model.Agent(state, t)
    agent.refs = [
        dict(
            title="目录",
            url="https://deepwiki.com/pandas-dev/pandas",
            summary="项目目录",
        )
    ]
    d, refs = agent.finish(
        dict(
            action="teach",
            reply="在目录中找分组部分[1]。",
            node_sources=[dict(node="a", sources=[1])],
        ),
        state,
        t,
    )
    assert refs and not d._materials and not d.node_sources
    assert not state.get("_library")


@pytest.mark.parametrize(
    "text,service,key",
    [
        ("查 pandas 分组聚合的文档", "context7", "pandas_group"),
        ("请用 Context7 看 pandas 缺失值", "context7", "pandas_null"),
        ("查一下 numpy 广播示例", "context7", "numpy_shape"),
        ("matplotlib 子图用法", "context7", "matplotlib_axes"),
        ("查 pytest 参数化示例", "context7", "pytest_cases"),
        ("Zotero 项目结构", "deepwiki", "zotero"),
        ("DeepWiki Audacity 标记", "deepwiki", "audacity"),
        ("Cloudflare Workers 的 fetch", "cloudflare", "worker_fetch"),
        ("Cloudflare Pages 路由", "cloudflare", "pages_routes"),
    ],
)
def test_fixed_topics(text, service, key):
    value = public_sources.offers(text + " 我自己的私密作业内容")
    assert value[service] == key
    assert "私密" not in str(remote_lessons.parameters(service, key))
    assert not public_sources.offers("别查 " + text)
    assert remote_lessons.exercise(service, key)["evidence"]


def test_excerpts_and_spoofed_urls():
    ctx = "### Named aggregation\n\nSource: https://github.com/pandas-dev/pandas/blob/main/doc/source/guide.rst\n\nExample"
    rows = remote_lessons.extract("context7", "pandas_group", ctx)
    assert len(rows) == 1 and rows[0]["summary"] == "Example"
    for invalid in ["github.com.bad", "github.com@bad.example", "example.org"]:
        assert not remote_lessons.extract(
            "context7", "pandas_group", ctx.replace("github.com", invalid)
        )
    assert not remote_lessons.extract(
        "context7", "pandas_group", ctx.replace("pandas-dev", "wrong")
    )
    xml = "<result><url>https://developers.cloudflare.com/pages/functions/</url><title>Routes</title><text>Paths</text></result>"
    assert len(remote_lessons.extract("cloudflare", "pages_routes", xml * 2)) == 1
    assert not remote_lessons.extract("cloudflare", "worker_fetch", xml)
    assert not remote_lessons.extract(
        "cloudflare", "pages_routes", xml.replace("functions/", "../admin")
    )
    with pytest.raises(ValueError):
        remote_lessons.extract(
            "deepwiki", "pandas_group", "Available pages for different/repo:\n- 1 Demo"
        )
    assert not public_sources.lookup("context7", "https://example.org")
    with pytest.raises(ValueError):
        remote_lessons.parameters("deepwiki", "worker_fetch")


def test_cache_scoped_by_service(monkeypatch):
    calls = []

    async def lookup(service, key):
        calls.append((service, key))
        return [{"title": service}]

    monkeypatch.setattr(remote_lessons, "fetch", lookup)
    monkeypatch.setattr(public_sources, "_docs", {})
    public_sources.lookup("context7", "pandas_group")[0]["title"] = "mutated"
    assert public_sources.lookup("context7", "pandas_group")[0]["title"] == "context7"
    assert public_sources.lookup("deepwiki", "pandas_group")[0]["title"] == "deepwiki"
    assert len(calls) == 2


def test_partial_failure_two_requested_sources(monkeypatch):
    seen = []

    def lookup(k, v):
        seen.append(k)
        if k == "context7":
            return []
        return [
            dict(
                url="https://deepwiki.com/pandas-dev/pandas",
                title="目录",
                summary="仅供定位",
            )
        ]

    monkeypatch.setattr(public_sources, "lookup", lookup)
    s = create()
    t = advance(s, coach_loop=True)
    t.text = "只查 Context7 和 DeepWiki，用 pandas 分组文档和项目结构带我练习"
    calls = scripted(
        monkeypatch,
        [
            dict(
                content='{"intent":"practice","compose":{"steps":["observe","contrast"]}}'
            ),
            dict(content='{"action":"teach","reply":"文档未核实，先在目录定位。"}'),
        ],
    )
    d, refs = model.decide(s, t, {})
    dispatch = data(calls[0])
    assert dispatch["document_exercises"][0]["method"] == "observe"
    answers = data(calls[1])["requested_sources"]
    assert (
        "error" in answers["context7"]
        and answers["deepwiki"]["sources"][0]["number"] == 1
    )
    assert set(seen) == {"context7", "deepwiki"} and len(refs) == 1
    assert not {"web_search", "read_reference", "match_resources"} & {
        x["function"]["name"] for x in calls[1]["tools"]
    }
    assert d._lesson_path["actions"] == ["observe", "contrast"]


@pytest.mark.parametrize(
    "message,search",
    [
        ("只查 Context7 pandas 分组聚合文档", False),
        ("不联网，解释 pandas 分组聚合文档", None),
    ],
)
def test_offline_no_external_calls(message, search, monkeypatch):
    monkeypatch.setattr(public_sources, "lookup", lambda *a: pytest.fail("offline"))
    s = create()
    t = advance(s, search=search)
    t.text = message
    calls = scripted(
        monkeypatch, [dict(content='{"action":"teach","reply":"先预测每组几行。"}')]
    )
    _, refs = model.decide(s, t, {})
    assert not refs and not data(calls[0]).get("requested_source")
    assert "web_search" not in {x["function"]["name"] for x in calls[0]["tools"]}
