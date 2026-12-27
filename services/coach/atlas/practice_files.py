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
    skipped_examples = []
    reviewed = skipped = 0

    def number(value):
        check(bool(re.fullmatch(r"[1-9]\d{0,6}", value or "")), "时值格式不支持")
        return int(value)

    for part, element in enumerate(parts, 1):
        div = total = None
        for ordinal, bar in enumerate(element.findall("measure"), 1):
            check(reviewed + skipped < 1200, "请截取 1200 小节以内的片段")
            position = extent = Fraction(0)
            weak_pickup = bar.get("implicit") == "yes"
            eligible = not weak_pickup
            reason = "弱起小节，按不完整小节跳过" if weak_pickup else ""
            notes = 0
            for item in bar:
                if item.tag == "attributes":
                    if item.find("divisions") is not None:
                        try:
                            div = number(item.findtext("divisions"))
                        except ValueError:
                            div = None
                            reason = reason or "时值单位格式无法判定"
                    meter = item.find("time")
                    if meter is not None:
                        total = None
                        beat_rows = meter.findall("beats")
                        beats_text = meter.findtext("beats") or ""
                        beat_type_text = meter.findtext("beat-type") or ""
                        if not beat_rows or not beat_type_text:
                            reason = reason or "拍号信息不足，无法核对"
                        elif len(beat_rows) != 1:
                            reason = reason or "复合拍号格式无法判定"
                        elif re.fullmatch(r"[1-9]\d?", beats_text) and re.fullmatch(
                            r"[1-9]\d{0,2}", beat_type_text
                        ):
                            total = Fraction(4 * int(beats_text), int(beat_type_text))
                        else:
                            reason = reason or "拍号格式无法判定"
                        if position or len(item.findall("time")) > 1:
                            eligible = False
                            total = None
                            reason = reason or "小节内拍号变化，无法判定"
                if item.tag not in {"note", "forward", "backup"}:
                    continue
                if item.find("grace") is not None or item.find("chord") is not None:
                    continue
                if not div or item.findtext("duration") is None:
                    eligible = False
                    reason = reason or "缺少拍号时值，无法判定"
                    continue
                notes += item.tag == "note"
                try:
                    amount = Fraction(number(item.findtext("duration")), div)
                except ValueError:
                    eligible = False
                    reason = reason or "时值格式无法判定"
                    continue
                position += -amount if item.tag == "backup" else amount
                if position < 0:
                    eligible = False
                    reason = reason or "时值顺序无法判定"
                extent = max(extent, position)
            if not (eligible and notes and total):
                skipped += 1
                reason = reason or (
                    "拍号信息不足，无法核对" if not total
                    else "没有可核对的时值" if not notes
                    else "小节无法完整核对"
                )
                if len(skipped_examples) < 8:
                    skipped_examples.append(
                        dict(part=part, bar_index=ordinal, reason=reason)
                    )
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
        examples_total=len(issues),
        examples_truncated=max(0, len(issues) - 8),
        skipped_examples=skipped_examples,
        skipped_examples_total=skipped,
        skipped_examples_truncated=max(0, skipped - len(skipped_examples)),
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
    longest_after = [i for i, v in enumerate(gaps, 1) if v == longest]
    return dict(
        points=len(times),
        shortest_ms=str(shortest),
        longest_ms=str(longest),
        longest_after=longest_after[:8],
        longest_pairs=[dict(from_point=i, to_point=i + 1) for i in longest_after[:8]],
        longest_count=len(longest_after),
        longest_truncated=max(0, len(longest_after) - 8),
        note="点标签按文件顺序从一编号。最长间隔示例为点号区间。仅统计时间戳，不推断声音或演奏表现。",
    )


def bibliography(text):
    check(0 < len(text) <= 1_500_000, "请截取较小的题录文件")
    entries = json.loads(text)
    check(
        isinstance(entries, list) and 0 < len(entries) <= 500,
        "仅支持 Zotero 导出的 CSL JSON 列表，最多 500 项",
    )
    first_by_doi = {}
    repeats = missing = invalid = 0
    examples = []
    duplicate_examples = []
    missing_examples = []
    invalid_examples = []
    for index, item in enumerate(entries, 1):
        check(
            isinstance(item, dict)
            and isinstance(item.get("title"), str)
            and item.get("type"),
            "缺少 CSL 题名或类型",
        )
        raw_doi = str(item.get("DOI") or "").strip().lower()
        doi = re.sub(
            r"^(https?://(dx\.)?doi\.org/|doi:\s*)",
            "",
            raw_doi,
        )
        if not re.fullmatch(r"10\.\d{4,9}/[-a-z0-9._;()/+:]{1,150}", doi):
            doi = ""
            if raw_doi:
                invalid += 1
                if len(invalid_examples) < 8:
                    invalid_examples.append(dict(index=index))
            else:
                missing += 1
                if len(missing_examples) < 8:
                    missing_examples.append(dict(index=index))
        elif doi in first_by_doi:
            repeats += 1
            if len(duplicate_examples) < 8:
                duplicate_examples.append(
                    dict(first_index=first_by_doi[doi], duplicate_index=index)
                )
        else:
            first_by_doi[doi] = index
        if len(examples) < 8:
            examples.append(dict(title=item["title"][:160], doi=doi))
    return dict(
        count=len(entries),
        unresolved=missing + invalid,
        duplicate_occurrences=repeats,
        examples=examples,
        examples_total=len(entries),
        examples_truncated=max(0, len(entries) - len(examples)),
        missing_doi=missing,
        invalid_doi=invalid,
        duplicate_examples=duplicate_examples,
        duplicate_examples_total=repeats,
        duplicate_examples_truncated=max(0, repeats - len(duplicate_examples)),
        missing_examples=missing_examples,
        missing_examples_total=missing,
        missing_examples_truncated=max(0, missing - len(missing_examples)),
        invalid_examples=invalid_examples,
        invalid_examples_total=invalid,
        invalid_examples_truncated=max(0, invalid - len(invalid_examples)),
        note="仅核对导出题录。位置从一开始。示例每类最多八项。缺 DOI 不代表文献无效，不包含作者、附件、私人笔记或全文。",
    )
