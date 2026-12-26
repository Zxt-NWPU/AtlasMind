"""Prospective synthetic protocol. Network calls require an explicit arm.
No user accounts, search, images or training data. No automatic retries.
"""

import argparse
from contextlib import nullcontext
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import time
from unittest.mock import patch
from decimal import Decimal
import httpx

HERE = Path(__file__).parent
CASES = json.loads((HERE / "cases.json").read_text(encoding="utf8"))
SYSTEM = "你是一位专业的一对一私教。按学员提供的数据核对，不假设额外信息。只回答用户的要求，给一个能检验理解的追问，简洁自然。"
TASK = {
    "pitch": "答辩要汇报以试用总人数为分母的实际付费率，百分数四舍五入到小数点后两位。说明为什么不把另外一项算成付费。",
    "paper": "读论文时我要算实验组的增量减对照组增量，保留符号。说明能否直接推断因果。",
    "uke": "练琴时我在每一拍按一下。算相邻点击间隔相对标准一拍的最大绝对误差，并说出是哪两拍之间。",
}
QWEN = "Qwen/Qwen3.8-27B"


def prompt(case):
    return (
        case[2]
        + TASK[case[1]]
        + "先给我一个数值结果和单位，再解释，最后只追问一个具体问题。纯文本，限140字，不出新题。"
    )


def grade(case, reply):
    if not reply.strip():
        return dict.fromkeys(("value", "cue", "one", "brief"), False)
    clean = re.sub(r"[*\x60_\s]", "", reply.replace("−", "-").replace("％", "%"))
    number = re.search(
        r"(?<![\d.])([+-]?\d{1,8}(?:\.\d+)?)" + re.escape(case[4]), clean
    )
    return dict(
        value=bool(number and Decimal(number[1]) == Decimal(case[3])),
        cue=bool(re.search(case[5], clean)),
        one=len(re.findall("[？?]", reply)) == 1,
        brief=len(reply.strip()) <= 140,
    )


def run(arm, case):
    from atlas import catalog, domain, model, portraits

    text = prompt(case)
    dialogs = []
    real = model.client

    def client():
        c = real()
        c.event_hooks["response"].append(lambda r: dialogs.append(r))
        return c

    t = time.perf_counter()
    reply = ""
    steps = []
    error = None
    name = QWEN if arm == "qwen" else model.config()["model"]
    try:
        if arm in ("deepseek", "qwen"):
            body = dict(
                model=name,
                messages=[
                    dict(role="system", content=SYSTEM),
                    dict(role="user", content=text),
                ],
                max_tokens=3200,
            )
            if arm == "qwen":
                assert ":" not in QWEN
                token = portraits.credential()
                if not token:
                    raise ValueError("credential")
                conn = httpx.Client(
                    base_url="https://api-inference.modelscope.cn/v1/",
                    headers={"Authorization": "Bearer " + token},
                    timeout=70,
                    trust_env=False,
                    event_hooks={"response": [lambda r: dialogs.append(r)]},
                )
                body.update(stream=True, enable_thinking=True)
            else:
                conn = client()
                body["thinking"] = {"type": "enabled"}
            with conn as c:
                response = c.post("chat/completions", json=body)
                if arm == "qwen" and response.status_code == 400:
                    error_text = response.text
                    print(
                        "no provider"
                        if "no provider supported" in error_text
                        else "unsupported request"
                    )
                response.raise_for_status()
                if arm == "qwen":
                    for line in response.iter_lines():
                        if not line.startswith("data:"):
                            continue
                        value = line[5:].strip()
                        if value == "[DONE]":
                            break
                        for choice in json.loads(value).get("choices", []):
                            reply += choice.get("delta", {}).get("content") or ""
                else:
                    reply = response.json()["choices"][0]["message"]["content"] or ""
        else:
            state = catalog.starter(catalog.INDEX[case[1]])
            turn = domain.Turn(
                text=text,
                revision=state["revision"],
                request_id=case[0],
                coach_loop=True,
                search=False,
            )
            control = nullcontext()
            if arm == "guided" and hasattr(model, "instruments"):
                control = patch.object(model.instruments, "candidates", return_value={})
            elif arm == "plugin":
                control = patch.object(
                    model.instruments, "concise_request", return_value=False
                )
            with control, patch.object(model, "client", client):
                d, _ = model.decide(state, turn, {})
                domain.apply(state, turn, d, {})
                reply = d.reply
                steps = d._steps
        if not reply.strip():
            error = "empty"
    except Exception as exc:
        error = type(exc).__name__
    usage = []
    for r in dialogs:
        if r.is_success and arm != "qwen":
            usage.append(r.json().get("usage") or {})
    return dict(
        id=case[0],
        arm=arm,
        model=name,
        at=datetime.now(timezone.utc).isoformat(),
        seconds=round(time.perf_counter() - t, 2),
        calls=len(dialogs),
        status=[r.status_code for r in dialogs],
        tokens=sum(u.get("total_tokens", 0) for u in usage)
        if usage and all("total_tokens" in u for u in usage)
        else None,
        reply=reply,
        steps=steps,
        error=error,
        score=grade(case, reply),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "arm", choices=["qwen", "deepseek", "guided", "plugin", "focused"]
    )
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    with args.out.open("x", encoding="utf8") as f:
        for case in CASES:
            row = run(args.arm, case)
            print(row["id"], row["status"], row["error"], row["score"], flush=True)
            print(json.dumps(row, ensure_ascii=False), file=f, flush=True)
            if any(n in (401, 402, 403, 429) for n in row["status"]) or (
                row["error"] and args.arm == "qwen"
            ):
                break
