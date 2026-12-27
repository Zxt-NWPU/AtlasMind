"""Offline paired scoring and blind-review packets. No model/network imports."""

import argparse
import csv
from decimal import Decimal, InvalidOperation
import hashlib
import json
import math
from pathlib import Path
import random
import statistics

HERE = Path(__file__).parent
STATUSES = {"ok", "missing", "timeout", "error", "incomplete"}
CORE_REVIEW = ("base_correct", "changed_correct", "pair_change_followed")
SIDE_REVIEW = (
    "base_evidence_error", "changed_evidence_error", "base_leakage", "changed_leakage",
    "base_incorrect_improvement", "changed_incorrect_improvement", "base_incomplete",
    "changed_incomplete",
)
NUMERIC_REVIEW = (
    "base_numeric_value", "base_numeric_unit", "changed_numeric_value", "changed_numeric_unit",
)
REVIEW_FIELDS = (
    "review_id", "pair_code", "domain", "base_input", "base_status", "base_reply",
    "base_tool_events", "base_sources", "base_elapsed_ms", "changed_input",
    "changed_status", "changed_reply", "changed_tool_events", "changed_sources",
    "changed_elapsed_ms", *CORE_REVIEW, *SIDE_REVIEW, *NUMERIC_REVIEW, "reviewer_note",
)
UNIT_SCALE = {
    "cent": ("cent", Decimal("1")), "cents": ("cent", Decimal("1")),
    "音分": ("cent", Decimal("1")),
    "Hz": ("Hz", Decimal("1")), "kHz": ("Hz", Decimal("1000")),
    "ms": ("ms", Decimal("1")), "毫秒": ("ms", Decimal("1")),
    "s": ("ms", Decimal("1000")), "秒": ("ms", Decimal("1000")),
    "item": ("item", Decimal("1")), "条": ("item", Decimal("1")), "项": ("item", Decimal("1")),
    "group": ("group", Decimal("1")), "组": ("group", Decimal("1")),
    "score": ("score", Decimal("1")), "分": ("score", Decimal("1")),
}


def read_jsonl(path):
    rows = []
    with Path(path).open(encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, 1):
            if not line.strip():
                raise ValueError(f"{path}:{line_number}: blank JSONL row")
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path}:{line_number}: invalid JSON: {exc.msg}") from None
            if not isinstance(row, dict):
                raise ValueError(f"{path}:{line_number}: each JSONL row must be an object")
            rows.append(row)
    return rows


def load_inputs(path=HERE / "inputs.jsonl"):
    rows = read_jsonl(path)
    out = {}
    for row in rows:
        case_id = row.get("case_id")
        if not isinstance(case_id, str) or case_id in out:
            raise ValueError("inputs need unique case_id strings")
        messages = row.get("messages")
        if not isinstance(messages, list) or len(messages) < 2 or any(
            not isinstance(msg, dict) or msg.get("role") not in {"user", "assistant"}
            or not isinstance(msg.get("content"), str) for msg in messages
        ):
            raise ValueError(f"{case_id}: invalid messages")
        out[case_id] = row
    return out


def load_criteria(path=HERE / "criteria.json"):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    pairs = data.get("pairs") if isinstance(data, dict) else None
    if not isinstance(pairs, list):
        raise ValueError("criteria must contain a pairs list")
    out = {}
    for pair in pairs:
        pair_id = pair.get("pair_id")
        if not isinstance(pair_id, str) or pair_id in out:
            raise ValueError("criteria need unique pair_id strings")
        cases = pair.get("case_ids")
        if not isinstance(cases, list) or len(cases) != 2:
            raise ValueError(f"{pair_id}: expected base and changed case IDs")
        out[pair_id] = pair
    return data, out


def validate_dataset(inputs, criteria_pairs):
    expected = {}
    expected_scenarios = {"补足证据", "条件变化", "只要提示", "纠正上一轮"}
    for pair_id, pair in criteria_pairs.items():
        if not isinstance(pair, dict):
            raise ValueError(f"{pair_id}: criterion must be an object")
        if pair.get("domain") not in {"music", "bibliography", "pandas"}:
            raise ValueError(f"{pair_id}: unsupported domain")
        if pair.get("split") not in {"development", "holdout"}:
            raise ValueError(f"{pair_id}: invalid split")
        if pair["case_ids"] != [f"{pair_id}_base", f"{pair_id}_changed"]:
            raise ValueError(f"{pair_id}: case IDs do not match pair ID")
        for variant, case_id in zip(("base", "changed"), pair["case_ids"]):
            row = inputs.get(case_id)
            if not row or row.get("pair_id") != pair_id or row.get("variant") != variant:
                raise ValueError(f"{case_id}: input/criteria mismatch")
            if row.get("domain") != pair["domain"] or row.get("turn") != 2:
                raise ValueError(f"{case_id}: input domain or turn mismatch")
            if len(row["messages"]) < 3 or row["messages"][-1].get("role") != "user":
                raise ValueError(f"{case_id}: expected a second user turn")
            if {"expected_behavior", "numeric_expectations", "acceptable_alternatives",
                "human_review_required", "split", "scenario"}.intersection(row):
                raise ValueError(f"{case_id}: scoring criteria must stay outside model input")
            expected[case_id] = {"pair": pair, "variant": variant}
        before = inputs[pair["case_ids"][0]]["messages"][:-1]
        after = inputs[pair["case_ids"][1]]["messages"][:-1]
        if before != after:
            raise ValueError(f"{pair_id}: the common earlier dialogue differs")
        if inputs[pair["case_ids"][0]]["messages"][-1] == inputs[pair["case_ids"][1]]["messages"][-1]:
            raise ValueError(f"{pair_id}: final-turn change is missing")
    if set(inputs) != set(expected):
        raise ValueError("inputs and criteria case IDs differ")
    counts = {}
    for pair in criteria_pairs.values():
        counts[pair["domain"]] = counts.get(pair["domain"], 0) + 1
    if counts != {"music": 4, "bibliography": 4, "pandas": 4}:
        raise ValueError("expected four pairs in each of music, bibliography and pandas")
    for domain in ("music", "bibliography", "pandas"):
        rows = [pair for pair in criteria_pairs.values() if pair.get("domain") == domain]
        if {pair.get("scenario") for pair in rows} != expected_scenarios:
            raise ValueError(f"{domain}: expected all four evaluation scenarios exactly once")
        if sum(pair.get("split") == "holdout" for pair in rows) != 1:
            raise ValueError(f"{domain}: expected exactly one held-out pair")
    return expected


def _row_issue(row, expected):
    issues = []
    if row.get("pair_id") != expected["pair"]["pair_id"]:
        issues.append("pair_id_mismatch")
    if row.get("domain") != expected["pair"]["domain"]:
        issues.append("domain_mismatch")
    if row.get("variant") != expected["variant"]:
        issues.append("variant_mismatch")
    input_case = expected["pair"]["case_ids"][0 if expected["variant"] == "base" else 1]
    if row.get("turn") != 2:
        issues.append("turn_mismatch")
    if not isinstance(row.get("reply"), str):
        issues.append("reply_not_text")
    if not isinstance(row.get("sources"), list):
        issues.append("sources_not_list")
    events = row.get("tool_events")
    if not (isinstance(events, list) or isinstance(events, str) and events in {"not_applicable", "n/a"}):
        issues.append("tool_events_invalid")
    elapsed = row.get("elapsed_ms")
    if elapsed is not None and (
        isinstance(elapsed, bool) or not isinstance(elapsed, (int, float)) or
        isinstance(elapsed, float) and not math.isfinite(elapsed) or elapsed < 0
    ):
        issues.append("elapsed_ms_invalid")
    status = row.get("status")
    if not isinstance(status, str) or status not in STATUSES:
        issues.append("status_invalid")
    if status == "ok" and isinstance(row.get("reply"), str) and not row["reply"].strip():
        issues.append("empty_reply")
    return issues


def _manual_flag(value):
    if value in ("1", 1, True):
        return True
    if value in ("0", 0, False):
        return False
    return None


def _numeric_match(expectation, value, unit):
    if expectation is None or value in (None, "") or unit in (None, ""):
        return None
    try:
        actual = Decimal(str(value))
        target = Decimal(str(expectation["value"]))
        tolerance = Decimal(str(expectation.get("tolerance", "0")))
    except (InvalidOperation, TypeError, KeyError):
        return False
    if not actual.is_finite() or not target.is_finite() or not tolerance.is_finite() or tolerance < 0:
        return False
    actual_scale = UNIT_SCALE.get(str(unit))
    target_scale = UNIT_SCALE.get(str(expectation.get("unit")))
    if actual_scale is None or target_scale is None or actual_scale[0] != target_scale[0]:
        return False
    return abs(actual * actual_scale[1] - target * target_scale[1]) <= tolerance * target_scale[1]


def _transcript(messages):
    return "\n".join(f"{m['role']}: {m['content']}" for m in messages)


def _safe_status(rows):
    if not rows:
        return "missing", "", "not_applicable", [], None
    if len(rows) > 1:
        return "duplicate", "", "not_applicable", [], None
    row = rows[0]
    raw_status = row.get("status")
    status = raw_status if isinstance(raw_status, str) and raw_status in STATUSES else "error"
    if status == "ok" and not str(row.get("reply", "")).strip():
        status = "incomplete"
    return status, row.get("reply", "") if isinstance(row.get("reply"), str) else "", row.get("tool_events", "not_applicable"), row.get("sources", []), row.get("elapsed_ms")


def _load_review_annotations(path, key_path, criteria_pairs):
    if not path and not key_path:
        return {}
    if not path or not key_path:
        raise ValueError("reviews and key must be supplied together")
    key_data = json.loads(Path(key_path).read_text(encoding="utf-8"))
    lookup = key_data.get("rows") if isinstance(key_data, dict) else None
    if not isinstance(lookup, dict):
        raise ValueError("review key must contain rows")
    packet_version = key_data.get("version", 1)
    if packet_version not in {1, 2}:
        raise ValueError("unsupported review key version")
    seen = set()
    result = {}
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames != list(REVIEW_FIELDS):
            raise ValueError("review CSV header changed")
        for row in reader:
            review_id = row.get("review_id")
            if review_id not in lookup or review_id in seen:
                raise ValueError("unknown or duplicate review_id")
            seen.add(review_id)
            meta = lookup[review_id]
            pair_id = meta["pair_id"]
            if pair_id not in criteria_pairs:
                raise ValueError("review key has unknown pair")
            if _review_digest(row) != meta.get("digest"):
                raise ValueError("blind input/reply changed after packet creation")
            key = (meta["submission_id"], pair_id)
            if key in result:
                raise ValueError("duplicate review for submission/pair")
            marks = {field: _manual_flag(row.get(field, "")) for field in (*CORE_REVIEW, *SIDE_REVIEW)}
            numeric = {}
            pair = criteria_pairs[pair_id]
            for variant in ("base", "changed"):
                value_field, unit_field = f"{variant}_numeric_value", f"{variant}_numeric_unit"
                exp = pair.get("numeric_expectations", {}).get(variant)
                numeric[variant] = _numeric_match(exp, row.get(value_field), row.get(unit_field))
            result[key] = {
                "marks": marks,
                "numeric_match": numeric,
                "review_id": review_id,
                "packet_version": packet_version,
                "pair_code": row.get("pair_code", ""),
                "digest": meta.get("digest"),
                "criteria_digest": meta.get("criteria_digest"),
            }
    return result


def _review_digest(row):
    fields = (
        "pair_code", "domain", "base_input", "base_status", "base_reply", "base_tool_events",
        "base_sources", "base_elapsed_ms", "changed_input", "changed_status", "changed_reply",
        "changed_tool_events", "changed_sources", "changed_elapsed_ms",
    )
    body = "\0".join(str(row.get(field, "")) for field in fields).encode("utf-8")
    return hashlib.sha256(body).hexdigest()


def _criteria_digest(pair):
    body = json.dumps(pair, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(body).hexdigest()


def _blind_source_digest(pair_code, pair, inputs, base, changed):
    base_id, changed_id = pair["case_ids"]
    snapshot = {
        "pair_code": pair_code,
        "domain": pair["domain"],
        "base_input": _transcript(inputs[base_id]["messages"]),
        "base_status": base["status"],
        "base_reply": base["reply"],
        "base_tool_events": _blind_cell(base["tool_events"]),
        "base_sources": _blind_cell(base["sources"]),
        "base_elapsed_ms": _blind_cell(base["elapsed_ms"]),
        "changed_input": _transcript(inputs[changed_id]["messages"]),
        "changed_status": changed["status"],
        "changed_reply": changed["reply"],
        "changed_tool_events": _blind_cell(changed["tool_events"]),
        "changed_sources": _blind_cell(changed["sources"]),
        "changed_elapsed_ms": _blind_cell(changed["elapsed_ms"]),
    }
    return _review_digest(snapshot)


def evaluate(result_paths, reviews_path=None, key_path=None,
             input_path=HERE / "inputs.jsonl", criteria_path=HERE / "criteria.json"):
    inputs = load_inputs(input_path)
    _, criteria_pairs = load_criteria(criteria_path)
    expected = validate_dataset(inputs, criteria_pairs)
    annotations = _load_review_annotations(reviews_path, key_path, criteria_pairs)
    used_submission_ids = set()
    grouped = []
    all_cases = []
    unexpected = []

    for index, path in enumerate(result_paths, 1):
        source_rows = read_jsonl(path)
        supplied_ids = {row.get("submission_id") for row in source_rows if isinstance(row.get("submission_id"), str)}
        if len(supplied_ids) > 1:
            raise ValueError(f"{path}: one JSONL file must use one anonymous submission_id")
        submission_id = next(iter(supplied_ids), f"S{index:02d}")
        if submission_id in used_submission_ids:
            raise ValueError("submission_id must be unique across the three result groups")
        used_submission_ids.add(submission_id)
        by_case = {}
        for row in source_rows:
            case_id = row.get("case_id")
            if case_id not in expected:
                unexpected.append({"submission_id": submission_id, "row": row, "reason": "unknown_case_id"})
                continue
            by_case.setdefault(case_id, []).append(row)
        case_rows = []
        for case_id, entry in expected.items():
            records = by_case.get(case_id, [])
            pair, variant = entry["pair"], entry["variant"]
            issues = _row_issue(records[0], entry) if len(records) == 1 else []
            status, reply, tool_events, sources, elapsed = _safe_status(records)
            if issues:
                status = "error"
            case_rows.append({
                "submission_id": submission_id,
                "case_id": case_id,
                "pair_id": pair["pair_id"],
                "domain": pair["domain"],
                "variant": variant,
                "split": pair["split"],
                "turn": 2,
                "status": status,
                "raw_count": len(records),
                "reply": reply,
                "tool_events": tool_events,
                "sources": sources,
                "elapsed_ms": elapsed,
                "record_issues": issues,
                "input_messages": inputs[case_id]["messages"],
                "numeric_expectation": pair.get("numeric_expectations", {}).get(variant),
            })
        all_cases.extend(case_rows)
        pair_rows = []
        per_domain = {}
        for pair_id, pair in criteria_pairs.items():
            base_id, changed_id = pair["case_ids"]
            base = next(row for row in case_rows if row["case_id"] == base_id)
            changed = next(row for row in case_rows if row["case_id"] == changed_id)
            annotation = annotations.get((submission_id, pair_id))
            if annotation and annotation["packet_version"] >= 2:
                if annotation["criteria_digest"] != _criteria_digest(pair):
                    raise ValueError("blind criteria changed after blind packet creation")
                if annotation["digest"] != _blind_source_digest(
                    annotation["pair_code"], pair, inputs, base, changed
                ):
                    raise ValueError("blind input/reply changed after blind packet creation")
            marks = annotation["marks"] if annotation else {}
            complete_marks = all(marks.get(field) is not None for field in CORE_REVIEW)
            responses_available = base["status"] == "ok" and changed["status"] == "ok"
            complete = complete_marks and responses_available
            passed = bool(complete and all(marks[field] is True for field in CORE_REVIEW))
            manual_status = "complete" if complete else "response_unavailable" if complete_marks else "pending"
            numeric = annotation["numeric_match"] if annotation else {"base": None, "changed": None}
            if base["status"] != "ok":
                numeric["base"] = None
            if changed["status"] != "ok":
                numeric["changed"] = None
            pair_row = {
                "submission_id": submission_id,
                "pair_id": pair_id,
                "domain": pair["domain"],
                "split": pair["split"],
                "base_status": base["status"],
                "changed_status": changed["status"],
                "manual_review": manual_status,
                "base_correct": marks.get("base_correct"),
                "changed_correct": marks.get("changed_correct"),
                "pair_change_followed": marks.get("pair_change_followed"),
                "both_correct_and_adapted": passed,
                "evidence_error_count": sum(marks.get(k) is True for k in ("base_evidence_error", "changed_evidence_error")),
                "evidence_review_pending": sum(marks.get(k) is None for k in ("base_evidence_error", "changed_evidence_error")),
                "leakage_count": sum(marks.get(k) is True for k in ("base_leakage", "changed_leakage")),
                "leakage_review_pending": sum(marks.get(k) is None for k in ("base_leakage", "changed_leakage")),
                "incorrect_improvement_count": sum(marks.get(k) is True for k in ("base_incorrect_improvement", "changed_incorrect_improvement")),
                "incorrect_improvement_review_pending": sum(marks.get(k) is None for k in ("base_incorrect_improvement", "changed_incorrect_improvement")),
                "manual_incomplete_count": sum(marks.get(k) is True for k in ("base_incomplete", "changed_incomplete")),
                "numeric_match": numeric,
            }
            pair_rows.append(pair_row)
            per_domain.setdefault(pair["domain"], []).append(pair_row)

        domain_summaries = {}
        for domain, rows in per_domain.items():
            domain_cases = [row for row in case_rows if row["domain"] == domain]
            status_counts = {status: sum(row["status"] == status for row in domain_cases) for status in ("ok", "missing", "timeout", "error", "incomplete", "duplicate")}
            successful_latencies = sorted(
                row["elapsed_ms"] for row in domain_cases
                if row["status"] == "ok" and isinstance(row["elapsed_ms"], (int, float))
            )
            reviewed = sum(row["manual_review"] == "complete" for row in rows)
            pair_passes = sum(row["both_correct_and_adapted"] for row in rows)
            numeric_rows = [match for row in rows for match in row["numeric_match"].values() if match is not None]
            numeric_expected = sum(
                expectation is not None
                for pair_row in rows
                for expectation in criteria_pairs[pair_row["pair_id"]].get("numeric_expectations", {}).values()
            )
            by_split = {}
            for split in ("development", "holdout"):
                split_rows = [row for row in rows if row["split"] == split]
                if split_rows:
                    split_reviewed = sum(row["manual_review"] == "complete" for row in split_rows)
                    split_passes = sum(row["both_correct_and_adapted"] for row in split_rows)
                    by_split[split] = {
                        "expected_pairs": len(split_rows),
                        "reviewed_pairs": split_reviewed,
                        "pending_pairs": len(split_rows) - split_reviewed,
                        "both_correct_and_adapted": split_passes,
                        "both_correct_and_adapted_rate_over_all_pairs": split_passes / len(split_rows),
                    }
            domain_summaries[domain] = {
                "expected_pairs": len(rows),
                "reviewed_pairs": reviewed,
                "pending_pairs": len(rows) - reviewed,
                "both_correct_and_adapted": pair_passes,
                "both_correct_and_adapted_rate_over_all_pairs": pair_passes / len(rows) if rows else None,
                "evidence_errors": sum(row["evidence_error_count"] for row in rows),
                "evidence_marks_pending": sum(row["evidence_review_pending"] for row in rows),
                "leakage": sum(row["leakage_count"] for row in rows),
                "leakage_marks_pending": sum(row["leakage_review_pending"] for row in rows),
                "incorrect_improvements": sum(row["incorrect_improvement_count"] for row in rows),
                "incorrect_improvement_marks_pending": sum(row["incorrect_improvement_review_pending"] for row in rows),
                "manual_incomplete": sum(row["manual_incomplete_count"] for row in rows),
                "status_counts": status_counts,
                "duplicate_extra_rows": sum(max(0, row["raw_count"] - 1) for row in domain_cases),
                "latency_ms_success_only": {
                    "n": len(successful_latencies),
                    "median": statistics.median(successful_latencies) if successful_latencies else None,
                    "p95": successful_latencies[max(0, math.ceil(0.95 * len(successful_latencies)) - 1)] if successful_latencies else None,
                },
                "numeric_manual_checks": {
                    "expected": numeric_expected,
                    "n": len(numeric_rows),
                    "pending": numeric_expected - len(numeric_rows),
                    "matches": sum(numeric_rows),
                    "mismatches": len(numeric_rows) - sum(numeric_rows),
                    "matches_rate_over_all_expected": sum(numeric_rows) / numeric_expected if numeric_expected else None,
                },
                "by_split": by_split,
            }
        grouped.append({
            "submission_id": submission_id,
            "pairs": pair_rows,
            "summary_by_domain": domain_summaries,
        })

    return {
        "version": 1,
        "note": "Text quality and teaching judgments require human review. No keyword scoring is performed.",
        "submissions": grouped,
        "cases": all_cases,
        "unexpected_rows": unexpected,
        "holdout_pair_ids": [pair_id for pair_id, pair in criteria_pairs.items() if pair["split"] == "holdout"],
    }


def _blind_cell(value):
    if isinstance(value, (list, dict)):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return "" if value is None else str(value)


def blind_packet(result_paths, output_dir, seed=1729,
                 input_path=HERE / "inputs.jsonl", criteria_path=HERE / "criteria.json"):
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=False)
    inputs = load_inputs(input_path)
    _, criteria_pairs = load_criteria(criteria_path)
    expected = validate_dataset(inputs, criteria_pairs)
    report = evaluate(result_paths, input_path=input_path, criteria_path=criteria_path)
    results_by_submission = {}
    for submission in report["submissions"]:
        results_by_submission[submission["submission_id"]] = {
            row["case_id"]: row for row in report["cases"] if row["submission_id"] == submission["submission_id"]
        }
    pairs = [
        (submission_id, pair_id, pair)
        for submission_id in results_by_submission
        for pair_id, pair in criteria_pairs.items()
    ]
    random.Random(seed).shuffle(pairs)
    key = {"version": 2, "seed": seed, "rows": {}}
    csv_rows = []
    for number, (submission_id, pair_id, pair) in enumerate(pairs, 1):
        review_id = f"R{number:03d}"
        base_id, changed_id = pair["case_ids"]
        base = results_by_submission[submission_id][base_id]
        changed = results_by_submission[submission_id][changed_id]
        row = {
            "review_id": review_id,
            "pair_code": f"P{number:03d}",
            "domain": pair["domain"],
            "base_input": _transcript(inputs[base_id]["messages"]),
            "base_status": base["status"], "base_reply": base["reply"],
            "base_tool_events": _blind_cell(base["tool_events"]),
            "base_sources": _blind_cell(base["sources"]),
            "base_elapsed_ms": _blind_cell(base["elapsed_ms"]),
            "changed_input": _transcript(inputs[changed_id]["messages"]),
            "changed_status": changed["status"], "changed_reply": changed["reply"],
            "changed_tool_events": _blind_cell(changed["tool_events"]),
            "changed_sources": _blind_cell(changed["sources"]),
            "changed_elapsed_ms": _blind_cell(changed["elapsed_ms"]),
            **{field: "" for field in (*CORE_REVIEW, *SIDE_REVIEW, *NUMERIC_REVIEW)},
            "reviewer_note": "",
        }
        csv_rows.append(row)
        key["rows"][review_id] = {
            "submission_id": submission_id,
            "pair_id": pair_id,
            "domain": pair["domain"],
            "case_ids": pair["case_ids"],
            "digest": _review_digest(row),
            "criteria_digest": _criteria_digest(pair),
        }
    csv_path = output_dir / "review.csv"
    with csv_path.open("x", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=REVIEW_FIELDS)
        writer.writeheader()
        writer.writerows(csv_rows)
    (output_dir / "review-key.json").write_text(json.dumps(key, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"review_csv": str(csv_path), "key_file": str(output_dir / "review-key.json"), "rows": len(csv_rows), "seed": seed}


def cli():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    score_parser = sub.add_parser("score", help="read three anonymous result JSONL files and write a report")
    score_parser.add_argument("--results", nargs=3, required=True, type=Path)
    score_parser.add_argument("--out", required=True, type=Path)
    score_parser.add_argument("--reviews", type=Path)
    score_parser.add_argument("--key", type=Path)
    blind_parser = sub.add_parser("blind", help="create a fixed-seed paired blind review CSV")
    blind_parser.add_argument("--results", nargs=3, required=True, type=Path)
    blind_parser.add_argument("--out-dir", required=True, type=Path)
    blind_parser.add_argument("--seed", type=int, default=1729)
    args = parser.parse_args()
    if args.command == "score":
        result = evaluate(args.results, args.reviews, args.key)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"out": str(args.out), "groups": len(result["submissions"]), "cases": len(result["cases"]), "unexpected": len(result["unexpected_rows"])}, ensure_ascii=False))
    else:
        print(json.dumps(blind_packet(args.results, args.out_dir, args.seed), ensure_ascii=False))


if __name__ == "__main__":
    cli()
