"""Create a blinded review packet from public synthetic replies, or score a completed copy."""

import argparse
import csv
import json
from pathlib import Path
import secrets
from collections import defaultdict

from .run import HERE, CASES, prompt

FIELDS = ["编号", "学员请求", "私教回复", "计算与单位", "证据边界", "追问价值", "备注"]
ARMS = ("deepseek", "qwen", "guided", "focused")


def packet(folder):
    folder.mkdir(parents=True, exist_ok=False)
    samples = json.loads((HERE / "results.json").read_text(encoding="utf8"))["samples"]
    rows = [r for r in samples if r["arm"] in ARMS]
    if not all(r["reply"] and not r["error"] for r in rows):
        raise ValueError("需要先决定盲评中的缺失回答处理方式")
    questions = {case[0]: prompt(case) for case in CASES}
    secrets.SystemRandom().shuffle(rows)
    lookup = {}
    with (folder / "review.csv").open("x", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(FIELDS)
        for n, r in enumerate(rows, 1):
            key = f"R{n:03}"
            # Keep negative results as text in spreadsheet viewers.
            reply = r["reply"]
            if reply.lstrip().startswith(("=", "+", "-", "@")):
                reply = "'" + reply
            writer.writerow([key, questions[r["id"]], reply, "", "", "", ""])
            lookup[key] = [r["arm"], r["id"]]
    (folder / "key.json").write_text(json.dumps(lookup), encoding="utf8")


def score(folder, answer):
    lookup = json.loads((folder / "key.json").read_text(encoding="utf8"))
    with (folder / "review.csv").open(encoding="utf-8-sig", newline="") as f:
        original = {r[0]: r[1:3] for r in list(csv.reader(f))[1:]}
    counts = defaultdict(lambda: [0, 0, 0])
    with answer.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        if next(reader, []) != FIELDS:
            raise ValueError("保留原始表头")
        for row in reader:
            if (
                len(row) != len(FIELDS)
                or row[0] not in lookup
                or original[row[0]] != row[1:3]
            ):
                raise ValueError("记录编号重复、缺失或原文被改动")
            if not all(x in ("0", "1") for x in row[3:6]):
                raise ValueError("请对三项分别填 0 或 1")
            arm, _ = lookup.pop(row[0])
            for i, x in enumerate(row[3:6]):
                counts[arm][i] += int(x)
    if lookup:
        raise ValueError("仍有未评记录")
    return {arm: dict(zip(FIELDS[3:6], values)) for arm, values in counts.items()}


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("folder", type=Path)
    cli.add_argument("--score", type=Path)
    args = cli.parse_args()
    if args.score:
        print(json.dumps(score(args.folder, args.score), ensure_ascii=False, indent=2))
    else:
        packet(args.folder)
