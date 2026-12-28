"""Generate synthetic pipeline fixtures with known labels, never model output."""

import random
from datetime import datetime, time, timedelta

from .study import LOCAL, LIMIT, PHASES, assignments, period_day, write_csv, write_json, write_jsonl, write_blind, report, read_csv


def generate(data, seed, start_date=None):
    _, meta, keys, _, cells = data
    rng = random.Random(seed + 1)
    rows, labels = [], {}
    for participant, assignment in assignments(seed).items():
        for period in (1, 2):
            form = assignment["forms"][period - 1]
            condition = assignment["sequence"][period - 1]
            day = period_day(period, start_date) if start_date else period_day(period)
            for (block, f, phase), task in sorted(cells.items()):
                if f != form or phase not in PHASES:
                    continue
                hour = {"pre": 9, "practice": 10, "transfer": 10}[phase]
                day_offset = 1 if phase == "transfer" else 0
                minute = int(block[1:]) * 5
                stamp = datetime.combine(day + timedelta(days=day_offset), time(hour), LOCAL) + timedelta(minutes=minute)
                event_id = f"E-{participant}-{period}-{task}-1"
                status = rng.choices(("submitted", "absent", "timeout", "failed"), (87, 5, 4, 4))[0]
                # A predeclared missing-follow-up fixture exercises the loss rule.
                if participant == "P12" and period == 2 and phase == "transfer":
                    status = "absent"
                assisted = (phase == "practice" and condition == "A") or rng.random() < 0.09
                assistance = "hint" if assisted and status != "absent" else "none"
                good = rng.random() < (0.68 if phase == "pre" else 0.76)
                evidence = good or rng.random() < 0.45
                elapsed = None if status == "absent" else LIMIT if status == "timeout" else rng.randint(40, 170)
                answer = keys[task]["answer"] if good else "我暂时不能确定。"
                explanation = keys[task]["independent_evidence"] if evidence else "没有写出判断依据。"
                if status != "submitted":
                    answer, explanation = "", ""
                row = {"event_id": event_id, "participant": participant, "period": period, "task_id": task,
                       "attempt": 1, "status": status, "assistance": assistance, "started_at": stamp.isoformat(),
                       "elapsed_s": elapsed, "answer": answer, "explanation": explanation}
                rows.append(row)
                labels[event_id] = ("1" if good else "0", "1" if evidence else "0")
                if rng.random() < 0.06:
                    rows.append(dict(row))  # identical retransmission
                if status == "submitted" and not good and rng.random() < 0.35:
                    rows.append({**row, "event_id": event_id + "-retry", "attempt": 2, "assistance": "solution",
                                 "answer": keys[task]["answer"], "explanation": keys[task]["independent_evidence"]})
            # A separate redo question after the transfer window, kept outside the primary metric.
            for (block, f, phase), task in sorted(cells.items()):
                if f == form and phase == "redo" and rng.random() < 0.15:
                    stamp = datetime.combine(day + timedelta(days=1), time(22), LOCAL) + timedelta(minutes=int(block[1:]) * 4)
                    rows.append({"event_id": f"R-{participant}-{period}-{task}", "participant": participant,
                                 "period": period, "task_id": task, "attempt": 1, "status": "submitted",
                                 "assistance": "solution", "started_at": stamp.isoformat(), "elapsed_s": 75,
                                 "answer": keys[task]["answer"], "explanation": keys[task]["independent_evidence"]})
    return rows, labels


def demo(data, seed, blind_seed, out, start_date=None):
    from pathlib import Path
    out = Path(out)
    if out.exists() and any(out.iterdir()):
        raise ValueError("output directory must be empty")
    out.mkdir(parents=True, exist_ok=True)
    rows, labels = generate(data, seed, start_date)
    write_jsonl(out / "events.jsonl", rows)
    allocation = assignments(seed)
    write_json(out / "allocation-private.json", allocation)
    write_blind(rows, blind_seed, allocation, data, out / "blind", start_date=start_date) if start_date else write_blind(rows, blind_seed, allocation, data, out / "blind")
    link = __import__("json").loads((out / "blind/review-link.json").read_text(encoding="utf-8"))
    by_slot = {(r["participant"], r["period"], r["task_id"], r["attempt"]): r for r in rows}
    for reviewer in ("a", "b"):
        path = out / f"blind/review-{reviewer}.csv"
        review = read_csv(path)
        for row in review:
            event = by_slot[tuple(link["links"][row["blind_id"]])]
            correct, evidence = labels[event["event_id"]]
            # Deterministic disagreements exercise adjudication, not human ratings.
            if reviewer == "b" and int(row["blind_id"][1:5], 16) % 31 == 0:
                correct = "1" if correct == "0" else "0"
            row.update(correct=correct, evidence=evidence, note="synthetic fixture")
        write_csv(path, review)
    a, b = read_csv(out / "blind/review-a.csv"), read_csv(out / "blind/review-b.csv")
    b_by_id = {r["blind_id"]: r for r in b}
    resolutions = []
    for row in a:
        other = b_by_id[row["blind_id"]]
        if (row["correct"], row["evidence"]) != (other["correct"], other["evidence"]):
            resolutions.append({"blind_id": row["blind_id"], "correct": row["correct"], "evidence": row["evidence"],
                                "reason": "synthetic fixture uses the generated label"})
    write_csv(out / "blind/adjudications.csv", resolutions, ("blind_id", "correct", "evidence", "reason"))
    result = report(rows, seed, blind_seed, link, a, b, resolutions, data)
    result["source"] = "synthetic_fixture_only"
    write_json(out / "report.json", result)
    return result
