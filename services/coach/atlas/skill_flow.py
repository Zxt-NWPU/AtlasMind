"""Bounded, read-only teaching plans. No scores, credentials or mutations in this module."""

import re
from decimal import Decimal
from typing import Literal
from pydantic import Field

from .domain import Record, check
from . import evidence

Action = Literal[
    "observe",
    "defend_claim",
    "compare_quantities",
    "isolate_variable",
    "contrast",
    "scaffold",
    "teach_back",
    "transfer",
    "verify",
]

# Every action has an observation that determines whether the next action still applies.
ACTIONS = {
    "observe": (
        "取得一次尝试",
        "用现有作答定位一个可观察动作，缺失时只问一处。",
        "学员给出一次具体尝试",
    ),
    "defend_claim": (
        "检验论据",
        "保留有依据的部分，对越界的一句只追问一个反例或适用条件。",
        "能区分已验证的事实和推断",
    ),
    "compare_quantities": (
        "对齐数据",
        "先核对分母、时点和单位，条件不同时停下，找出还缺什么。",
        "给出两处同口径读数及单位",
    ),
    "isolate_variable": (
        "隔离变量",
        "固定其余条件，只改变一个变量。已给对照结果就从差异首次出现处继续。",
        "有改变前后的两次记录",
    ),
    "contrast": (
        "辨别差异",
        "给一对只差关键条件的相邻例子，请学员找分界，不复述答案。",
        "能指出两例的关键差异",
    ),
    "scaffold": (
        "拆小一步",
        "只示范相邻例子的第一步，留出关键一步给学员。",
        "学员亲自完成留下的步骤",
    ),
    "teach_back": (
        "让学员复述",
        "请对方用自己的话向新手解释一个关键选择，识别猜对但讲不清的地方。",
        "能给出具体理由",
    ),
    "transfer": (
        "独立换例",
        "沿用未解决的那项标准，去掉提示，换对象或约束，等待独立作答。",
        "新情境有独立原作",
    ),
    "verify": (
        "核对原作",
        "只按原题原标准逐项核对本轮证据，缺少的标明待核对。",
        "逐项有依据或已指出缺口",
    ),
}
RULES = """teaching_skill.flow 是当前节点的可调整教学方案。只落实第一个适用动作，后面的动作等学员提供可观察结果后重新决定。用户纠正、换话题或只要解释时，以最新意图为准。focus 是练习重点，不能替换原评分标准。模拟案例不是个人成绩。严禁输出流程名、内部字段和计划清单。"""


RULES += """
flow.references 是教研核对过的方法摘要，不代表本轮在线搜索。只用与原作相符的内容。不要输出网址或伪造引用序号。
flow.hint_only 为真时只用全新数值或相邻情境，绝不代算原题或报出原题答案。别出题时给一个可执行动作后结束。不要重复询问已给出的数字或条件。
flow.quantity_check 只核对原话中一对百分数的算术。必须先确认是同一指标。百分点变化和相对变化单位不可互换，基数为零时相对变化未定义。样本人数不同不直接否定比例差异，分清描述与推断。不要添加未提供的图、音频、速度或观察结果。"""

# Reviewed teaching notes, kept separate from live search citations.
REFERENCES = {
    "compare_quantities": dict(
        source="国家统计局 · 百分数与百分点",
        url="https://www.stats.gov.cn/zs/tjws/tjbk/202301/t20230101_1912934.html",
        note="两个比率相减得到百分点差。说相对变化时必须指出基期。",
    ),
    "defend_claim": dict(
        source="UC Berkeley · Experiments and observations",
        url="https://www.stat.berkeley.edu/~stark/SticiGui/Text/experiments.htm",
        note="先界定比较的对象，再看分组差异能否单独解释所观察到的结果。",
    ),
    "rhythm": dict(
        source="Berklee · Confessions of a Serial Rusher",
        url="https://www.berklee.edu/news/confessions-serial-rusher",
        note="用稳定的外部节拍作参照，回放同一段，定位偏离首次发生的位置。",
    ),
}


def quantity_check(text):
    # Multiple series need clarification, even if the units match.
    pattern = r"(?<![.+\-−\d])(\d{1,6}(?:\.\d{1,6})?)\s*[%％]"
    pairs = list(
        re.finditer(
            pattern + r"\s*(?:升至|升到|降至|降到|涨到|变成|到|至|→|->)\s*" + pattern,
            text,
        )
    )
    if len(pairs) != 1:
        return None
    start, end = map(Decimal, pairs[0].groups())

    def number(n):
        return format(n.normalize(), "f")

    return dict(
        start_percent=number(start),
        end_percent=number(end),
        delta_points=number(end - start),
        relative_percent=number(round((end - start) * 100 / start, 4))
        if start
        else None,
    )


class Compose(Record):
    steps: list[Action] = Field(min_length=1, max_length=3)
    criterion: int | None = Field(default=None, ge=0, le=4, strict=True)
    signal: Literal["new", "ready", "stuck", "partial"] = "new"
    quote: str | None = Field(default=None, min_length=2, max_length=140)


CONTINUATION = """
调用 compose_skills 时用 steps 提交教法顺序，只有第一步在本轮执行。flow.previous 表示刚才私教真实选过的方案，先读上次问题和这次原话。
学员尝试了上一动作时，请调用 compose_skills，quote 从本轮 message 逐字摘录能支持判断的短语。已给出所需观察用 signal=ready，第一步选上轮待办中的下一步。只补全一部分用 partial，保留已做对的，换一种教法追问一个缺口。明确遇阻用 stuck，先从 contrast、scaffold、observe 中换一种。只说“懂了”不算展示。换话题、纠正目标或没有上轮方案用 new，自由重组。按工具返回的 focus、do 和 until 决定本轮回应。没有可用原句先澄清，不替学员作答。"""


def remember(state, plan, flow, target=None):
    target = target or state.get("current")
    scope = state.get("scopes", {}).get(target)
    if not target or not scope:
        return None
    # No learner quote or generated instructions in the durable record.
    focus = plan["focus"]
    return dict(
        node=target,
        scope=scope,
        criterion=flow["criteria"].index(focus) if focus in flow["criteria"] else None,
        actions=[item["action"] for item in plan["steps"]],
    )


def previous_plan(state, target, criteria):
    if not target or not state.get("history"):
        return None
    last = state["history"][-1]
    path = last.get("_lesson_path") or {}
    actions = path.get("actions") or []
    if (
        not actions
        or path.get("node") != target
        or not path.get("scope")
        or path["scope"] != state.get("scopes", {}).get(target)
        or last.get("id") in evidence.unavailable_sources(state)
        or not all(k in ACTIONS for k in actions)
    ):
        return None
    index = path.get("criterion")
    return dict(
        attempted=actions[0],
        expected=ACTIONS[actions[0]][2],
        remaining=actions[1:],
        focus=criteria[index]
        if type(index) is int and 0 <= index < len(criteria)
        else None,
        prompt=last.get("reply", "")[-440:],
    )


def compare_attempt(task, answer):
    """Compare actual dialogue turns without inferring a grade from similarity."""
    path = task.get("path") or []
    if not path or not isinstance(answer, str) or not answer.strip():
        return None
    last = path[-1]
    prior = last.get("answer", "")
    if not prior:
        return None

    def normalize(x):
        return re.sub(r"[\s，。！？,!?]+", "", x)

    same = normalize(prior) == normalize(answer)
    strategy = (last.get("adjustment") or {}).get("strategy") or last.get("strategy")
    moves = ["contrast", "scaffold"] if same else ["verify", "teach_back"]
    if same and moves[0] == strategy:
        moves.reverse()
    return dict(
        repeated=same,
        previous_strategy=strategy,
        next_actions=moves,
        previous_question=last.get("question", "")[:300],
    )


def sample_limits(text):
    """A shared source population alone does not establish paired observations."""
    if not re.search(
        r"各(?:有|问了?|调查了?|采访了?)?\s*[一二三四五六七八九十百千两\d]+\s*(?:人|名|位|个)|两组|两个班|两次调查",
        text,
    ):
        return None
    if re.search(
        r"同一批|同一组人|完全相同的人|没有重叠|不重叠|不同的两批|均为同一人", text
    ):
        return None
    return "两组是否为同一批人、是否有交叉均未知。来自同一地点不能认定参与者相同。仅分组描述比例，不加总为独立人数，不推测没选新版的人选了旧版。"


def validate_comparison(flow, reply):
    if not flow or not flow.get("sample_limits"):
        return
    for sentence in re.split(r"[。！？?!\n]", reply):
        if re.search(
            r"不(?:能|知道|确定|一定|代表|说明|等于)|未知|是否|假设|如果|若|可能|尚|未必|无法|是不是|吗",
            sentence,
        ):
            continue
        check(
            not re.search(
                r"(?:就是|也就是|确实是|属于|显然是|均是|都是|为)同一批|(?:共计|总计|合计|一共|合起来|总共)\s*[一二三四五六七八九十百千两\d]+\s*(?:个)?人",
                sentence,
            ),
            flow["sample_limits"],
        )


def recent_results(state, target):
    """Order cases and assessments by actual turn order, ignoring stale/withdrawn work."""
    scope = state.get("scopes", {}).get(target)
    if not scope:
        return []
    hidden = evidence.unavailable_sources(state)
    for r in reversed(state["history"]):
        if (
            r.get("node") != target
            or r.get("scope") != scope
            or r.get("id") in hidden
            or r.get("outcome") not in ("retry", "assisted", "pass")
            or (r.get("exercise") or {}).get("rehearsal")
            or r.get("diagnostic")
            and not r.get("skill_result")
        ):
            continue
        yield r


def recent_pattern(state, target):
    rows = []
    for r in recent_results(state, target):
        result = (
            "assisted" if r["outcome"] == "pass" and r.get("helped") else r["outcome"]
        )
        rows.append(
            {
                "result": result,
                "case": (r.get("skill_result") or {}).get("case"),
                "missing": [
                    m["title"]
                    for m in r.get("marks", [])
                    if m.get("result") != "met" and m.get("title")
                ],
            }
        )
        if len(rows) >= 3:
            break
    return rows


def adapt(flow, change, proposed=None):
    """Keep explicit teaching orders. A new condition invalidates a queued continuation."""
    if not change or flow.get("required") or flow.get("combine_requested"):
        return proposed
    if proposed and change == "addition":
        return proposed
    choices = {
        "correction": ["observe", "teach_back"],
        "condition": ["isolate_variable", "contrast"],
        "blocked": ["scaffold", "contrast", "observe"],
        "hint": ["observe", "scaffold"],
        "addition": ["teach_back"],
    }[change]
    previous = flow.get("previous") or {}
    usable = [
        s
        for s in choices
        if s in flow["allowed"]
        and not (change == "blocked" and previous.get("attempted") == s)
    ]
    if (
        proposed
        and proposed.signal == "new"
        and proposed.steps[0] in usable
        and not ("transfer" in proposed.steps and change in ("blocked", "hint"))
    ):
        return proposed
    return Compose(steps=usable[:2]) if usable else None


def fallback(flow, change=None):
    """Reuse the locally prepared plan, without inventing readiness or evidence.

    Only dispatcher parameter failures use this path. The same compiler still
    enforces required methods and task/hint restrictions. Never silently replace
    an explicit composition request when the local plan cannot represent it.
    """
    actions = [row["action"] for row in flow.get("steps", [])]
    if not actions or (flow.get("combine_requested") and len(actions) < 2):
        return None
    selection = adapt(flow, change) or Compose(steps=actions)
    compile_steps(flow, selection)
    return selection


def compile_steps(flow, selection, message=""):
    steps = selection.steps
    check(len(set(steps)) == len(steps), "同一教法本轮只选一次")
    check(set(steps) <= set(flow["allowed"]), "请按本轮可用教法重新选择")
    check("transfer" not in steps[:-1], "换例后要等待独立作答")
    check("verify" not in steps[1:], "先核对原作")
    if flow["required"]:
        check(steps[0] == flow["required"], "本轮先执行 " + flow["required"])
    focus = flow["focus"]
    if selection.signal != "new":
        prior = flow.get("previous")
        check(prior is not None, "没有可续接的本轮练习，使用 new")
        q = (selection.quote or "").strip()
        check(len(q) >= 2 and q in message, "quote 只能引用学员这次的原话")
        if selection.signal == "ready":
            check(
                not flow["hint_only"] and flow["reason"] != "help",
                "学员正在求助，先换教法",
            )
            check(
                not re.fullmatch(
                    r"(?:我|嗯|好|会|懂|明白|知道|继续|可以|了|的|[，。！\s])+", q
                ),
                "先取得具体尝试",
            )
            if prior["remaining"]:
                check(
                    steps[0] == prior["remaining"][0],
                    "先接续上轮第二步，若改变目标请用 new",
                )
        else:
            check(
                steps[0] != prior["attempted"] and "transfer" not in steps,
                "换教法解决当前缺口，先不换题",
            )
            if selection.signal == "stuck":
                check(
                    steps[0] in ("contrast", "scaffold", "observe"),
                    "先缩小问题或作对照",
                )
        focus = prior["focus"] or focus
    if selection.criterion is not None:
        check(selection.criterion < len(flow["criteria"]), "请选择本题已有标准")
        focus = flow["criteria"][selection.criterion]
    return {
        "focus": focus,
        "steps": [dict(action=k, do=ACTIONS[k][1], until=ACTIONS[k][2]) for k in steps],
    }


def prepare(state, turn, node, policy, data):
    target = node.get("id")
    ex = state.get("exercise") or {}
    task = ex if ex.get("node") == target else {}
    criteria = task.get("criteria") or (node.get("lesson") or {}).get("criteria") or []
    history = recent_pattern(state, target)
    mode = turn.command
    text = data.get("answer") or data.get("response") or turn.text or ""
    if not isinstance(text, str):
        text = turn.text or ""
    gap = next(
        (
            g
            for p in (data.get("training") or {}).get("memory", {}).get("practice", [])
            if p.get("node") == target
            for g in p.get("gaps", [])
            if g.get("title") in criteria
        ),
        None,
    )
    focus = (data.get("lesson_focus") or {}).get("standard") or (gap or {}).get("title")
    if not focus:
        focus = next(
            (v for v in (history[0]["missing"] if history else []) if v in criteria),
            None,
        )
    if not focus and criteria:
        focus = criteria[0]
    # Current question and explicit help outrank any prior plan.
    repeated = bool(gap and gap.get("count", 0) >= 2)
    if len(history) > 1:
        a, b = history[:2]
        repeated |= a["result"] == b["result"] == "retry" and bool(
            set(a["missing"]) & set(b["missing"])
            or a["case"]
            and a["case"] == b["case"]
        )
    methods = []
    if re.search(r"\d\s*(?:[%％]|个百分点)|核对数据|基准|分母|留存率|两组读数", text):
        methods.append("compare_quantities")
    if re.search(r"所以|证明|都喜欢|导致|主张|质疑|一定", text):
        methods.append("defend_claim")
    if re.search(r"只改|一换|停顿|不停|会停|开关|排查", text):
        methods.insert(0, "isolate_variable")
    if policy.get("node_method"):
        methods.append(policy["node_method"])
    by_domain = {
        "pitch": "defend_claim",
        "paper": "compare_quantities",
        "uke": "isolate_variable",
    }
    methods.extend(by_domain[k] for k in policy["methods"] if k in by_domain)
    suggested = policy.get("suggested_method")
    if not methods and suggested in ACTIONS and suggested not in {"transfer", "verify"}:
        methods.append(suggested)
    methods = list(dict.fromkeys(methods))
    required = None
    allowed = list(ACTIONS)
    latest = history[0]["result"] if history else None
    hint_only = mode == "hint" or (
        mode == "talk"
        and bool(
            re.search(r"提示|别.{0,4}答案|其他数字|换.{0,3}例子|只给.{0,3}思路", text)
        )
        and not re.search(r"不要提示|不用提示", text)
    )
    if mode == "hint":
        required = "scaffold" if turn.hint_level == 2 else "observe"
        allowed = ["observe", "scaffold", "contrast", *methods]
        steps = [required]
        reason = "hint"
    elif mode == "submit":
        required = "verify"
        allowed.remove("transfer")
        steps = ["verify", *methods, "contrast" if repeated else "teach_back"]
        reason = "submission"
    elif task:
        allowed.remove("transfer")
        allowed.remove("verify")
        steps = [*methods, "scaffold" if repeated else "observe"]
        reason = "active"
    elif hint_only or re.search(r"不懂|没懂|不会|卡住|举个例子|先解释|帮我拆", text):
        allowed = ["scaffold", "contrast", "observe", *methods]
        steps = ["scaffold", *methods, "contrast"]
        reason = "help"
    elif repeated and latest not in ("assisted", "pass"):
        allowed.remove("verify")
        steps = ["contrast", "scaffold", *methods]
        reason = "repeated_gap"
    elif (
        latest in ("assisted", "pass")
        and not gap
        and not re.search(r"\d|因为|说明|所以|会停|证明|导致", text)
    ):
        allowed.remove("verify")
        steps = ["transfer"]
        reason = "independent_retry" if latest == "assisted" else "new_context"
    else:
        allowed.remove("verify")
        steps = [*methods, "contrast" if latest == "retry" else "observe", "teach_back"]
        reason = "gap" if gap or latest == "retry" else "baseline"
    flow = dict(
        allowed=list(dict.fromkeys(allowed)),
        criteria=criteria,
        focus=focus,
        required=required,
        reason=reason,
    )
    flow["hint_only"] = hint_only
    if mode == "talk" and not task:
        if limits := sample_limits(text):
            flow["sample_limits"] = limits
        # Ordering an answer is a formatting request, not a sequence of lessons.
        sequence = re.sub(
            r"先[^。！？\n]{0,16}(?:结果|数值|结论|答案|数字)[^。！？\n]{0,8}(?:再|然后)(?:解释|说明|分析|讲)",
            "",
            text,
        )
        if len(methods) > 1 and re.search(r"先.{1,32}(?:再|然后)|组合教法", sequence):
            flow["combine_requested"] = True
        previous = previous_plan(state, target, criteria)
        if previous:
            flow["previous"] = previous
            if reason == "help" and previous["attempted"] == steps[0]:
                steps = ["contrast", *steps]
    if mode == "submit" and (change := compare_attempt(task, text)):
        flow["change"] = change
        if change["repeated"]:
            steps = ["verify", *change["next_actions"]]
    refs = [REFERENCES[k] for k in methods if k in REFERENCES]
    if "uke" in policy["methods"]:
        refs.append(REFERENCES["rhythm"])
    if refs:
        flow["references"] = refs
    if (
        not hint_only
        and not task
        and mode == "talk"
        and "compare_quantities" in methods
    ):
        if result := quantity_check(text):
            flow["quantity_check"] = result
    selection = Compose(steps=list(dict.fromkeys(steps))[:3])
    flow.update(compile_steps(flow, selection))
    return flow
