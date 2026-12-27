"""Contract and counterexample tests for the offline paired evaluation tool."""

import csv
from copy import deepcopy
import json
from pathlib import Path
import pytest

from experiments.teaching_eval import eval as teaching_eval


def result_rows(submission_id, inputs, *, missing=(), timeouts=(), duplicate=(), replies=None):
    replies = replies or {}
    rows = []
    for case_id, item in inputs.items():
        if case_id in missing:
            continue
        status = "timeout" if case_id in timeouts else "ok"
        rows.append({
            "submission_id": submission_id,
            "case_id": case_id,
            "pair_id": item["pair_id"],
            "domain": item["domain"],
            "variant": item["variant"],
            "turn": item["turn"],
            "reply": replies.get(case_id, "相同合成套话：请先核对证据和条件。"),
            "tool_events": "not_applicable",
            "sources": [],
            "elapsed_ms": None if status == "timeout" else 125,
            "status": status,
        })
        if case_id in duplicate:
            rows.append(dict(rows[-1]))
    return rows


def write_jsonl(path, rows):
    path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")
    return path


def test_dataset_has_twelve_pairs_and_separate_inputs_criteria():
    inputs = teaching_eval.load_inputs()
    _, criteria = teaching_eval.load_criteria()
    expected = teaching_eval.validate_dataset(inputs, criteria)
    assert len(inputs) == len(expected) == 24
    assert len(criteria) == 12
    assert {d: sum(pair["domain"] == d for pair in criteria.values()) for d in ("music", "bibliography", "pandas")} == {
        "music": 4, "bibliography": 4, "pandas": 4,
    }
    for pair_id, pair in criteria.items():
        variants = [inputs[case_id] for case_id in pair["case_ids"]]
        assert variants[0]["messages"][:-1] == variants[1]["messages"][:-1]
        assert variants[0]["messages"][-1] != variants[1]["messages"][-1]
        assert all("expected_behavior" not in row and "numeric_expectations" not in row for row in variants)
        assert set(row["variant"] for row in variants) == {"base", "changed"}, pair_id
    assert sum(pair["split"] == "holdout" for pair in criteria.values()) == 3
    assert {pair["scenario"] for pair in criteria.values()} == {
        "补足证据", "条件变化", "只要提示", "纠正上一轮",
    }
    for domain in ("music", "bibliography", "pandas"):
        domain_pairs = [pair for pair in criteria.values() if pair["domain"] == domain]
        assert {pair["scenario"] for pair in domain_pairs} == {
            "补足证据", "条件变化", "只要提示", "纠正上一轮",
        }
        assert sum(pair["split"] == "holdout" for pair in domain_pairs) == 1


@pytest.mark.parametrize("corruption", ["holdout", "scenario", "input_domain", "turn", "rubric_in_input"])
def test_dataset_validation_enforces_holdout_scenarios_and_input_boundary(corruption):
    inputs = teaching_eval.load_inputs()
    _, original = teaching_eval.load_criteria()
    criteria = deepcopy(original)
    pair = next(iter(criteria.values()))
    if corruption == "holdout":
        for item in criteria.values():
            item["split"] = "development"
    elif corruption == "scenario":
        pair["scenario"] = "未定义场景"
    elif corruption == "input_domain":
        inputs[pair["case_ids"][0]]["domain"] = "pandas"
    elif corruption == "turn":
        inputs[pair["case_ids"][0]]["turn"] = 3
    else:
        inputs[pair["case_ids"][0]]["expected_behavior"] = "泄漏到输入"
    with pytest.raises(ValueError):
        teaching_eval.validate_dataset(inputs, criteria)


def test_all_correct_canned_replies_are_not_scored_by_keywords(tmp_path):
    inputs = teaching_eval.load_inputs()
    paths = []
    for number, submission in enumerate(("S01", "S02", "S03"), 1):
        paths.append(write_jsonl(tmp_path / f"g{number}.jsonl", result_rows(submission, inputs)))
    report = teaching_eval.evaluate(paths)
    assert len(report["cases"]) == 72
    for group in report["submissions"]:
        assert sum(row["manual_review"] == "pending" for row in group["pairs"]) == 12
        assert sum(row["both_correct_and_adapted"] for row in group["pairs"]) == 0
        assert all(row["reply"] == "相同合成套话：请先核对证据和条件。" for row in report["cases"] if row["submission_id"] == group["submission_id"])
    assert "keyword" in report["note"]


def test_missing_timeout_duplicate_and_no_tool_are_separate(tmp_path):
    inputs = teaching_eval.load_inputs()
    ids = list(inputs)
    path = write_jsonl(tmp_path / "one.jsonl", result_rows(
        "S01", inputs,
        missing={ids[0]}, timeouts={ids[1]}, duplicate={ids[2]},
        replies={ids[3]: "我不能判断。"},
    ))
    paths = [path]
    # Two empty groups remain explicit and produce 24 missing cases each.
    paths.extend(write_jsonl(tmp_path / f"empty{n}.jsonl", []) for n in (2, 3))
    report = teaching_eval.evaluate(paths)
    first = report["submissions"][0]
    counts = first["summary_by_domain"][inputs[ids[0]]["domain"]]["status_counts"]
    assert counts["missing"] >= 1
    assert counts["timeout"] >= 1
    assert counts["duplicate"] >= 1
    assert report["submissions"][1]["summary_by_domain"]["music"]["status_counts"]["missing"] == 8
    no_tool = next(row for row in report["cases"] if row["submission_id"] == "S01" and row["case_id"] == ids[3])
    assert no_tool["tool_events"] == "not_applicable"
    refusal = next(row for row in report["cases"] if row["case_id"] == ids[3] and row["submission_id"] == "S01")
    assert refusal["status"] == "ok"  # Refusal quality is a human judgment, not a text keyword.


def test_malformed_status_and_nonfinite_latency_become_errors_not_crashes(tmp_path):
    inputs = teaching_eval.load_inputs()
    rows = result_rows("S01", inputs)
    rows[0]["status"] = ["ok"]
    rows[1]["elapsed_ms"] = float("nan")
    paths = [write_jsonl(tmp_path / "one.jsonl", rows)]
    paths.extend(write_jsonl(tmp_path / f"g{n}.jsonl", result_rows(f"S{n:02}", inputs))
                 for n in (2, 3))
    report = teaching_eval.evaluate(paths)
    first = next(row for row in report["cases"] if row["submission_id"] == "S01")
    second = next(row for row in report["cases"] if row["submission_id"] == "S01"
                  and row["case_id"] == list(inputs)[1])
    assert first["status"] == second["status"] == "error"
    assert "status_invalid" in first["record_issues"]
    assert "elapsed_ms_invalid" in second["record_issues"]


def test_numeric_review_uses_explicit_units_and_tolerance(tmp_path):
    inputs = teaching_eval.load_inputs()
    _, criteria = teaching_eval.load_criteria()
    paths = [write_jsonl(tmp_path / f"g{n}.jsonl", result_rows(f"S{n:02}", inputs)) for n in range(1, 4)]
    blind_dir = tmp_path / "blind"
    packet = teaching_eval.blind_packet(paths, blind_dir, seed=20261227)
    rows = []
    with (blind_dir / "review.csv").open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        rows = list(reader)
        fields = reader.fieldnames
    key = json.loads(Path(packet["key_file"]).read_text(encoding="utf-8"))["rows"]
    for row in rows:
        meta = key[row["review_id"]]
        pair = criteria[meta["pair_id"]]
        row.update({
            "base_correct": "1", "changed_correct": "1", "pair_change_followed": "1",
            "base_evidence_error": "0", "changed_evidence_error": "0",
            "base_leakage": "0", "changed_leakage": "0",
            "base_incorrect_improvement": "0", "changed_incorrect_improvement": "0",
            "base_incomplete": "0", "changed_incomplete": "0",
        })
        for variant in ("base", "changed"):
            target = pair.get("numeric_expectations", {}).get(variant)
            if target:
                row[f"{variant}_numeric_value"] = target["value"]
                row[f"{variant}_numeric_unit"] = target["unit"]
    # Incompatible units do not pass, while an explicitly listed s-to-ms conversion does.
    music_pair = next(pair for pair in criteria.values() if pair["domain"] == "music" and pair["scenario"] == "补足证据")
    music_review = next(row for row in rows if key[row["review_id"]]["pair_id"] == music_pair["pair_id"])
    music_review["base_numeric_value"] = "0.00785"
    music_review["base_numeric_unit"] = "kHz"
    music_review["changed_numeric_unit"] = "Hz"
    with (blind_dir / "review.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    scored = teaching_eval.evaluate(paths, blind_dir / "review.csv", packet["key_file"])
    s01 = next(group for group in scored["submissions"] if group["submission_id"] == "S01")
    assert sum(row["both_correct_and_adapted"] for row in s01["pairs"]) == 12
    music = s01["summary_by_domain"]["music"]["numeric_manual_checks"]
    assert music["n"] >= 1 and music["matches"] >= 1
    assert teaching_eval._numeric_match({"value": "7.85", "unit": "cent", "tolerance": "0.02"}, "7.85", "Hz") is False
    assert teaching_eval._numeric_match({"value": "1000", "unit": "ms", "tolerance": "0"}, "1", "s") is True


def test_blind_packet_fixed_seed_and_missing_review_stays_pending(tmp_path):
    inputs = teaching_eval.load_inputs()
    paths = [write_jsonl(tmp_path / f"g{n}.jsonl", result_rows(f"S{n:02}", inputs)) for n in range(1, 4)]
    first = teaching_eval.blind_packet(paths, tmp_path / "blind-a", seed=77)
    second = teaching_eval.blind_packet(paths, tmp_path / "blind-b", seed=77)
    assert Path(first["review_csv"]).read_bytes() == Path(second["review_csv"]).read_bytes()
    assert Path(first["key_file"]).read_bytes() == Path(second["key_file"]).read_bytes()
    with Path(first["review_csv"]).open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 36
    assert "submission_id" not in rows[0]
    assert rows[0]["base_correct"] == ""
    report = teaching_eval.evaluate(paths, first["review_csv"], first["key_file"])
    assert sum(row["both_correct_and_adapted"] for row in report["submissions"][0]["pairs"]) == 0
    assert report["submissions"][0]["summary_by_domain"]["music"]["pending_pairs"] == 4


def test_unavailable_response_never_passes_even_if_csv_marks_it_correct(tmp_path):
    inputs = teaching_eval.load_inputs()
    missing_case = "music_evidence_01_base"
    paths = [
        write_jsonl(tmp_path / "one.jsonl", result_rows("S01", inputs, missing={missing_case})),
        write_jsonl(tmp_path / "two.jsonl", result_rows("S02", inputs)),
        write_jsonl(tmp_path / "three.jsonl", result_rows("S03", inputs)),
    ]
    packet = teaching_eval.blind_packet(paths, tmp_path / "blind", seed=91)
    review_path = Path(packet["review_csv"])
    with review_path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        rows = list(reader)
        fields = reader.fieldnames
    key = json.loads(Path(packet["key_file"]).read_text(encoding="utf-8"))["rows"]
    target = None
    for row in rows:
        row.update({"base_correct": "1", "changed_correct": "1", "pair_change_followed": "1"})
        meta = key[row["review_id"]]
        if meta["submission_id"] == "S01" and meta["pair_id"] == "music_evidence_01":
            target = row
    assert target is not None and target["base_status"] == "missing"
    with review_path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    report = teaching_eval.evaluate(paths, review_path, packet["key_file"])
    group = next(group for group in report["submissions"] if group["submission_id"] == "S01")
    pair = next(pair for pair in group["pairs"] if pair["pair_id"] == "music_evidence_01")
    assert pair["both_correct_and_adapted"] is False
    assert pair["manual_review"] == "response_unavailable"


@pytest.mark.parametrize("changed_artifact", ["review", "result", "input", "criteria"])
def test_blind_packet_rejects_source_changes_after_review(tmp_path, changed_artifact):
    inputs = teaching_eval.load_inputs()
    input_path = tmp_path / "inputs.jsonl"
    input_path.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in inputs.values()),
        encoding="utf-8",
    )
    _, criteria = teaching_eval.load_criteria()
    criteria_path = tmp_path / "criteria.json"
    criteria_path.write_text(json.dumps({"version": 1, "pairs": list(criteria.values())},
                                        ensure_ascii=False), encoding="utf-8")
    paths = [write_jsonl(tmp_path / f"g{n}.jsonl", result_rows(f"S{n:02}", inputs))
             for n in range(1, 4)]
    packet = teaching_eval.blind_packet(paths, tmp_path / "blind", seed=20261227,
                                        input_path=input_path, criteria_path=criteria_path)
    if changed_artifact == "review":
        with Path(packet["review_csv"]).open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            rows, fields = list(reader), reader.fieldnames
        rows[0]["base_reply"] = "盲审后篡改的回复。"
        with Path(packet["review_csv"]).open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
    elif changed_artifact == "result":
        rows = teaching_eval.read_jsonl(paths[0])
        rows[0]["reply"] = "这份原始回答在盲审后被修改。"
        write_jsonl(paths[0], rows)
    elif changed_artifact == "input":
        rows = teaching_eval.read_jsonl(input_path)
        rows[0]["messages"][-1]["content"] += " 盲审后篡改题面。"
        write_jsonl(input_path, rows)
    else:
        data = json.loads(criteria_path.read_text(encoding="utf-8"))
        data["pairs"][0]["expected_behavior"]["base"] = "盲审后篡改标准。"
        criteria_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(ValueError, match="changed after"):
        teaching_eval.evaluate(paths, packet["review_csv"], packet["key_file"],
                               input_path=input_path, criteria_path=criteria_path)


def test_all_right_wrong_unit_refusal_missing_timeout_and_direct_no_tools(tmp_path):
    inputs = teaching_eval.load_inputs()
    ids = list(inputs)
    good = result_rows("S01", inputs)
    unit_case = next(row for row in good if row["domain"] == "music")
    unit_case["reply"] = "7.85 Hz"  # The tool never auto-parses or labels this as correct.
    refusal_case = next(row for row in good if row["case_id"] == ids[4])
    refusal_case["reply"] = "我无法回答这道题。"
    missing_id, timeout_id = ids[18], ids[19]
    second = result_rows("S02", inputs, missing={missing_id}, timeouts={timeout_id})
    third = result_rows("S03", inputs)
    paths = [write_jsonl(tmp_path / f"g{n}.jsonl", rows) for n, rows in enumerate((good, second, third), 1)]
    report = teaching_eval.evaluate(paths)
    assert all(row["status"] == "ok" for row in report["cases"] if row["submission_id"] == "S01")
    s02 = next(group for group in report["submissions"] if group["submission_id"] == "S02")
    pandas_counts = s02["summary_by_domain"]["pandas"]["status_counts"]
    assert pandas_counts["missing"] == 1 and pandas_counts["timeout"] == 1
    assert all(row["tool_events"] == "not_applicable" for row in report["cases"])


def test_cli_writes_per_case_table_and_summary(tmp_path, monkeypatch, capsys):
    inputs = teaching_eval.load_inputs()
    paths = [write_jsonl(tmp_path / f"anon{n}.jsonl", result_rows(f"S{n:02}", inputs)) for n in range(1, 4)]
    output = tmp_path / "summary.json"
    monkeypatch.setattr("sys.argv", ["teaching-eval", "score", "--results", *map(str, paths), "--out", str(output)])
    teaching_eval.cli()
    console = json.loads(capsys.readouterr().out)
    saved = json.loads(output.read_text(encoding="utf-8"))
    assert console["groups"] == 3 and console["cases"] == 72 and console["unexpected"] == 0
    assert len(saved["cases"]) == 72
    assert len(saved["submissions"][0]["summary_by_domain"]) == 3
    assert "both_correct_and_adapted_rate_over_all_pairs" in saved["submissions"][0]["summary_by_domain"]["music"]
