#!/usr/bin/env python3
"""Validate the structure of the public-resource candidate list.

This script does not make network requests. It checks metadata and reports
qualified video counts only when a manually recorded, content-level basis and
a concrete segment are present. It never treats HTTP status as verification.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit


DATA_PATH = Path(__file__).with_name("resources.json")
ALLOWED_TYPES = {"webpage", "pdf", "video"}
ALLOWED_LANGUAGES = {"zh-Hans", "zh-Hant"}
CONTENT_BASES = {"watched", "chapter_list_checked", "transcript_checked"}
BLOCKED_HOSTS = {"google.com", "www.google.com", "bing.com", "www.bing.com", "baidu.com", "www.baidu.com"}
TIME_RE = re.compile(r"^(?:(\d{1,2}):)?([0-5]?\d):([0-5]\d)$")


def parse_timecode(value: str) -> int | None:
    match = TIME_RE.fullmatch(value)
    if not match:
        return None
    hours = int(match.group(1) or 0)
    minutes = int(match.group(2))
    seconds = int(match.group(3))
    return hours * 3600 + minutes * 60 + seconds


def is_qualified_video(row: dict) -> bool:
    if row.get("type") != "video" or row.get("language") not in ALLOWED_LANGUAGES:
        return False
    verification = row.get("verification", {})
    fragment = row.get("recommended_fragment")
    return (
        bool(verification.get("video_content_checked"))
        and verification.get("video_content_basis") in CONTENT_BASES
        and isinstance(fragment, dict)
        and fragment.get("kind") in {"time_range", "chapter"}
    )


def validate(data: dict, strict_targets: bool = False) -> tuple[list[str], list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    notes: list[str] = []
    records = data.get("records")
    scenes = data.get("scenes")
    minimums = data.get("minimums", {})
    if not isinstance(records, list) or not isinstance(scenes, dict):
        return ["root must contain records[] and scenes{}"], [], []

    ids = [row.get("id") for row in records if isinstance(row, dict)]
    if len(ids) != len(records):
        errors.append("every record must be an object")
    if len(ids) != len(set(ids)):
        errors.append("duplicate record IDs")
    by_id = {row.get("id"): row for row in records if isinstance(row, dict)}

    canonical_urls: list[str] = []
    scene_counts: Counter[str] = Counter()
    video_candidates: Counter[str] = Counter()
    qualified_videos: Counter[str] = Counter()
    for index, row in enumerate(records, start=1):
        label = row.get("id") or f"record #{index}"
        required = {
            "id", "scene", "slot", "title", "creator", "url", "type", "language",
            "knowledge_point", "exercise_example", "recommended_fragment", "segment_reason",
            "self_test", "checked_date", "access", "verification", "alternative_ids",
        }
        missing = sorted(required - row.keys())
        if missing:
            errors.append(f"{label}: missing fields {', '.join(missing)}")
            continue
        if row["scene"] not in scenes:
            errors.append(f"{label}: unknown scene {row['scene']!r}")
        else:
            scene_counts[row["scene"]] += 1
        if row["type"] not in ALLOWED_TYPES:
            errors.append(f"{label}: unsupported type {row['type']!r}")
        if row["language"] not in ALLOWED_LANGUAGES:
            errors.append(f"{label}: language must be an explicit Chinese language tag")
        if not all(isinstance(row[field], str) and row[field].strip() for field in (
            "title", "creator", "knowledge_point", "exercise_example"
        )):
            errors.append(f"{label}: title/creator/knowledge_point/exercise_example cannot be empty")

        url = row.get("url", "")
        parsed = urlsplit(url)
        if parsed.scheme != "https" or not parsed.netloc:
            errors.append(f"{label}: URL must be a direct HTTPS detail URL")
        elif parsed.hostname and parsed.hostname.lower() in BLOCKED_HOSTS:
            errors.append(f"{label}: search-result URL is not a source detail page")
        else:
            canonical_urls.append(f"{parsed.scheme}://{parsed.netloc}{parsed.path}?{parsed.query}".rstrip("?"))

        try:
            date.fromisoformat(row.get("checked_date", ""))
        except (TypeError, ValueError):
            errors.append(f"{label}: checked_date must be YYYY-MM-DD")
        if not isinstance(row.get("self_test"), dict) or not all(
            isinstance(row["self_test"].get(field), str) and row["self_test"][field].strip()
            for field in ("question", "criterion")
        ):
            errors.append(f"{label}: self_test needs question and criterion")
        elif re.fullmatch(r"\d{4}-\d{2}-\d{2}", row["self_test"]["criterion"].strip()):
            errors.append(f"{label}: a publication date is not a grading criterion")

        fragment = row.get("recommended_fragment")
        if row["type"] == "video":
            video_candidates[row["scene"]] += 1
            try:
                published = date.fromisoformat(row["verification"]["published"])
                if published > date.fromisoformat(row["checked_date"]):
                    errors.append(f"{label}: video publication is later than the check")
            except (KeyError, TypeError, ValueError):
                errors.append(f"{label}: expected the verified publication date")
            if fragment is None:
                if not isinstance(row.get("segment_reason"), str) or not row["segment_reason"].strip():
                    errors.append(f"{label}: a blank video fragment needs a reason")
            elif not isinstance(fragment, dict):
                errors.append(f"{label}: video fragment must be an object or null")
            elif fragment.get("kind") == "time_range":
                start = parse_timecode(str(fragment.get("start", "")))
                end = parse_timecode(str(fragment.get("end", "")))
                if start is None or end is None or end <= start:
                    errors.append(f"{label}: invalid time range; use MM:SS or HH:MM:SS with end > start")
            elif fragment.get("kind") == "chapter":
                if not isinstance(fragment.get("location"), str) or not fragment["location"].strip():
                    errors.append(f"{label}: chapter fragment needs an exact chapter label")
            else:
                errors.append(f"{label}: video fragment kind must be time_range or chapter")
            if is_qualified_video(row):
                qualified_videos[row["scene"]] += 1
        elif not isinstance(fragment, dict) or fragment.get("kind") not in {"page", "section"} or not fragment.get("location"):
            errors.append(f"{label}: webpage/PDF needs a concrete section or page reference")

        if not isinstance(row.get("segment_reason"), (str, type(None))):
            errors.append(f"{label}: segment_reason must be text or null")
        alternatives = row.get("alternative_ids")
        if not isinstance(alternatives, list) or not alternatives:
            errors.append(f"{label}: needs at least one concrete alternative ID")
        else:
            for alt_id in alternatives:
                target = by_id.get(alt_id)
                if not target:
                    errors.append(f"{label}: alternative {alt_id!r} is not a listed record")
                elif alt_id == row["id"] or target.get("scene") != row["scene"]:
                    errors.append(f"{label}: alternative must be a different item in the same scene")

    if len(canonical_urls) != len(set(canonical_urls)):
        errors.append("duplicate source URLs after removing fragments")

    per_scene = int(minimums.get("records_per_scene", 6))
    candidate_min = int(minimums.get("chinese_video_candidates_per_scene", 2))
    verified_min = int(minimums.get("verified_chinese_videos_per_scene", 2))
    for scene_id in scenes:
        count = scene_counts[scene_id]
        candidates = video_candidates[scene_id]
        qualified = qualified_videos[scene_id]
        notes.append(f"{scenes[scene_id]}: {count} records, {candidates} Chinese video candidates, {qualified} qualified videos")
        if count != per_scene:
            errors.append(f"{scene_id}: expected exactly {per_scene} records, got {count}")
        if candidates < candidate_min:
            warnings.append(f"{scene_id}: video candidate count {candidates} below {candidate_min}")
        if qualified < verified_min:
            message = f"{scene_id}: qualified Chinese video count {qualified} below required {verified_min}"
            if strict_targets:
                errors.append(message)
            else:
                warnings.append(message)
    return errors, warnings, notes


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DATA_PATH, help="resource JSON path")
    parser.add_argument("--strict-targets", action="store_true", help="fail when verified video minimums are unmet")
    args = parser.parse_args()
    try:
        data = json.loads(args.data.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: cannot read JSON: {exc}", file=sys.stderr)
        return 2
    errors, warnings, notes = validate(data, args.strict_targets)
    for note in notes:
        print(note)
    for warning in warnings:
        print(f"GAP: {warning}")
    for error in errors:
        print(f"ERROR: {error}")
    if errors:
        return 1
    print(f"STRUCTURE OK: {len(data['records'])} records; no network access performed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
