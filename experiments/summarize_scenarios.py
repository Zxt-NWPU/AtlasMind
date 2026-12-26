"""Recompute the predeclared scores using the saved synthetic final answers. Offline."""

import json
from pathlib import Path
from statistics import mean, median
import argparse

from scenario_bench import CASES, grade, prompt, reference

ARMS = ("atlas", "no_measure", "deepseek", "deepseek6400", "qwenfast")


def summarize(rows):
    if len(rows) != len(CASES) or [r["id"] for r in rows] != [c[0] for c in CASES]:
        raise ValueError("需要九条按固定题序排列的记录")
    metrics = []
    for case, row in zip(CASES, rows):
        result = grade(case, row["reply"] if not row["error"] else "")
        if not all(row[k] == v for k, v in result.items()):
            raise ValueError("记录中的原始评分与重算不符")
        metrics.append(result)
    seconds = [r["seconds"] for r in rows]
    return dict(
        **{k: sum(x[k] for x in metrics) for k in metrics[0]},
        all_checks=sum(all(x.values()) for x in metrics),
        median=median(seconds),
        mean=round(mean(seconds), 2),
        group_medians={
            label: median(seconds[i : i + 3])
            for label, i in [("color", 0), ("music", 3), ("model", 6)]
        },
        responses=sum(x["responses"] for x in rows),
    )


def report(directory):
    def read(name):
        return [
            json.loads(line)
            for line in (directory / (name + ".jsonl"))
            .read_text(encoding="utf8")
            .splitlines()
        ]

    runs = {arm: read(arm) for arm in ARMS}
    return dict(
        tasks=[dict(id=c[0], prompt=prompt(c), answer=reference(c)) for c in CASES],
        summary={arm: summarize(rows) for arm, rows in runs.items()},
        runs=runs,
        partial_thinking_qwen=read("qwen"),
        specialists=read("specialists"),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--source",
        type=Path,
        help="Build a new report from a directory of synthetic benchmark outputs.",
    )
    parser.add_argument(
        "--report", type=Path, default=Path(__file__).with_name("scenario_results.json")
    )
    args = parser.parse_args()
    if args.source:
        data = report(args.source)
        with args.report.open("x", encoding="utf8") as stream:
            json.dump(data, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
    data = json.loads(args.report.read_text(encoding="utf8"))
    if data["tasks"] != [
        dict(id=c[0], prompt=prompt(c), answer=list(reference(c))) for c in CASES
    ]:
        raise ValueError("题目或参考答案已发生变化")
    for arm in ARMS:
        summary = summarize(data["runs"][arm])
        if summary != data["summary"][arm]:
            raise ValueError("报告与逐题重算不符")
        print(arm, summary["all_checks"], summary["median"], summary["group_medians"])
