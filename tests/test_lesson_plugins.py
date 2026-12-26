import json
from pathlib import Path

import pytest

from atlas import model
from atlas.instruments import concise_reply, measure
from experiments.coach_bench.run import CASES, prompt, grade
from experiments.coach_bench.report import report
from experiments.coloros import Preview, demo, ERRORS
from test_domain import create, advance
from test_agent import scripted, tool
from experiments.coach_bench.blind import packet, score


def test_recompute():
    data = json.loads(
        (
            Path(__file__).resolve().parents[1] / "experiments/coach_bench/results.json"
        ).read_text(encoding="utf8")
    )
    assert data["summary"] == report(data["samples"])
    assert not any(grade(CASES[0], "").values())
    with pytest.raises(ValueError):
        report(data["samples"][:-1])


@pytest.mark.parametrize(
    "index,method", [(1, "paired_gain"), (3, "conversion"), (8, "beat_gap")]
)
def test_short_mode(monkeypatch, index, method):
    s = create()
    t = advance(s, coach_loop=True, search=False)
    t.text = prompt(CASES[index])
    calls = scripted(
        monkeypatch,
        [
            dict(
                content=json.dumps(
                    dict(
                        intent="answer",
                        instrument=method,
                        quick_question="能举出影响这次比较的一个因素吗？",
                    )
                )
            )
        ],
    )
    d, _ = model.decide(s, t, {})
    assert len(calls) == 1 and all(grade(CASES[index], d.reply).values())
    assert d.action == "teach" and not d.plan and not d.exercise


def test_router_cannot_overrule_search_or_invent_figures(monkeypatch):
    s = create()
    t = advance(s, coach_loop=True, search=True)
    t.text = prompt(CASES[0])
    queries = []
    monkeypatch.setattr(model, "search", lambda _, q: queries.append(q) or [])
    calls = scripted(
        monkeypatch,
        [
            dict(
                content=json.dumps(
                    dict(
                        intent="answer",
                        instrument="paired_gain",
                        quick_question="你会增加什么观测？",
                    )
                )
            ),
            tool("web_search", query="平行趋势假设"),
            dict(content='{"action":"teach","reply":"还缺少可比性证据。"}'),
        ],
    )
    model.decide(s, t, {})
    assert queries == ["平行趋势假设"]
    assert [a["function"]["name"] for a in calls[1]["tools"]] == ["web_search"]
    assert (
        concise_reply(
            "conversion",
            measure("conversion", prompt(CASES[3])),
            "为什么你有90个客户？",
        )
        is None
    )
    assert (
        concise_reply(
            "beat_gap",
            measure("beat_gap", "目标120BPM，点击时刻（毫秒）：0,505,1000"),
            "为什么？",
        )
        is None
    )


def test_preview():
    rows = demo()["events"]
    assert [r["intentAction"]["actionStatus"] for r in rows] == [0, 1, 2, 0, 2]
    assert len({r["identifier"] for r in rows}) == 5
    a, b, c, d, e = [r["intentEntity"]["entityId"] for r in rows]
    assert a == b == c and d == e and a != d
    assert all(r["intentEntity"]["entityName"] == "TASK" for r in rows)


def test_blind_scoring(tmp_path):
    import csv

    folder = tmp_path / "blind"
    packet(folder)
    with (folder / "review.csv").open(encoding="utf-8-sig", newline="") as f:
        header, *rows = list(csv.reader(f))
    assert len(rows) == 36
    with pytest.raises(ValueError):
        score(folder, folder / "review.csv")

    def save():
        with (folder / "copy.csv").open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(header)
            for row in rows:
                writer.writerow([*row[:3], 1, 0, 1, ""])

    save()
    assert all(
        list(v.values()) == [9, 0, 9]
        for v in score(folder, folder / "copy.csv").values()
    )
    rows[0] = rows[-1]
    save()
    with pytest.raises(ValueError):
        score(folder, folder / "copy.csv")


def test_no_leak_or_replay():
    live = dict(
        version=1,
        action="resume",
        state="active",
        revision=4,
        round=1,
        server_ms=1,
        expires_ms=80,
        activity="sensitive",
        text="sensitive",
    )
    p = Preview()
    initial = p.render(live, 1)
    assert "sensitive" not in json.dumps(initial)
    assert p.render(dict(live, revision=3, state="end"), 2) is None
    assert p.render(live, 2) is None
    assert p.render(live, 80)["intentEntity"]["milestone"]["code"] == 51
    assert p.render(live, 1) is None
    new = p.render(dict(live, revision=5), 4)
    assert p.discard()["entityIds"] == [new["intentEntity"]["entityId"]]
    assert p.discard() is None and p.render(live, 5) is None
    for error in (*ERRORS, None, False, "0", 123):
        p = Preview()
        p.result(error)
        assert p.render(live, 1) is None
