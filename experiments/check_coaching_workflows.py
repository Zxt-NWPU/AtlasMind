"""Opt-in, synthetic DeepSeek smoke checks. No learner database or external writes."""

import argparse
import json
import time

from atlas import api, catalog, domain, model, practice_files


def cases():
    entries = [dict(type="article", title="练习样本", DOI="10.1234/demo")] * 2
    report = practice_files.bibliography(json.dumps(entries))
    yield (
        "paper",
        "我导出了 Zotero 题录。请根据文件检查安排一次动手练习，帮我做一张复习卡。",
        dict(
            name="practice.json",
            mime="application/json",
            practice_tool="bibliography",
            excerpt=json.dumps(report, ensure_ascii=False),
        ),
    )
    yield (
        "uke",
        (
            "第一次：目标频率440 Hz，实测频率442 Hz。\n"
            "第二次：目标频率440 Hz，实测频率439 Hz。帮我核对两次偏差，根据实测决定下一步怎么练，再做两张 Anki 复习卡。"
        ),
        None,
    )
    yield (
        "data",
        "请只查 Context7 和 DeepWiki 两个来源，核对 pandas 分组聚合的文档和项目结构，区分目录、文档各能证明什么。结合教法先安排一小步练习，附上资料编号。",
        None,
    )


def run(guide, question, attachment):
    state = catalog.starter(catalog.INDEX[guide])
    t = domain.Turn(
        request_id="sample_" + guide,
        revision=state["revision"],
        text=question,
        search=None if guide == "data" else False,
        coach_loop=True,
        thinking=True,
    )
    start = time.monotonic()
    decision, refs = model.decide(state, t, {}, attachment)
    domain.apply(state, t, decision, {})
    event = api.history_view(state, [state["history"][-1]], 0)[0]
    cards = len(event.get("kit", {}).get("cards", []))
    urls = [r["url"] for r in refs]
    readings = event.get("readings", [])
    checks = dict(
        skill=bool(decision._lesson_path), progress_unchanged=not state["done"]
    )
    if guide == "data":
        checks.update(
            directory="https://deepwiki.com/pandas-dev/pandas" in urls,
            documents=any(
                u.startswith("https://github.com/pandas-dev/pandas/blob/") for u in urls
            ),
        )
    elif guide == "uke":
        checks.update(
            cards=cards == 2,
            readings=any(
                r.get("pair", {}).get("previous") == "7.85"
                and r["value"] == "-3.94音分"
                for r in readings
            ),
        )
    else:
        checks.update(
            cards=cards == 1,
            checked=any(s.startswith("已检查") for s in decision._steps),
        )
    return dict(
        guide=guide,
        seconds=round(time.monotonic() - start, 2),
        checks=checks,
        steps=decision._steps,
        sources=urls,
        reply=decision.reply,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--live",
        action="store_true",
        help="Use the configured DeepSeek API for three synthetic cases. Charges may apply.",
    )
    live = parser.parse_args().live
    ok = True
    for case in cases():
        if not live:
            print(case[0], case[1])
            continue
        try:
            result = run(*case)
            print(json.dumps(result, ensure_ascii=False), flush=True)
            ok &= all(result["checks"].values())
        except Exception as exc:
            print(case[0], type(exc).__name__, flush=True)
            ok = False
    raise SystemExit(0 if ok else 1)
