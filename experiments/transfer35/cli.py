"""Command line for frozen offline transfer materials and synthetic checks."""

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from . import simulate
from .study import (assignments, load_frozen, read_csv, read_events, read_json, report,
                    write_blind, write_json, write_jsonl)

ALLOCATION_SEED = 350032
BLIND_SEED = 350033
ADJ_FIELDS = ("blind_id", "correct", "evidence", "reason")


def empty_directory(path):
    path = Path(path)
    if path.exists() and any(path.iterdir()):
        raise ValueError("output directory must be empty")
    path.mkdir(parents=True, exist_ok=True)
    return path


def compact(result):
    groups = [g for g in result["groups"] if g["phase"] == "transfer" and g["condition"] in ("A", "B") and g["scene"] == "all"]
    return {"source": result.get("source", "offline"), "allocation_seed": result["allocation_seed"],
            "blind_seed": result["blind_seed"], "participants": result["participants"],
            "sequence_counts": result["sequence_counts"], "transfer_groups": groups,
            "no_transfer_contact_periods": sum(x["no_transfer_contact"] is True for x in result["transfer_contact"]),
            "unknown_transfer_contact_periods": sum(x["no_transfer_contact"] is None for x in result["transfer_contact"]),
            "redo_summary": {k: v for k, v in result["redo_summary"].items() if k != "records"},
            "retry_summary": {k: v for k, v in result["retry_summary"].items() if k != "records"},
            "excluded_redo_or_repeat_rows": result["excluded_redo_or_repeat_rows"],
            "review_conflicts": len(result["review_conflicts"]), "event_issues": result["event_issues"]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("validate")
    for name in ("simulate", "demo"):
        sub = commands.add_parser(name)
        sub.add_argument("--out", type=Path, required=True)
        sub.add_argument("--allocation-seed", type=int, default=ALLOCATION_SEED)
        sub.add_argument("--start-date", type=date.fromisoformat, default=date(2026, 1, 5))
        if name == "demo":
            sub.add_argument("--blind-seed", type=int, default=BLIND_SEED)
    blind = commands.add_parser("blind")
    blind.add_argument("--events", type=Path, required=True)
    blind.add_argument("--out", type=Path, required=True)
    blind.add_argument("--allocation-seed", type=int, default=ALLOCATION_SEED)
    blind.add_argument("--blind-seed", type=int, default=BLIND_SEED)
    blind.add_argument("--start-date", type=date.fromisoformat, default=date(2026, 1, 5))
    score = commands.add_parser("score")
    for name in ("events", "link", "review-a", "review-b", "adjudications", "out"):
        score.add_argument("--" + name, type=Path, required=True)
    score.add_argument("--allocation-seed", type=int, default=ALLOCATION_SEED)
    score.add_argument("--start-date", type=date.fromisoformat, default=None)
    args = parser.parse_args(argv)
    try:
        data = load_frozen()
        if args.command == "validate":
            result = {"ok": True, "tasks": len(data[0]), "primary_tasks": 54, "redo_tasks": 18,
                      "scenes": ["答辩", "论文读图", "节拍"]}
        elif args.command == "simulate":
            out = empty_directory(args.out)
            rows, _ = simulate.generate(data, args.allocation_seed, args.start_date)
            write_jsonl(out / "events.jsonl", rows)
            write_json(out / "allocation-private.json", assignments(args.allocation_seed))
            result = {"source": "synthetic", "event_rows": len(rows), "out": str(out)}
        elif args.command == "demo":
            out = empty_directory(args.out)
            report_data = simulate.demo(data, args.allocation_seed, args.blind_seed, out, args.start_date)
            result = compact(report_data)
            write_json(out / "summary.json", result)
        elif args.command == "blind":
            rows, malformed = read_events(args.events)
            out = empty_directory(args.out)
            result = write_blind(rows, args.blind_seed, assignments(args.allocation_seed), data, out, start_date=args.start_date)
            result["malformed_json_lines_omitted"] = malformed
        else:
            if args.out.exists():
                raise ValueError("report output already exists")
            rows, malformed = read_events(args.events)
            link = read_json(args.link)
            if args.start_date and args.start_date.isoformat() != link.get("start_date"):
                raise ValueError("--start-date does not match blinded review link")
            result_data = report(rows, args.allocation_seed, link["seed"], link, read_csv(args.review_a),
                                 read_csv(args.review_b), read_csv(args.adjudications, ADJ_FIELDS), data, malformed=malformed)
            write_json(args.out, result_data)
            result = compact(result_data)
        print(json.dumps(result, ensure_ascii=False, sort_keys=True, allow_nan=False))
        return 0
    except (OSError, ValueError, KeyError, TypeError, OverflowError) as exc:
        print(f"transfer35: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
