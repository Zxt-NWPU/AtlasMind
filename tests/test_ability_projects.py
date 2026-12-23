from base64 import b64encode
from copy import deepcopy

import pytest

from atlas import model, projects
from atlas.domain import Decision, Plan, install
from test_adaptive import data, opening, stream, turn
from test_api import core as core
from test_coach_continuity import save_state
from test_discovery import add, other_client


CASES = [
    (
        "pitch",
        "我想试一次完整答辩",
        "大家都需要",
        "借书新生找不到入口。六名新生只测过一次。",
        "如果评委问样本来自两所学校，你会补查什么？",
        "两校分别抽样，记录入口和完成时间。",
    ),
    (
        "paper",
        "我想试一次完整读图",
        "人数提高了百分之五十",
        "三月从20人到30人。周末组没有同幅增长。",
        "换一张每周样本数变化的图，先确认哪个基数？",
        "先按周读取实际样本数，再比较同一时间段。",
    ),
    (
        "uke",
        "我想试一次空弦和换弦对照",
        "我会弹",
        "自述空弦能接上。换弦后空一拍，没录音无法核对。",
        "把和弦改成另一组，空弦和换弦的自述会怎样记录？",
        "按同速分别记录空弦和另一组换弦后的停顿位置。",
    ),
]


def request(c, url, **payload):
    r = c.post(url, json=payload)
    assert r.is_success, r.text
    return r.json()


@pytest.mark.parametrize("guide,phrase,first,second,variation,transfer", CASES)
def test_two_drafts_and_independent_transfer(
    core, monkeypatch, guide, phrase, first, second, variation, transfer
):
    c, _ = core
    path = add(c, guide)
    intro = turn(c, path, 0, "talk", text=phrase)
    offer = intro["history"][-1]["project_offer"]
    assert len(offer["spec"]["nodes"]) == 2
    blocked = c.post(
        path + "/projects", json=dict(revision=1, offer="r0", request_id="create")
    )
    assert blocked.status_code == 409 and blocked.json()["detail"]["prerequisites"] == [
        guide + "_1"
    ]

    def ready(state):
        state.update(done=[state["route"][0]], current=state["route"][1])

    save_state(path, ready)
    calls = stream(monkeypatch, opening)
    exercise = turn(c, path, 1)["exercise"]
    assert len(calls) == 1
    started = request(
        c, path + "/projects", revision=2, offer="r0", request_id="create"
    )
    project = started["project"]
    url = path + "/projects/" + project["id"]
    assert other_client().get(url).status_code == 404
    attempts = []

    def grade(item, write, criteria, materials):
        attempts.append((write.action, criteria))
        assert not materials
        return projects.Feedback(
            marks=[
                dict(
                    criterion=i,
                    result="partial" if write.text == first else "met",
                    note="依据原文继续核对",
                    quote=write.text,
                )
                for i in criteria
            ],
            next_step="下一次只核对这一项",
            transfer_question=variation if write.text == second else None,
            transfer_criterion=0 if write.text == second else None,
        )

    monkeypatch.setattr(model, "grade_project", grade)
    draft = request(
        c, url, revision=3, version=0, request_id="save", action="draft", text=first
    )
    assert draft["project"]["draft"]["text"] == first and not attempts
    first_result = request(
        c, url, revision=4, version=1, request_id="one", action="submit", text=first
    )
    assert first_result["project"]["status"] == "revise"
    second_payload = dict(
        revision=5,
        version=2,
        request_id="two",
        action="submit",
        parent="one",
        text=second,
    )
    ready_result = request(c, url, **second_payload)
    assert ready_result["project"]["transfer"]["question"] == variation
    request(c, url, **second_payload)
    assert len(attempts) == 2
    compared = c.get(url + "/compare", params=dict(left="one", right="two")).json()
    assert all(
        item["before"]["result"] == "partial" and item["after"]["result"] == "met"
        for item in compared["common"]
    )
    assert (
        c.post(
            url,
            json=dict(
                revision=6,
                version=3,
                request_id="copy",
                action="transfer",
                parent="two",
                text=second,
            ),
        ).status_code
        == 409
    )
    finished = request(
        c,
        url,
        revision=6,
        version=3,
        request_id="new",
        action="transfer",
        parent="two",
        text=transfer,
    )
    assert finished["project"]["status"] == "complete" and attempts[-1] == (
        "transfer",
        [0],
    )
    state = c.get(path).json()
    assert state["exercise"]["id"] == exercise["id"] and state["done"] == [guide + "_1"]
    assert (
        "text" not in c.get(path + "/projects").json()["projects"][0]["submissions"][0]
    )

    def changed(doc):
        plan = deepcopy(doc["plan"])
        plan["nodes"][0]["title"] += "改版"
        install(doc, Plan.model_validate(plan))

    save_state(path, changed)
    past = c.get(url).json()["project"]
    assert not past["valid"] and [r["text"] for r in past["submissions"]] == [
        first,
        second,
        transfer,
    ]


def test_grade_checks_real_owned_attachment_quote(core, monkeypatch):
    c, _ = core
    path = add(c, "pitch")
    quote = "实际记录：六人参加"
    monkeypatch.setattr(
        model, "decide", lambda *_: (Decision(action="teach", reply="已收到材料"), [])
    )
    turn(
        c,
        path,
        0,
        "talk",
        text="附上本次样本",
        files=[
            dict(name="sample.txt", data=b64encode(quote.encode()).decode()),
        ],
    )
    turn(c, path, 1, "talk", text="我想试一次完整答辩")
    save_state(path, lambda s: s.update(done=["pitch_1"], current="pitch_2"))
    item = request(c, path + "/projects", revision=2, offer="r1", request_id="start")[
        "project"
    ]
    url = path + "/projects/" + item["id"]
    response = dict(
        marks=[
            dict(
                criterion=0, result="met", quote="不存在", material=0, note="引用错误"
            ),
            dict(criterion=1, result="missing", note="解释比较边界"),
        ],
        next_step="补一条样本限制",
    )
    calls = stream(monkeypatch, response)
    payload = dict(
        revision=3,
        version=0,
        action="submit",
        request_id="work",
        text="首次提交",
        materials=[{"turn": "r0"}],
    )
    bad = c.post(url, json=payload)
    assert bad.status_code == 422 and c.get(url).json()["project"]["version"] == 0
    assert quote in data(calls[0])["materials"][0]["evidence"]
    response["marks"][0]["quote"] = quote
    stream(monkeypatch, response)
    saved = request(c, url, **payload)["project"]
    assert saved["submissions"][0]["materials"] == [{"turn": "r0", "index": 0}]
