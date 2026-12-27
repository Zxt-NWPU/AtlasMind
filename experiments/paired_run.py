"""Explicit paid runs, synthetic turns, no database. Existing rows are never retried."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import random
import time
from contextvars import ContextVar
from unittest.mock import patch
from experiments.paired_dialogues import cases

SYSTEM = "你是一对一私教。根据学员实际作答提供简明、专业的反馈，按学员要求回应。"
trace = ContextVar("trace")


def run(item, variant):
    from atlas import catalog, domain, model, measurement_log

    row = dict(
        case_id=item["case_id"],
        variant=variant,
        turn=2,
        model=model.config()["model"],
        utc=datetime.now(timezone.utc).isoformat(),
        http=[],
        tool_events=[],
        sources=[],
        reply="",
        status="error",
    )
    begin = time.perf_counter()
    trace.set(row)
    try:
        if variant in ("legacy", "full", "replay"):
            state = catalog.starter(catalog.INDEX[item["guide"]])
            node = state["current"]
            first = domain.Turn(
                text=item["user"],
                revision=state["revision"],
                search=False,
                request_id="paired_first",
            )
            answer = domain.Decision(action="teach", reply=item["reply"])
            if item["pair_id"] in ("uke1", "uke4"):
                answer._readings = dict(
                    node=node,
                    scope=state["scopes"][node],
                    items=[measurement_log.inspect("tuning", first.text)],
                )
            domain.apply(state, first, answer, {})
            t = domain.Turn(
                text=item["text"],
                revision=state["revision"],
                request_id="paired_next",
                search=False,
                coach_loop=True,
                thinking=True,
            )
            decision, refs = model.decide(state, t, {})
            domain.apply(state, t, decision, {})
            row.update(
                reply=decision.reply,
                sources=[r["url"] for r in refs],
                actions=(decision._lesson_path or {}).get("actions", []),
                change=(decision._lesson_path or {}).get("change"),
                comparisons=sum(
                    "comparison" in entry
                    for entry in (decision._readings or {}).get("items", [])
                ),
                progress_changed=bool(state["done"]),
                lab=bool(decision._lab),
            )
        else:
            system = SYSTEM
            if variant == "skill":
                from atlas import dialogue, handbook, skill_flow

                system += "\n" + dialogue.instructions(item["user"], item["text"])
                for key in handbook.recommend(item["user"], item["text"], limit=2):
                    card = handbook.CARDS[key]
                    action = skill_flow.ACTIONS.get(card.method)
                    system += (
                        "\n可选教法，服从本轮请求。"
                        + card.note
                        + (action[1] if action else card.practice)
                    )
            messages = [
                dict(role="system", content=system),
                dict(role="user", content=item["user"]),
                dict(role="assistant", content=item["reply"]),
                dict(role="user", content=item["text"]),
            ]
            with model.client() as c:
                res = c.post(
                    "/chat/completions",
                    json=dict(
                        model=row["model"],
                        messages=messages,
                        thinking=dict(type="enabled"),
                        max_tokens=6400,
                    ),
                )
                res.raise_for_status()
                row["reply"] = res.json()["choices"][0]["message"]["content"] or ""
        row["status"] = "ok" if row["reply"].strip() else "empty"
    except Exception as e:
        row["status"] = type(e).__name__
    row["elapsed_ms"] = round(1000 * (time.perf_counter() - begin))
    return row


def execute(jobs, path, workers):
    from atlas import model

    original = model.client
    call = model.Agent.run

    def observe(res):
        info = dict(status=res.status_code)
        trace.get()["http"].append(info)
        if res.is_success:
            res.read()
            data = res.json()
            for key in (
                "prompt_tokens",
                "completion_tokens",
                "prompt_cache_hit_tokens",
                "prompt_cache_miss_tokens",
            ):
                if key in (data.get("usage") or {}):
                    info[key] = data["usage"][key]
            info["model"] = data.get("model")

    def client():
        c = original()
        c.event_hooks["response"].append(observe)
        return c

    def action(agent, c, request):
        trace.get()["tool_events"].append(request.get("name"))
        return call(agent, c, request)

    with (
        patch.object(model, "client", client),
        patch.object(model.Agent, "run", action),
        ThreadPoolExecutor(max_workers=workers) as pool,
        path.open("a", encoding="utf-8") as out,
    ):
        pending = [pool.submit(run, *job) for job in jobs]
        for f in as_completed(pending):
            row = f.result()
            print(json.dumps(row, ensure_ascii=False), file=out, flush=True)
            print(
                row["variant"],
                row["case_id"],
                row["status"],
                row["elapsed_ms"],
                len(row["http"]),
                flush=True,
            )


def main(scenarios=cases):
    cli = argparse.ArgumentParser()
    cli.add_argument(
        "arms", nargs="+", choices=["direct", "legacy", "skill", "full", "replay"]
    )
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--live", action="store_true")
    cli.add_argument("--workers", type=int, choices=range(1, 5), default=3)
    cli.add_argument("--only")
    args = cli.parse_args()
    if args.live and "legacy" in args.arms:
        from atlas import model

        if hasattr(model, "dialogue"):
            cli.error("Use the coach service from 25f9862 for the legacy arm.")
    dataset = list(scenarios())
    print(
        "fixture",
        hashlib.sha256(json.dumps(dataset, sort_keys=True).encode()).hexdigest(),
        flush=True,
    )
    done = set()
    if args.out.exists():
        done = {
            (r["case_id"], r["variant"])
            for r in map(json.loads, args.out.read_text(encoding="utf-8").splitlines())
        }
    jobs = [
        (d, a)
        for a in dict.fromkeys(args.arms)
        for d in dataset
        if (d["case_id"], a) not in done
        and (not args.only or args.only == d["case_id"])
        and (a != "legacy" or d["split"] == "dev")
    ]
    random.Random(27).shuffle(jobs)
    print(len(jobs), "pending", flush=True)
    if args.live and jobs:
        execute(jobs, args.out, args.workers)


if __name__ == "__main__":
    main()
