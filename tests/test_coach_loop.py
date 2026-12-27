import json
import pytest
from atlas import model, harness
from atlas.domain import Turn, blank
from test_discovery import add
from test_adaptive import data, turn, stream
from test_agent import scripted, tool
from test_api import core as core


@pytest.mark.parametrize(
    "name,move",
    [
        ("pitch", "defend_claim"),
        ("paper", "compare_quantities"),
        ("uke", "isolate_variable"),
    ],
)
def test_specialist_protocol(core, monkeypatch, name, move):
    c, _ = core
    path = add(c, name)
    args = dict(text="我想动手做对照练习", search=False, coach_loop=True)
    calls = stream(
        monkeypatch,
        dict(intent="practice", compose=dict(steps=[move, "observe"]), lab=name),
        dict(action="teach", reply="先试试看。"),
    )
    before = c.get(path).json()
    result = turn(c, path, 0, "talk", **args)
    assert result["history"][-1]["lab"]["kind"] == name
    assert result["current"] == before["current"] and not result["done"]
    assert "_lesson_path" not in result["history"][-1]
    assert turn(c, path, 0, "talk", **args) == result and len(calls) == 2
    assert "tools" not in calls[0] and calls[1]["thinking"]["type"] == "enabled"
    assert data(calls[1])["coaching_pass"]["plan"]["steps"][0]["action"] == move
    assert not {"compose_skills", "web_search"}.intersection(
        x["function"]["name"] for x in calls[1]["tools"]
    )
    next_calls = stream(
        monkeypatch, dict(intent="answer", lab=name), dict(action="teach", reply="好。")
    )
    after = turn(
        c, path, 1, "talk", text="只解释，别出题", search=False, coach_loop=True
    )
    assert "lab" not in after["history"][-1]
    assert data(next_calls[1])["previous_lab"]["kind"] == name


def test_invalid_proposal_never_writes(core, monkeypatch):
    c, _ = core
    path = add(c, "paper")
    calls = stream(
        monkeypatch,
        dict(intent="practice", lab="uke", compose=dict(steps=["verify"])),
        dict(action="teach", reply="先核对口径。"),
    )
    result = turn(c, path, 0, "talk", text="看这张图", search=False, coach_loop=True)
    planning = data(calls[1])["coaching_pass"]
    assert planning["fallback"] == dict(tool="compose_skills", mode="validated_local_plan")
    assert all(step["action"] != "verify" for step in planning["plan"]["steps"])
    assert "lab" not in result["history"][-1] and not result["done"] and not result["exercise"]
    calls = stream(
        monkeypatch,
        dict(intent="practice", edit_graph={"remove": ["n1"]}),
        dict(action="teach", reply="先核对读数。"),
    )
    again = turn(c, path, 1, "talk", text="再来", search=False, coach_loop=True)
    assert (
        "status" in data(calls[1])["coaching_pass"] and again["plan"] == result["plan"]
    )


def history():
    return [
        dict(
            id=str(i),
            user="记录第" + str(i) + "次。" + "练习读图。" * 90,
            reply="核对日期。" * 90,
        )
        for i in range(120)
    ]


def test_budget_and_verbatim():
    rows = history()
    rows[0]["user"] += "最初基线是十九米。"
    rows[50]["user"] += "更正，改为二十一米。"
    rows[-1]["user"] = "旧说明" * 530 + "实际上只有三次。"
    snapshot = json.dumps(rows)
    pairs, digest = harness.compact(rows, "基线")
    assert len(pairs) == 10 and pairs[0]["ref"] == 1
    assert "十九米" in pairs[0]["user"] and "只有三次" in pairs[-1]["user"]
    assert any(x["kind"] == "correction" for x in digest["excerpts"])
    assert len(json.dumps([pairs, digest], ensure_ascii=False)) < 8500
    assert json.dumps(rows) == snapshot
    first = harness.read(rows, harness.ReadTurn(ref=120))
    rest = harness.read(rows, harness.ReadTurn(ref=120, offset=first["next_offset"]))
    assert first["text"] + rest["text"] == rows[-1]["user"]
    with pytest.raises(ValueError):
        harness.read(rows, harness.ReadTurn(ref=121))


def test_read_only_visible_turns(monkeypatch):
    s = blank()
    s["history"] = history()
    s["history"][0]["user"] = "隐藏样本"
    s["history"][1].update(quote_id="0", user="被撤回的衍生")
    s["history"][2]["user"] = "唯一旧记录，木尺基线七厘米。"
    s["_evidence_visibility"] = {"0": {"all": True}}
    calls = scripted(
        monkeypatch,
        [
            dict(content='{"intent":"explore","read_ref":1}'),
            tool("read_turn", ref=1, side="user"),
            dict(content='{"action":"ask","reply":"你的目标是？"}'),
        ],
    )
    decision, _ = model.decide(
        s, Turn(request_id="aa", revision=0, coach_loop=True, text="木尺基线"), {}
    )
    assert len(calls) == 3 and data(calls[1])["coaching_pass"]["original"][
        "text"
    ].startswith("唯一")
    assert json.loads(calls[2]["messages"][-1]["content"])["text"].startswith("唯一")
    assert "隐藏样本" not in str(calls) and "被撤回的衍生" not in str(calls)
    assert "private" not in str(decision)


def test_map_question_is_scoped_and_read_only(core, monkeypatch):
    c, _ = core
    path = add(c, "paper")
    before = c.get(path).json()
    node = before["route"][-1]
    bad = c.post(
        path + "/turn",
        json=dict(revision=0, request_id="bad", text="解释", topic_node="missing"),
    )
    assert bad.status_code == 422
    calls = stream(
        monkeypatch,
        dict(intent="explain"),
        dict(action="teach", reply="试着核对范围。"),
    )
    result = turn(
        c,
        path,
        0,
        "talk",
        text="帮我讲讲这个节点",
        topic_node=node,
        coach_loop=True,
        search=False,
    )
    assert data(calls[1])["discuss"]["id"] == node
    assert "edit_graph" not in {x["function"]["name"] for x in calls[1]["tools"]}
    for key in ("plan", "current", "done"):
        assert result[key] == before[key]
