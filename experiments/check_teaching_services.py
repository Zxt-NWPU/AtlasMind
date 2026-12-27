"""Run a real stdio MCP handshake with optional public, synthetic network probes."""

import argparse
import asyncio
import json
import os
from pathlib import Path
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]


async def check(online):
    env = {"PYTHONPATH": str(ROOT / "services/coach"), "PYTHONUTF8": "1"}
    if "SYSTEMROOT" in os.environ:
        env["SYSTEMROOT"] = os.environ["SYSTEMROOT"]
    params = StdioServerParameters(
        command=sys.executable,
        args=[str(ROOT / "services/teaching_mcp/server.py")],
        env=env,
    )
    async with (
        stdio_client(params) as (read, write),
        ClientSession(read, write) as client,
    ):
        await client.initialize()
        tools = sorted(t.name for t in (await client.list_tools()).tools)
        resources = sorted(
            str(r.uri) for r in (await client.list_resources()).resources
        )
        catalog = await client.read_resource("atlasmind://teaching/library")
        data = json.loads(catalog.contents[0].text)
        print(
            json.dumps(
                dict(tools=tools, resources=resources, cards=len(data["cards"])),
                ensure_ascii=False,
            )
        )
        results = []
        if online:
            for source, identifier in [
                ("crossref", "10.1038/nature12373"),
                ("pypi", "httpx"),
                ("learn", "csharp_async"),
                ("github", "https://github.com/octocat/Hello-World/pull/12045"),
                ("deepwiki", "pandas_group"),
                ("context7", "pandas_group"),
                ("cloudflare", "worker_fetch"),
            ]:
                response = await client.call_tool(
                    "public_reference", dict(source=source, identifier=identifier)
                )
                records = (response.structuredContent or {}).get("result", [])
                if not records and not response.isError:
                    records = [json.loads(item.text) for item in response.content]
                ok = bool(records) and not response.isError
                print(source, len(records), records[0]["url"] if ok else "unavailable")
                results.append(ok)
        return len(tools) == 19 and len(data["cards"]) == 45 and all(results)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument(
        "--online",
        action="store_true",
        help="Query seven public sources. Sends no files or student data.",
    )
    sys.exit(0 if asyncio.run(check(cli.parse_args().online)) else 1)
