"""Local MCP facade over the exact same stateless tools as the coach."""

from mcp.server.fastmcp import FastMCP
from atlas.instruments import REGISTRY, measure
from atlas import handbook, practice_files, public_sources, review_kit
import time
import base64

server = FastMCP("AtlasMind 教学测量")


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
    """crossref 查 DOI，pypi 查发行名，learn 查固定主题，github 仅读一条用户提供的公开 PR 或完整提交链接的变更统计和检查。"""
    import asyncio

    return await asyncio.to_thread(public_sources.lookup, source, identifier)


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
