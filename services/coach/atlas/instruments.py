"""Read-only teaching instruments. Inputs must be found in the current utterance."""

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
import re
from typing import Callable
from unicodedata import normalize

from .domain import Record, check

D = Decimal
NUMBER = r"(\d{1,7}(?:\.\d{1,4})?)"
LINK = r"\s*(?:到|升至|降到|变为|至|→|->)\s*"
BREAK = r"\s*[,、;。]?\s*"


def score_pair(group):
    return (
        group
        + r"\s*[:为]?\s*(?:从)?\s*"
        + NUMBER
        + r"\s*分?"
        + LINK
        + NUMBER
        + r"\s*分(?!钟|贝)"
    )


PAPER = score_pair("实验组") + BREAK + score_pair("对照组")
PITCH = (
    r"试用(?:人数)?\s*[:为]?\s*(\d{1,7})\s*人"
    + BREAK
    + r"(?:愿意付费|有付费意向)\s*[:为]?\s*(\d{1,7})\s*人"
    + BREAK
    + r"实际付费\s*[:为]?\s*(\d{1,7})\s*人(?!次|民币)"
)
PULSE = (
    r"(?:目标|速度)?\s*(?<![\d.\-])(\d{2,3})\s*BPM"
    + BREAK
    + r"(?:点击|敲击|拍点)(?:时刻|时间戳)\s*\((?:毫秒|ms)\)\s*:\s*"
    r"(\d{1,8}(?:\s*[,、]\s*\d{1,8}){2,63})(?![\d.]|\s*[,、]\s*[+\-\d])"
)


def num(n):
    return format(n.normalize(), "f") if n else "0"


def paired_gain(values):
    a, b, c, d = map(D, values)
    left, right = b - a, d - c
    return dict(
        value=num(left - right),
        unit="分",
        change=[num(left), num(right)],
        method="实验组前后变化减对照组前后变化",
        boundary="仅描述变化差。四个均值无法检验平行趋势，不能单独证明因果。",
    )


def conversion(values):
    users, intent, paid = map(int, values)
    check(
        users > 0 and max(intent, paid) <= users,
        "请确认试用总人数非零，两个子组都在同一试用人群内",
    )
    rate = (D(paid) * 100 / users).quantize(D(".01"), rounding=ROUND_HALF_UP)
    return dict(
        value=str(rate),
        unit="%",
        numerator=paid,
        denominator=users,
        method="实际付费人数除以同一批试用总人数",
        boundary="意愿不计入实付，不能据此推断复购或整个市场。",
    )


def beat_gap(values):
    bpm = int(values[0])
    times = list(map(int, re.split("[,、]", values[1])))
    check(
        20 <= bpm <= 300 and all(b > a for a, b in zip(times, times[1:])),
        "需要 20 至 300 BPM 和严格递增的毫秒时刻",
    )
    # Keep exact integer numerators until the largest residual is known.
    offsets = [(b - a) * bpm - 60000 for a, b in zip(times, times[1:])]
    worst = max(map(abs, offsets))
    gaps = [
        dict(
            start=i,
            end=i + 1,
            direction="长" if off > 0 else "短" if off < 0 else "一致",
        )
        for i, off in enumerate(offsets, 1)
        if abs(off) == worst
    ]
    return dict(
        value=num((D(worst) / bpm).quantize(D(".01"), rounding=ROUND_HALF_UP)),
        unit="毫秒",
        gaps=gaps,
        method="每拍点击一次，相邻间隔与 60000/BPM 的最大绝对偏差",
        boundary="只反映点击间隔，不能断定琴声、音准或左右手表现。",
    )


def tuning(values):
    from math import log2

    target, observed = map(float, values)
    check(10 <= target <= 24000 and 10 <= observed <= 24000, "请确认两项频率读数")
    cents = round(1200 * log2(observed / target), 2)
    return dict(
        value=num(D(str(cents))),
        unit="音分",
        method="1200 × log₂(实测频率/目标频率)",
        direction="偏高" if cents > 0 else "偏低" if cents < 0 else "在显示精度内一致",
        boundary="按文字给出的两次频率读数计算，不能推断实际声音、稳定性或演奏成绩。",
    )


def runtime(values):
    before, after = map(D, values)
    check(before > 0 and after > 0, "请提供两次正耗时")
    return dict(
        value=num(
            ((before - after) * 100 / before).quantize(D(".01"), rounding=ROUND_HALF_UP)
        ),
        unit="%",
        method="耗时降幅，正值代表用时减少。速度倍数另算。",
        boundary="只比较给出的两次读数，未确认输入、预热和重复次数前不外推。",
    )


@dataclass(frozen=True)
class Instrument:
    title: str
    pattern: str
    calculate: Callable
    follow_up: str
    example: str


def contrast_ratio(values):
    def luminance(rgb):
        def linear(pair):
            v = int(pair, 16) / 255
            return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4

        return sum(
            w * linear(rgb[i : i + 2])
            for i, w in ((0, 0.2126), (2, 0.7152), (4, 0.0722))
        )

    dark, light = sorted(map(luminance, values))
    ratio = (light + 0.05) / (dark + 0.05)
    return dict(
        value=f"{ratio:.3f}",
        unit=":1",
        normal_aa=ratio >= 4.5,
        method="两色相对亮度各加 0.05 后用亮色除以暗色",
        boundary="按未舍入值判断普通正文 AA 的 4.5:1 阈值。仅限一组不透明纯色，不能证明整个页面可访问。",
    )


def classification(values):
    tp, fp, fn = map(int, values)
    check(2 * tp + fp + fn > 0, "没有正例或预测正例，F1 未定义")

    def pct(a, b):
        return (
            str((D(100 * a) / b).quantize(D(".01"), rounding=ROUND_HALF_UP))
            if b
            else None
        )

    return dict(
        value=pct(2 * tp, 2 * tp + fp + fn),
        unit="%",
        precision=pct(tp, tp + fp),
        recall=pct(tp, tp + fn),
        method="正类 F1 = 2TP / (2TP + FP + FN)",
        boundary="同一批预测、同一正类和同一阈值。不能当成准确率。分母为零的单项为空。",
    )


def speech_pace(values):
    words, seconds = map(int, values)
    check(0 < seconds <= 86400 and words > 0, "请核对词数和时长")
    return dict(
        value=num((D(words * 60) / seconds).quantize(D(".01"), rounding=ROUND_HALF_UP)),
        unit="词/分钟",
        method="实际说出的词数乘 60 再除以录音秒数",
        boundary="按整段含停顿的时长计算。平均语速无法判断发音、清晰度或哪句过快。",
    )


REGISTRY = {
    "classification": Instrument(
        "核对正类 F1",
        r"(?<!\w)TP\s*[:=]\s*(\d{1,8})"
        + BREAK
        + r"FP\s*[:=]\s*(\d{1,8})"
        + BREAK
        + r"FN\s*[:=]\s*(\d{1,8})(?![\d.]|\s*%)",
        classification,
        "只改漏报数，预测召回率和 F1 的方向。",
        "TP=37，FP=8，FN=11。",
    ),
    "speech_pace": Instrument(
        "核对口头表达语速",
        r"(?:讲了|说了|实际说出)\s*(\d{1,6})\s*(?:个)?词"
        + BREAK
        + r"(?:录音|用时|时长)\s*[:为]?\s*(\d{1,5})\s*秒",
        speech_pace,
        "对比相同段落的两次录音，先定位听不清的一句。",
        "讲了120个词，用时45秒。",
    ),
    "contrast_ratio": Instrument(
        "核对正文对比度",
        r"(?:文字|前景|正文)(?:色)?\s*[:为]?\s*#([a-f0-9]{6})"
        + BREAK
        + r"背景(?:色)?\s*[:为]?\s*#([a-f0-9]{6})(?![a-f0-9])",
        contrast_ratio,
        "保留背景色，只换文字色，重新核对一次。",
        "文字 #767676，背景 #FFFFFF。",
    ),
    "tuning": Instrument(
        "核对调音偏差",
        r"(?:基准|目标)(?:频率|音)?\s*[:为]?\s*"
        + NUMBER
        + r"\s*Hz"
        + BREAK
        + r"实测(?:频率)?\s*[:为]?\s*"
        + NUMBER
        + r"\s*Hz(?![a-z0-9])",
        tuning,
        "先说方向，固定基准后请学员再读一次调音器。",
        "目标频率440 Hz，实测频率442 Hz。",
    ),
    "runtime": Instrument(
        "比较耗时降幅",
        r"优化前(?:耗时)?\s*[:为]?\s*"
        + NUMBER
        + r"\s*(?:ms|毫秒)"
        + BREAK
        + r"优化后(?:耗时)?\s*[:为]?\s*"
        + NUMBER
        + r"\s*(?:ms|毫秒)",
        runtime,
        "只追问一个影响公平性的测量条件。",
        "优化前耗时120毫秒，优化后耗时90毫秒。",
    ),
    "paired_gain": Instrument(
        "核对两组变化",
        PAPER,
        paired_gain,
        "追问一项比较假设或额外的干预前观测。",
        "实验组从50分到64分，对照组从51分到60分。",
    ),
    "conversion": Instrument(
        "核对真实转化",
        PITCH,
        conversion,
        "像评委一样追问统计周期、分母或代表性之一。",
        "试用100人，愿意付费20人，实际付费5人。",
    ),
    "beat_gap": Instrument(
        "定位不稳的拍点",
        PULSE,
        beat_gap,
        "指出相邻拍号和偏长或偏短，固定速度复练该交界，只问一处。",
        "目标120 BPM，点击时刻（毫秒）：0,500,1030,1530。",
    ),
}


class Use(Record):
    method: str


def concise_request(text):
    return (
        len(text) < 550
        and re.search(r"算|核对|数值|误差|多少|差值|付费率", text)
        and re.search(r"追问|问我|反问", text)
        and not re.search(
            r"联网|搜索|来源|文献|资料|地图|路线|作业|出一|不要问|别问|不追问|不要追问|翻译|英文|提示|不要答案|别给答案",
            text,
        )
    )


def concise_reply(method, result, question):
    """The router supplies only the follow-up. Calculations stay server-owned."""
    if not question or not re.fullmatch(r"[^?？。！!\n<>\d]{4,48}[?？]", question):
        return None
    if method == "paired_gain":
        left, right = result["change"]
        reason = (
            f"实验组变化{left}分，对照组变化{right}分。仅凭两组前后均值无法推断因果。"
        )
    elif method == "tuning":
        reason = (
            result["direction"]
            + "。同一基准下按频率比换算，这次读数不能说明音准稳定性。"
        )
    elif method == "runtime":
        reason = "这是以优化前为基准的耗时降幅，需在相同输入与环境下比较。"
    elif method == "conversion":
        reason = f"用实际付款的{result['numerator']}人除以试用的{result['denominator']}人。付费意愿不能算成交。"
    elif method == "beat_gap" and len(result["gaps"]) == 1 and result["value"] != "0":
        gap = result["gaps"][0]
        reason = f"第{gap['start']}拍到第{gap['end']}拍的点击间隔偏{gap['direction']}。固定速度，单练这一处衔接。"
    else:
        return None
    return result["value"] + result["unit"] + "。" + reason + question


def resolve(item, text):
    body = normalize("NFKC", text)
    hits = list(re.finditer(item.pattern, body, re.I))
    check(len(hits) == 1, "请提供一组完整、带单位的原始记录")
    start, end = hits[0].span()
    outside = body[:start] + body[end:]
    if item.calculate is classification:
        check(
            not re.search(r"(?:TP|FP|FN)\s*[:=]", outside, re.I),
            "请只给出一组混淆矩阵计数",
        )
    if item.calculate is speech_pace:
        # An explicitly planned practice duration is not another recording.
        other_recordings = re.sub(
            r"(?:复习|复练|练习|再练|安排|练)\s*\d{1,3}\s*分钟", "", outside
        )
        check(
            not re.search(r"\d\s*(?:秒|个?词|分钟)", other_recordings),
            "请只给出一段时长和词数",
        )
    if item.calculate is contrast_ratio:
        check(
            not re.search(r"#[0-9a-f]{3}|渐变|透明|叠加|图片背景", outside, re.I),
            "需要一组确定的纯色",
        )
    check(
        not re.search(
            r"更正|改为|作废|撤回|说错|不是|另一次|(?:实验组|对照组|实际付费|试用|优化前|优化后|实测)\s*(?:从|为|:)?\s*\d|\d\s*(?:BPM|Hz)",
            outside,
            re.I,
        ),
        "发现更正或多组输入，请先确认要使用哪一组",
    )
    return item.calculate(hits[0].groups())


def suppressed(text):
    return bool(
        not text
        or len(text) > 8000
        or re.search(
            r"(?:别|不要|不用|请勿|不许|不想|不必|不能|暂不).{0,8}(?:答案|结果|算|数值|结论)|只.{0,6}(?:提示|思路|方法)",
            text,
        )
    )


def candidates(text):
    if suppressed(text):
        return {}
    available = {}
    for key, item in REGISTRY.items():
        try:
            resolve(item, text)
        except ValueError:
            continue
        available[key] = item.title
    return available


def measure(method, text):
    check(
        method in REGISTRY and 0 < len(text) <= 8000,
        "请使用支持的练习类型和一条当前记录",
    )
    item = REGISTRY[method]
    return dict(**resolve(item, text), next_step=item.follow_up)


PROMPT = """instruments 是本次原话中可复核的数据。需要具体数值时使用 measure 工具，只传 method，不抄写或修改输入数据。已有 measurement 时不重复调用。先回应学员实际要求，采用工具单位与数值，注意 boundary，最多一个追问。拒绝推测没见过的证据，不把计算结果当成学习成绩或掌握。"""
PROMPT += """工具给出 pair 才能把两次测量并列，先看单位、目标和条件，保持工具给出的精度。比较数值后只给一次能验证猜想的改动。若未给 pair，不从旧摘要补齐。没有学员指定的语速目标时，不凭均值判断快慢。没有漏报成本和阈值实验时不判断哪种修复更划算。"""
