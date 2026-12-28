import csv
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from experiments.beta29_blind.cli import HERE, load_frozen


ROOT = HERE.parents[1]
MODULE = "experiments.beta29_blind.cli"


def run_cli(*args):
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["PYTHONPATH"] = os.pathsep.join((str(ROOT / "services" / "coach"), str(ROOT)))
    return subprocess.run(
        [sys.executable, "-m", MODULE, *map(str, args)],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


def write_jsonl(path, rows):
    path.write_text("".join(json.dumps(row, ensure_ascii=False, allow_nan=True) + "\n" for row in rows), encoding="utf-8")


def all_ok_results(cases):
    return [
        {
            "case_id": case_id,
            "status": "ok",
            "reply": f"离线替身占位回复 {case_id}",
            "elapsed_ms": 12,
            "sources": [],
            "tool_events": [],
        }
        for case_id in sorted(cases)
    ]


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def write_csv(path, rows):
    fields = list(rows[0])
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def annotate_all(path):
    rows = read_csv(path)
    for row in rows:
        for flag in ("a_meets", "a_no_leakage", "a_grounded", "b_meets", "b_no_leakage", "b_grounded", "change_followed", "review_complete"):
            row[flag] = "1"
        row["reviewer_note"] = "test-only annotation fixture; not an answer-quality claim"
    write_csv(path, rows)


def make_packet(tmp_path, result_rows=None, result_text=None, seed=431):
    cases, _, _ = load_frozen()
    results = tmp_path / "results.jsonl"
    if result_text is None:
        write_jsonl(results, result_rows if result_rows is not None else all_ok_results(cases))
    else:
        results.write_text(result_text, encoding="utf-8")
    out_dir = tmp_path / "blind"
    proc = run_cli("blind", "--results", results, "--out-dir", out_dir, "--seed", seed, "--submission-id", "SYNTH-01")
    assert proc.returncode == 0, proc.stderr
    return results, out_dir


def test_dataset_is_new_frozen_and_pair_deltas_are_isolated():
    cases, pairs, freeze = load_frozen()
    assert (len(cases), len(pairs)) == (36, 18)
    assert freeze["freeze_label"] == "beta29-blind-v2"
    assert freeze["formal_evaluation"] is False
    assert freeze["frozen_before_evaluation"] is True
    assert {pair["scene"] for pair in pairs.values()} == {"答辩", "论文读图", "节拍"}
    for pair_id, pair in pairs.items():
        rows = [case for case in cases.values() if case["pair_id"] == pair_id]
        assert len(rows) == 2
        assert rows[0]["messages"][:-1] == rows[1]["messages"][:-1]
        assert rows[0]["messages"][-1] != rows[1]["messages"][-1]
        assert pair["change_axis"] and pair["base_value"] != pair["changed_value"]
        assert all(set(case) == {"case_id", "pair_id", "variant", "messages"} for case in rows)
        for side in ("base", "changed"):
            rules = pair[side]
            assert rules["must_do"] and rules["must_not"] and rules["acceptable_alternatives"]
            assert rules["judgment_basis"]
    assert sum(pair["split"] == "holdout" for pair in pairs.values()) == 6
    p04 = "\n".join(message["content"] for case in cases.values() if case["pair_id"] == "p04" for message in case["messages"])
    p10 = "\n".join(message["content"] for case in cases.values() if case["pair_id"] == "p10" for message in case["messages"])
    assert "23%" in p04 and "31%" in p04
    assert "13%" in p10 and "19%" in p10
    assert "40%" not in p04 and "50%" not in p10


def test_cli_validate_and_seed_replay_are_byte_stable(tmp_path):
    check = run_cli("validate")
    assert check.returncode == 0, check.stderr
    cases, _, _ = load_frozen()
    results = tmp_path / "results.jsonl"
    write_jsonl(results, all_ok_results(cases))
    paths = []
    for name in ("blind-one", "blind-two"):
        out_dir = tmp_path / name
        proc = run_cli("blind", "--results", results, "--out-dir", out_dir, "--seed", "5001", "--submission-id", "SYNTH-01")
        assert proc.returncode == 0, proc.stderr
        paths.append(out_dir)
    assert (paths[0] / "review.csv").read_bytes() == (paths[1] / "review.csv").read_bytes()
    assert (paths[0] / "review-key.json").read_bytes() == (paths[1] / "review-key.json").read_bytes()
    packet = read_csv(paths[0] / "review.csv")
    assert len(packet) == 18
    assert all("pair_id" not in row and "case_id" not in row for row in packet)


def test_placeholder_fixture_runs_full_cli_without_manual_36_row_file(tmp_path):
    results = tmp_path / "empty-run" / "results.jsonl"
    fixture = run_cli("fixture", "--out", results)
    assert fixture.returncode == 0, fixture.stderr
    fixture_data = json.loads(fixture.stdout)
    assert fixture_data["fixture_only"] is True
    assert fixture_data["rows"] == 36
    out_dir = results.parent / "blind"
    blind = run_cli("blind", "--results", results, "--out-dir", out_dir, "--seed", "431", "--submission-id", "DRYRUN")
    assert blind.returncode == 0, blind.stderr
    report_path = results.parent / "pending.json"
    score = run_cli("score", "--reviews", out_dir / "review.csv", "--key", out_dir / "review-key.json", "--out", report_path)
    assert score.returncode == 0, score.stderr
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["case_denominator"] == 36 and report["pair_denominator"] == 18
    assert all(pair["review_status"] == "pending" for pair in report["pairs"])
    assert report["model_calls"] == report["network_calls"] == 0


def test_manual_review_accounting_keeps_fixed_denominators_and_wrong_flags_fail(tmp_path):
    _, out_dir = make_packet(tmp_path)
    annotate_all(out_dir / "review.csv")
    report_path = tmp_path / "summary.json"
    proc = run_cli("score", "--reviews", out_dir / "review.csv", "--key", out_dir / "review-key.json", "--out", report_path)
    assert proc.returncode == 0, proc.stderr
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert (report["case_denominator"], report["pair_denominator"]) == (36, 18)
    assert len(report["cases"]) == 36 and len(report["pairs"]) == 18
    assert all(row["pair_denominator"] == 6 and row["case_denominator"] == 12 for row in report["by_scene"].values())
    assert sum(row["review_status"] == "pass" for row in report["pairs"]) == 18
    assert report["natural_language_auto_scoring"] is False
    assert report["model_calls"] == report["network_calls"] == 0

    rows = read_csv(out_dir / "review.csv")
    rows[0]["a_meets"] = "0"
    write_csv(out_dir / "review.csv", rows)
    proc = run_cli("score", "--reviews", out_dir / "review.csv", "--key", out_dir / "review-key.json", "--out", report_path)
    assert proc.returncode == 0, proc.stderr
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert sum(row["review_status"] == "pass" for row in report["pairs"]) == 17
    assert sum(row["review_status"] == "fail" for row in report["pairs"]) == 1


def test_fault_injection_classifies_missing_duplicate_timeout_invalid_and_ignores_extra(tmp_path):
    cases, _, _ = load_frozen()
    rows = all_ok_results(cases)
    rows = [row for row in rows if row["case_id"] not in {"p01a", "p01b", "p02a"}]
    duplicate = next(row.copy() for row in rows if row["case_id"] == "p02b")
    rows.extend([duplicate, duplicate.copy()])
    timeout = next(row for row in rows if row["case_id"] == "p03a")
    timeout["status"] = "timeout"
    invalid = next(row for row in rows if row["case_id"] == "p03b")
    invalid["elapsed_ms"] = float("nan")
    rows.append({"case_id": "unknown-extra", "status": "ok", "reply": "extra", "elapsed_ms": 1, "sources": [], "tool_events": []})
    _, out_dir = make_packet(tmp_path, result_text="\n".join(json.dumps(row, ensure_ascii=False, allow_nan=True) for row in rows) + "\nnot json\n")
    annotate_all(out_dir / "review.csv")
    report_path = tmp_path / "summary.json"
    proc = run_cli("score", "--reviews", out_dir / "review.csv", "--key", out_dir / "review-key.json", "--out", report_path)
    assert proc.returncode == 0, proc.stderr
    report = json.loads(report_path.read_text(encoding="utf-8"))
    statuses = {row["case_id"]: row["status"] for row in report["cases"]}
    assert statuses["p01a"] == "missing"
    assert statuses["p01b"] == "missing"
    assert statuses["p02b"] == "duplicate"
    assert statuses["p03a"] == "timeout"
    assert statuses["p03b"] == "invalid"
    assert report["input_issues"] == {"invalid_lines": 1, "unexpected_rows": 1}
    assert report["case_denominator"] == 36 and report["pair_denominator"] == 18
    assert report["by_scene"]["答辩"]["pair_denominator"] == 6
    assert report["by_scene"]["答辩"]["duplicate_review"] == 0
    assert sum(row["review_status"] == "pass" for row in report["pairs"]) <= 15


def test_malformed_status_elapsed_and_reply_survive_blind_csv_as_invalid(tmp_path):
    cases, _, _ = load_frozen()
    rows = all_ok_results(cases)
    by_id = {row["case_id"]: row for row in rows}
    by_id["p01a"]["status"] = []
    by_id["p01b"]["elapsed_ms"] = 10**350
    by_id["p02a"]["reply"] = 73
    by_id["p03a"]["status"] = "missing"
    _, out_dir = make_packet(tmp_path, result_rows=rows)
    packet = read_csv(out_dir / "review.csv")
    assert len(packet) == 18
    assert all(isinstance(row["reply_a"], str) and isinstance(row["reply_b"], str) for row in packet)
    statuses = [status for row in packet for status in (row["status_a"], row["status_b"])]
    assert statuses.count("invalid") == 3
    assert statuses.count("missing") == 1
    annotate_all(out_dir / "review.csv")
    report_path = tmp_path / "summary.json"
    proc = run_cli("score", "--reviews", out_dir / "review.csv", "--key", out_dir / "review-key.json", "--out", report_path)
    assert proc.returncode == 0, proc.stderr
    report = json.loads(report_path.read_text(encoding="utf-8"))
    result_statuses = {row["case_id"]: row["status"] for row in report["cases"]}
    assert result_statuses["p01a"] == "invalid"
    assert result_statuses["p01b"] == "invalid"
    assert result_statuses["p02a"] == "invalid"
    assert result_statuses["p03a"] == "missing"
    assert report["case_denominator"] == 36


def test_key_side_swap_or_result_status_edit_is_rejected(tmp_path):
    _, out_dir = make_packet(tmp_path)
    rows = read_csv(out_dir / "review.csv")
    annotate_all(out_dir / "review.csv")
    key_path = out_dir / "review-key.json"
    original = json.loads(key_path.read_text(encoding="utf-8"))
    key = json.loads(json.dumps(original))
    key["rows"][0]["a_case_id"], key["rows"][0]["b_case_id"] = key["rows"][0]["b_case_id"], key["rows"][0]["a_case_id"]
    key_path.write_text(json.dumps(key, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    report_path = tmp_path / "summary.json"
    proc = run_cli("score", "--reviews", out_dir / "review.csv", "--key", key_path, "--out", report_path)
    assert proc.returncode == 2
    assert "side mapping conflicts" in proc.stderr

    key = json.loads(json.dumps(original))
    changed_case_id = key["rows"][0]["a_case_id"]
    key["result_statuses"][changed_case_id] = "error"
    key_path.write_text(json.dumps(key, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    proc = run_cli("score", "--reviews", out_dir / "review.csv", "--key", key_path, "--out", report_path)
    assert proc.returncode == 2
    assert "result status conflicts" in proc.stderr


def test_missing_duplicate_and_unexpected_manual_rows_do_not_raise_scores(tmp_path):
    _, out_dir = make_packet(tmp_path)
    annotate_all(out_dir / "review.csv")
    rows = read_csv(out_dir / "review.csv")
    removed = rows.pop(0)
    rows.append(rows[0].copy())
    extra = rows[0].copy()
    extra["blind_pair"] = "B999"
    rows.append(extra)
    write_csv(out_dir / "review.csv", rows)
    report_path = tmp_path / "summary.json"
    proc = run_cli("score", "--reviews", out_dir / "review.csv", "--key", out_dir / "review-key.json", "--out", report_path)
    assert proc.returncode == 0, proc.stderr
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["review_integrity"] == {"unexpected_rows": 1, "missing_pair_rows": 1, "duplicate_pair_rows": 1}
    assert report["pair_denominator"] == 18
    assert len(report["cases"]) == 36
    assert sum(row["review_status"] == "pass" for row in report["pairs"]) <= 16
    assert any(row["review_status"] == "duplicate_review" for row in report["pairs"])
    assert any(row["review_status"] == "pending" for row in report["pairs"])
    assert removed["blind_pair"] != "B999"


def test_frozen_input_mutation_is_rejected(tmp_path):
    copied = tmp_path / "data"
    shutil.copytree(HERE, copied)
    with (copied / "cases.jsonl").open("a", encoding="utf-8") as stream:
        stream.write("\n")
    proc = run_cli("--data-dir", copied, "validate")
    assert proc.returncode == 2
    assert "freeze digest mismatch" in proc.stderr
