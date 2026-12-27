"""Read-only public catalogues. The coach may select a source, never invent its input."""

import asyncio
from copy import deepcopy
from dataclasses import dataclass, field
from threading import Event, Lock
from time import monotonic
import json
import re
from urllib.parse import quote, urlsplit

import httpx

from .domain import check
from . import github_review, remote_lessons

UA = "AtlasMind/1.0 (https://github.com/Zxt-NWPU/AtlasMind)"
LEARN = "https://learn.microsoft.com/api/mcp"
_docs = {}
_lock = Lock()
_inflight = {}
_flight_wait_seconds = 32


@dataclass
class _Flight:
    event: Event = field(default_factory=Event)
    rows: list | None = None
TOPICS = {
    "csharp_async": (r"C#|CSharp|\.NET", "C# async await Task"),
    "excel_pivot": (r"透视表|pivot table", "Excel PivotTable introduction"),
    "excel_lookup": (r"XLOOKUP|VLOOKUP", "Excel XLOOKUP VLOOKUP functions"),
    "power_bi": (r"Power\s*BI|DAX 度量", "Power BI DAX measures"),
    "dotnet_tests": (r"xUnit|MSTest", "dotnet unit testing"),
    "typescript": (r"TypeScript", "TypeScript types introduction"),
    "vscode": (r"VS\s*Code|Visual Studio Code", "Visual Studio Code debugging"),
}
NAMES = {
    **{k: v[2] for k, v in remote_lessons.SERVICES.items()},
    "github": "GitHub 改动与检查",
    "crossref": "Crossref 题录",
    "pypi": "PyPI 发行信息",
    "learn": "Microsoft Learn 文档",
}
MENTIONS = {
    **remote_lessons.MENTIONS,
    "learn": r"Microsoft Learn|微软文档",
    "pypi": "PyPI",
    "crossref": "Crossref",
}


def requested(message, options):
    if "github" in options:
        return "github"
    if len(options) != 1 or not re.search(
        r"查|搜索|检索|核对|核验|核实|引用|最新版本", message
    ):
        return None
    key = next(iter(options))
    if re.search(MENTIONS[key], message, re.I):
        return key


DOI = r"10\.\d{4,9}/[-a-z0-9._;()/+:]{1,150}"
PROJECT = r"[a-zA-Z0-9](?:[a-zA-Z0-9_.-]{0,78}[a-zA-Z0-9])?"


def offline(message):
    return bool(
        message
        and re.search(
            r"不(?:要|用|能|想|必|许)?(?:联网|查|搜)(?!其他)|别查(?!其他)|仅本地|离线|禁止联网",
            message,
        )
    )


def offers(message):
    if not message or offline(message):
        return {}
    chosen = {}
    if link := github_review.offered(message):
        return {"github": link}
    identifiers = re.findall(r"(?<![a-z0-9.])" + DOI, message, re.I)
    if len(identifiers) == 1 and re.search(
        "DOI|题录|核实|核验|Crossref|查文献", message, re.I
    ):
        chosen["crossref"] = identifiers[0].rstrip(".;")
    projects = re.findall(
        r"(?i)(?<![a-z0-9_])PyPI(?:\s*[:：]\s*|\s+)(" + PROJECT + r")(?![a-z0-9_.\-])",
        message,
    )
    if len(projects) == 1:
        chosen["pypi"] = projects[0]
    if re.search(r"官方文档|微软文档|Microsoft Learn|微软学习", message, re.I):
        for name, (pattern, _) in TOPICS.items():
            if re.search(pattern, message, re.I) and (
                name != "csharp_async" or re.search("async|await|异步", message, re.I)
            ):
                chosen["learn"] = name
                break
    chosen.update(remote_lessons.offers(message))
    if re.search(r"(?:仅|只)(?:查|用|从|引用|检索|搜索)|不搜其他", message):
        named = {
            k: v for k, v in chosen.items() if re.search(MENTIONS[k], message, re.I)
        }
        if named:
            return named
    return chosen


def clean(value, limit=200):
    return " ".join(re.sub("<[^>]{0,180}>", " ", str(value or "")).split())[:limit]


def rest(source, key):
    if source == "crossref":
        check(bool(re.fullmatch(DOI, key, re.I)) and ".." not in key, "请核对 DOI")
        url = "https://api.crossref.org/works/" + quote(key, safe="/")
    else:
        check(source == "pypi" and bool(re.fullmatch(PROJECT, key)), "请核对发行名")
        url = f"https://pypi.org/pypi/{key}/json"
    with httpx.stream(
        "GET", url, headers={"User-Agent": UA}, trust_env=False, timeout=8
    ) as response:
        response.raise_for_status()
        body = bytearray()
        for block in response.iter_bytes():
            check(len(body) + len(block) <= 4_000_000, "题录过大")
            body.extend(block)
    data = json.loads(body)
    if source == "crossref":
        info = data["message"]
        check(info["DOI"].casefold() == key.casefold(), "DOI 不匹配")
        year = info.get("published", {}).get("date-parts", [[]])[0]
        journal = (info.get("container-title") or [""])[0]
        return [
            dict(
                title=clean(info["title"][0]),
                url="https://doi.org/" + quote(key, safe="/"),
                summary=clean(
                    f"{journal} · {year[0] if year else '年份待确认'} · DOI {key}。仅核对出版信息，未读取论文正文。",
                    360,
                ),
                kind="metadata_record",
                read_status="metadata_only",
            )
        ]
    info = data["info"]

    def norm(x):
        return re.sub(r"[-_.]+", "-", x.lower())

    check(norm(info["name"]) == norm(key), "发行名不匹配")
    return [
        dict(
            title=clean(info["name"] + " " + info["version"]),
            url=f"https://pypi.org/project/{key}/",
            summary=clean(
                "PyPI 发行信息，Python 要求 "
                + (info.get("requires_python") or "未声明")
                + "。未检查本机环境。"
            ),
            kind="metadata_record",
            read_status="metadata_only",
        )
    ]


def learn_rows(data):
    result = []
    seen = set()
    for r in data["results"][:10]:
        url = r.get("contentUrl", "")
        parsed = urlsplit(url)
        if (
            parsed.scheme != "https"
            or parsed.netloc != "learn.microsoft.com"
            or len(url) > 1000
            or parsed.path in seen
            or not r.get("title")
        ):
            continue
        seen.add(parsed.path)
        row = dict(url=url, title=clean(r["title"]), summary=clean(r.get("content"), 460))
        if row["summary"]:
            row.update(kind="document_excerpt", read_status="excerpt_only")
        result.append(row)
        if len(result) == 3:
            break
    return result


async def microsoft(topic):
    from mcp import ClientSession
    from mcp.client.streamable_http import streamablehttp_client

    def factory(headers=None, timeout=None, auth=None):
        return httpx.AsyncClient(headers=headers, timeout=18, trust_env=False)

    # This server rejects DELETE with 405. Close our HTTP client without requesting
    # remote session deletion for each short-lived documentation query.
    async with streamablehttp_client(
        LEARN, httpx_client_factory=factory, terminate_on_close=False
    ) as (
        read,
        write,
        _,
    ):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            check(
                any(t.name == "microsoft_docs_search" for t in tools.tools),
                "未开放文档搜索",
            )
            response = await session.call_tool(
                "microsoft_docs_search", {"query": TOPICS[topic][1]}
            )
            check(not response.isError and bool(response.content), "未收到文档")
            return learn_rows(json.loads(response.content[0].text))


def lookup(source, key):
    try:
        if source == "github":
            return github_review.lookup(key)
        if source in remote_lessons.SERVICES or (source == "learn" and key in TOPICS):
            # Only valid, preconfigured source/topic pairs enter shared state.
            if source in remote_lessons.SERVICES:
                remote_lessons.parameters(source, key)
            cache_key = (source, key)
            with _lock:
                expires, cached = _docs.get(cache_key, (0, None))
                if expires > monotonic():
                    return deepcopy(cached)
                flight = _inflight.get(cache_key)
                leader = flight is None
                if leader:
                    flight = _Flight()
                    _inflight[cache_key] = flight
            if not leader:
                if not flight.event.wait(_flight_wait_seconds):
                    return []
                return deepcopy(flight.rows or [])

            rows = []
            try:
                call = (
                    microsoft(key)
                    if source == "learn"
                    else remote_lessons.fetch(source, key)
                )
                rows = asyncio.run(
                    asyncio.wait_for(call, timeout=30 if source == "learn" else 18)
                )
                if not isinstance(rows, list):
                    rows = []
            except Exception:
                # Failed and empty requests are shared with current waiters only.
                rows = []
            finally:
                with _lock:
                    flight.rows = deepcopy(rows)
                    if rows:
                        _docs[cache_key] = (monotonic() + 1800, deepcopy(rows))
                    if _inflight.get(cache_key) is flight:
                        del _inflight[cache_key]
                    flight.event.set()
            return deepcopy(rows)
        return rest(source, key)
    except Exception:
        # Network, malformed metadata and unavailable optional SDK are recoverable.
        return []
