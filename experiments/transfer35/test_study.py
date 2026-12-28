"""Offline contract and counterexample tests. All inputs are synthetic."""

import copy
import json
import os
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest

from experiments.transfer35 import simulate
from experiments.transfer35.cli import ADJ_FIELDS, ALLOCATION_SEED, BLIND_SEED, compact
from experiments.transfer35.study import (HERE, PHASES, SCENES, assignments, decisions, event_index,
    load_frozen, outcome, packet_binding, read_csv, read_events, read_json, report, write_blind, write_csv)


@pytest.fixture(scope="module")
def data():
    return load_frozen()


@pytest.fixture(scope="module")
def rows(data):
    return simulate.generate(data, ALLOCATION_SEED)[0]


def test_materials_and_order_are_balanced(data):
    tasks, meta, keys, _, cells = data
    assert len(tasks) == len(meta) == len(keys) == 72
    assert Counter(m["scene"] for m in meta.values() if m["phase"] in PHASES) == Counter({s: 18 for s in SCENES})
    assert len({t["prompt"] for t in tasks.values()}) == 72
    assert all(set(t) == {"id", "prompt"} for t in tasks.values())
    assert len(cells) == 72
    for phase in PHASES:
        assert Counter(m["scene"] for m in meta.values() if m["phase"] == phase) == Counter({scene: 6 for scene in SCENES})
    allocation = assignments(ALLOCATION_SEED)
    assert allocation == assignments(ALLOCATION_SEED)
    assert Counter(a["sequence"] for a in allocation.values()) == {"AB": 6, "BA": 6}
    assert Counter((a["sequence"], a["forms"]) for a in allocation.values()) == {
        (s, f): 3 for s in ("AB", "BA") for f in ("XY", "YX")}
    for block, form, phase in cells:
        if phase in PHASES:
            key = keys[cells[block, form, phase]]
            assert key["redo_id"] == cells[block, form, "redo"]
            assert key["independent_evidence"] and key["key_errors"] and key["acceptable_explanations"]
    design = read_json(HERE / "design.json")
    for block, cue in design["practice_cues"].items():
        for form in ("X", "Y"):
            for phase in PHASES:
                key = keys[cells[block, form, phase]]
                assert key["answer"] not in cue
    sample = json.loads((HERE / "sample-event.jsonl").read_text(encoding="utf-8"))
    index, _, _ = event_index([sample], meta, assignments(ALLOCATION_SEED))
    assert ("P01", 1, sample["task_id"], 1) in index


def test_freeze_rejects_mutation(tmp_path):
    root = tmp_path / "material"
    root.mkdir()
    for name in ("tasks.jsonl", "keys.json", "design.json", "protocol.json", "freeze.json"):
        shutil.copyfile(HERE / name, root / name)
    with (root / "tasks.jsonl").open("ab") as stream:
        stream.write(b"\n")
    with pytest.raises(ValueError, match="digest"):
        load_frozen(root)


def test_duplicates_conflicts_invalid_and_original_first_are_separate(data, rows):
    _, meta, _, _, _ = data
    allocation = assignments(ALLOCATION_SEED)
    base = next(r for r in rows if r["status"] == "submitted" and meta[r["task_id"]]["phase"] == "transfer")
    slot = (base["participant"], base["period"], base["task_id"], 1)
    index, issues, _ = event_index([base, dict(base)], meta, allocation)
    assert index[slot] == base and issues["duplicate_retransmissions"] == 1
    changed = {**base, "event_id": "other", "answer": "改写的答案"}
    index, issues, blocked = event_index([base, changed], meta, allocation)
    assert slot not in index and slot in blocked and issues["conflicting_slots"] == 1
    index, issues, blocked = event_index([base, {**base, "answer": "改写的答案"}], meta, allocation)
    assert slot not in index and slot in blocked and issues["conflicting_ids"] == 1
    retry = {**base, "event_id": "retry", "attempt": 2, "assistance": "solution"}
    index, _, _ = event_index([base, retry], meta, allocation)
    assert index[slot] == base and index[slot[:-1] + (2,)]["assistance"] == "solution"
    for patch in ({"started_at": "2020-01-01T10:00:00+08:00"}, {"elapsed_s": True},
                  {"elapsed_s": 181}, {"status": []}, {"answer": 4}, {"assistance": "unknown"}):
        index, issues, blocked = event_index([{**base, **patch}], meta, allocation)
        assert slot not in index and slot in blocked and issues["invalid_rows"] == 1
    _, issues, _ = event_index([{**base, "participant": "someone"}, {**base, "task_id": "unknown"}], meta, allocation)
    assert issues["conflicting_ids"] == 1
    allocation_a = next((p, x) for p, x in assignments(ALLOCATION_SEED).items() if x["sequence"][0] == "A")
    participant, assigned = allocation_a
    form = assigned["forms"][0]
    task = next(task_id for task_id, info in meta.items() if info["phase"] == "practice" and info["form"] == form)
    practice = next(r for r in rows if r["participant"] == participant and r["period"] == 1 and r["task_id"] == task and r["attempt"] == 1)
    invalid_exposure = {**practice, "assistance": "none"}
    index, issues, blocked = event_index([invalid_exposure], meta, assignments(ALLOCATION_SEED))
    slot = (participant, 1, task, 1)
    assert slot not in index and slot in blocked and issues["invalid_rows"] == 1


def test_windows_use_start_date_and_require_explicit_utc_offset(data, rows):
    _, meta, _, _, _ = data
    allocation = assignments(ALLOCATION_SEED)
    shifted = __import__("datetime").date(2030, 6, 1)
    row = next(r for r in rows if r["status"] == "submitted")
    info = meta[row["task_id"]]
    original = __import__("datetime").datetime.fromisoformat(row["started_at"])
    delta = shifted - __import__("datetime").date(2026, 1, 5)
    updated = {**row, "started_at": (original + __import__("datetime").timedelta(days=delta.days)).isoformat()}
    index, _, _ = event_index([updated], meta, allocation, shifted)
    assert (updated["participant"], updated["period"], updated["task_id"], 1) in index
    wrong_zone = {**updated, "started_at": updated["started_at"].replace("+08:00", "+00:00")}
    index, issues, blocked = event_index([wrong_zone], meta, allocation, shifted)
    slot = (updated["participant"], updated["period"], updated["task_id"], 1)
    assert slot not in index and slot in blocked and issues["invalid_rows"] == 1


def test_review_blinding_binding_disagreement_and_missing(data, rows, tmp_path):
    tasks, meta, keys, _, _ = data
    allocation = assignments(ALLOCATION_SEED)
    packet, link, guide, _ = packet_binding(rows, BLIND_SEED, allocation, tasks, meta, keys)
    assert packet and len(packet) == len(guide) == len(link["links"])
    assert all(set(row) == {"blind_id", "prompt", "answer", "explanation", "correct", "evidence", "note"} for row in packet)
    assert all(row["correct"] == row["evidence"] == "" for row in packet)
    assert packet_binding(rows, BLIND_SEED, allocation, tasks, meta, keys)[1] == link
    assert packet_binding(rows, BLIND_SEED + 1, allocation, tasks, meta, keys)[1]["links"] != link["links"]
    write_blind(rows, BLIND_SEED, allocation, data, tmp_path / "blind")
    a = read_csv(tmp_path / "blind/review-a.csv")
    b = read_csv(tmp_path / "blind/review-b.csv")
    assert not ({"correct_answer", "key_errors", "redo_id"} & set(a[0]))
    guide = read_json(tmp_path / "blind/review-guide.json")
    assert all("answer" in item and "key_errors" in item for item in guide.values())
    assert [r["blind_id"] for r in a] != [r["blind_id"] for r in b]
    for row in a + b:
        row.update(correct="1", evidence="1")
    blind = a[0]["blind_id"]
    next(r for r in b if r["blind_id"] == blind)["evidence"] = "0"
    rated, conflicts, _ = decisions(packet, link, a, b, [])
    slot = tuple(link["links"][blind])
    assert rated[slot]["state"] == "disputed" and conflicts[0]["resolved"] is False
    adjud = [{"blind_id": blind, "correct": "1", "evidence": "0", "reason": "合成裁决依据不足"}]
    rated, conflicts, _ = decisions(packet, link, a, b, adjud)
    assert rated[slot] == {"state": "adjudicated", "correct": True, "evidence": False}
    assert conflicts[0]["adjudication"]["reason"]
    rated, _, issues = decisions(packet, link, a[1:] + [a[1]], b, adjud)
    assert rated[slot]["state"] == "pending" and issues["a_missing"] == issues["a_duplicate"] == 1
    tampered = copy.deepcopy(a)
    tampered[0]["answer"] += "改写"
    with pytest.raises(ValueError, match="content"):
        decisions(packet, link, tampered, b, [])
    changed_link = copy.deepcopy(link)
    changed_link["links"][blind][0] = "P99"
    with pytest.raises(ValueError, match="link"):
        report(rows, ALLOCATION_SEED, BLIND_SEED, changed_link, a, b, [], data)
    with pytest.raises(ValueError, match="link"):
        report(rows + [rows[0]], ALLOCATION_SEED, BLIND_SEED, link, a, b, [], data)


def test_missing_assistance_and_empty_evidence_cannot_pass():
    good = {"status": "submitted", "assistance": "none", "explanation": "依据"}
    yes = {"state": "agreed", "correct": True, "evidence": True}
    assert outcome(good, yes) == "independent_correct"
    assert outcome({**good, "assistance": "hint"}, yes) == "assisted_correct"
    assert outcome({**good, "explanation": ""}, yes) == "failed"
    assert outcome(good, {"state": "pending"}) == "pending"
    assert outcome(good, {"state": "disputed"}) == "disputed"
    assert outcome(None, yes) == "missing"
    assert outcome({"status": "absent"}, yes) == "absent"
    assert outcome({"status": "timeout"}, yes) == "timeout"
    assert outcome({"status": "failed"}, yes) == "failed"


def test_full_cli_demo_replay_and_fixed_denominators(tmp_path, data, rows):
    root = HERE.parents[1]
    env = os.environ.copy()
    env.update(PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", PYTHONPATH=os.pathsep.join((str(root / "services/coach"), str(root))))
    def cli(*args):
        return subprocess.run([sys.executable, "-m", "experiments.transfer35.cli", *map(str, args)],
                              cwd=root, env=env, capture_output=True, text=True, encoding="utf-8")
    first, second = tmp_path / "one", tmp_path / "two"
    for path in (first, second):
        result = cli("demo", "--out", path)
        assert result.returncode == 0, result.stderr
    assert (first / "summary.json").read_bytes() == (second / "summary.json").read_bytes()
    summary = read_json(first / "summary.json")
    assert summary["source"] == "synthetic_fixture_only" and summary["sequence_counts"] == {"AB": 6, "BA": 6}
    assert summary["no_transfer_contact_periods"] >= 1 and summary["excluded_redo_or_repeat_rows"] > 0
    full = read_json(first / "report.json")
    assert full["redo_summary"]["assigned"] == 216
    assert full["redo_summary"]["outcomes"].get("missing", 0) > 0
    assert full["retry_summary"]["unique_retry_rows"] > 0
    result = cli("score", "--events", first / "events.jsonl", "--link", first / "blind/review-link.json",
                 "--review-a", first / "blind/review-a.csv", "--review-b", first / "blind/review-b.csv",
                 "--adjudications", first / "blind/adjudications.csv", "--out", first / "rescored.json")
    assert result.returncode == 0, result.stderr
    scored = read_json(first / "rescored.json")
    assert len(scored["person_period_phase"]) == 72 and len(scored["person_scene_phase"]) == 216
    assert all(p["assigned"] == 9 for p in scored["person_period_phase"])
    assert all(p["assigned"] == 3 for p in scored["person_scene_phase"])
    assert len(scored["review_conflicts"]) > 0 and all(c["resolved"] for c in scored["review_conflicts"])
    assert cli("demo", "--out", first).returncode == 2
    shifted = tmp_path / "shifted"
    shifted_run = cli("demo", "--out", shifted, "--start-date", "2030-06-01")
    assert shifted_run.returncode == 0, shifted_run.stderr
    assert read_json(shifted / "report.json")["start_date"] == "2030-06-01"


def test_cli_blind_reports_malformed_rows_without_losing_valid_events(tmp_path, data):
    root = HERE.parents[1]
    env = os.environ.copy()
    env.update(PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", PYTHONPATH=os.pathsep.join((str(root / "services/coach"), str(root))))
    rows, _ = simulate.generate(data, ALLOCATION_SEED)
    events = tmp_path / "events.jsonl"
    events.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows) + "not-json\n", encoding="utf-8")
    out = tmp_path / "blind"
    result = subprocess.run([sys.executable, "-m", "experiments.transfer35.cli", "blind", "--events", str(events),
                             "--out", str(out)], cwd=root, env=env, capture_output=True, text=True, encoding="utf-8")
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["malformed_json_lines_omitted"] == 1
    assert len(read_csv(out / "review-a.csv")) > 0


def test_redo_and_missing_do_not_raise_rate(data, rows):
    tasks, meta, keys, _, _ = data
    allocation = assignments(ALLOCATION_SEED)
    packet, link, _, _ = packet_binding(rows, BLIND_SEED, allocation, tasks, meta, keys)
    rated = [{**r, "correct": "1", "evidence": "1"} for r in packet]
    before = report(rows, ALLOCATION_SEED, BLIND_SEED, link, rated, rated, [], data)
    original = next(r for r in rows if r["status"] == "submitted" and r["attempt"] == 1 and meta[r["task_id"]]["phase"] == "transfer")
    removed = [r for r in rows if not (r["participant"] == original["participant"] and r["period"] == original["period"]
                                      and r["task_id"] == original["task_id"] and r["attempt"] == 1)]
    packet, link, _, _ = packet_binding(removed, BLIND_SEED, allocation, tasks, meta, keys)
    rated = [{**r, "correct": "1", "evidence": "1"} for r in packet]
    after = report(removed, ALLOCATION_SEED, BLIND_SEED, link, rated, rated, [], data)
    assert sum(x["independent_correct"] for x in after["person_period_phase"]) < sum(x["independent_correct"] for x in before["person_period_phase"])
    assert sum(x["assigned"] for x in after["person_period_phase"]) == 648


def test_redo_and_retry_rows_never_increase_primary_independent_count(data, rows):
    tasks, meta, keys, _, _ = data
    allocation = assignments(ALLOCATION_SEED)
    primary_only = [r for r in rows if r["attempt"] == 1 and meta[r["task_id"]]["phase"] in PHASES]
    _, link_primary, _, _ = packet_binding(primary_only, BLIND_SEED, allocation, tasks, meta, keys)
    packet, _, _, _ = packet_binding(primary_only, BLIND_SEED, allocation, tasks, meta, keys)
    reviews = [{**r, "correct": "1", "evidence": "1"} for r in packet]
    base = report(primary_only, ALLOCATION_SEED, BLIND_SEED, link_primary, reviews, reviews, [], data)
    _, link_all, _, _ = packet_binding(rows, BLIND_SEED, allocation, tasks, meta, keys)
    expanded = report(rows, ALLOCATION_SEED, BLIND_SEED, link_all, reviews, reviews, [], data)
    assert [x["independent_correct"] for x in base["person_period_phase"]] == [x["independent_correct"] for x in expanded["person_period_phase"]]
    assert [x["assigned"] for x in expanded["person_period_phase"]] == [9] * 72
    assert expanded["excluded_redo_or_repeat_rows"] > 0
    assert expanded["redo_summary"]["assigned"] == 216
