"""Local-only analysis of explicitly supplied practice records, no URL or file resolution."""

import json
import re
from decimal import Decimal
from fractions import Fraction
from xml.etree import ElementTree as ET

from .domain import check


def score_report(text):
    """Read uncompressed partwise MusicXML. Duration only, never return the pitches."""
    check(
        0 < len(text) <= 1_500_000
        and not re.search(r"<!ENTITY|<!DOCTYPE[^>]*\[|\x00", text, re.I),
        "请导出不含实体声明的未压缩 MusicXML",
    )
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        raise ValueError("无法读取 MusicXML") from None
    for element in root.iter():
        element.tag = element.tag.split("}")[-1]
    parts = root.findall("part")
    check(
        root.tag == "score-partwise" and 0 < len(parts) <= 16,
        "请导出分谱格式，最多 16 个声部组",
    )
    issues = []
    reviewed = skipped = 0

    def number(value):
        check(bool(re.fullmatch(r"[1-9]\d{0,6}", value or "")), "时值格式不支持")
        return int(value)

    for part, element in enumerate(parts, 1):
        div = total = None
        for ordinal, bar in enumerate(element.findall("measure"), 1):
            check(reviewed + skipped < 1200, "请截取 1200 小节以内的片段")
            position = extent = Fraction(0)
            eligible = bar.get("implicit") != "yes"
            notes = 0
            for item in bar:
                if item.tag == "attributes":
                    if item.find("divisions") is not None:
                        div = number(item.findtext("divisions"))
                    meter = item.find("time")
                    if meter is not None:
                        total = None
                        if len(meter.findall("beats")) == 1 and re.fullmatch(
                            r"[1-9]\d?", meter.findtext("beats") or ""
                        ):
                            total = Fraction(
                                4 * number(meter.findtext("beats")),
                                number(meter.findtext("beat-type")),
                            )
                        if position or len(item.findall("time")) > 1:
                            eligible = False
                            total = None
                if item.tag not in {"note", "forward", "backup"}:
                    continue
                if item.find("grace") is not None or item.find("chord") is not None:
                    continue
                if not div or item.findtext("duration") is None:
                    eligible = False
                    continue
                notes += item.tag == "note"
                amount = Fraction(number(item.findtext("duration")), div)
                position += -amount if item.tag == "backup" else amount
                if position < 0:
                    eligible = False
                extent = max(extent, position)
            if not (eligible and notes and total):
                skipped += 1
                continue
            reviewed += 1
            if extent != total:
                issues.append(
                    dict(
                        part=part,
                        bar_index=ordinal,
                        expected=str(total),
                        observed=str(extent),
                    )
                )
    check(reviewed + skipped > 0, "没有小节")
    return dict(
        checked=reviewed,
        skipped=skipped,
        differences=len(issues),
        examples=issues[:8],
        note="单位为四分音符。序号从一开始。只看各声部组小节最大时间位置，无法验证每个声部、音高和演奏。弱起或不完整小节可有意缩短。",
    )


def label_report(text):
    check(0 < len(text) <= 120000, "标记文件过长")
    times = []
    for line in text.splitlines():
        if not line.strip():
            continue
        fields = line.split("\t")
        check(
            2 <= len(fields) <= 3
            and all(re.fullmatch(r"\d{1,6}(?:\.\d{1,9})?", v) for v in fields[:2]),
            "请使用 Audacity 秒单位的点标签",
        )
        start, end = map(Decimal, fields[:2])
        check(
            start == end and (not times or start > times[-1]),
            "需要严格递增的点标签，不能包含区间",
        )
        times.append(start)
    check(3 <= len(times) <= 2000, "请截取 3 到 2000 个点标签")
    gaps = [(b - a) * 1000 for a, b in zip(times, times[1:])]
    longest = max(gaps)
    shortest = min(gaps)
    return dict(
        points=len(times),
        shortest_ms=str(shortest),
        longest_ms=str(longest),
        longest_after=[i for i, v in enumerate(gaps, 1) if v == longest][:8],
        note="按先后顺序从一编号。只统计标记间隔。先确认是否逐拍标记，不推断实际演奏好坏。",
    )


def bibliography(text):
    check(0 < len(text) <= 1_500_000, "请截取较小的题录文件")
    entries = json.loads(text)
    check(
        isinstance(entries, list) and 0 < len(entries) <= 500,
        "仅支持 Zotero 导出的 CSL JSON 列表，最多 500 项",
    )
    seen = set()
    repeats = missing = 0
    examples = []
    for item in entries:
        check(
            isinstance(item, dict)
            and isinstance(item.get("title"), str)
            and item.get("type"),
            "缺少 CSL 题名或类型",
        )
        doi = re.sub(
            r"^(https?://(dx\.)?doi\.org/|doi:\s*)",
            "",
            str(item.get("DOI") or "").strip().lower(),
        )
        if not re.fullmatch(r"10\.\d{4,9}/[-a-z0-9._;()/+:]{1,150}", doi):
            doi = ""
            missing += 1
        elif doi in seen:
            repeats += 1
        else:
            seen.add(doi)
        if len(examples) < 10:
            examples.append(dict(title=item["title"][:160], doi=doi))
    return dict(
        count=len(entries),
        unresolved=missing,
        duplicate_occurrences=repeats,
        examples=examples,
        note="仅核对导出题录，缺 DOI 不代表文献无效。示例最多十项，不含私人笔记、作者、附件或全文。",
    )
