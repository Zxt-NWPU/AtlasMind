"""Frozen, offline blind packet and manual scoring CLI. Never calls a model."""

from __future__ import annotations

import argparse
import csv
import difflib
import hashlib
import json
import math
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCENES = ("答辩", "论文读图", "节拍")
CORE_SCENARIOS = ("补足证据", "纠正旧说法", "只要提示", "换条件")
RESULT_FIELDS = {"case_id", "status", "reply", "elapsed_ms", "sources", "tool_events"}
PACKET_FIELDS = (
    "blind_pair", "prompt_a", "status_a", "reply_a", "sources_a", "tools_a",
    "prompt_b", "status_b", "reply_b", "sources_b", "tools_b",
    "a_meets", "a_no_leakage", "a_grounded", "b_meets", "b_no_leakage", "b_grounded",
    "change_followed", "review_complete", "reviewer_note",
)
ANNOTATION_FIELDS = set(PACKET_FIELDS[-9:])
VALID_RESULT_STATUSES = {"ok", "missing", "timeout", "error", "incomplete"}


def _json_bytes(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")


def _sha_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _sha_file(path: Path) -> str:
    return _sha_bytes(path.read_bytes())


def _read_json(path: Path) -> dict:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{path.name}: expected JSON object")
    return value


def _read_jsonl(path: Path) -> list[dict]:
    rows = []
    for number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not raw.strip():
            raise ValueError(f"{path.name}:{number}: blank JSONL row")
        try:
            row = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ValueError(f"{path.name}:{number}: invalid JSON: {exc.msg}") from None
        if not isinstance(row, dict):
            raise ValueError(f"{path.name}:{number}: expected object")
        rows.append(row)
    return rows


def _transcript(messages: list[dict]) -> str:
    return "\n".join(f"{item['role']}: {item['content']}" for item in messages)


def load_frozen(data_dir: Path = HERE) -> tuple[dict[str, dict], dict[str, dict], dict]:
    cases_path = data_dir / "cases.jsonl"
    rubric_path = data_dir / "rubric.json"
    freeze_path = data_dir / "freeze.json"
    freeze = _read_json(freeze_path)
    hashes = freeze.get("sha256")
    if not isinstance(hashes, dict) or hashes.get("cases.jsonl") != _sha_file(cases_path) or hashes.get("rubric.json") != _sha_file(rubric_path):
        raise ValueError("freeze digest mismatch; frozen inputs or rubric changed")

    case_rows = _read_jsonl(cases_path)
    rubric_doc = _read_json(rubric_path)
    rubric_rows = rubric_doc.get("pairs")
    if not isinstance(rubric_rows, list):
        raise ValueError("rubric needs a pairs list")
    cases = {}
    for case in case_rows:
        case_id = case.get("case_id")
        if not isinstance(case_id, str) or case_id in cases:
            raise ValueError("case ids must be unique strings")
        messages = case.get("messages")
        if not isinstance(messages, list) or len(messages) != 3:
            raise ValueError(f"{case_id}: exactly three messages are required")
        if [(m.get("role"), isinstance(m.get("content"), str)) for m in messages] != [("user", True), ("assistant", True), ("user", True)]:
            raise ValueError(f"{case_id}: expected user/assistant/user text messages")
        if set(case) != {"case_id", "pair_id", "variant", "messages"}:
            raise ValueError(f"{case_id}: model input row has non-input fields")
        cases[case_id] = case

    pairs = {}
    for pair in rubric_rows:
        pair_id = pair.get("pair_id") if isinstance(pair, dict) else None
        if not isinstance(pair_id, str) or pair_id in pairs:
            raise ValueError("rubric pair ids must be unique strings")
        pairs[pair_id] = pair
        for side in ("base", "changed"):
            rules = pair.get(side)
            if not isinstance(rules, dict) or not all(isinstance(rules.get(k), list) and rules[k] for k in ("must_do", "must_not", "acceptable_alternatives")) or not isinstance(rules.get("judgment_basis"), str) or not rules["judgment_basis"].strip():
                raise ValueError(f"{pair_id}.{side}: incomplete independent rubric")
    if len(cases) != 36 or len(pairs) != 18 or freeze.get("case_count") != 36 or freeze.get("pair_count") != 18:
        raise ValueError("frozen dataset must contain 36 cases and 18 pairs")
    if set(pair.get("pair_id") for pair in pairs.values()) != set(c.get("pair_id") for c in cases.values()):
        raise ValueError("case and rubric pair ids differ")

    by_scene = Counter()
    for pair_id, pair in pairs.items():
        if pair.get("scene") not in SCENES or pair.get("split") not in {"development", "holdout"}:
            raise ValueError(f"{pair_id}: invalid scene or split")
        by_scene[pair["scene"]] += 1
        matched = [case for case in cases.values() if case.get("pair_id") == pair_id]
        if len(matched) != 2 or {case.get("variant") for case in matched} != {"base", "changed"}:
            raise ValueError(f"{pair_id}: expected exactly base and changed cases")
        left = next(case for case in matched if case["variant"] == "base")
        right = next(case for case in matched if case["variant"] == "changed")
        if left["messages"][:-1] != right["messages"][:-1] or left["messages"][-1] == right["messages"][-1]:
            raise ValueError(f"{pair_id}: common dialogue must match and final request must differ")
        if not all(isinstance(pair.get(field), str) and pair[field] for field in ("change_axis", "base_value", "changed_value", "changed_fact", "pair_requirement")) or pair["base_value"] == pair["changed_value"]:
            raise ValueError(f"{pair_id}: missing explicit one-variable pair manifest")
        base_text = left["messages"][-1]["content"]
        changed_text = right["messages"][-1]["content"]
        edits = [(i1, i2, j1, j2) for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, base_text, changed_text, autojunk=False).get_opcodes() if tag != "equal"]
        if len(edits) != 1:
            raise ValueError(f"{pair_id}: paired final messages must have exactly one changed text span")
        i1, i2, j1, j2 = edits[0]
        if base_text[i1:i2] != pair["base_value"] or changed_text[j1:j2] != pair["changed_value"]:
            raise ValueError(f"{pair_id}: changed span does not match the declared single variable")
        if left.get("case_id") == right.get("case_id"):
            raise ValueError(f"{pair_id}: duplicate case id")
    if by_scene != Counter({"答辩": 6, "论文读图": 6, "节拍": 6}):
        raise ValueError("expected six pairs in each scene")
    for scene in SCENES:
        scene_pairs = [p for p in pairs.values() if p["scene"] == scene]
        if {p["scenario"] for p in scene_pairs if p["split"] == "development"} != set(CORE_SCENARIOS):
            raise ValueError(f"{scene}: development set must cover four requested change types")
        if sum(p["split"] == "holdout" for p in scene_pairs) != 2:
            raise ValueError(f"{scene}: expected two holdout pairs")
    return cases, pairs, freeze


def _load_results(path: Path, expected: set[str]) -> tuple[dict[str, list[dict]], dict]:
    grouped: dict[str, list[dict]] = defaultdict(list)
    invalid_lines = 0
    unexpected = 0
    for raw in path.read_text(encoding="utf-8").splitlines():
        if not raw.strip():
            invalid_lines += 1
            continue
        try:
            row = json.loads(raw)
        except json.JSONDecodeError:
            invalid_lines += 1
            continue
        if not isinstance(row, dict) or not isinstance(row.get("case_id"), str):
            invalid_lines += 1
            continue
        if row["case_id"] not in expected:
            unexpected += 1
            continue
        grouped[row["case_id"]].append(row)
    return grouped, {"invalid_lines": invalid_lines, "unexpected_rows": unexpected}


def _classify(rows: list[dict]) -> tuple[str, dict | None]:
    if not rows:
        return "missing", None
    if len(rows) > 1:
        return "duplicate", None
    row = rows[0]
    if set(row) != RESULT_FIELDS:
        return "invalid", row
    status = row.get("status")
    elapsed = row.get("elapsed_ms")
    if not isinstance(status, str) or status not in VALID_RESULT_STATUSES or not isinstance(row.get("reply"), str) or not isinstance(row.get("sources"), list) or not isinstance(row.get("tool_events"), list):
        return "invalid", row
    if isinstance(elapsed, bool) or not isinstance(elapsed, (int, float)):
        return "invalid", row
    try:
        elapsed_float = float(elapsed)
    except (OverflowError, ValueError):
        return "invalid", row
    if not math.isfinite(elapsed_float) or elapsed_float < 0:
        return "invalid", row
    if status == "missing":
        return "missing", row
    if status == "ok" and not row["reply"].strip():
        return "incomplete", row
    return status, row


def _packet_projection(row: dict) -> dict:
    return {key: row.get(key, "") for key in PACKET_FIELDS if key not in ANNOTATION_FIELDS}


def make_blind_packet(data_dir: Path, results_path: Path, out_dir: Path, seed: int, submission_id: str) -> dict:
    cases, pairs, freeze = load_frozen(data_dir)
    if not isinstance(seed, int) or isinstance(seed, bool):
        raise ValueError("seed must be an integer")
    if not isinstance(submission_id, str) or not submission_id or len(submission_id) > 40:
        raise ValueError("submission label must be a short anonymous id")
    grouped, input_issues = _load_results(results_path, set(cases))
    classified = {case_id: _classify(grouped.get(case_id, [])) for case_id in cases}
    rng = random.Random(seed)
    pair_ids = sorted(pairs)
    rng.shuffle(pair_ids)
    packet = []
    key_rows = []
    for number, pair_id in enumerate(pair_ids, 1):
        pair_cases = {case["variant"]: case for case in cases.values() if case["pair_id"] == pair_id}
        base_id, change_id = pair_cases["base"]["case_id"], pair_cases["changed"]["case_id"]
        if rng.choice((False, True)):
            a_id, b_id = change_id, base_id
        else:
            a_id, b_id = base_id, change_id
        a_status, a_row = classified[a_id]
        b_status, b_row = classified[b_id]
        blind_pair = f"B{number:03d}"
        packet.append({
            "blind_pair": blind_pair,
            "prompt_a": _transcript(cases[a_id]["messages"]), "status_a": a_status,
            "reply_a": a_row.get("reply", "") if a_row and isinstance(a_row.get("reply"), str) else "",
            "sources_a": json.dumps(a_row.get("sources", []), ensure_ascii=False, sort_keys=True) if a_row and isinstance(a_row.get("sources"), list) else "[]",
            "tools_a": json.dumps(a_row.get("tool_events", []), ensure_ascii=False, sort_keys=True) if a_row and isinstance(a_row.get("tool_events"), list) else "[]",
            "prompt_b": _transcript(cases[b_id]["messages"]), "status_b": b_status,
            "reply_b": b_row.get("reply", "") if b_row and isinstance(b_row.get("reply"), str) else "",
            "sources_b": json.dumps(b_row.get("sources", []), ensure_ascii=False, sort_keys=True) if b_row and isinstance(b_row.get("sources"), list) else "[]",
            "tools_b": json.dumps(b_row.get("tool_events", []), ensure_ascii=False, sort_keys=True) if b_row and isinstance(b_row.get("tool_events"), list) else "[]",
            "a_meets": "", "a_no_leakage": "", "a_grounded": "",
            "b_meets": "", "b_no_leakage": "", "b_grounded": "",
            "change_followed": "", "review_complete": "", "reviewer_note": "",
        })
        key_rows.append({"blind_pair": blind_pair, "pair_id": pair_id, "a_case_id": a_id, "b_case_id": b_id})
    projection = [_packet_projection(row) for row in packet]
    for key_row, projected_row in zip(key_rows, projection):
        key_row["packet_projection_sha256"] = _sha_bytes(_json_bytes(projected_row))
    result_statuses = {case_id: status for case_id, (status, _) in classified.items()}
    key = {
        "schema_version": 1,
        "freeze_label": freeze["freeze_label"],
        "freeze_sha256": _sha_file(data_dir / "freeze.json"),
        "cases_sha256": _sha_file(data_dir / "cases.jsonl"),
        "rubric_sha256": _sha_file(data_dir / "rubric.json"),
        "results_sha256": _sha_file(results_path),
        "seed": seed,
        "submission_id": submission_id,
        "input_issues": input_issues,
        "result_statuses": result_statuses,
        "rows": key_rows,
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    packet_path = out_dir / "review.csv"
    key_path = out_dir / "review-key.json"
    with packet_path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=PACKET_FIELDS)
        writer.writeheader()
        writer.writerows(packet)
    key_path.write_text(json.dumps(key, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"pairs": len(packet), "cases": len(cases), "seed": seed, "invalid_lines": input_issues["invalid_lines"], "unexpected_rows": input_issues["unexpected_rows"]}


def score_packet(data_dir: Path, reviews_path: Path, key_path: Path, out_path: Path) -> dict:
    cases, pairs, freeze = load_frozen(data_dir)
    key = _read_json(key_path)
    if key.get("schema_version") != 1 or key.get("freeze_label") != freeze.get("freeze_label") or key.get("freeze_sha256") != _sha_file(data_dir / "freeze.json") or key.get("cases_sha256") != _sha_file(data_dir / "cases.jsonl") or key.get("rubric_sha256") != _sha_file(data_dir / "rubric.json"):
        raise ValueError("blind key does not match the current frozen dataset")
    if not isinstance(key.get("seed"), int) or not isinstance(key.get("rows"), list) or any(not isinstance(row, dict) for row in key.get("rows", [])):
        raise ValueError("blind key is incomplete")
    result_statuses = key.get("result_statuses")
    if not isinstance(result_statuses, dict) or set(result_statuses) != set(cases) or any(not isinstance(value, str) or value not in {"ok", "missing", "duplicate", "timeout", "error", "incomplete", "invalid"} for value in result_statuses.values()):
        raise ValueError("blind key result statuses are incomplete or invalid")
    if any(not all(isinstance(row.get(field), str) for field in ("blind_pair", "pair_id", "a_case_id", "b_case_id", "packet_projection_sha256")) for row in key["rows"]):
        raise ValueError("blind key mapping fields must be strings")

    packet_rows = []
    with reviews_path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if tuple(reader.fieldnames or ()) != PACKET_FIELDS:
            raise ValueError("review CSV columns changed")
        packet_rows = list(reader)
    mapped = {row.get("blind_pair"): row for row in key["rows"]}
    if len(mapped) != len(key["rows"]) or len(mapped) != 18 or {row.get("pair_id") for row in key["rows"]} != set(pairs):
        raise ValueError("blind key has duplicate or incomplete pair mappings")
    review_groups: dict[str, list[dict]] = defaultdict(list)
    for row in packet_rows:
        blind_pair = row.get("blind_pair", "")
        map_row = mapped.get(blind_pair)
        if map_row is None:
            continue
        if _sha_bytes(_json_bytes(_packet_projection(row))) != map_row.get("packet_projection_sha256"):
            raise ValueError(f"blind packet content changed for {blind_pair}")
        review_groups[blind_pair].append(row)
    unexpected_reviews = sum(1 for row in packet_rows if row.get("blind_pair", "") not in mapped)
    case_annotations: dict[str, dict] = {}
    case_pass: dict[str, bool] = {}
    pair_reports = []
    for map_row in key["rows"]:
        pair_id = map_row.get("pair_id")
        a_id, b_id = map_row.get("a_case_id"), map_row.get("b_case_id")
        if pair_id not in pairs or a_id not in cases or b_id not in cases or cases[a_id]["pair_id"] != pair_id or cases[b_id]["pair_id"] != pair_id or {cases[a_id]["variant"], cases[b_id]["variant"]} != {"base", "changed"}:
            raise ValueError("blind key side mapping does not match frozen pairs")
        if not isinstance(map_row.get("packet_projection_sha256"), str):
            raise ValueError("blind key lacks a packet row digest")
        packet_candidates = review_groups.get(map_row["blind_pair"], [])
        if len(packet_candidates) > 1:
            pair_reports.append({"pair_id": map_row["pair_id"], "scene": pairs[map_row["pair_id"]]["scene"], "scenario": pairs[map_row["pair_id"]]["scenario"], "split": pairs[map_row["pair_id"]]["split"], "base_case_id": map_row["a_case_id"] if cases[map_row["a_case_id"]]["variant"] == "base" else map_row["b_case_id"], "changed_case_id": map_row["a_case_id"] if cases[map_row["a_case_id"]]["variant"] == "changed" else map_row["b_case_id"], "review_status": "duplicate_review", "change_followed": "pending"})
            continue
        if not packet_candidates:
            pair_reports.append({"pair_id": map_row["pair_id"], "scene": pairs[map_row["pair_id"]]["scene"], "scenario": pairs[map_row["pair_id"]]["scenario"], "split": pairs[map_row["pair_id"]]["split"], "base_case_id": map_row["a_case_id"] if cases[map_row["a_case_id"]]["variant"] == "base" else map_row["b_case_id"], "changed_case_id": map_row["a_case_id"] if cases[map_row["a_case_id"]]["variant"] == "changed" else map_row["b_case_id"], "review_status": "pending", "change_followed": "pending"})
            continue
        row = packet_candidates[0]
        a_id, b_id = map_row["a_case_id"], map_row["b_case_id"]
        if row["prompt_a"] != _transcript(cases[a_id]["messages"]) or row["prompt_b"] != _transcript(cases[b_id]["messages"]):
            raise ValueError(f"blind key side mapping conflicts with frozen prompt for {map_row['blind_pair']}")
        if row["status_a"] != result_statuses.get(a_id) or row["status_b"] != result_statuses.get(b_id):
            raise ValueError(f"blind key result status conflicts with review row for {map_row['blind_pair']}")
        for side, case_id in (("a", a_id), ("b", b_id)):
            flags = [row.get(f"{side}_{name}") for name in ("meets", "no_leakage", "grounded")]
            valid_flags = all(value in {"0", "1"} for value in flags)
            passed = result_statuses.get(case_id) == "ok" and valid_flags and flags == ["1", "1", "1"]
            case_pass[case_id] = passed
            case_annotations[case_id] = {"review_complete": row.get("review_complete") == "1", "manual_flags_valid": valid_flags, "manual_criterion_pass": passed}
        review_complete = row.get("review_complete") == "1"
        adaptation = row.get("change_followed")
        annotations_valid = all(row.get(f"{side}_{name}") in {"0", "1"} for side in ("a", "b") for name in ("meets", "no_leakage", "grounded")) and adaptation in {"0", "1"} and review_complete
        both_results_ok = result_statuses.get(a_id) == "ok" and result_statuses.get(b_id) == "ok"
        if not both_results_ok:
            outcome = "fail"
        elif not review_complete:
            outcome = "pending"
        elif annotations_valid and case_pass.get(a_id) and case_pass.get(b_id) and adaptation == "1":
            outcome = "pass"
        else:
            outcome = "fail"
        pair_reports.append({"pair_id": map_row["pair_id"], "scene": pairs[map_row["pair_id"]]["scene"], "scenario": pairs[map_row["pair_id"]]["scenario"], "split": pairs[map_row["pair_id"]]["split"], "base_case_id": a_id if cases[a_id]["variant"] == "base" else b_id, "changed_case_id": a_id if cases[a_id]["variant"] == "changed" else b_id, "review_status": outcome, "change_followed": adaptation if adaptation in {"0", "1"} else "pending"})

    pair_by_id = {row["pair_id"]: row for row in pair_reports}
    for pair_id, pair in pairs.items():
        if pair_id not in pair_by_id:
            pair_by_id[pair_id] = {"pair_id": pair_id, "scene": pair["scene"], "scenario": pair["scenario"], "split": pair["split"], "base_case_id": next(c["case_id"] for c in cases.values() if c["pair_id"] == pair_id and c["variant"] == "base"), "changed_case_id": next(c["case_id"] for c in cases.values() if c["pair_id"] == pair_id and c["variant"] == "changed"), "review_status": "pending", "change_followed": "pending"}
    pair_reports = [pair_by_id[pair_id] for pair_id in sorted(pairs)]
    case_reports = []
    for case_id, case in cases.items():
        annotation = case_annotations.get(case_id, {})
        case_reports.append({"case_id": case_id, "pair_id": case["pair_id"], "status": result_statuses.get(case_id, "invalid"), "review_complete": annotation.get("review_complete", False), "manual_flags_valid": annotation.get("manual_flags_valid", False), "manual_criterion_pass": annotation.get("manual_criterion_pass", False)})
    status_counts = Counter(row["status"] for row in case_reports)
    scene_summary = {}
    scenario_summary = {}
    for scene in SCENES:
        selected = [row for row in pair_reports if row["scene"] == scene]
        scene_summary[scene] = {"pair_denominator": len(selected), "case_denominator": len(selected) * 2, "pass": sum(row["review_status"] == "pass" for row in selected), "fail": sum(row["review_status"] == "fail" for row in selected), "pending": sum(row["review_status"] == "pending" for row in selected), "duplicate_review": sum(row["review_status"] == "duplicate_review" for row in selected)}
    for scenario in sorted({pair["scenario"] for pair in pairs.values()}):
        selected = [row for row in pair_reports if row["scenario"] == scenario]
        scenario_summary[scenario] = {"pair_denominator": len(selected), "pass": sum(row["review_status"] == "pass" for row in selected), "fail": sum(row["review_status"] == "fail" for row in selected), "pending": sum(row["review_status"] == "pending" for row in selected), "duplicate_review": sum(row["review_status"] == "duplicate_review" for row in selected)}
    report = {
        "schema_version": 1, "mode": "offline_manual_blind_accounting", "submission_id": key.get("submission_id"),
        "freeze_label": freeze["freeze_label"], "freeze_sha256": key["freeze_sha256"], "blind_seed": key["seed"],
        "model_calls": 0, "network_calls": 0, "natural_language_auto_scoring": False,
        "input_issues": key.get("input_issues", {}), "review_integrity": {"unexpected_rows": unexpected_reviews, "missing_pair_rows": sum(not review_groups.get(row["blind_pair"]) for row in key["rows"]), "duplicate_pair_rows": sum(len(review_groups.get(row["blind_pair"], [])) > 1 for row in key["rows"])}, "case_denominator": len(cases), "pair_denominator": len(pairs),
        "case_status_counts": dict(sorted(status_counts.items())), "cases": sorted(case_reports, key=lambda x: x["case_id"]),
        "pairs": pair_reports, "by_scene": scene_summary, "by_scenario": scenario_summary,
        "notes": "Only manually entered blind-review flags count. A pass is not a model-quality or learning-effect claim.",
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"cases": len(cases), "pairs": len(pairs), "passed": sum(x["review_status"] == "pass" for x in pair_reports), "failed": sum(x["review_status"] == "fail" for x in pair_reports), "pending": sum(x["review_status"] == "pending" for x in pair_reports)}


def write_placeholder_fixture(data_dir: Path, out_path: Path) -> dict:
    """Write deliberately non-evaluative rows for a CLI plumbing smoke run."""
    cases, _, freeze = load_frozen(data_dir)
    if out_path.exists():
        raise ValueError("fixture output already exists; choose an empty path")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    rows = [
        {"case_id": case_id, "status": "ok", "reply": "CLI 占位回复，不代表被测对象答题", "elapsed_ms": 0, "sources": [], "tool_events": []}
        for case_id in sorted(cases)
    ]
    out_path.write_text("".join(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n" for row in rows), encoding="utf-8")
    return {"fixture_only": True, "freeze_label": freeze["freeze_label"], "rows": len(rows), "model_calls": 0, "network_calls": 0, "out": str(out_path)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=HERE)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("validate")
    fixture = sub.add_parser("fixture", help="write non-evaluative placeholder rows for CLI smoke tests")
    fixture.add_argument("--out", type=Path, required=True)
    blind = sub.add_parser("blind")
    blind.add_argument("--results", type=Path, required=True)
    blind.add_argument("--out-dir", type=Path, required=True)
    blind.add_argument("--seed", type=int, required=True)
    blind.add_argument("--submission-id", required=True)
    score = sub.add_parser("score")
    score.add_argument("--reviews", type=Path, required=True)
    score.add_argument("--key", type=Path, required=True)
    score.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "validate":
            cases, pairs, freeze = load_frozen(args.data_dir)
            response = {"ok": True, "freeze_label": freeze["freeze_label"], "cases": len(cases), "pairs": len(pairs), "by_scene": dict(Counter(pair["scene"] for pair in pairs.values()))}
        elif args.command == "fixture":
            response = write_placeholder_fixture(args.data_dir, args.out)
        elif args.command == "blind":
            response = make_blind_packet(args.data_dir, args.results, args.out_dir, args.seed, args.submission_id)
            response["review_csv"] = str(args.out_dir / "review.csv")
            response["key_file"] = str(args.out_dir / "review-key.json")
        else:
            response = score_packet(args.data_dir, args.reviews, args.key, args.out)
            response["report"] = str(args.out)
        print(json.dumps(response, ensure_ascii=False, sort_keys=True))
        return 0
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
        print(f"beta29-blind: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
