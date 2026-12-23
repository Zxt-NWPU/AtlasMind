"""Four domains, six repeatable response/feedback cases per domain."""

import json
from types import SimpleNamespace

import pytest

from atlas.adaptive import Follow, conclude


DOMAINS = [
    ("答辩", "谁会遇到困难？", "借书的新生", "他们在哪一步找不到入口？"),
    (
        "读图",
        "这两个比例为什么不同？",
        "前后基数不同",
        "请指出图中比较用了哪一个时间范围？",
    ),
    (
        "尤克里里",
        "你从哪一拍开始停？",
        "空弦也停了一拍",
        "只数拍时第四拍能接回第一拍吗？",
    ),
    (
        "编程解释",
        "你预期这段循环怎么结束？",
        "条件在末尾才变更",
        "给一个能验证退出条件的最小输入好吗？",
    ),
]
CASES = [
    "grounded",
    "false_anchor",
    "repeat_question",
    "same_method_twice",
    "no_evidence",
    "assisted",
    "independent",
]


def replay(domain, variant):
    label, original, answer, question = domain
    ex = {"prompt": original, "criteria": ["提供一处可核对的依据"], "path": []}
    turn = SimpleNamespace(helped=variant == "assisted")
    feedback = dict(
        action="continue",
        feedback="先核对一个具体动作",
        anchor=answer,
        next_question=question,
        adjustment=dict(
            strategy="contrast", why="根据你的原话", next_step="换个对照检验"
        ),
    )
    if variant == "false_anchor":
        feedback["anchor"] = "答卷没有这段话"
    if variant == "repeat_question":
        ex["path"] = [{"question": question, "answer": "还没确认"}]
    if variant == "same_method_twice":
        ex["path"] = [
            {
                "question": "能说得更具体一点吗？",
                "answer": answer,
                "strategy": "contrast",
            },
            {
                "question": "请再写一条依据好吗？",
                "answer": answer,
                "strategy": "contrast",
            },
        ]
    if variant in ("no_evidence", "assisted", "independent"):
        feedback.update(
            action="finish",
            anchor="",
            next_question=None,
            marks=[dict(criterion=0, result="met", reason="检查原作")],
        )
        if variant == "no_evidence":
            answer = "不知道"
    try:
        result = conclude(Follow.model_validate(feedback), ex, turn, answer, False)
        actual = "continue" if result._follow else result.outcome
    except ValueError:
        actual = "rejected"
    expected = dict(
        grounded="continue",
        false_anchor="rejected",
        repeat_question="rejected",
        same_method_twice="rejected",
        no_evidence="retry",
        assisted="assisted",
        independent="pass",
    )[variant]
    return dict(
        domain=label,
        case=variant,
        first_question=original,
        learner_answer=answer,
        another_question=question,
        expected=expected,
        actual=actual,
        network_calls=0,
    )


@pytest.mark.parametrize("domain", DOMAINS, ids=[d[0] for d in DOMAINS])
@pytest.mark.parametrize("case", CASES)
def test_replay_matrix(domain, case):
    result = replay(domain, case)
    assert result["actual"] == result["expected"]


if __name__ == "__main__":
    rows = [replay(domain, variant) for domain in DOMAINS for variant in CASES]
    print(
        json.dumps(
            {
                "rows": len(rows),
                "failures": [r for r in rows if r["actual"] != r["expected"]],
                "network_calls": sum(r["network_calls"] for r in rows),
            },
            ensure_ascii=False,
        )
    )
