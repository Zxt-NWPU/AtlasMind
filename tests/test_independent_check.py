import pytest
from test_api import core as core
from test_teaching_engine import start, submit, turn


@pytest.mark.parametrize("help_stage", [0, 1, 2])
def test_two_step_check_after_help(core, help_stage):
    c, _ = core
    path, s = start(c, "paper", "来一道百分点题")
    s = submit(c, path, s, "10个百分点", helped=True)
    assert s["history"][-1]["outcome"] == "assisted"
    s = turn(c, path, s["revision"], "talk", text="换题独立复验")
    e = s["exercise"]
    assert e["transfer"] and not e.get("hint")
    assert e["comparison"]["values"] == [25, 32]
    if help_stage == 1:
        s = turn(c, path, s["revision"], "hint", exercise_id=e["id"])
    s = submit(c, path, s, "7个百分点")
    e = s["exercise"]
    assert not e.get("input_options") and "first_ok" not in str(s)
    assert e == c.get(path + "/resume").json()["exercise"]
    if help_stage == 2:
        s = turn(c, path, s["revision"], "hint", exercise_id=e["id"])
    s = submit(c, path, s, "不变")
    assert s["history"][-1]["skill_result"]["transfer"]
    assert s["history"][-1]["outcome"] == ("assisted" if help_stage else "pass")
    assert not s["done"] and not s["mastery"]
    s = turn(c, path, s["revision"], "talk", text="换题独立复验")
    assert s["exercise"]["comparison"]["values"] != [25, 32]


@pytest.mark.parametrize("first,base,outcome", [
    ("28%", "25%", "pass"), ("28%", "32%", "retry"), ("7%", "25%", "retry"),
])
def test_check_requires_both_relative_and_basis(core, first, base, outcome):
    c, _ = core
    path, s = start(c, "paper", "来一道增长率题")
    s = submit(c, path, s, "25%", helped=True)
    s = turn(c, path, s["revision"], "talk", text="换题独立复验")
    s = submit(c, path, s, first)
    s = submit(c, path, s, base)
    assert s["history"][-1]["outcome"] == outcome
    assert not s["done"]
