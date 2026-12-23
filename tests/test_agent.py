import json

import httpx
import pytest
from atlas import model
from atlas.domain import Decision, apply
from atlas.graph import Edit, Workspace
from test_domain import advance, create


def tool(name, **args):
    return dict(
        role="assistant",
        reasoning_content="private",
        content=None,
        tool_calls=[
            dict(
                id="op",
                type="function",
                function=dict(name=name, arguments=json.dumps(args)),
            )
        ],
    )


def scripted(monkeypatch, replies):
    bodies = []

    def handler(request):
        data = json.loads(request.content)
        bodies.append(data)
        return httpx.Response(200, json={"choices": [{"message": replies.pop(0)}]})

    monkeypatch.setattr(
        model,
        "client",
        lambda: httpx.Client(
            base_url=model.BASE, transport=httpx.MockTransport(handler)
        ),
    )
    return bodies


def test_loop(monkeypatch):
    s = create()
    t = advance(s)
    t.quote_id = "0"
    bodies = scripted(
        monkeypatch,
        [
            tool("read_graph", id="a"),
            tool("edit_graph", set_requires=[dict(id="a", requires=["c"])]),
            tool(
                "edit_graph",
                add=[
                    dict(
                        id="tap",
                        title="跟拍",
                        lesson=dict(
                            objective="听着点击声跟拍",
                            steps=["跟拍八次"],
                            criteria=["八拍不中断"],
                        ),
                    )
                ],
                set_requires=[dict(id="a", requires=["tap"])],
            ),
            dict(content='{"action":"teach","reply":"先跟拍。"}'),
        ],
    )
    decision, _ = model.decide(s, t, {})
    assert s["current"] == "a"
    assert json.loads(bodies[0]["messages"][1]["content"])["quoted_reply"] == "试一次"
    assert bodies[1]["messages"][-2]["reasoning_content"] == "private"
    assert "循环" in bodies[2]["messages"][-1]["content"]
    assert bodies[-1]["thinking"]["type"] == "enabled"
    apply(s, t, decision, {})
    assert s["current"] == "tap" and len(s["history"][-1]["changes"]) == 2
    assert "private" not in str(s)
    apply(s, advance(s, "undo"), None, {})
    assert s["current"] == "a" and "tap" not in s["route"]


def test_batch():
    s = create()
    work = Workspace(s)
    work.edit(Edit(rename=[dict(id="a", title="四拍")]))
    for patch in [
        dict(remove=["b"]),
        dict(add=[dict(id="b", title="重复")]),
        dict(set_requires=[dict(id="a", requires=["c"])]),
        dict(rename=[dict(id="a", title="坏"), dict(id="none", title="错")]),
    ]:
        with pytest.raises(ValueError):
            work.edit(Edit(**patch))
        assert work.plan.nodes[1].title == "四拍"
    assert work.edit(Edit(goal="即兴伴奏"))["needs_confirmation"]
    assert s["plan"]["goal"] == "弹唱"


def test_review_read_only(monkeypatch):
    s = create()
    apply(
        s,
        advance(s),
        Decision(
            action="assess",
            reply="试试",
            exercise=dict(
                title="节奏", kind="explain", prompt="数一数", criteria=["稳定"]
            ),
        ),
        {},
    )
    original = s["exercise"].copy()
    agent = model.Agent(s, advance(s))
    agent.run(None, tool("edit_graph", stage="跟节奏")["tool_calls"][0]["function"])
    d, _ = agent.finish(dict(action="teach", reply="好"), s, advance(s))
    apply(s, advance(s), d, {})
    assert s["exercise"] == original
    t = advance(s, "submit")
    bodies = scripted(
        monkeypatch,
        [
            tool("edit_graph", goal="其他"),
            dict(content='{"action":"review","reply":"再试一次","outcome":"retry"}'),
        ],
    )
    d, _ = model.decide(s, t, {})
    assert all(x["function"]["name"] != "edit_graph" for x in bodies[0]["tools"])
    assert "不可用" in bodies[1]["messages"][-1]["content"]
    assert d.plan is None


def test_do_not_replace_or_commit_partial(monkeypatch):
    s = create()
    agent = model.Agent(s, advance(s))
    with pytest.raises(ValueError):
        agent.finish(dict(action="revise", plan=s["plan"], reply="好"), s, advance(s))
    scripted(
        monkeypatch,
        [
            tool("edit_graph", stage="跟节奏"),
            tool("edit_graph", remove=["a"]),
            dict(content='{"action":"teach","reply":"完成"}'),
        ],
    )
    with pytest.raises(ValueError):
        model.decide(s, advance(s), {})
    assert s["plan"]["stage"] == "合奏"
