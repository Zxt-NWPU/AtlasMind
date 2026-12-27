"""Convert a checked reading or a local attachment summary into one testable task."""

from decimal import Decimal
from typing import Literal
from pydantic import Field
from . import handbook, instruments, retest, skill_flow
from .domain import Record, check


class Request(Record):
    source: str = Field(min_length=1, max_length=48)
    approach: Literal["auto", "contrast", "scaffold", "teach_back"] = "auto"


FILES = {"recording", "meter", "bibliography"}
CARDS = dict(
    tuning="tuning",
    beat_gap="pulse",
    contrast_ratio="contrast_check",
    speech_pace="pacing",
    classification="confusion",
    runtime="timing",
    paired_gain="causal",
    conversion="rates",
    **{key: key for key in FILES},
)


def from_file(key, report):
    if key == "recording":
        return (
            "isolate_variable",
            f"最长间隔为 {report['longest_ms']} 毫秒，先回看第 {report['longest_after'][0]} 个标记之后的一段。",
            "保持标记单位和拍号，核对有没有漏标，再导出点标签。",
        )
    if key == "meter":
        if report["differences"]:
            sample = report["examples"][0]
            return (
                "contrast",
                f"对照第 {sample['part']} 声部组第 {sample['bar_index']} 小节，时值为 {sample['observed']}，按拍号预计为 {sample['expected']}。",
                "确认是否为有意缩短的小节，再说明时值从哪里开始不同。",
            )
        if not report["checked"]:
            return (
                "scaffold",
                "没有可核对的完整小节。",
                "先检查拍号和时值单位，再导出一小节。",
            )
        return (
            "teach_back",
            f"已检查 {report['checked']} 小节，跳过 {report['skipped']} 小节。",
            "选一个已核对小节解释时值相加过程，不据此判断演奏。",
        )
    if key == "bibliography":
        if report["duplicate_occurrences"]:
            return (
                "contrast",
                f"有 {report['duplicate_occurrences']} 次 DOI 重复出现。",
                "核对同号条目的版本和发布日期，遇到预印本、终稿或勘误先分别保留，不直接删除或合并。",
            )
        if report["unresolved"]:
            return (
                "scaffold",
                f"有 {report['unresolved']} 项 DOI 缺失或格式未识别。",
                "查一条出版信息，分清缺失与格式错误，不据此排除论文。",
            )
        return (
            "teach_back",
            "未见重复或未识别的 DOI。",
            "选一条题录核对原站年份与标题，说明题录检查能支持的结论。",
        )
    raise ValueError("没有这项文件检查")


def from_reading(key, entry):
    value = entry["result"]
    amount = Decimal(value["value"])
    pair = retest.comparison(entry)
    if key == "tuning":
        if (
            pair
            and abs(amount) < abs(Decimal(pair["previous"]))
            and abs(amount) <= 1
            and amount
        ):
            return (
                "isolate_variable",
                "本次偏差缩小，已接近基准，但一次读数不能证明稳定。",
                "停手不调弦，保持基准和拨弦位置再测一次，核对读数是否保持。",
            )
        if pair and amount * Decimal(pair["previous"]) < 0:
            return (
                "contrast",
                "两次偏差方向相反。",
                "保持目标频率不变，把调整幅度减半，再记录目标和实测频率。",
            )
        if not amount:
            return (
                "teach_back",
                "当前显示精度内与目标一致。",
                "保持目标、拨弦位置和力度不变，停手后复拨一次，以第二个读数核对稳定性。",
            )
        return (
            "isolate_variable",
            value["direction"] + "，只做一次小幅调整。",
            "保持基准不变，重新报告目标和实测频率。",
        )
    if key == "beat_gap":
        g = value["gaps"][0]
        if not amount:
            return (
                "teach_back",
                "这段点击间隔与目标一致。",
                "保持相同速度再录一组，解释间隔一致与对齐强拍的区别。",
            )
        return (
            "isolate_variable",
            f"最大偏差出现在第 {g['start']} 到 {g['end']} 拍，间隔偏{g['direction']}。",
            "只练该交界，保持目标 BPM 和点击次数，回传毫秒时刻。",
        )
    if key == "classification":
        precision, recall = value["precision"], value["recall"]
        if precision is None or recall is None:
            return (
                "scaffold",
                "至少一项分母为零。",
                "列出实际正例和预测正例的数量，先解释哪一项无定义。",
            )
        if Decimal(precision) == Decimal(recall):
            return (
                "teach_back",
                "精确率与召回率在显示精度内相同。",
                "构造只改变误报数的反例，解释两项读数如何变化。",
            )
        low = "召回率" if Decimal(recall) < Decimal(precision) else "精确率"
        return (
            "contrast",
            low + "在这两项读数中较低。",
            "从原样本挑出一条对应错误，核对真实标签和预测标签，再给同批计数。",
        )
    if key == "contrast_ratio":
        if value["normal_aa"]:
            return (
                "teach_back",
                "这组纯色达到普通正文 AA 阈值。",
                "只改变文字色，先预测再核对新配色。",
            )
        return (
            "isolate_variable",
            "这组纯色低于普通正文 AA 阈值。",
            "固定背景，只改变文字色，重新提供两个色值。",
        )
    if key == "speech_pace":
        return (
            "isolate_variable",
            "平均语速无法定位听不清的位置。",
            "保持同一段原稿，只调整一个停顿。重新报告词数和用时。",
        )
    if key == "runtime":
        return (
            "isolate_variable",
            "本次" + ("用时变长。" if amount < 0 else "耗时降幅只能描述这一组读数。"),
            "固定输入与预热条件，重新记录同一基线和改动版耗时。",
        )
    if key == "conversion":
        return (
            "compare_quantities",
            f"实际付费人数为 {value['numerator']}，分母为 {value['denominator']}。",
            "只改变意愿人数，解释实际付费率是否会变，另列统计周期。",
        )
    if key == "paired_gain":
        return (
            "defend_claim",
            "两组变化分别为 " + "、".join(value["change"]) + " 分。",
            "提出一种非干预解释，再说还需核对哪一次干预前观测。",
        )
    raise ValueError("未知读数")


def prepare(key, source, approach="auto"):
    check(key in CARDS, "请使用本轮已检查的读数或文件")
    file = key in FILES
    method, observation, task = (
        from_file(key, source) if file else from_reading(key, source)
    )
    first = method if approach == "auto" else approach
    actions = list(dict.fromkeys([first, method, "teach_back"]))[:2]
    card = handbook.open_card(CARDS[key], "observe")
    return dict(
        observation=observation,
        task=task,
        steps=actions,
        boundary=source["note"] if file else source["result"]["boundary"],
        check=card["evidence"],
        title=card["title"],
        url=card["source"],
    )


def for_client(record, request):
    trial = retest.paired(record)
    if trial is not None:
        check(not trial.issue, trial.issue)
        entries = trial.entries
    else:
        from .measurement_log import inspect

        entries = {k: inspect(k, record) for k in instruments.candidates(record)}
    check(request.source in entries, "请从可复算的指标中选择")
    entry = entries[request.source]
    result = prepare(request.source, entry, request.approach)
    result["reading"] = entry["result"]
    result["comparison"] = retest.comparison(entry)
    result["skills"] = [
        dict(name=k, do=skill_flow.ACTIONS[k][1], until=skill_flow.ACTIONS[k][2])
        for k in result["steps"]
    ]
    return result


GUIDE = """
若学员要根据实测安排下一步练习，先 measure 复算，再用 plan_retest 选择最重要的一项。source 只能取已核对的指标键或 field_files 中的文件编号，不能重写数值。approach 默认 auto 根据结果选教法，卡住可用 scaffold，分辨边界可选 contrast，自我解释用 teach_back。该工具组合读数、教学资料和教法，按返回的 observation 与 task 引导一次最小尝试，保留未知项。只落实第一步，等待真实回答，不宣称达标。学员要求复习附件时，按同一练习制作草稿。只问数字时不强加任务。"""
