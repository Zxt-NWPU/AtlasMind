import pytest
from atlas.domain import Decision, Plan, Turn, blank, apply


def advance(s, cmd="talk", **kw):
    t = Turn(
        revision=s["revision"],
        request_id=str(s["revision"]),
        command=cmd,
        text="我想学",
        exercise_id=s["exercise"]["id"] if s["exercise"] else None,
        **kw,
    )
    return t


def plan(goal="弹唱"):
    return dict(
        goal=goal,
        stage="合奏",
        nodes=[
            dict(id="c", title="合奏", requires=["a", "b"]),
            dict(id="a", title="节拍"),
            dict(id="b", title="音准"),
        ],
    )


def create():
    s = blank()
    apply(
        s,
        advance(s),
        Decision(action="create", name="小夏", plan=plan(), reply="试一次"),
        {},
    )
    return s


def test_open_length():
    s = blank()
    for i in range(8):
        apply(s, advance(s), Decision(action="ask", reply="上次卡在哪里？"), {})
        assert s["plan"] is None and s["revision"] == i + 1
    assert create()["route"] == ["a", "b", "c"]


@pytest.mark.parametrize("edges", [["x"], ["c"]])
def test_graph(edges):
    p = plan()
    p["nodes"][1]["requires"] = edges
    with pytest.raises(ValueError):
        Plan(**p)


def test_control():
    s = create()
    apply(s, advance(s, "skip"), None, {})
    assert s["current"] == "b" and not s["done"]
    apply(s, advance(s, "undo"), None, {})
    assert s["current"] == "a"
    apply(
        s,
        advance(s),
        Decision(action="revise", reply="换目标？", plan=plan("吉他")),
        {},
    )
    assert s["plan"]["goal"] == "弹唱" and s["pending"]
    apply(s, advance(s, "confirm"), None, {})
    assert s["plan"]["goal"] == "吉他"
    apply(s, advance(s, "undo"), None, {})
    assert s["plan"]["goal"] == "弹唱"


@pytest.mark.parametrize(
    "kind",
    ["choice", "multiple", "order", "diagnose", "project", "roleplay", "explain"],
)
def test_assess(kind):
    s = create()
    for assisted in (True, False):
        apply(
            s,
            advance(s),
            Decision(
                action="assess",
                reply="试试",
                exercise=dict(
                    kind=kind,
                    title="入门",
                    prompt="试一遍",
                    items=["a", "b"],
                    criteria=["节拍"],
                ),
            ),
            {},
        )
        t = advance(
            s, "submit", helped=assisted, picks=[0, 1] if kind == "order" else [0]
        )
        apply(s, t, Decision(action="review", reply="好", outcome="pass"), {})
        assert s["current"] == ("a" if assisted else "b")
    assert len(s["done"]) == 1 and s["history"][-1]["exercise"]["id"] == t.exercise_id


def test_stale():
    s = create()
    with pytest.raises(ValueError):
        apply(
            s,
            advance(s, "submit"),
            Decision(action="review", reply="好", outcome="pass"),
            {},
        )
    assert not s["done"]


def test_memory():
    s = create()
    p = {}
    apply(
        s,
        advance(s),
        Decision(action="teach", reply="好", personal="慢练", preference="先示范"),
        p,
    )
    assert p["preference"] == "先示范" and s["personal"] == "慢练"
    apply(s, advance(s, "inherit"), None, p)
    assert s["personal"] is None and p["preference"] == "先示范"


def detailed_plan():
    data = plan()
    for n in data["nodes"]:
        n["lesson"] = dict(
            objective="在录音中核对" + n["title"],
            steps=["录下完整片段"],
            criteria=["可独立指出偏差"],
        )
    return data
