"""Local MCP facade over the exact same stateless tools as the coach."""

from mcp.server.fastmcp import FastMCP
from atlas.instruments import REGISTRY, measure

server = FastMCP("AtlasMind 教学测量")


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
    """三种工具的适用记录与追问策略。"""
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
