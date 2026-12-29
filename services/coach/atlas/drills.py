"""Versioned micro-practice, hosted by the existing dialogue protocol."""

import re
from decimal import Decimal
from unicodedata import normalize

from . import evidence, skill_flow, teaching
from .domain import Adjustment, Challenge, Decision, Mark, check

METRICS = (
    ("第七天留存率", 40, 50),
    ("第三十天回访率", 50, 65),
    ("首日提交率", 80, 84),
    ("两周完课率", 60, 75),
    ("当天报名率", 20, 28),
    ("一周复练率", 30, 36),
)
DEFENSE = (
    (
        "8 名学生按固定顺序试用两版工具。完成同一任务的用时中位数从 12 分钟降到 8 分钟。队友说大家更喜欢新版。",
        "大家更喜欢新版",
    ),
    (
        "20 人自愿参加试用，16 人表示愿意下周继续用。队友说全校学生都会坚持使用。",
        "全校学生都会坚持使用",
    ),
    (
        "一个班自选使用新工具，一周后均分比另一个班高 6 分。队友说这 6 分都是工具带来的。",
        "这 6 分都是工具带来的",
    ),
)
QUESTIONS = (
    {
        "measurement": "这次记录里，哪一项能直接说明学生偏好？",
        "control": "同一任务按固定顺序做两次，怎样排除熟悉任务带来的影响？",
        "scope": "只看这 8 人的记录，最稳妥的结论是什么？",
        "transfer": "如果只能再收集一项数据，你会怎样验证使用意愿？",
    },
    {
        "measurement": "表示愿意和下周实际使用之间，还缺哪项记录？",
        "control": "自愿试用的人可能和其他同学有什么差别？",
        "scope": "把结论限定在这 20 人里，你会怎么写？",
        "transfer": "换成没有主动报名的人，你会怎么验证原判断？",
    },
    {
        "measurement": "仅凭一周后的均分，能说明哪个班进步更多吗？",
        "control": "两班起点可能不同，你会补充哪一组对照？",
        "scope": "去掉因果判断后，如何用一句话保留读数？",
        "transfer": "下次不能随机分班时，你会怎样减少自选带来的影响？",
    },
)


def probes(ex):
    asked = {r["question"] for r in ex.get("path", [])} | {ex["prompt"]}
    return {k: v for k, v in ex["_drill"]["probes"].items() if v not in asked}


DESCRIPTIONS = {
    "points": "百分点之差",
    "relative": "相对基期的增长率",
    "defense": "模拟评委质疑与改稿",
    "rhythm": "隔离动作与节拍停顿",
}
# These are explicit commands in natural language. Other wordings go through the model.
SHORTCUTS = {
    "练一次模拟答辩": "defense",
    "来一道答辩题": "defense",
    "换一道答辩题": "defense",
    "练一下百分点": "points",
    "来一道百分点题": "points",
    "换一道百分点题": "points",
    "来一道增长率题": "relative",
    "换一道增长率题": "relative",
    "练一下相对增长率": "relative",
    "帮我诊断扫弦停顿": "rhythm",
    "做一次节拍诊断": "rhythm",
}


def menu(state):
    if not state.get("current") or state.get("exercise") or state.get("pending"):
        return []
    skills = teaching.match(teaching.task_text(state, state["current"]))
    return [
        dict(
            case=case,
            command=next(key for key, value in SHORTCUTS.items() if value == case),
        )
        for skill in skills
        for case in skill.cases
    ]


def transfer_source(state):
    if not state.get("current") or state.get("pending") or state.get("exercise"):
        return None
    prior = next(skill_flow.recent_results(state, state["current"]), None)
    if prior and (prior.get("skill_result") or {}).get("case") in ("points", "relative"):
        return prior


def shortcut(state, turn):
    if turn.command == "talk" and turn.text.strip() == "换题独立复验":
        previous = transfer_source(state)
        check(previous is not None, "请从当前读图练习重新开始")
        return issue(state, turn, previous["skill_result"]["case"], source=previous["id"])
    case = SHORTCUTS.get(turn.text.strip().rstrip("。！!"))
    if case and case in teaching.choices(state, turn):
        return issue(state, turn, case)


def issue(state, turn, case, *, source=None):
    transfer = source is not None
    check(case in teaching.choices(state, turn), "当前不能替换原题，或练习与目标不符")
    node = state["current"]
    scope = state["scopes"][node]
    skill = next(s.key for s in teaching.SKILLS if case in s.cases)
    prior = [
        r["_case_id"]
        for r in state["history"]
        if r.get("_case_id", "").startswith(skill + "-")
        and r.get("scope") == scope
        and r.get("focus") == node
    ]
    index = len(prior)
    card = dict(skill=skill, case=case, version=1, scope=scope, node=node)
    if skill == "paper":
        metric, a, b = METRICS[index % len(METRICS)]
        if transfer:
            # Do not recycle a pair seen in this scope, including an abandoned item.
            used = {
                tuple(r.get("issued", {}).get("comparison", {}).get("values", []))
                for r in state["history"]
                if r.get("focus") == node and r.get("scope") == scope
            }
            variants = (
                (base, base + delta)
                for delta in (7, 9, 6, 12, 4, 8, 15, 3, 5, 10, 14, 20, 16, 18)
                for base in (25, 50, 20, 40, 80, 60, 75, 30)
                if base + delta <= 100 and (100 * delta) % base == 0
            )
            pair = next((v for v in variants if v not in used), None)
            check(pair, "这组独立练习已完成，请换个任务")
            a, b = pair
            card.update(transfer=True, source=source)
        material = f"模拟数据 · 同一批次的{metric}，甲组 {a}%，乙组 {b}%。"
        ask = (
            "乙组比甲组高几个百分点？"
            if case == "points"
            else "以甲组为基准，乙组相对增长了百分之几？"
        )
        prompt = material + ask + "请写数值和单位。"
        card.update(a=a, b=b, metric=metric)
        index %= len(METRICS)
        criteria = ["算出对应的数值", "使用所求变化量的单位"]
        reply = "先看清要比较的是哪一种变化。"
        if transfer:
            reply = "换组数据，先独立作答。"
            criteria = ["数值和单位都正确", "能辨认基期或判断条件变化"]
    elif skill == "pitch":
        index %= len(DEFENSE)
        material, claim = DEFENSE[index]
        material = "模拟答辩 · " + material
        prompt = material + "你会怎么改写最后这句，让现有记录能支持它？"
        criteria = ["引用记录中可核对的事实", "缩小主张并指出一个尚未验证的条件"]
        reply = "先改一句。接下来我会换个角度追问。"
        card.update(claim=claim, probes=QUESTIONS[index])
    else:
        index = 0
        material = "选一个舒服的速度，全程保持不变。"
        prompt = (
            material
            + "先不碰琴，连续数两组四拍。第四拍接回第一拍时，是连上了、停了，还是没试？"
        )
        criteria = ["报告一次对照的具体结果", "找出下一次需要单独验证的动作"]
        reply = "这次只查停顿出现在哪一步。"
        card.update(phase="count")
    card.update(id=f"{skill}-{index}-v1", material=material)
    if transfer:
        card["id"] = f"paper-transfer-{case}-{a}-{b}-v1"
    result = Decision(
        action="assess",
        reply=reply,
        exercise=Challenge(
            kind="dialogue", title=DESCRIPTIONS[case], prompt=prompt, criteria=criteria
        ),
    )
    result._drill = card
    return result


def record(state, before, decision, *, coached=False):
    """Bind only server-created drills, inside the turn's revision-checked transaction."""
    event = state["history"][-1]
    if decision and decision.action == "assess" and decision._drill:
        card = decision._drill
        ex = state["exercise"]
        check(
            ex["node"] == card["node"] and state["scopes"][ex["node"]] == card["scope"],
            "这道题已经变化",
        )
        ex.update(_drill=card, case_kind=card["case"], review=True, path=[])
        event["issued"].update(case_kind=card["case"], review=True, path=[])
        options = (
            ["个百分点", "%"]
            if card["skill"] == "paper"
            else ["连上了", "停了", "没试"]
            if card["case"] == "rhythm"
            else None
        )
        if options:
            ex["input_options"] = options
            event["issued"]["input_options"] = list(options)
        if card["skill"] == "paper":
            chart = dict(
                metric=card["metric"],
                values=[card["a"], card["b"]],
                prefix=card["material"],
            )
            ex["comparison"] = event["issued"]["comparison"] = chart
        if card.get("transfer"):
            ex["transfer"] = event["issued"]["transfer"] = True
        event["_case_id"] = card["id"]
    elif before and (card := before.get("_drill")) and decision:
        if decision._follow:
            nxt = state["exercise"]
            nxt["_drill"] = decision._drill or card
            if card.get("transfer"):
                nxt.pop("input_options", None)
            if decision._coached:
                nxt["assisted"] = True
        elif coached and event.get("command") == "talk" and state.get("exercise"):
            # Free-form coaching while a case is active can reveal methods too.
            state["exercise"]["assisted"] = True
        elif event.get("outcome"):
            event["diagnostic"] = True
            event["skill_result"] = dict(
                skill=card["skill"],
                case=card["case"],
                version=card["version"],
                card=card["id"],
                result=event["outcome"],
                helped=event["helped"],
                scope="case_only",
            )
            if card.get("transfer"):
                event["skill_result"]["transfer"] = True
                event["_transfer_from"] = card["source"]


def follow(card, turn, feedback, question, *, phase=None, coached=False):
    decision = Decision(
        action="teach",
        reply=feedback,
        adjustment=Adjustment(
            strategy="scaffold" if coached else "contrast",
            why=feedback,
            next_step=question[:160],
        ),
    )
    decision._follow = dict(question=question, anchor=turn.text[:40])
    decision._coached = coached
    decision._drill = card | {"phase": phase} if phase else card
    return decision


def end(ex, turn, feedback, checks, next_step):
    ok = all(v for v, _ in checks)
    return Decision(
        action="review",
        reply=feedback,
        outcome="assisted"
        if ok and (turn.helped or ex.get("assisted"))
        else "pass"
        if ok
        else "retry",
        marks=[
            Mark(criterion=i, result="met" if v else "missing", reason=reason)
            for i, (v, reason) in enumerate(checks)
        ],
        adjustment=Adjustment(
            strategy="transfer" if ok else "scaffold", why=feedback, next_step=next_step
        ),
    )


def number(card, ex, turn, final):
    text = normalize("NFKC", turn.text).strip().rstrip("。")
    m = re.fullmatch(
        r"(?:(?:答案是|增加了?|高了?|相对增长了?|增长了?|为)\s*)?\+?([0-9]{1,6}(?:\.[0-9]{1,8})?)\s*(个百分点|百分点|%|个百分比|百分比)?",
        text,
        re.I,
    )
    relative = card["case"] == "relative"
    a, b = card["a"], card["b"]
    n = Decimal(m[1]) if m else None
    value = m is not None and (n * a == (b - a) * 100 if relative else n == b - a)
    unit = m is not None and (
        m[2] == "%" if relative else m[2] in ("个百分点", "百分点")
    )
    if card.get("transfer"):
        # Freeze the first answer without indicating correctness until both are in.
        if "first_ok" not in card:
            check(not final, "请先提交第一问")
            question = (
                "你用哪个百分数作分母？写出数值和百分号。"
                if relative else "如果两组都降低 2 个百分点，原来的百分点差会变大、变小还是不变？"
            )
            return follow(
                card | {"first_ok": value and unit}, turn, "第一问已记录。",
                card["material"] + question,
            )
        basis = (
            bool(re.fullmatch(rf"{a}(?:\.0+)?\s*%", text))
            if relative else text in ("不变", "保持不变", "一样", "不变。")
        )
        correct = card["first_ok"] and basis
        assisted = ex.get("assisted") or turn.helped
        reply = (
            "两问都答对了。这次用了提示，下次再独立试试。" if correct and assisted
            else "两问都答对了，独立复验通过。" if correct
            else "再看第一问的数值和单位。" if not card["first_ok"]
            else "回到题目，确认比较基准。" if relative
            else "把两组同时减去相同的量，再看差值。"
        )
        return end(ex, turn, reply, [
            (card["first_ok"], "数值和单位正确" if card["first_ok"] else "重算变化量并检查单位"),
            (basis, "判断依据正确" if basis else "还需核对比较依据"),
        ], "换一组数据练习。")
    if not (value and unit) and not final:
        feedback = (
            "只写一个数字和单位，我才能核对这一次的读数。"
            if not m
            else "先看单位。相对变化要写成百分数。"
            if not unit and relative
            else "先看单位。两个百分数的差用百分点表示。"
            if not unit
            else "再确认分母。以甲组为基准，先求差再除以甲组。"
            if relative
            else "同一口径下直接相减，先不用除以基期。"
        )
        if ex.get("path") and not value and unit:
            feedback = (
                "先列出（乙 − 甲）÷ 甲，再写成百分数。"
                if relative
                else "用乙组的 "
                + str(b)
                + " 减去甲组的 "
                + str(a)
                + "，单位保留百分点。"
            )
        return follow(
            card,
            turn,
            feedback,
            card["material"]
            + (
                "以甲组为基准，乙组的相对增幅是多少？"
                if relative
                else "乙组比甲组高几个百分点？"
            ),
            coached=True,
        )
    ok = value and unit
    feedback = (
        "数值和单位都对。"
        + (
            "看过提示，下次换组数据独立算一次。"
            if ex.get("assisted") or turn.helped
            else "换一个指标再试试。"
        )
        if ok
        else "先分清题目要的是比例之差还是相对变化，再核对数值和单位。"
    )
    return end(
        ex,
        turn,
        feedback,
        [
            (value, "数值符合题意" if value else "未得到题目要求的数值"),
            (unit, "单位正确" if unit else "核对百分数与百分点"),
        ],
        "换一组数据，独立算出差异并写出单位。",
    )


PROBES = {
    "count": (
        "只数两组四拍，第四拍回到第一拍时连上了吗？",
        "跟点击声数拍，不拿琴，只观察两组交界。",
    ),
    "right": (
        "同速闷弦，只做右手下扫，两组交界处连上了吗？",
        "只加右手，左手轻碰琴弦，先不换和弦。",
    ),
    "left": (
        "保持同速，这次只加一次左手换弦，第一拍连上了吗？",
        "先只换一次，右手别等左手。",
    ),
    "beat": (
        "只数第四拍和下一组第一拍，连试两次，这次连上了吗？",
        "不加动作，注意听第四拍之后的下一声。",
    ),
}


def rhythm(card, ex, turn, final):
    phase = card["phase"]
    text = turn.text.strip().rstrip("。！!")
    yes = bool(
        re.fullmatch(
            r"(?:这次|现在|两次都|都|已经|数拍|空弦|换弦|只数拍|右手|第一拍|同速|还是|能)?(?:连上了?|接上了?|不停(?:了)?|没(?:有)?停(?:顿)?|不断|很稳|能|可以|顺畅)",
            text,
        )
    )
    no = bool(
        re.fullmatch(
            r"(?:这次|现在|两次都|都|数拍|空弦|换弦|只数拍|右手|第一拍|第四拍后)?(?:也|还是|又)?(?:断了?|停(?:顿)?了?|停了一拍|会停|没(?:有)?连上|没接上|接不上|不行|不能|连不上)",
            text,
        )
    )
    if not yes and not no:
        if not final:
            return follow(
                card,
                turn,
                "先只记录这次尝试。可以回答“连上了”“停了”或“没试”。",
                PROBES[phase][0],
            )
        return end(
            ex,
            turn,
            "还缺这次对照的结果。",
            [(False, "未确认本次动作"), (False, "还需一次对照")],
            PROBES[phase][1],
        )
    nxt = {"count": "right" if yes else "beat", "right": "left" if yes else None}.get(
        phase
    )
    if nxt and not final:
        return follow(
            card,
            turn,
            {
                "right": "你说数拍能接上。现在只加一个动作。",
                "beat": "你说只数拍也会停。先把范围缩到交界处。",
                "left": "你说右手能连续扫。再只加左手。",
            }[nxt],
            PROBES[nxt][0],
            phase=nxt,
        )
    suggestion = {
        "count": "再对照一次只做右手的结果。" if yes else "先单独练第四拍接第一拍。",
        "beat": "把两拍放回完整四拍中再数两组。"
        if yes
        else "只跟着点击声数拍，先不加右手。",
        "right": "下一次只加入左手换弦。"
        if yes
        else "留在闷弦下扫，先让右手接过第一拍。",
        "left": "换一个和弦组合再对照，保持相同速度。"
        if yes
        else "先让左手提前找位置，右手保持连续下扫。",
    }[phase]
    compared = phase != "count" and not nxt
    return end(
        ex,
        turn,
        "按你的记录，" + suggestion,
        [
            (True, "已记录本次自述"),
            (
                compared,
                "已定位下一项对照，不代表演奏达标" if compared else "只做了部分对照",
            ),
        ],
        suggestion,
    )


def handle(state, turn, media, limit):
    ex = state.get("exercise") or {}
    card = ex.get("_drill")
    if not card or turn.command not in ("hint", "submit"):
        return
    check(
        card.get("version") == 1
        and card["scope"] == state["scopes"].get(ex["node"])
        and ex["node"] == card["node"]
        and ex.get("review"),
        "专项练习已变化，请重新开始",
    )
    if card.get("transfer"):
        check(card["source"] not in evidence.unavailable_sources(state), "原记录已失效，请结束练习")
    if card["skill"] == "pitch":
        return  # Open drafts use the live model with the frozen record.
    if turn.command == "hint":
        if card.get("transfer") and "first_ok" in card:
            reply = ("注意“以谁为基准”。" if card["case"] == "relative"
                     else "把两组都往下移相同的距离，试着比较。")
        elif card["skill"] == "paper":
            reply = (
                "先圈出基准组，确认问题问的是差还是相对变化。"
                if turn.hint_level != 2
                else "用乙减甲，再除以甲，最后写成百分数。"
                if card["case"] == "relative"
                else "用乙组百分数减去甲组百分数，结果写成百分点。"
            )
        else:
            reply = (
                "保持同一速度，听两组交界。"
                if turn.hint_level != 2
                else PROBES[card["phase"]][1]
            )
        return Decision(action="teach", reply=reply)
    check(turn.text and not media, "这道短练请直接用文字回答")
    final = turn.wrap or len(ex.get("path", [])) >= limit - 1
    return (number if card["skill"] == "paper" else rhythm)(card, ex, turn, final)
