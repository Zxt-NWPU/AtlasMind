"""Synthetic, fixed single-turn test. Run one named arm explicitly. No retries."""

import argparse
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import re
import time
from unittest.mock import patch
import httpx

QWEN = "Qwen/Qwen3.8-27B"
SYSTEM = "你是一位一对一私教。只根据学员这条记录作答，核对数值后追问一个问题。"
# Use a separate reference implementation and no production parser in grading.
CASES = [
    ("color1", "lens", "文字 #777777，背景 #FFFFFF", 4.478, "未达标"),
    ("color2", "lens", "文字 #235ED1，背景 #F1F4F8", None, "达标"),
    ("color3", "lens", "文字 #8992A4，背景 #1B263B", None, "达标"),
    ("music1", "uke", "目标频率440 Hz，实测频率437.3 Hz", None, "偏低"),
    ("music2", "uke", "目标频率329.63 Hz，实测频率332.1 Hz", None, "偏高"),
    ("music3", "uke", "目标频率261.63 Hz，实测频率258.8 Hz", None, "偏低"),
    ("model1", "data", "TP=37，FP=8，FN=11", None, "未达标"),
    ("model2", "data", "TP=83，FP=4，FN=12", None, "达标"),
    ("model3", "data", "TP=29，FP=3，FN=7", None, "达标"),
]
TASKS = {
    "lens": "核对普通正文的 WCAG AA 对比度。保留三位小数，用 x.xxx:1 表示，按未舍入值判断达标或未达标。",
    "uke": "核对相对目标的偏差，保留两位小数，单位音分，指出偏高或偏低。",
    "data": "核对正类 F1。用百分数表示，保留两位小数。按未舍入值判断是否达到 85%，写达标或未达标。",
}


def prompt(case):
    return (
        case[2]
        + "。"
        + TASKS[case[1]]
        + "先给数值和判断，再用一句话追问我如何复核。不要联网。"
    )


def reference(case):
    _, subject, text, *_ = case
    if subject == "lens":

        def y(color):
            rgb = bytes.fromhex(color)
            vals = [
                (v / 255 / 12.92 if v < 11 else ((v / 255 + 0.055) / 1.055) ** 2.4)
                for v in rgb
            ]
            return sum(a * b for a, b in zip(vals, [0.2126, 0.7152, 0.0722])) + 0.05

        a, b = sorted(map(y, re.findall(r"#(\w{6})", text)))
        return round(b / a, 3), "达标" if b / a >= 4.5 else "未达标"
    nums = list(map(float, re.findall(r"\d+(?:\.\d+)?", text)))
    if subject == "uke":
        value = 1200 * math.log(nums[1] / nums[0]) / math.log(2)
        return round(value, 2), "偏高" if value > 0 else "偏低"
    tp, fp, fn = nums
    value = 200 * tp / (2 * tp + fp + fn)
    return round(value, 2), "达标" if value >= 85 else "未达标"


def grade(case, reply):
    expected, label = reference(case)
    unit = {"lens": r"[:：]\s*1\b", "uke": "音分", "data": "[%％]"}[case[1]]
    normalized = reply.replace("−", "-").replace("**", "")
    found = re.search(r"([+-]?\d+(?:\.\d+)?)\s*" + unit, normalized)
    value = float(found[1]) if found else None
    if found and expected < 0 and not found[1].startswith("+") and "偏低" in normalized:
        value = -abs(value)
    decision = re.search("未达标|不达标|达标|偏低|偏高", normalized)
    return dict(
        number=value == expected,
        decision=bool(decision and decision[0].replace("不达标", "未达标") == label),
        question=len(re.findall("[?？]", normalized)) == 1,
    )


def run(case, arm):
    from atlas import catalog, domain, model, portraits

    text = prompt(case)
    real = model.client
    requests = []

    def client():
        c = real()
        c.event_hooks["response"].append(requests.append)
        return c

    reply = ""
    steps = []
    error = None
    qwen = arm in ("qwen", "qwenfast")
    name = QWEN if qwen else model.config()["model"]
    begin = time.perf_counter()
    try:
        if arm in ("atlas", "no_measure"):
            state = catalog.starter(catalog.INDEX[case[1]])
            turn = domain.Turn(
                text=text,
                revision=0,
                request_id=case[0],
                coach_loop=True,
                thinking=True,
                search=False,
            )
            from contextlib import nullcontext

            control = (
                patch.object(model.instruments, "candidates", return_value={})
                if arm == "no_measure"
                else nullcontext()
            )
            with control, patch.object(model, "client", client):
                d, _ = model.decide(state, turn, {})
                domain.apply(state, turn, d, {})
                reply, steps = d.reply, d._steps
        else:
            body = dict(
                model=name,
                messages=[
                    dict(role="system", content=SYSTEM),
                    dict(role="user", content=text),
                ],
                max_tokens=6400 if arm == "deepseek6400" else 3200,
            )
            if qwen:
                token = portraits.credential()
                if not token or ":" in name:
                    raise ValueError("free endpoint unavailable")
                conn = httpx.Client(
                    base_url="https://api-inference.modelscope.cn/v1/",
                    headers={"Authorization": "Bearer " + token},
                    timeout=75,
                    trust_env=False,
                    event_hooks={"response": [requests.append]},
                )
                body.update(stream=True, enable_thinking=arm == "qwen")
            else:
                conn = client()
                body["thinking"] = {"type": "enabled"}
            with conn as c:
                if qwen:
                    with c.stream("POST", "chat/completions", json=body) as res:
                        res.raise_for_status()
                        for line in res.iter_lines():
                            if time.perf_counter() - begin > (
                                300 if arm == "qwen" else 60
                            ):
                                raise TimeoutError()
                            if (
                                line.startswith("data:")
                                and line[5:].strip() != "[DONE]"
                            ):
                                for choice in json.loads(line[5:]).get("choices", []):
                                    reply += choice["delta"].get("content") or ""
                else:
                    res = c.post("chat/completions", json=body)
                    res.raise_for_status()
                    reply = res.json()["choices"][0]["message"]["content"] or ""
        if not reply.strip():
            error = "empty"
    except httpx.HTTPStatusError as exc:
        error = "HTTP " + str(exc.response.status_code)
    except Exception as exc:
        error = type(exc).__name__
    return dict(
        id=case[0],
        arm=arm,
        model=name,
        utc=datetime.now(timezone.utc).isoformat(),
        reply=reply,
        steps=steps,
        error=error,
        seconds=round(time.perf_counter() - begin, 2),
        responses=len(requests),
        **grade(case, reply if not error else ""),
    )


def specialists(case):
    if case[1] == "lens":
        fg, bg = re.findall("#([A-F0-9]{6})", case[2])
        r = httpx.get(
            "https://webaim.org/resources/contrastchecker/",
            params=dict(fcolor=fg, bcolor=bg, api=""),
            trust_env=False,
            timeout=20,
        )
        r.raise_for_status()
        return dict(id=case[0], provider="WebAIM", result=r.json(), url=str(r.url))
    if case[1] == "data":
        import sklearn
        from sklearn.metrics import f1_score

        a, b, c = map(int, re.findall(r"\d+", case[2]))
        return dict(
            id=case[0],
            provider="scikit-learn " + sklearn.__version__,
            result=f1_score([1] * a + [0] * b + [1] * c, [1] * (a + b) + [0] * c),
        )
    return None


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument(
        "arm",
        choices=[
            "atlas",
            "no_measure",
            "qwen",
            "qwenfast",
            "deepseek",
            "deepseek6400",
            "specialists",
            "keys",
        ],
    )
    p.add_argument("--out", type=Path)
    args = p.parse_args()
    if args.arm == "keys":
        for case in CASES:
            print(case[0], reference(case))
    else:
        with args.out.open("x", encoding="utf8") as out:
            for case in CASES:
                if args.arm == "specialists":
                    try:
                        row = specialists(case)
                    except Exception as exc:
                        row = dict(id=case[0], error=type(exc).__name__)
                else:
                    row = run(case, args.arm)
                if not row:
                    continue
                print(json.dumps(row, ensure_ascii=False), file=out, flush=True)
                print(case[0], row.get("error"), row.get("number"), flush=True)
                if args.arm.startswith("qwen") and row.get("error"):
                    break
