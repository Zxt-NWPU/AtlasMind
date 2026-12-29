"""Shared teaching policy. Only server-owned instructions go in system messages."""

import re
from dataclasses import dataclass

from . import skill_flow, handbook
from .domain import Decision, Mark

METHODS = {
    "defend_claim": "请学员说一句主张，定位能核对的依据，选一个反例质疑，再请其改写结论，保留一个尚未验证的条件。",
    "compare_quantities": "核对比较对象、时间和单位，再分别定位两个原始数值。换样本做同类比较，最后追问结论边界。",
    "isolate_variable": "固定其余条件，先测基线。每次只改变一个变量，记录前后结果。切回原条件再测一次，排查顺序效应。",
}
PLANNING = "设计或更新节点时，若有以下教法匹配，请在对应节点的 lesson.method 填写代号。论证、面试或沟通用 defend_claim；比较数据用 compare_quantities；动作、实验或排错用 isolate_variable。每个节点单独判断，不适合就省略。"


@dataclass(frozen=True)
class Skill:
    key: str
    domain: str
    intent: str
    method: str
    cases: tuple[str, ...]


SKILLS = (
    Skill(
        "pitch",
        r"答辩|路演|评委|立论|论证|说服|提案|面试|汇报|pitch\b|defen[cs]e\b",
        r"答辩|评委|路演|能否证明|证明.*喜欢|支撑结论|怎么回应质疑",
        "把陈述拆成主张、可观察证据和适用范围。听众不清时让对方还原一次受阻的动作。"
        "效率数据不能推出偏好。混合主张时先追问没有测量的那一项，已有原始记录就不再问空泛的来源。"
        "实测和计划分开。二稿保留能成立的部分，换一位评委从样本偏差、基线或顺序效应中只选一个质疑。"
        "没计时不声称满足时长。",
        ("defense",),
    ),
    Skill(
        "paper",
        r"读图|图表|图例|坐标轴|论文|数据分析|统计|百分点|增长率|留存率|比率|折线图|柱状图|chart\b|graph reading",
        r"读图|百分点|相对增[长幅]|增长率|同比|图例|横轴|纵轴|两组数据|留存率|图表",
        "先定位原图的轴、图例和单位，再对齐同一时间窗、样本口径和分母，最后核对两个读数。"
        "区分百分比之差与相对基期的变化，基数为零不能算相对变化。条件不同先解释不可比处。"
        "图缺失先问一个缺的读数，不能猜原文。只陈述样本支持的结论，相关不能推出因果。"
        "单位错误只提示所求的量，受助后换一组未见数据。",
        ("points", "relative"),
    ),
    Skill(
        "uke",
        r"尤克里里|乌克丽丽|吉他|扫弦|换弦|和弦|弹唱|节拍|ukulele\b|guitar\b",
        r"节拍诊断|扫弦|空弦|换弦|换和弦|数拍|第四拍|跟拍|弹唱|右手.*停",
        "保持同一舒适速度，用只数拍、只做右手动作、加入左手、加入演唱逐层隔离变量。"
        "只数也停就先试第四拍接第一拍；数拍不断而空弦停就只试右手；仅换弦停才试提前准备左手。"
        "每次只变一个条件，问停在哪一拍、几次中有几次接上。已有对照就不要从头盘问。"
        "转写和文字只算自述。不能断言心理原因、听到的音准或实际演奏达标。",
        ("rhythm",),
    ),
)
INDEX = {s.key: s for s in SKILLS}
POLICY = """你是同一位私教。用学员最新的更正覆盖旧推断。只回应当前意图，问候、查资料、解释与计划变更不强行考核。
按 teaching_skill 选一次最有帮助的动作。先指出原话中一个可观察的细节，再给一个可执行的尝试或只问一个会改变下一步的问题。不要连问，也不要把两个问题塞进一个问号。
上一轮有提示就换情境检验，反复卡住换教法。学员主动跳过时尊重选择。只依据当前原题的标准判分，缺失材料和猜测不能作证。
示例和过去的标准不替代原作。不要把私人原话、稿件、数据或文件放进搜索词。不要向学员朗读流程、内部字段或编号。"""
GENERIC = "先取得一次可观察的尝试。区分没理解任务、缺先修与执行困难。用最小的对照检验一种假设，再换条件独立复验。"


def match(task, utterance=""):
    """Re-evaluate on each node. Never pin a coach permanently to a subject."""
    scores = []
    for skill in SKILLS:
        if skill.key == "uke" and not re.search(
            r"尤克里里|乌克丽丽|吉他|扫弦|换弦|空弦|弹唱|ukulele\b|guitar\b",
            task + " " + utterance,
            re.I,
        ):
            continue
        if (
            skill.key == "uke"
            and re.search(
                r"钢琴|键盘|架子鼓|小提琴|声乐|长笛|鼓点|贝斯|和声|三和弦|转位|音程",
                task + " " + utterance,
            )
            and not re.search(r"吉他|尤克里里|乌克丽丽|扫弦", utterance)
        ):
            continue
        topic = bool(re.search(skill.domain, task, re.I))
        intent = bool(re.search(skill.intent, utterance, re.I))
        if topic or intent:
            scores.append((2 * intent + topic, skill))
    return [s for _, s in sorted(scores, key=lambda p: -p[0])][:2]


def task_text(state, node):
    plan = state.get("plan") or {}
    target = next((n for n in plan.get("nodes", []) if n["id"] == node), {})
    lesson = target.get("lesson") or {}
    return " ".join(
        [
            plan.get("goal", ""),
            plan.get("stage", ""),
            target.get("title", ""),
            lesson.get("objective", ""),
            *lesson.get("criteria", []),
        ]
    )


def choices(state, turn):
    if (
        not state.get("current")
        or state.get("pending")
        or state.get("exercise")
        or turn.command != "talk"
        or turn.extend_route
        or turn.reply_letter_id
        or turn.resource_node
        or turn.review_node
        or turn.quote_id
        or turn.uploads
        or turn.search
        or not re.search(
            r"练|试试|来一|模拟|出.*题|换.*[例题]|测测|考考|挑战|诊断|再来", turn.text
        )
        or re.search(r"不想|不要|不练|别出|不用|先不|取消|只讲|不需要|别练", turn.text)
    ):
        return []
    if re.search(
        r"我的(?:稿|项目|报告|材料|原图|论文)|这张图|这份|这段|怎么练|如何练|我.{0,24}(?:不停|不断|会停|不间断|接不上)",
        turn.text,
    ):
        return []
    return [
        case
        for s in match(task_text(state, state["current"]), turn.text)
        for case in s.cases
    ]


def node_method(node):
    """Old routes and plans with optional fields omitted can still use the same steps."""
    lesson = node.get("lesson") or {}
    if lesson.get("method") in METHODS:
        return lesson["method"]
    intent = " ".join(
        [
            node.get("title", ""),
            lesson.get("objective", ""),
            *lesson.get("criteria", []),
        ]
    )
    for method, pattern in (
        (
            "isolate_variable",
            r"单变量|控制变量|排查|复现故障|隔离.{0,5}(?:问题|变量)|定位.{0,5}(?:原因|瓶颈|故障)|逐项排除|排错|调试|debug",
        ),
        (
            "compare_quantities",
            r"两组读数|对比.{0,6}(?:耗时|比例|样本|数据)|比较.{0,6}(?:差异|数量|比例|数据)|变化率|百分[比点]|基期|分母",
        ),
        (
            "defend_claim",
            r"论据|用证据|回应质疑|主张|反驳|反例|说服|论证|陈述观点|驳斥",
        ),
    ):
        if re.search(pattern, intent, re.I):
            return method


def build(state, turn, target, data):
    ex = state.get("exercise") or {}
    drill = ex.get("_drill") or {}
    text = data.get("answer") or turn.text
    task = task_text(state, target) + " " + ex.get("prompt", "")
    skills = [INDEX[drill["skill"]]] if drill else match(task, text)
    if not state.get("plan"):
        # Until a goal is confirmed, avoid teaching the wrong domain.
        return (
            "\n"
            + PLANNING
            + "创建时按本人的原话找一个可观测的终点和起点。让各步标准可独立复验，不预设能力。"
        )
    recent = (data.get("training") or {}).get("recent_first") or []
    last = recent[0]["result"] if recent else None
    mode = (
        "hint"
        if turn.command == "hint"
        else "verify"
        if turn.command == "submit"
        else "transfer"
        if last in ("assisted", "pass")
        else "contrast"
        if last == "retry"
        else "observe"
    )
    policy = {
        "version": 1,
        "methods": [s.key for s in skills] or ["general"],
        "mode": mode,
    }
    node = next((n for n in state["plan"]["nodes"] if n["id"] == target), {})
    if not drill:
        handbook.attach(policy, task, text if isinstance(text, str) and not ex else "")
        if policy.get("library") and not ex:
            explicit = handbook.recommend("", text)
            if (
                explicit
                and not any(re.search(s.intent, text, re.I) for s in skills)
                and policy["field"] not in {"学习方法", "表达"}
            ):
                skills = [
                    s
                    for s in skills
                    if {"pitch": "表达", "paper": "数据", "uke": "音乐"}[s.key]
                    == policy["field"]
                    or (s.key == "paper" and policy["field"] == "科研")
                ]
                policy["methods"] = [s.key for s in skills] or ["general"]
    method = node_method(node)
    extra = ""
    if not drill and method in METHODS:
        policy["node_method"] = method
        extra = "\n与当前任务相符时采用以下节点教法。" + METHODS[method]
    if turn.command == "talk" and not ex:
        extra += "\n" + PLANNING
    if "uke" in policy["methods"] and not drill and not ex:
        if re.search(
            r"(?:只数|数拍).{0,5}(?:不停|不断|不间断|连上|没问题)", text
        ) and re.search(r"(?:右手|空弦).{0,18}(?:会停|接不上|断了)", text):
            policy["observation"] = (
                "自述数拍连续、只做右手会停。保留原速，直接比较右手动作，不重测数拍。"
            )
    if drill:
        policy.update(case=drill["case"], material=drill["material"])
    elif target:
        prior = next(skill_flow.recent_results(state, target), None)
        if prior and (prior.get("skill_result") or {}).get("skill") in policy["methods"]:
            policy["previous_case"] = prior["skill_result"]
            if prior["outcome"] == "retry" and prior["skill_result"].get("transfer"):
                missing = [m["title"] for m in prior.get("marks", []) if m.get("result") != "met"]
                policy["next_check"] = "repair_then_retry"
                policy["check_gaps"] = missing
                extra += "\n复验还没过。只处理 check_gaps 里的缺口。先让学员解释卡住的那一步，再用新题撤掉提示复验。"
            elif prior["skill_result"].get("helped") or prior["outcome"] == "assisted":
                extra += "\n上次借助过帮助。先回应本轮请求。需要复验时撤掉示例和解法，改变数据，保留原考点；学生要求提示则继续帮助，不据此判独立达标。"
                policy["next_check"] = "unassisted_variant"
            elif prior["skill_result"].get("transfer") and prior["outcome"] == "pass":
                extra += "\n本题换数据后独立答对两问。下一次可换情境验证，不重复同题，也不外推到整个节点。"
                policy["next_check"] = "new_context"
            if not recent and turn.command == "talk":
                policy["mode"] = (
                    "contrast" if prior["outcome"] == "retry" else "transfer"
                )
    policy["flow"] = skill_flow.prepare(state, turn, node, policy, data)
    extra += "\n" + skill_flow.RULES
    data["teaching_skill"] = policy
    return (
        "\n" + POLICY + "\n" + ("\n".join(s.method for s in skills) or GENERIC) + extra
    )


def project_policy(spec):
    content = str(spec.get("scenario", "")) + " " + str(spec.get("criteria", []))
    return "\n作品只按原标准处理。以下是核对方法，不增加评分项。\n" + "\n".join(
        s.method for s in match(content)
    )


def fragments(text):
    parts = re.findall(r"[^。！？，；\n!?;,]+", text)
    return [p[i : i + 40] for p in map(str.strip, parts) for i in range(0, len(p), 40)]


def guard_performance(ex, decision, media):
    """Describing how to play and actually playing are different tasks."""
    if (
        not decision
        or decision.action != "review"
        or decision.outcome not in ("pass", "assisted")
        or ex.get("_drill")
        or ex.get("rehearsal")
        or ex["kind"] not in ("dialogue", "project", "roleplay", "explain")
    ):
        return decision
    physical = [
        i
        for i, criterion in enumerate(ex["criteria"])
        if re.search(
            "下扫|换弦|弹唱|按响|演奏|右手持续|音准稳定|双手合奏|双手连弹|唱准|实弹|独奏|拉奏|击鼓",
            criterion,
        )
        and not re.search("描述|指出|说出|说明|解释|识别|分析|写出|判断", criterion)
    ]
    if not physical:
        return decision
    items = media.get("attachments", [media]) if media else []
    if any(
        m.get("observations") and m.get("mime", "").startswith(("audio/", "video/"))
        for m in items
    ):
        return decision
    return Decision(
        action="review",
        outcome="retry",
        reply="这次记录了你的自述。要核对实际演奏，还需要一段能分析的演奏录音或视频。也可以先练定位停顿。",
        marks=[
            Mark(criterion=i, result="missing", reason="缺少能核对动作或声音的记录")
            if i in physical
            else next(
                (m for m in decision.marks if m.criterion == i),
                Mark(criterion=i, result="missing", reason="尚待核对"),
            )
            for i in range(len(ex["criteria"]))
        ],
    )
