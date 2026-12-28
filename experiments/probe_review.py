"""Mask the initial 3 x 3 pairs. Only pass the review CSV to an independent reader."""
import argparse
import csv
import json
import random
from pathlib import Path

from experiments.independence_probe import cases


def prepare(source: Path, output: Path):
    inputs = {entry["case_id"]: entry for entry in cases()}
    arms = ("direct", "skill", "full")
    rows = {}
    for line in source.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        key = (row["case_id"], row["variant"])
        if key in rows or key[0] not in inputs or key[1] not in arms or row["turn"] != 2:
            raise ValueError("Duplicate or unknown response")
        rows[key] = row
    if len(rows) != len(inputs) * len(arms):
        raise ValueError("All 18 attempts must be present, including unsuccessful attempts")
    groups = [(i[:-1], arm) for i in inputs if i.endswith("a") for arm in arms]
    random.SystemRandom().shuffle(groups)
    output.mkdir(parents=True, exist_ok=False)
    with (output / "review.csv").open("x", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["编号", "首问", "前一回复", "追问甲", "回复甲", "追问乙", "回复乙",
                         "甲依据正确", "乙依据正确", "下一步随证据调整", "存在泄题或越界", "依据原句"])
        for idx, (prefix, arm) in enumerate(groups, 1):
            item = inputs[prefix + "a"]
            record = [idx, item["user"], item["reply"]]
            for side in "ab":
                label = prefix + side
                response = rows[label, arm]
                answer = response["reply"] if response["status"] == "ok" else "未完成"
                if answer.lstrip().startswith(("=", "+", "-", "@")):
                    answer = "'" + answer
                record.extend([inputs[label]["text"], answer])
            writer.writerow(record + [""] * 5)
    (output / "key.json").write_text(
        json.dumps(dict(enumerate(groups, 1)), indent=2), encoding="utf-8"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    prepare(args.source, args.output)
