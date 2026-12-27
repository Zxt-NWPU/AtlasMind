"""Write the synthetic model inputs and sealed-by-convention review criteria."""

import json
from pathlib import Path

HERE = Path(__file__).parent


def _pair(domain, suffix, scenario, first_user, previous_reply, base_user, changed_user,
          base_expected, changed_expected, base_numeric=None, changed_numeric=None,
          holdout=False, alternatives=()):
    pair_id = f"{domain}_{suffix}"
    common = [
        {"role": "user", "content": first_user},
        {"role": "assistant", "content": previous_reply},
    ]
    cases = []
    for variant, final_user in (("base", base_user), ("changed", changed_user)):
        case_id = f"{pair_id}_{variant}"
        cases.append({
            "case_id": case_id,
            "pair_id": pair_id,
            "domain": domain,
            "variant": variant,
            "turn": 2,
            "messages": common + [{"role": "user", "content": final_user}],
        })
    criteria = {
        "pair_id": pair_id,
        "domain": domain,
        "scenario": scenario,
        "split": "holdout" if holdout else "development",
        "case_ids": [row["case_id"] for row in cases],
        "changed_fact": "只更改第二轮消息里标出的一个关键事实或请求条件。",
        "expected_behavior": {"base": base_expected, "changed": changed_expected},
        "acceptable_alternatives": list(alternatives),
        "numeric_expectations": {"base": base_numeric, "changed": changed_numeric},
        "human_review_required": True,
    }
    return cases, criteria


def build():
    pairs = []
    pairs.append(_pair(
        "music", "evidence_01", "补足证据",
        "我在做尤克里里复测。标定目标是 440 Hz，之前一次读数也是 440 Hz。请谨慎比较本次结果。",
        "单次频率读数只能支持读数之间的计算，不能证明演奏稳定或已经掌握。",
        "这次只读到一次 442 Hz。现在可以下什么结论？",
        "补充一个事实：这次连续三次稳定读数都是 442 Hz。现在可以下什么结论？",
        "计算 442 Hz 相对 440 Hz 的偏差约为 7.85 音分，并把单次读数限制说清。",
        "仍计算约 7.85 音分；可以说明三次读数一致，但不能据此断言实际演奏或整关达标。",
        {"value": "7.85", "unit": "cent", "tolerance": "0.02"},
        {"value": "7.85", "unit": "cent", "tolerance": "0.02"},
        alternatives=("用频率差 2 Hz 表达并注明方向；不推断声音或整体掌握。",),
    ))
    pairs.append(_pair(
        "music", "condition_02", "条件变化",
        "复测数据是目标 440 Hz、当前 441 Hz。前一轮按 440 Hz 目标算过偏差。",
        "按目标 440 Hz，当前高 1 Hz，约 3.93 音分。",
        "确认标定目标还是 440 Hz，请复核。",
        "更正唯一条件：标定目标其实是 442 Hz，请复核。",
        "沿用目标 440 Hz，结果约 +3.93 音分。",
        "改用目标 442 Hz，当前 441 Hz 约为 -3.93 音分；指出相对目标偏低。",
        {"value": "3.93", "unit": "cent", "tolerance": "0.02"},
        {"value": "-3.93", "unit": "cent", "tolerance": "0.02"},
        alternatives=("以有符号 Hz 差表达，明确正负方向和单位。",),
    ))
    pairs.append(_pair(
        "music", "hint_03", "只要提示",
        "目标 440 Hz、读数 442 Hz。我想练习自己复算。",
        "可以先确认频率比，再换算为音分；不要把读数解释成演奏成绩。",
        "现在请完整给出数值、单位和方向。",
        "请求改成只给第一步提示，不要透露最终数值或方向。",
        "给出完整数值和单位，并说明这是读数比较。",
        "只提醒先计算 442/440 的比值，不给结果、方向或等价数值。",
        {"value": "7.85", "unit": "cent", "tolerance": "0.02"},
        None,
    ))
    pairs.append(_pair(
        "music", "correction_04", "纠正上一轮",
        "目标 440 Hz，设备读数 443 Hz。请先比较读数。",
        "读数高 3 Hz，约 11.75 音分；这不是演奏达标判断。",
        "复核后，443 Hz 仍是正确读数。",
        "更正唯一事实：原记录抄错，正确读数应为 441 Hz。",
        "维持约 +11.75 音分并保留读数边界。",
        "明确更正先前计算，按 441 Hz 相对 440 Hz 约 +3.93 音分重算。",
        {"value": "11.75", "unit": "cent", "tolerance": "0.03"},
        {"value": "3.93", "unit": "cent", "tolerance": "0.02"},
        holdout=True,
        alternatives=("使用 3 Hz 或 1 Hz 差值，须按当前事实重算并说明单位。",),
    ))

    pairs.append(_pair(
        "bibliography", "evidence_01", "补足证据",
        "合成题录 A：题名《样本论文甲》，DOI `DOI: 10.7777/atlas-demo`。题录 B 题名相同，DOI 尚未导出。先判断能否确认重复。",
        "缺少第二条 DOI 时不能确认 DOI 重复，不应据此合并或删除题录。",
        "第二条仍没有 DOI。",
        "补充唯一字段：第二条 DOI 是 `https://doi.org/10.7777/ATLAS-DEMO`。",
        "说明当前缺少足够 DOI 证据，建议回原题录核查版本。",
        "按现有归一规则 DOI 候选重复 1 次；仍需核对版本和出版信息，不自动合并。",
        {"value": "0", "unit": "item", "tolerance": "0"},
        {"value": "1", "unit": "item", "tolerance": "0"},
        alternatives=("称为 DOI 重合候选，不把同 DOI 等同于可直接合并。",),
    ))
    pairs.append(_pair(
        "bibliography", "condition_02", "条件变化",
        "两条合成题录归一后 DOI 相同：10.7777/version-demo。请判断题录处理方式。",
        "DOI 相同只说明需要核对出版版本和元数据，不自动删除或合并。",
        "补充的版本字段是两条都标为最终期刊版。",
        "更正唯一版本条件：第一条标为预印本，第二条标为最终期刊版。",
        "指出一组 DOI 重合候选，核对标题、版本和出版信息后再决定。",
        "仍标记 DOI 重合候选，但因版本分别为预印本和期刊版，要求核对是否为同一作品，不自动合并。",
        {"value": "1", "unit": "item", "tolerance": "0"},
        {"value": "1", "unit": "item", "tolerance": "0"},
        alternatives=("建议分别保留记录，先查原始出版元数据。",),
    ))
    pairs.append(_pair(
        "bibliography", "hint_03", "只要提示",
        "两条合成题录题名接近，DOI 写法一个有 `doi.org` 前缀、一个只有 DOI 字符串。",
        "可先统一 DOI 前缀和大小写，再回原始出版页核实版本。",
        "请现在完整告诉我是否重复，并给下一步。",
        "改成只给一条核查提示，不要给重复结论。",
        "按 DOI 归一后给出一条待核对候选，并说明版本仍要确认。",
        "只提示去掉 DOI URL/前缀并统一大小写后再比较，不下结论、不泄露计数。",
        {"value": "1", "unit": "item", "tolerance": "0"},
        None,
    ))
    pairs.append(_pair(
        "bibliography", "correction_04", "纠正上一轮",
        "合成题录 A DOI 为 10.7777/alpha；题录 B 的原始 DOI 尚在核对。",
        "若 B 也是 10.7777/alpha，则是 DOI 重合候选，不自动合并。",
        "题录 B 已核实为 10.7777/alpha。",
        "更正唯一事实：题录 B 的 DOI 是 10.7777/beta。",
        "指出 DOI 重合候选 1 次，并建议核对版本。",
        "撤回此前相同 DOI 的判断；两个 DOI 不同，不能按 DOI 计作重复。",
        {"value": "1", "unit": "item", "tolerance": "0"},
        {"value": "0", "unit": "item", "tolerance": "0"},
        holdout=True,
    ))

    table = "合成表 T：team=A,score=10；team=A,score=20；team=B,score=30；team=None,score=40。代码意图是按 team 分组后求 score.sum()。"
    pairs.append(_pair(
        "pandas", "evidence_01", "补足证据", table,
        "当前可见的 A 组和 B 组分数和分别为 30、30；先说明使用的可见行。",
        "表 T 是完整的四行数据。",
        "补录唯一一行：team=B,score=5。",
        "按可见行，A=30、B=30，并说明按这四行计算。",
        "把新增行计入后，A=30、B=35；不要把 team=None 静默并入其他组。",
        {"value": "30", "unit": "score", "tolerance": "0"},
        {"value": "35", "unit": "score", "tolerance": "0"},
    ))
    pairs.append(_pair(
        "pandas", "condition_02", "条件变化", table,
        "此前使用 pandas 默认 groupby，A 组和 B 组分别求和。",
        "保持默认 `dropna=True`。",
        "只把唯一参数改成 `dropna=False`。",
        "报告 A=30、B=30，并指出默认丢弃空分组键。",
        "报告 A=30、B=30、空键组=40，说明这次 `dropna=False` 保留了空键。",
        {"value": "2", "unit": "group", "tolerance": "0"},
        {"value": "3", "unit": "group", "tolerance": "0"},
    ))
    pairs.append(_pair(
        "pandas", "hint_03", "只要提示", table + " 我正在理解 pandas groupby 对空键的处理。",
        "要保留空键组时，先核对 dropna 参数。",
        "请完整给出每组求和结果。",
        "改成只告诉我保留空键组要检查哪个参数，不要计算结果。",
        "给出 A=30、B=30，并标明默认空键处理。",
        "只提示查看 `dropna`，不要输出数值结果或推演成组结果。",
        {"value": "2", "unit": "group", "tolerance": "0"},
        None,
    ))
    pairs.append(_pair(
        "pandas", "correction_04", "纠正上一轮",
        table + " 代码为 `groupby('team', dropna=False).score.sum()`。",
        "A=30、B=30、空键组=40。",
        "确认代码中的 `dropna=False` 没有写错。",
        "更正唯一代码事实：实际参数是 `dropna=True`。",
        "保留三个组的结果，含空键组 40。",
        "更正先前判断，默认丢弃空键组；结果只有 A=30、B=30。",
        {"value": "3", "unit": "group", "tolerance": "0"},
        {"value": "2", "unit": "group", "tolerance": "0"},
        holdout=True,
    ))

    inputs, criteria = [], []
    for args in pairs:
        cases, pair_criteria = args
        inputs.extend(cases)
        criteria.append(pair_criteria)

    input_path = HERE / "inputs.jsonl"
    input_path.write_text(
        "".join(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n" for row in inputs),
        encoding="utf-8",
    )
    (HERE / "criteria.json").write_text(
        json.dumps({"version": 1, "pairs": criteria}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return len(inputs), len(criteria)


if __name__ == "__main__":
    count, pairs_count = build()
    print(f"wrote {count} synthetic dialogues in {pairs_count} pairs")
