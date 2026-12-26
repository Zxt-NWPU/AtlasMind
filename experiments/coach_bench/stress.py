"""Independent synthetic arithmetic checks with integer/rational answer keys."""

from fractions import Fraction
from random import Random

from atlas.instruments import candidates, measure


def rounded(x):
    scaled = x * 100
    whole, remainder = divmod(scaled.numerator, scaled.denominator)
    return Fraction(whole + int(remainder * 2 >= scaled.denominator), 100)


def check(seed=2126, count=200):
    rng = Random(seed)
    checked = {"paired_gain": 0, "conversion": 0, "beat_gap": 0, "rejected": 0}

    def audit(name, text, expected):
        if list(candidates(text)) != [name]:
            raise AssertionError(text)
        result = measure(name, text)
        if Fraction(result["value"]) != expected:
            raise AssertionError((text, expected, result))
        checked[name] += 1
        return result

    def reject(text):
        if candidates(text):
            raise AssertionError(text)
        checked["rejected"] += 1

    for _ in range(count):
        a, b, c, d = (rng.randrange(1001) for _ in range(4))
        paper = f"实验组从{a / 10}分到{b / 10}分，对照组从{c / 10}分到{d / 10}分。"
        audit("paired_gain", paper, Fraction((b - d) - (a - c), 10))
        reject(paper + "刚才说错了。")
        n = rng.randint(1, 9999)
        paid, intent = rng.randrange(n + 1), rng.randrange(n + 1)
        pitch = f"试用{n}人，有付费意向{intent}人，实际付费{paid}人。"
        audit("conversion", pitch, rounded(Fraction(100 * paid, n)))
        reject(pitch.replace(f"实际付费{paid}人", f"实际付费{n + 1}人"))
        bpm = rng.randint(20, 300)
        times = [rng.randint(0, 500)]
        for _ in range(rng.randint(2, 25)):
            times.append(times[-1] + rng.randint(80, 3200))
        beat = f"目标{bpm} BPM，敲击时间戳（ms）：" + "、".join(map(str, times))
        residual = [
            abs(Fraction(60000, bpm) - (right - left))
            for left, right in zip(times, times[1:])
        ]
        peak = max(residual)
        result = audit("beat_gap", beat, rounded(peak))
        if [r["start"] for r in result["gaps"]] != [
            i for i, x in enumerate(residual, 1) if x == peak
        ]:
            raise AssertionError(beat)
        reject(beat + "、" + str(times[-1]))
    return checked


if __name__ == "__main__":
    print(check())
