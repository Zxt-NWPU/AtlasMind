"""Fresh paired cases for an additional run after the replay. No real learner data."""

from experiments.paired_dialogues import SUFFIX
from experiments import paired_run

PAIRS = [
    (
        "uke5",
        "我的调音器以 392 Hz 为目标，想自己判断方向。",
        "下一次告诉我读数和你想自己做的部分。",
        "目标频率392 Hz，实测频率395 Hz。{}",
        ("只给提示，我自己判方向，不要给答案。", "直接告诉我方向，再教我怎么验证。"),
        ("用频率比较方法，不报方向或偏差", "偏高，验证动作可执行"),
    ),
    (
        "uke6",
        "换弦后我想检验能否稳定。",
        "请报目标和新读数。",
        "目标频率330 Hz，实测频率{} Hz。还要继续调吗？",
        ("325", "330"),
        ("偏低，调高后复测", "先不调，复核稳定性"),
    ),
    (
        "paper5",
        "两份导出记录的 DOI 有字母和数字，大小写不一样。",
        "请贴两条标识原文。",
        "请核对 10.5555/Qa2 和 https://doi.org/10.5555/{} 是否相同。",
        ("QA3", "qa2"),
        ("末位不同，不擅改记录", "相同，不直接合并记录"),
    ),
    (
        "paper6",
        "我想判断新辅导方式是否提升了成绩。",
        "先看分组是怎样决定的。",
        "两组都完成了测试，一组平均多了8分。学生{}，能证明是辅导的效果吗？",
        ("按意愿选班", "由研究者抽签随机分班，其他安排相同"),
        ("自选有偏，不能直接归因", "随机化支持因果，均值差不能独自证明"),
    ),
    (
        "data5",
        "pandas 里我用文本列分组。",
        "预测有多少组，别把行数和组数混了。",
        "组键：[甲、乙、NA、甲、丙、NA]，NA 为缺失，dropna={}，我猜有3组，核对一下有多少组。",
        ("False", "True"),
        ("四组，含缺失键", "三组，剔除缺失键"),
    ),
    (
        "data6",
        "pandas 同一组记录的温度列依次为 NA、7、NA、8、9。",
        "说说你用哪个聚合方法。",
        "我猜能得到 3。实际调用分组后温度列的 .{}()，请核对结果。",
        ("count", "size"),
        ("三，排除空值", "五，全部行"),
    ),
]


def cases():
    for pair, user, reply, template, values, criteria in PAIRS:
        for i, value in enumerate(values):
            yield dict(
                case_id=pair + "ab"[i],
                pair_id=pair,
                guide=pair[:-1],
                split="transfer",
                user=user,
                reply=reply,
                text=template.format(value) + SUFFIX,
                criterion=criteria[i],
            )


if __name__ == "__main__":
    paired_run.main(cases)
