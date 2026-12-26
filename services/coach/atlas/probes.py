"""Choose a short question that separates plausible explanations for one gap."""

import math
import re
import unicodedata
from typing import Annotated

from pydantic import Field, StrictInt, model_validator

from .domain import Record, Short, check


class Question(Record):
    question: Short
    yes: list[Annotated[float, Field(strict=True, ge=0, le=1)]] = Field(
        min_length=2, max_length=4
    )
    seconds: StrictInt = Field(default=20, ge=5, le=300)


def key(text):
    text = unicodedata.normalize("NFKC", text).casefold()
    return "".join(text.split()).rstrip("?!。.")


class Options(Record):
    causes: list[Short] = Field(min_length=2, max_length=4)
    questions: list[Question] = Field(min_length=2, max_length=4)

    @model_validator(mode="after")
    def valid(self):
        check(
            len(set(map(key, self.causes))) == len(self.causes), "请提供不同的可能原因"
        )
        for item in self.questions:
            check(len(item.yes) == len(self.causes), "每个原因需要对应一个回答是的概率")
            check(
                key(item.question)
                and re.search(r"[?？]$", item.question)
                and not re.search(r"[?？]", item.question[:-1]),
                "每项只写一个是非问句",
            )
        return self


def entropy(p):
    return -sum(x * math.log2(x) for x in (p, 1 - p) if x)


def choose(options, asked=()):
    # Uniform prior. I(cause;answer) = H(answer) - E[H(answer | cause)].
    seen = {key(q) for q in asked}
    best = None
    for item in options.questions:
        if key(item.question) in seen:
            continue
        n = len(item.yes)
        gain = entropy(sum(item.yes) / n) - sum(map(entropy, item.yes)) / n
        if gain <= 1e-9:
            continue
        score = gain / (1 + item.seconds / 60)
        if best is None or score > best[0]:
            best = score, item.question
    return dict(
        question=best[1] if best else None,
        status="uncalibrated",
        next="只问这一项，等实际回答再决定教法。"
        if best
        else "不重复追问，改用一次短尝试。",
    )


def prior_questions(rows):
    for row in rows:
        for part in re.split(r"(?<=[。！？!?\n])", row.get("reply", "")):
            if part.endswith(("?", "？")):
                yield part


def pending(state, history, target):
    if history and history[-1] is state["history"][-1]:
        last = history[-1]
        if (
            last.get("_probe")
            and last.get("focus") == target
            and last.get("scope") == state.get("scopes", {}).get(target)
        ):
            return last["reply"]


GUIDE = """
仅当下一步只需要澄清一个原因时使用 select_probe，返回的问题将直接发给学员。每项写成一个能独立理解、能马上尝试的短问句，包含必要的操作条件，不暗示答案。学员明确要求讲解、制作附件或计算时，先满足请求。
学员卡住且仍有多种解释时，可先 read_attempts 查原作，再用 select_probe 从不同的是非问句中挑一个。causes 写 2 到 4 种可能原因，每题 yes 按原因顺序填回答「是」的估计概率，seconds 是回答耗时。假设只供选题，不把猜测当诊断。返回问题时只问选中的一项，下一轮依据原话选择 compose_skills 拆解、对照或迁移。已有足够信息就直接行动。"""
