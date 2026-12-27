"""Local MCP facade over the exact same stateless tools as the coach."""

from mcp.server.fastmcp import FastMCP
from atlas.instruments import REGISTRY, measure, candidates
from atlas import (
    measurement_log,
    node_library,
    probes,
    fieldwork,
    retest,
    remote_lessons,
)
from atlas import handbook, practice_files, public_sources, review_kit
import time
import base64

server = FastMCP("AtlasMind 教学测量")


@server.tool()
def match_resources(topics: list[str]) -> list[dict]:
    """按节点主题批量匹配内置资料。编号只在本次返回内有效。"""
    return node_library.match(node_library.Topics(topics=topics), [])


@server.tool()
def select_probe(
    causes: list[str], questions: list[probes.Question], asked: list[str] | None = None
) -> dict:
    """从多个是非问题中选择一项。yes 按 causes 顺序给估计概率，asked 传已问过的原句。"""
    return probes.choose(
        probes.Options(causes=causes, questions=questions), asked or []
    )


@server.tool()
def inspect_record(record: str) -> dict:
    """返回本次记录可核对的指标和可选教法。只识别，不计算。只给提示时不开放测量。"""
    if not 0 < len(record) <= 8000:
        raise ValueError("请提供一条练习记录")
    trial = retest.paired(record)
    if trial is not None:
        return dict(
            instruments={k: REGISTRY[k].title for k in trial.entries},
            methods={},
            comparison_issue=trial.issue,
            tool="compare_trials" if trial.entries else None,
        )
    return dict(
        instruments=candidates(record),
        methods={k: handbook.CARDS[k].title for k in handbook.recommend("", record)},
    )


@server.tool()
def compare_trials(record: str) -> dict:
    """比较一条消息内明确标为第一次、第二次的同口径练习。每条单独一行并带冒号。"""
    return retest.trial_results(record)


@server.tool()
def plan_retest(record: str, source: str, approach: str = "auto") -> dict:
    """根据原始练习记录选择下一步。source 填指标键，或 musicxml、audacity、zotero。文件只回传核对结果与练法。"""
    request = fieldwork.Request(source=source, approach=approach)
    if key := {
        "musicxml": "meter",
        "audacity": "recording",
        "zotero": "bibliography",
    }.get(source):
        return fieldwork.prepare(key, practice_report(source, record), request.approach)
    return fieldwork.for_client(record, request)


@server.tool()
def compare_readings(method: str, previous: str, current: str) -> dict:
    """显式传入两次同一任务的原始读数，先核对基准，再并列结果。拒绝不相容数据。"""
    if method not in candidates(previous) or method not in candidates(current):
        raise ValueError("需要两次带单位的完整记录")
    pair = measurement_log.compare(
        measurement_log.inspect(method, current),
        measurement_log.inspect(method, previous),
    )
    if not pair:
        raise ValueError("先确认两次记录的基准和单位")
    return pair


@server.prompt()
def follow_up() -> str:
    """组合多项测量、复测和复习。"""
    return (
        "先用 inspect_record 识别学员这一轮提供的记录。只用返回的指标名，按目标选一至三项测量。"
        "标明第一次和第二次时用 compare_trials 核对，想继续练时用 plan_retest 选一个指标或一份文件，只推进返回的第一步。"
        "学员明确要求复测且给了两次同一任务的数据时，用 compare_readings。基准不一致就只问一个澄清问题。"
        "用 lesson_method 查找练法，只推进最影响目标的一步。若学员要带走练习，再用 anki_deck 或 calendar_events。"
    )


@server.tool()
def classification(record: str) -> dict:
    """用同一批 TP、FP、FN 计算正类 F1、精确率和召回率。"""
    return measure("classification", record)


@server.tool()
def speech_pace(record: str) -> dict:
    """用口述词数和秒数核对语速，例 讲了120个词，用时45秒。"""
    return measure("speech_pace", record)


@server.tool()
def contrast_ratio(record: str) -> dict:
    """核对一对不透明正文和背景色的 WCAG 对比度。例 文字 #767676，背景 #FFFFFF。"""
    return measure("contrast_ratio", record)


@server.tool()
def tuning(record: str) -> dict:
    """依据同一基准与实测 Hz 读数核对音分。"""
    return measure("tuning", record)


@server.tool()
def runtime(record: str) -> dict:
    """核对优化前后的毫秒耗时变化。"""
    return measure("runtime", record)


@server.tool()
def lesson_method(topic: str) -> list[dict]:
    """按简短主题查询最多三种教学方法和出处，不查询学员记录。"""
    return [
        handbook.open_card(k, "observe") for k in handbook.recommend("", topic[:500])
    ]


@server.tool()
def practice_report(kind: str, content: str) -> dict:
    """本地复核用户提供的 musicxml、audacity 点标签或 zotero 的 CSL JSON 字符串。"""
    return {
        "musicxml": practice_files.score_report,
        "audacity": practice_files.label_report,
        "zotero": practice_files.bibliography,
    }[kind](content)


@server.tool()
async def public_reference(source: str, identifier: str) -> list[dict]:
    """crossref 查 DOI，pypi 查发行名，learn 查固定主题，github 查公开 PR 或提交概况。context7、deepwiki、cloudflare 仅接受 atlasmind://teaching/remote 的主题键。"""
    import asyncio

    return await asyncio.to_thread(public_sources.lookup, source, identifier)


@server.resource("atlasmind://teaching/remote")
def remote_topics() -> dict:
    """可选公开文档服务、固定主题和每种资料能支持的练习。"""
    result = {}
    for service, (_, _, name) in remote_lessons.SERVICES.items():
        topics = {}
        for key in remote_lessons.TOPICS:
            try:
                params = remote_lessons.parameters(service, key)
            except ValueError:
                continue
            topics[key] = dict(
                request=params, exercise=remote_lessons.exercise(service, key)
            )
        result[service] = dict(label=name, topics=topics)
    return result


@server.tool()
def anki_deck(cards: list[review_kit.Recall], packaged: bool = False) -> dict:
    """把学员确认的问答卡转换为 Anki 导入文本。packaged=true 返回 apkg 的 Base64。不会写入文件或访问账户。"""
    items = review_kit.Deck(cards=cards).model_dump()["cards"]
    if packaged:
        return dict(
            filename="AtlasMind.apkg",
            base64=base64.b64encode(review_kit.package(items, "mcp")).decode(),
        )
    return dict(filename="AtlasMind.txt", text=review_kit.plain(items).decode())


@server.tool()
def calendar_events(sessions: list[review_kit.Session]) -> dict:
    """生成待确认的 ICS 文本。day 为距今天数，clock 必填，北京时间 HH:MM。不会访问用户日历。"""
    events = review_kit.arrange(review_kit.Schedule(sessions=sessions), time.time())
    return dict(
        filename="AtlasMind.ics",
        text=review_kit.calendar(events, "mcp").decode(),
        events=events,
    )


@server.prompt()
def review_changes() -> str:
    """从一次公开变更开始做回归测试练习。"""
    return (
        "用 public_reference 的 github 核对用户明确提供的单条公开链接。没有检查记录不能判通过。"
        "从 lesson_method 查回归测试。先让学员说明失败输入和预期行为，再核对实际结果。"
        "按需用 anki_deck 导出一个反例和一张换例卡，用 calendar_events 安排延迟重测。请用户确认后自行导入。"
    )


@server.resource("atlasmind://teaching/library")
def library() -> dict:
    """本地教法与 Microsoft Learn 可查询主题。"""
    return dict(
        cards={
            k: dict(field=v.field, title=v.title) for k, v in handbook.CARDS.items()
        },
        learn={k: x[1] for k, x in public_sources.TOPICS.items()},
    )


@server.tool()
def paired_gain(record: str) -> dict:
    """核对两组前后变化差。例：实验组从50分到64分，对照组从51分到60分。"""
    return measure("paired_gain", record)


@server.tool()
def conversion(record: str) -> dict:
    """计算实际付费转化率。例：试用100人，愿意付费20人，实际付费5人。"""
    return measure("conversion", record)


@server.tool()
def beat_gap(record: str) -> dict:
    """定位每拍一击的最大绝对间隔偏差。例：目标120 BPM，点击时刻（毫秒）：0,500,1030,1530。"""
    return measure("beat_gap", record)


@server.resource("atlasmind://teaching/methods")
def methods() -> dict:
    """各项复算工具的适用记录与追问策略。"""
    return {
        k: dict(name=v.title, example=v.example, follow_up=v.follow_up)
        for k, v in REGISTRY.items()
    }


@server.prompt()
def coach_review(method: str) -> str:
    """按工具选择一次有证据的短反馈。"""
    item = REGISTRY[method]
    return f"请用 {method} 核对学员提供的原始记录，不补写数字。例子仅说明格式：{item.example}。记录不完整时只澄清一个问题。给出结果与适用范围，{item.follow_up}不要授予成绩。"


if __name__ == "__main__":
    server.run(transport="stdio")
