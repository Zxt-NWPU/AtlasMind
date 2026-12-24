"""Run with the release service tree or the current tree. No provider requests."""

import os
import pytest
from atlas import model
from atlas.domain import Plan, install
from test_api import core as core
from test_ability_launch import launch
from test_adaptive import turn, stream
from test_coach_continuity import clock, save_state, change
from test_discovery import add
from test_domain import plan

TOPICS = [
    ("pitch", "答辩", "具体说出谁在何处遇到了困难", "新生找不到借书入口"),
    ("paper", "论文读图", "比较两个比例时先核对什么", "先核对两组样本的总数"),
    ("uke", "尤克里里", "说出在哪一拍出现了停顿", "第四拍换弦时停下"),
    (None, "讲清循环", "举一个循环退出的边界条件", "计数到三次就退出"),
]


@pytest.mark.parametrize("guide,title,prompt,answer", TOPICS)
@pytest.mark.parametrize("case", ["warmup", "hints", "correct"])
def test_cross_day(core, monkeypatch, guide, title, prompt, answer, case):
    c, p = core
    now = clock(monkeypatch)
    if guide:
        p = add(c, guide)
    else:

        def custom(state):
            value = plan(title)
            value["stage"] = "解释一段程序"
            for row, name in zip(value["nodes"], ["解释输出", "描述循环", "说明边界"]):
                row["title"] = name
            install(state, Plan(**value))
            state.update(name="小易")

        save_state(p, custom)

    def check_report():
        if not os.getenv("ATLAS_COMPARE_PRE_REFLECTION"):
            report = c.get(p + "/reflection").json()
            assert not report["proof"]
            return report

    if case == "warmup":
        monkeypatch.setattr(
            model, "decide", lambda *_: pytest.fail("unexpected model call")
        )
        turn(c, p, 0, "talk", text="今天只有一分钟")
        change(c, p, 1, offer="r0")
        item = c.get("/api/today?minutes=30").json()[0]
        assert item["launch"]["kind"] == "warmup"
        assert launch(c, p, item, response="我只试了第一步").is_success
        now.now += 86400
        assert launch(c, p, item, rid="late").status_code == 409
        assert not c.get(p).json()["done"]
        report = check_report()
        if report:
            assert (
                not report["recent"]
                and report["next_step"]["launch"]["day"] != item["launch"]["day"]
            )
        return
    feedback = dict(
        action="review",
        reply="这次给出了具体的例子。",
        approach="根据回答核对例子。",
        outcome="pass",
        marks=[dict(criterion=0, result="met", reason="举出了具体例子")],
    )
    hints = (
        [dict(clue="先确定情境。"), dict(clue="只举第一个例子，描述实际情况。")]
        if case == "hints"
        else []
    )
    calls = stream(monkeypatch, *hints, feedback)
    task = dict(title=title, prompt=prompt, criteria=["提供一个具体例子"])
    ex = turn(c, p, 0, "rehearse", rehearsal=dict(task=task))["exercise"]
    for i in range(1, len(hints) + 1):
        turn(c, p, i, "hint", exercise_id=ex["id"], hint_level=i)
    now.now += 86400
    state = c.get(p).json()
    assert state["exercise"]["id"] == ex["id"]
    params = dict(exercise_id=ex["id"], text=answer)
    rev = state["revision"]
    state = turn(c, p, rev, "submit", **params)
    # Reconnect after losing a successful response.
    assert turn(c, p, rev, "submit", **params)["revision"] == state["revision"]
    assert len(calls) == len(hints) + 1 and not state["done"]
    row = state["history"][-1]
    if case == "correct":
        assert c.post(
            p + "/evidence/" + row["id"],
            json=dict(
                revision=state["revision"],
                action="correct",
                note="我刚才描述的不是这次经历",
            ),
        ).is_success
    else:
        assert row["outcome"] == "assisted"
    now.now += 86400
    report = check_report()
    if report:
        if case == "correct":
            assert not report["recent"] and not report["gap"]
        else:
            assert (
                report["recent"]["outcome"] == "assisted"
                and report["recent"]["rehearsal"]
            )
    assert not c.get(p).json()["mastery"]
