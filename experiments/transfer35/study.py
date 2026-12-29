"""Offline study design, event validation and descriptive accounting. No network or model calls."""

from __future__ import annotations

import csv
import hashlib
import json
import random
from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from statistics import mean, median

HERE = Path(__file__).resolve().parent
SCENES = ("答辩", "论文读图", "节拍")
PHASES = ("pre", "practice", "transfer")
LOCAL = timezone(timedelta(hours=8))
START = date(2026, 1, 5)
LIMIT = 180
FROZEN_FILES = ("tasks.jsonl", "keys.json", "design.json", "protocol.json", "matching.json")
EVENT_FIELDS = {"event_id", "participant", "period", "task_id", "attempt", "status", "assistance",
                "started_at", "elapsed_s", "answer", "explanation"}
REVIEW_FIELDS = ("blind_id", "prompt", "answer", "explanation", "correct", "evidence", "note", "sheet_id")


def canonical(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def file_digest(path):
    return digest(Path(path).read_bytes())


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes((json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8"))


def write_jsonl(path, rows):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"".join(canonical(row) for row in rows))


def load_frozen(root=HERE):
    root = Path(root)
    manifest = read_json(root / "freeze.json")
    hashes = manifest.get("sha256") if isinstance(manifest, dict) else None
    if manifest.get("version") != "transfer35-v1" or not isinstance(hashes, dict) or any(
        hashes.get(name) != file_digest(root / name) for name in FROZEN_FILES
    ):
        raise ValueError("frozen material digest mismatch")
    rows = [json.loads(line) for line in (root / "tasks.jsonl").read_text(encoding="utf-8").splitlines()]
    tasks = {row["id"]: row for row in rows}
    design = read_json(root / "design.json")["items"]
    keys = read_json(root / "keys.json")["items"]
    matching = read_json(root / "matching.json")["blocks"]
    meta = {row["id"]: row for row in design}
    answers = {row["id"]: row for row in keys}
    if len(rows) != 72 or len(tasks) != 72 or len(meta) != 72 or len(answers) != 72 or set(tasks) != set(meta) or set(tasks) != set(answers):
        raise ValueError("expected 72 unique tasks, design rows and keys")
    if any(set(row) != {"id", "prompt"} or not isinstance(row["prompt"], str) or not row["prompt"].strip() for row in rows):
        raise ValueError("task sheet must contain only id and prompt")
    cells = {}
    for row in design:
        cell = (row["block"], row["form"], row["phase"])
        if cell in cells or row["scene"] not in SCENES or row["form"] not in ("X", "Y") or row["phase"] not in (*PHASES, "redo"):
            raise ValueError("invalid or duplicate design cell")
        cells[cell] = row["id"]
        key = answers[row["id"]]
        if not all(key.get(field) for field in ("answer", "independent_evidence", "help_boundary", "key_errors", "acceptable_explanations")):
            raise ValueError("incomplete answer key")
    blocks = {row["block"] for row in design}
    if len(blocks) != 9 or any((block, form, phase) not in cells for block in blocks for form in ("X", "Y") for phase in (*PHASES, "redo")):
        raise ValueError("incomplete parallel forms")
    if set(matching) != blocks:
        raise ValueError("parallel-form matching manifest differs from design")
    for block, specification in matching.items():
        if specification.get("difficulty_band") != "same block and form pair" or not specification.get("matching_basis"):
            raise ValueError("missing parallel-form difficulty description")
        for form in ("X", "Y"):
            for phase in (*PHASES, "redo"):
                if specification.get("forms", {}).get(form, {}).get(phase) != cells[block, form, phase]:
                    raise ValueError("parallel-form manifest task mapping mismatch")
    for block in blocks:
        for form in ("X", "Y"):
            redo = cells[block, form, "redo"]
            for phase in PHASES:
                if answers[cells[block, form, phase]]["redo_id"] != redo:
                    raise ValueError("redo must be a separate task in the same block and form")
    if Counter(row["scene"] for row in design) != Counter({s: 24 for s in SCENES}):
        raise ValueError("scene quota mismatch")
    return tasks, meta, answers, read_json(root / "protocol.json"), cells


def assignments(seed):
    """Six per sequence and three per sequence/form order, without personal information."""
    rng = random.Random(seed)
    orders = [(sequence, forms) for sequence in ("AB", "BA") for forms in ("XY", "YX") for _ in range(3)]
    rng.shuffle(orders)
    return {f"P{i:02d}": {"sequence": sequence, "forms": forms} for i, (sequence, forms) in enumerate(orders, 1)}


def period_day(period, start_date=START):
    return start_date + timedelta(days=(period - 1) * 4)


def in_window(stamp, period, phase, start_date=START):
    day = period_day(period, start_date)
    if phase == "pre":
        lo, hi = datetime.combine(day, time(9), LOCAL), datetime.combine(day, time(10), LOCAL)
    elif phase == "practice":
        lo, hi = datetime.combine(day, time(10), LOCAL), datetime.combine(day, time(11), LOCAL)
    elif phase == "transfer":
        day += timedelta(days=1)
        lo, hi = datetime.combine(day, time(9), LOCAL), datetime.combine(day, time(21), LOCAL)
    else:
        day += timedelta(days=1)
        lo, hi = datetime.combine(day, time(21), LOCAL), datetime.combine(day + timedelta(days=1), time(9), LOCAL)
    return lo <= stamp < hi and stamp + timedelta(seconds=LIMIT) <= hi


def event_index(rows, meta, allocation, start_date=START):
    """Quarantine conflicting IDs and slots. Identical retransmissions are idempotent."""
    counts = Counter()
    by_id = defaultdict(list)
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("event_id"), str) or not row["event_id"]:
            counts["invalid_rows"] += 1
            continue
        by_id[row["event_id"]].append(row)
    unique = []
    blocked = set()
    for group in by_id.values():
        fingerprints = {canonical(row) for row in group}
        if len(fingerprints) > 1:
            counts["conflicting_ids"] += 1
            for row in group:
                if isinstance(row.get("participant"), str) and type(row.get("period")) is int and isinstance(row.get("task_id"), str) and type(row.get("attempt")) is int:
                    blocked.add((row["participant"], row["period"], row["task_id"], row["attempt"]))
            continue
        counts["duplicate_retransmissions"] += len(group) - 1
        unique.append(group[0])
    slots = defaultdict(list)
    for row in unique:
        p, period, task, attempt = (row.get(k) for k in ("participant", "period", "task_id", "attempt"))
        if not isinstance(p, str) or p not in allocation or type(period) is not int or period not in (1, 2) or not isinstance(task, str) or task not in meta or type(attempt) is not int or attempt < 1:
            counts["invalid_rows"] += 1
            continue
        slot = (p, period, task, attempt)
        info = meta[task]
        try:
            stamp = datetime.fromisoformat(row["started_at"])
            elapsed = row["elapsed_s"]
            status = row["status"]
            valid = (set(row) == EVENT_FIELDS and stamp.utcoffset() == LOCAL.utcoffset(stamp)
                     and info["form"] == allocation[p]["forms"][period - 1]
                     and status in ("submitted", "absent", "timeout", "failed")
                     and row["assistance"] in ("none", "hint", "solution")
                     and isinstance(row["answer"], str) and isinstance(row["explanation"], str)
                     and in_window(stamp, period, info["phase"], start_date))
            assigned_condition = allocation[p]["sequence"][period - 1]
            if info["phase"] == "practice" and assigned_condition == "A" and attempt == 1 and status != "absent":
                valid = valid and row["assistance"] == "hint"
            if status == "absent":
                valid = (valid and elapsed is None and row["assistance"] == "none"
                         and not row["answer"] and not row["explanation"])
            else:
                valid = valid and type(elapsed) is int and 0 <= elapsed <= LIMIT
                valid = valid and ((status == "timeout") == (elapsed == LIMIT))
                valid = valid and (status != "submitted" or bool(row["answer"].strip()))
        except (KeyError, TypeError, ValueError, OverflowError):
            valid = False
        if not valid:
            counts["invalid_rows"] += 1
            blocked.add(slot)
            continue
        slots[slot].append(row)
    indexed = {}
    for slot, group in slots.items():
        if len(group) != 1 or slot in blocked:
            counts["conflicting_slots"] += 1
            blocked.add(slot)
        else:
            indexed[slot] = group[0]
    return indexed, dict(counts), blocked


def read_events(path):
    rows = []
    malformed = 0
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        try:
            rows.append(json.loads(line))
        except (ValueError, RecursionError):
            malformed += 1
    return rows, malformed


def make_packet(rows, seed, allocation, tasks, meta, keys, start_date=START):
    indexed, issues, _ = event_index(rows, meta, allocation, start_date)
    selected = [(slot, row) for slot, row in sorted(indexed.items())
                if slot[3] == 1 and meta[slot[2]]["phase"] in PHASES and row["status"] == "submitted"]
    rng = random.Random(seed)
    rng.shuffle(selected)
    links, guide, packet = {}, {}, []
    for slot, row in selected:
        # Bind adjudications to the response as well as its random position. A new
        # answer under the same seed and packet size must not inherit a verdict.
        task = slot[2]
        nonce = f"{rng.getrandbits(128):032x}"
        binding = digest(canonical([nonce, row, tasks[task], keys[task]]))
        blind_id = f"R{nonce[:16]}{binding[:16]}"
        if blind_id in links:
            raise ValueError("blind id collision")
        links[blind_id] = list(slot)
        guide[blind_id] = {k: v for k, v in keys[task].items() if k not in ("id", "redo_id")}
        packet.append({"blind_id": blind_id, "prompt": tasks[task]["prompt"], "answer": row["answer"],
                       "explanation": row["explanation"], "correct": "", "evidence": "", "note": ""})
    return packet, links, guide, issues


def write_csv(path, rows, fields=REVIEW_FIELDS):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def read_csv(path, fields=REVIEW_FIELDS):
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if tuple(reader.fieldnames or ()) != fields:
            raise ValueError(f"{Path(path).name}: unexpected columns")
        return list(reader)


def packet_binding(rows, seed, allocation, tasks, meta, keys, root=HERE, start_date=START, source="offline_unverified"):
    if source not in ("offline_unverified", "synthetic_fixture_only"):
        raise ValueError("unexpected review packet source")
    packet, links, guide, issues = make_packet(rows, seed, allocation, tasks, meta, keys, start_date)
    link = {"version": 2, "source": source, "seed": seed, "events_sha256": digest(canonical(rows)),
            "allocation_sha256": digest(canonical(allocation)),
            "freeze_sha256": file_digest(Path(root) / "freeze.json"), "start_date": start_date.isoformat(), "links": links,
            "packet_sha256": digest(canonical(packet)), "guide_sha256": digest(canonical(guide))}
    return packet, link, guide, issues


def sheet_id(link, reviewer):
    """Bind a sheet to this packet and reviewer role, without a name or participant ID."""
    return digest(canonical([link, reviewer]))[:24]


def write_blind(rows, seed, allocation, data, out, root=HERE, start_date=START, source="offline_unverified"):
    tasks, meta, keys, _, _ = data
    packet, link, guide, issues = packet_binding(rows, seed, allocation, tasks, meta, keys, root, start_date, source)
    out = Path(out)
    for reviewer in ("a", "b"):
        token = sheet_id(link, reviewer)
        ordered = [{**row, "sheet_id": token} for row in packet]
        random.Random(f"{seed}:{reviewer}").shuffle(ordered)
        write_csv(out / f"review-{reviewer}.csv", ordered)
    write_json(out / "review-link.json", link)
    write_json(out / "review-guide.json", guide)
    write_csv(out / "adjudications.csv", [], ("blind_id", "correct", "evidence", "reason"))
    return {"review_rows": len(packet), "issues": issues}


def decisions(packet, link, reviews_a, reviews_b, adjudications):
    expected = {row["blind_id"]: row for row in packet}
    issues = Counter()

    def parse(rows, reviewer):
        grouped = defaultdict(list)
        token = sheet_id(link, reviewer)
        for row in rows:
            if row.get("sheet_id") != token:
                raise ValueError(f"wrong review sheet for reviewer {reviewer} or packet")
            blind = row.get("blind_id")
            if blind not in expected:
                issues[f"{reviewer}_unknown"] += 1
                continue
            if any(row.get(k) != expected[blind][k] for k in ("prompt", "answer", "explanation")):
                raise ValueError("review content differs from frozen packet")
            grouped[blind].append(row)
        result = {}
        for blind in expected:
            group = grouped[blind]
            if len(group) != 1:
                issues[f"{reviewer}_{'missing' if not group else 'duplicate'}"] += 1
                continue
            row = group[0]
            flags = (row.get("correct"), row.get("evidence"))
            if flags in (("0", "0"), ("0", "1"), ("1", "0"), ("1", "1")):
                result[blind] = flags
            elif flags == ("", ""):
                issues[f"{reviewer}_unrated"] += 1
            else:
                issues[f"{reviewer}_invalid"] += 1
        return result

    a, b = parse(reviews_a, "a"), parse(reviews_b, "b")
    adjud = defaultdict(list)
    for row in adjudications:
        blind = row.get("blind_id")
        if blind not in expected:
            issues["adjudication_unknown"] += 1
        else:
            adjud[blind].append(row)
    results = {}
    conflicts = []
    for blind in expected:
        if blind not in a or blind not in b:
            results[tuple(link["links"][blind])] = {"state": "pending"}
            continue
        if a[blind] == b[blind]:
            flags, state = a[blind], "agreed"
        else:
            resolution = adjud[blind]
            valid = (len(resolution) == 1 and resolution[0].get("correct") in ("0", "1")
                     and resolution[0].get("evidence") in ("0", "1")
                     and isinstance(resolution[0].get("reason"), str) and bool(resolution[0]["reason"].strip()))
            conflicts.append({"blind_id": blind, "review_a": list(a[blind]), "review_b": list(b[blind]),
                              "resolved": valid, "adjudication": resolution[0] if valid else None})
            if not valid:
                results[tuple(link["links"][blind])] = {"state": "disputed"}
                continue
            flags, state = (resolution[0]["correct"], resolution[0]["evidence"]), "adjudicated"
        results[tuple(link["links"][blind])] = {"state": state, "correct": flags[0] == "1", "evidence": flags[1] == "1"}
    return results, conflicts, dict(issues)


def outcome(row, review):
    if row is None:
        return "missing"
    if row["status"] != "submitted":
        return row["status"]
    if review.get("state") in (None, "pending", "disputed"):
        return "disputed" if review.get("state") == "disputed" else "pending"
    correct = review.get("correct") and review.get("evidence") and bool(row["explanation"].strip())
    if row["assistance"] != "none":
        return "assisted_correct" if correct else "assisted_incorrect"
    return "independent_correct" if correct else "failed"


def summarize(records):
    counts = Counter(record["outcome"] for record in records)
    times = [r["elapsed_s"] for r in records if r["elapsed_s"] is not None and r["outcome"] != "timeout"]
    assisted = sum(r["assistance"] in ("hint", "solution") and r["outcome"] not in ("missing", "invalid", "absent") for r in records)
    n = len(records)
    return {"assigned": n, "independent_correct": counts["independent_correct"],
            "independent_rate": counts["independent_correct"] / n if n else None,
            "assisted": assisted, "assisted_rate": assisted / n if n else None,
            "elapsed_n": len(times), "mean_seconds": round(mean(times), 2) if times else None,
            "median_seconds": median(times) if times else None, "outcomes": dict(sorted(counts.items()))}


def report(rows, seed, packet_seed, link, reviews_a, reviews_b, adjudications, data, root=HERE, malformed=0):
    tasks, meta, keys, _, cells = data
    allocation = assignments(seed)
    start_date = date.fromisoformat(link.get("start_date", START.isoformat()))
    packet, expected_link, _, _ = packet_binding(rows, packet_seed, allocation, tasks, meta, keys, root, start_date,
                                                 link.get("source"))
    if link != expected_link:
        raise ValueError("review link does not match frozen material, events and seed")
    rated, conflicts, review_issues = decisions(packet, link, reviews_a, reviews_b, adjudications)
    indexed, event_issues, blocked = event_index(rows, meta, allocation, start_date)
    redo_records = []
    for participant, assignment in allocation.items():
        for period in (1, 2):
            form = assignment["forms"][period - 1]
            for (block, task_form, phase), task in sorted(cells.items()):
                if task_form != form or phase != "redo":
                    continue
                row = indexed.get((participant, period, task, 1))
                redo_records.append({"participant": participant, "period": period, "condition": assignment["sequence"][period - 1],
                                     "scene": meta[task]["scene"], "task_id": task,
                                     "outcome": "invalid" if (participant, period, task, 1) in blocked else (row["status"] if row else "missing"),
                                     "assistance": row["assistance"] if row else None,
                                     "elapsed_s": row["elapsed_s"] if row else None})
    retry_records = [{"participant": slot[0], "period": slot[1], "task_id": slot[2], "phase": meta[slot[2]]["phase"],
                      "status": row["status"], "assistance": row["assistance"], "elapsed_s": row["elapsed_s"]}
                     for slot, row in indexed.items() if slot[3] > 1]
    records = []
    for participant, assignment in allocation.items():
        for period in (1, 2):
            form = assignment["forms"][period - 1]
            for (block, task_form, phase), task in sorted(cells.items()):
                if task_form != form or phase not in PHASES:
                    continue
                slot = (participant, period, task, 1)
                row = indexed.get(slot)
                invalid = slot in blocked
                state = "invalid" if invalid else outcome(row, rated.get(slot, {}))
                records.append({"participant": participant, "period": period, "condition": assignment["sequence"][period - 1],
                                "sequence": assignment["sequence"], "scene": meta[task]["scene"], "phase": phase,
                                "task_id": task, "outcome": state, "assistance": row["assistance"] if row else None,
                                "elapsed_s": row["elapsed_s"] if row else None})
    # Distinct IDs in a slot also invalidate it even when the conflicting ID was otherwise valid.
    # Missing slots are retained in every denominator.
    persons = []
    for p in allocation:
        for period in (1, 2):
            for phase in PHASES:
                selected = [r for r in records if r["participant"] == p and r["period"] == period and r["phase"] == phase]
                persons.append({"participant": p, "period": period, "phase": phase, "sequence": allocation[p]["sequence"],
                                "condition": allocation[p]["sequence"][period - 1], **summarize(selected)})
    person_scenes = []
    for person in persons:
        for scene in SCENES:
            selected = [r for r in records if r["participant"] == person["participant"] and r["period"] == person["period"]
                        and r["phase"] == person["phase"] and r["scene"] == scene]
            person_scenes.append({k: person[k] for k in ("participant", "period", "phase", "sequence", "condition")}
                                 | {"scene": scene, **summarize(selected)})
    groups = []
    for phase in PHASES:
        for period in (1, 2):
            for scene in (*SCENES, "all"):
                for condition in ("A", "B", "all"):
                    selected = [r for r in records if r["phase"] == phase and r["period"] == period
                                and (scene == "all" or r["scene"] == scene) and (condition == "all" or r["condition"] == condition)]
                    if selected:
                        groups.append({"phase": phase, "period": period, "scene": scene, "condition": condition, **summarize(selected)})
    transfer_people = [p for p in persons if p["phase"] == "transfer"]
    # A retry proves contact, even though it cannot fill a missing first response.
    contacts = {(p, period) for (p, period, task, _), row in indexed.items()
                if meta[task]["phase"] == "transfer" and row["status"] != "absent"}
    uncertain = {(p, period) for p, period, task, _ in blocked
                 if task in meta and meta[task]["phase"] == "transfer"}
    loss = []
    for person in transfer_people:
        pair = (person["participant"], person["period"])
        no_contact = pair not in contacts
        loss.append({"participant": pair[0], "period": pair[1],
                     "no_transfer_contact": None if no_contact and pair in uncertain else no_contact})
    paired = []
    for p in allocation:
        per = [x for x in transfer_people if x["participant"] == p]
        rates = {x["condition"]: x["independent_rate"] for x in per}
        paired.append({"participant": p, "B_minus_A": round(rates["B"] - rates["A"], 6)})
    order_summary = []
    for sequence in ("AB", "BA"):
        for period in (1, 2):
            people = [p for p in transfer_people if p["sequence"] == sequence and p["period"] == period]
            order_summary.append({"sequence": sequence, "period": period, "people": len(people),
                                  "mean_person_independent_rate": mean(p["independent_rate"] for p in people),
                                  "mean_person_assisted_rate": mean(p["assisted_rate"] for p in people)})
    return {"mode": "synthetic_or_offline_descriptive", "source": link["source"],
            "allocation_seed": seed, "blind_seed": packet_seed,
            "start_date": start_date.isoformat(),
            "freeze_sha256": expected_link["freeze_sha256"], "participants": len(allocation),
            "sequence_counts": dict(Counter(x["sequence"] for x in allocation.values())),
            "event_issues": {**event_issues, "malformed_json_lines": malformed}, "review_issues": review_issues,
            "review_conflicts": conflicts, "person_period_phase": persons, "person_scene_phase": person_scenes,
            "groups": groups, "sequence_transfer": order_summary,
            "redo_summary": {"assigned": len(redo_records), "outcomes": dict(sorted(Counter(r["outcome"] for r in redo_records).items())),
                             "assisted": sum(r["assistance"] in ("hint", "solution") for r in redo_records),
                             "records": redo_records},
            "retry_summary": {"unique_retry_rows": len(retry_records), "outcomes": dict(sorted(Counter(r["status"] for r in retry_records).items())),
                              "assisted": sum(r["assistance"] in ("hint", "solution") for r in retry_records),
                              "records": retry_records},
            "transfer_contact": loss, "paired_transfer_difference": paired,
            "excluded_redo_or_repeat_rows": sum(1 for slot in indexed if slot[3] != 1 or meta[slot[2]]["phase"] == "redo"),
            "limitations": "Descriptive only. Missing and pending remain in assigned denominators. No real learning effect is measured."}
