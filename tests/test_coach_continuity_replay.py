"""Replay anonymous practice inputs with either AtlasMind release on PYTHONPATH."""

import json
from datetime import datetime
from pathlib import Path

import pytest

from atlas import continuity, session_plan
from atlas.review import BEIJING


CASES = json.loads(
    (Path(__file__).parent / "fixtures" / "coach-continuity-replay.json").read_text(
        encoding="utf8"
    )
)


def replay(case):
    base = datetime(2026, 12, 21, 12, tzinfo=BEIJING).timestamp()
    current = case["current"]
    nodes = [
        dict(
            id=key,
            title=title,
            requires=[],
            lesson=dict(criteria=criteria, criterion_ids=ids),
        )
        for key, (title, criteria, ids) in case["nodes"].items()
    ]
    history = []
    for key, node, scope, minutes, outcome, helped, answer, marks in case["attempts"]:
        history.append(
            dict(
                id=key,
                node=node,
                scope=scope,
                at=base + 60 * minutes,
                outcome=outcome,
                helped=helped,
                user=answer,
                exercise=dict(
                    criteria=[m[0] for m in marks], criterion_ids=[m[1] for m in marks]
                ),
                marks=[
                    dict(title=title, result=result, reason="合成作答")
                    for title, _, result in marks
                ],
            )
        )
    state = dict(
        plan={"nodes": nodes},
        scopes={n["id"]: "live" for n in nodes},
        current=current,
        done=[n["id"] for n in nodes if n["id"] != current],
        route=list(case["nodes"]),
        history=history,
        exercise=case.get("exercise"),
    )
    at = base + 2 * 86400
    review = continuity.reviews(state, at)
    actions = session_plan.choose([session_plan.options(state, at)], 5)
    ranked = next(iter(review))
    top = next(iter(actions))
    obs = continuity.observations(state)
    return dict(
        order=[r["node"] for r in review],
        today=top["node"],
        basis=ranked.get("basis"),
        today_basis=top.get("basis"),
        review_interval=ranked["interval"],
        gaps=[[g["title"], g["count"]] for g in obs[ranked["node"]]["gaps"]],
    )


@pytest.mark.parametrize("case", CASES, ids=[case["case"] for case in CASES])
def test_anonymous_coach_replay(case):
    actual = replay(case)
    assert {k: actual[k] for k in case["expected"]} == case["expected"]


if __name__ == "__main__":
    for case in CASES:
        actual = replay(case)
        differences = [
            k for k, expected in case["expected"].items() if actual[k] != expected
        ]
        print(
            json.dumps(
                dict(
                    case=case["case"],
                    expected=case["expected"],
                    actual=actual,
                    differences=differences,
                ),
                ensure_ascii=False,
            )
        )
