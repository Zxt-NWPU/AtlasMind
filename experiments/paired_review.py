"""Render masked paired replies first. Only reveal variants after saving assessments."""

import argparse
import hashlib
from collections import Counter
import json
import random
from pathlib import Path
from statistics import median

from experiments.paired_dialogues import cases
from experiments.paired_transfer import cases as transfer

ARMS = ("direct", "skill", "full", "legacy")


def protocol(mode):
    if mode == "new":
        return cases, ARMS[:3]
    if mode == "verification":
        return transfer, ("full",)
    if mode == "transfer":
        return transfer, ARMS[:3]
    if mode == "replay":
        return cases, ("replay",)
    return cases, ARMS


def groups(rows, mode="original"):
    dataset, variants = protocol(mode)
    fixture = {d["case_id"]: d for d in dataset()}
    index = {}
    for row in rows:
        key = (row["case_id"], row["variant"])
        if (
            key in index
            or row["turn"] != 2
            or key[0] not in fixture
            or key[1] not in variants
            or key[1] == "legacy"
            and fixture[key[0]]["split"] != "dev"
        ):
            raise ValueError("Unexpected or duplicate record: " + str(key))
        index[key] = row
    expected = sum(
        a != "legacy" or i["split"] == "dev" for a in variants for i in fixture.values()
    )
    if len(index) != expected:
        raise ValueError(f"Expected {expected} attempts, including failed attempts")
    rng = random.Random(27001)
    for pair in dict.fromkeys(i["pair_id"] for i in fixture.values()):
        arms = [
            a
            for a in variants
            if a != "legacy" or fixture[pair + "a"]["split"] == "dev"
        ]
        rng.shuffle(arms)
        for ix, arm in enumerate(arms, 1):
            yield pair + "-" + str(ix), [index[(pair + side, arm)] for side in "ab"]


def masked(rows, mode="original"):
    fixture = {d["case_id"]: d for d in protocol(mode)[0]()}
    for code, pair in groups(rows, mode):
        if code.endswith("-1"):
            print(
                "\n",
                code[:-2],
                *[fixture[x["case_id"]]["criterion"] for x in pair],
                sep=" | ",
            )
        print(
            code,
            *(r["reply"] if r["status"] == "ok" else "未完成" for r in pair),
            sep=" | ",
        )


def report(rows, marks, mode="original"):
    dataset, variants = protocol(mode)
    grades = {}
    if set(marks) != {code for code, _ in groups(rows, mode)}:
        raise ValueError("Incomplete or unknown review labels")
    for code, pair in groups(rows, mode):
        if not isinstance(marks[code], list) or len(marks[code]) != 2:
            raise ValueError(code)
        for r, grade in zip(pair, marks[code], strict=True):
            if not isinstance(grade, str) or not grade:
                raise ValueError(code)
            if r["status"] != "ok" or r.get("progress_changed"):
                grade = "未完成或误改进度"
            grades[r["case_id"], r["variant"]] = grade
    summary = {}
    for a in variants:
        arm = [r for r in rows if r["variant"] == a]
        failures = {i: g for (i, v), g in grades.items() if v == a and g != "通过"}
        metrics = {}
        for split in dict.fromkeys(i["split"] for i in dataset()):
            ids = {
                i["pair_id"]
                for i in dataset()
                if i["split"] == split and (i["case_id"], a) in grades
            }
            metrics[split] = [
                sum(all(k + side not in failures for side in "ab") for k in ids),
                len(ids),
            ]
        http = [h for r in arm for h in r["http"]]
        summary[a] = dict(
            **metrics,
            individual=[len(arm) - len(failures), len(arm)],
            failures=failures,
            incomplete=sum(r["status"] != "ok" for r in arm),
            p50_ms=median(r["elapsed_ms"] for r in arm),
            requests=len(http),
            calls=dict(Counter(k for r in arm for k in r["tool_events"])),
            **{
                k: sum(h.get(k, 0) for h in http)
                for k in (
                    "prompt_tokens",
                    "completion_tokens",
                    "prompt_cache_hit_tokens",
                )
            },
        )
    return summary


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("paths", nargs="+", type=Path)
    cli.add_argument("--marks", type=Path)
    cli.add_argument(
        "--mode",
        choices=["original", "replay", "transfer", "verification", "new"],
        default="original",
    )
    args = cli.parse_args()
    rows = [
        json.loads(line)
        for p in args.paths
        for line in p.read_text(encoding="utf-8").splitlines()
    ]
    if args.marks:
        # Published judgements apply only to the exact archived observations.
        if args.marks.resolve().parent == Path(__file__).resolve().parent:
            hashes = json.loads(
                Path(__file__)
                .with_name("paired_archive.json")
                .read_text(encoding="utf-8")
            )
            actual = hashlib.sha256(
                json.dumps(rows, sort_keys=True).encode()
            ).hexdigest()
            expected = hashes.get(args.mode, {})
            if actual != expected.get("sha256") or args.marks.name != expected.get(
                "marks"
            ):
                cli.error("Archived marks do not match. Review these responses again.")
        print(
            json.dumps(
                report(
                    rows, json.loads(args.marks.read_text(encoding="utf-8")), args.mode
                ),
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        masked(rows, args.mode)
