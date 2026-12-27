"""Offline paired control experiment. No model, credentials, audio or network.

Each arm changes one explicit answer fact. The route labels are declared test
fixtures, not predictions. This measures controller contracts, not learning gains.
"""

import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "services/coach"))
from atlas import dialogue, domain, skill_flow


PAIRS = [
    ("pottery", "手捏杯口", "补充了杯口的厚度记录", "试过后杯口仍然开裂", "blocked"),
    ("sketch", "画出明暗交界", "补充了光源方向的记录", "试过后仍然分不出明暗边界", "blocked"),
    ("baking", "比较面团发酵", "补充了原来室温下的记录", "更正，我把室温抄错了", "correction"),
    ("debug", "定位循环边界", "补充了原来输入的运行记录", "更正，我把循环次数写错了", "correction"),
    ("drawing", "保持排线间距", "补充了同一支笔的观察记录", "这次改用另一支笔做了记录", "condition"),
    ("gardening", "观察幼苗状态", "补充了原来位置的观察记录", "这次把花盆移到了另一扇窗边", "condition"),
    ("reasoning", "解释一个选择", "补充了我的具体理由", "只给提示，别说答案", "hint"),
    ("craft", "检查接缝", "补充了接缝的近距离观察", "只给提示，别说答案", "hint"),
]


def state_for(key, title):
    state = domain.blank()
    domain.install(state, domain.Plan(goal=title, stage="自建兴趣私教", nodes=[dict(
        id="custom", title=title, lesson=dict(objective="独立指出一个可观察的区别",
            steps=["保留本次具体记录"], criteria=["依据本次记录说明区别"], minutes=5))]))
    state["name"] = "自建" + key
    state["history"].append(dict(id="prior", command="talk", user="我按这一步试过了",
        reply="先观察一个小变化。", node="custom", scope=state["scopes"]["custom"],
        _lesson_path=dict(node="custom", scope=state["scopes"]["custom"], criterion=0, actions=["scaffold"])))
    return state


def arm(state, text, kind):
    before = deepcopy(state)
    turn = domain.Turn(revision=state["revision"], request_id="offline", command="talk", text=text)
    flow = skill_flow.prepare(state, turn, state["plan"]["nodes"][0], {"methods": ["general"]}, {})
    change = dialogue.change(dialogue.Change(kind=kind, quote=text), text, flow)
    selection = skill_flow.adapt(flow, change) or skill_flow.fallback(flow)
    plan = skill_flow.compile_steps(flow, selection, text)
    assert before == state, "controller changed learning state"
    assert not dialogue.change(dialogue.Change(kind=kind, quote="这句话不在作答中"), "完全不同的描述", {})
    assert not dialogue.previous(dict(state, scopes={"custom": "new-scope"}), state["history"], "custom")
    return dict(message=text, declared_route=kind, checked_change=change,
                actions=[x["action"] for x in plan["steps"]], focus=plan["focus"],
                no_progress_mutation=True, invalid_quote_rejected=True, stale_scope_rejected=True)


def run():
    rows = []
    for key, title, before, after, kind in PAIRS:
        state = state_for(key, title)
        left, right = arm(state, before, "addition"), arm(state, after, kind)
        expected = {"blocked": "contrast", "correction": "observe",
                    "condition": "isolate_variable", "hint": "observe"}[kind]
        assert right["actions"][0] == expected, (key, right)
        assert right["actions"] != left["actions"], key
        rows.append(dict(pair=key, split="holdout" if key in ("sketch", "debug", "gardening", "craft") else "development",
                         before=left, after=right, changed=True, contract_pass=True))
    return dict(schema=1, mode="offline_controller_fixture", model_calls=0, network_calls=0,
                pairs=len(rows), arms=len(rows)*2, contract_pass_pairs=sum(x["contract_pass"] for x in rows),
                human_review="not_run", learning_effect="not_measured", results=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("output already exists; choose a new path")
    result = run()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k:v for k,v in result.items() if k != "results"}, ensure_ascii=False))
