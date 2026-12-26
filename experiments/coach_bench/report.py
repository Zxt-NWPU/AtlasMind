"""Offline scoring. Usage: python -m experiments.coach_bench.report [private/round21]"""

import json
import sys
from pathlib import Path
from statistics import median
from .run import CASES, HERE, QWEN, grade

ARMS = ("deepseek", "qwen", "guided", "plugin", "compact", "focused")
# Explicit audit of public *tool events*, not a count of internal model activity.
EVENTS = {"paper": "核对两组变化", "pitch": "核对真实转化", "uke": "定位不稳的拍点"}


def report(rows):
    output = {}
    for arm in ARMS:
        group = [r for r in rows if r["arm"] == arm]
        if [r["id"] for r in group] != [c[0] for c in CASES]:
            raise ValueError("Incomplete, duplicate or out-of-order rows: " + arm)
        if len({r["model"] for r in group}) != 1 or (
            arm == "qwen" and group[0]["model"] != QWEN
        ):
            raise ValueError("Model changed within arm")
        ok = [r for r in group if not r["error"] and r["reply"].strip()]
        passed = [grade(c, r["reply"]) for c, r in zip(CASES, group) if r in ok]
        verified = 0
        for c, r in zip(CASES, group):
            expected = format(float(c[3]), ".2f") if c[1] == "pitch" else c[3]
            evidence = EVENTS[c[1]] + " · " + expected + c[4]
            verified += r in ok and evidence in r["steps"]
        tokens = [r["tokens"] for r in ok]
        output[arm] = dict(
            model=group[0]["model"],
            complete=len(ok),
            **{k: sum(s[k] for s in passed) for k in ("value", "brief", "one", "cue")},
            combined=sum(all(s.values()) for s in passed),
            median_seconds=median(r["seconds"] for r in ok) if ok else None,
            median_tokens=median(tokens) if tokens and None not in tokens else None,
            total_returned_tokens=sum(r["tokens"] or 0 for r in group)
            if tokens and None not in tokens
            else None,
            single_response=sum(len(r["status"]) == 1 for r in ok),
            mean_seconds=round(sum(r["seconds"] for r in group) / len(group), 2),
            max_seconds=max(r["seconds"] for r in group),
            http_responses=sum(len(r["status"]) for r in group),
            measurement_events=verified,
        )
    if len(rows) != len(ARMS) * len(CASES):
        raise ValueError("unexpected rows")
    return output


def export(folder):
    rows = []
    for arm in ARMS:
        path = folder / (("qwen-success" if arm == "qwen" else arm) + ".jsonl")
        for line in path.read_text(encoding="utf8").splitlines():
            r = json.loads(line)
            if r["arm"] != arm:
                raise ValueError(path.name)
            rows.append(
                {
                    key: r[key]
                    for key in (
                        "arm",
                        "model",
                        "at",
                        "id",
                        "reply",
                        "steps",
                        "seconds",
                        "status",
                        "tokens",
                        "error",
                    )
                }
            )
    return dict(summary=report(rows), samples=rows)


if __name__ == "__main__":
    dest = HERE / "results.json"
    if len(sys.argv) > 1:
        dest.write_text(
            json.dumps(export(Path(sys.argv[1])), ensure_ascii=False, indent=2) + "\n",
            encoding="utf8",
        )
    data = json.loads(dest.read_text(encoding="utf8"))
    result = report(data["samples"])
    if data["summary"] != result:
        raise ValueError("saved results do not match samples")
    print(json.dumps(result, ensure_ascii=False, indent=2))
