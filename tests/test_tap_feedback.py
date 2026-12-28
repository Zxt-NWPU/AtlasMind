import pytest

from atlas import dialogue
from test_adaptive import data
from test_dialogue import exchange, scripted_feedback

RECORD = "两轮都设为每拍600毫秒。触屏拍间隔分别为[510,690,510,690]和[590,610,590,610]毫秒。"


def test_timing_is_accuracy_against_target_not_tempo_average():
    pair = dialogue.inspect(RECORD)
    assert pair["mean_absolute_error_ms"] == [90, 10]
    assert pair["target_ms"] == 600
    assert pair["intervals_per_round"] == 4
    assert "实弹" in pair["limit"]
    reverse = "两次均为每拍５００ms，触屏拍间隔分别为［500，500，500］与［430，570，500］ms。"
    assert dialogue.inspect(reverse)["mean_absolute_error_ms"] == [0, 46.67]


@pytest.mark.parametrize("text", [
    RECORD.replace("510,", "", 1), RECORD.replace("610", "-610"),
    RECORD.replace("触屏", "实弹"), RECORD + " [500,600,700]",
    RECORD + "更正，第二次是每拍500毫秒。", RECORD + "第二次换速。",
    RECORD.replace("600毫秒", "600秒"), "我感觉更稳了。", RECORD.replace("两轮都", "第一轮"),
])
def test_incomparable_taps_do_not_produce_measurements(text):
    assert dialogue.inspect(text) is None


def test_verdict_keeps_the_answer_and_checked_evidence(monkeypatch):
    request = "请判断第二轮节奏是否改善。"
    assert dialogue.focused("两轮都设为每拍600毫秒。没有录音或读数。" + request)
    assert dialogue.focused("我只是照着答案念。怎么检验我会不会？")
    assert not dialogue.focused(request + "先问我一个问题。")
    assert not dialogue.focused(request + "然后帮我修改路线。")
    decision, calls = scripted_feedback(monkeypatch, exchange(), RECORD + request)
    assert not decision._probe
    assert data(calls[1])["evidence"]["checked_example"]["mean_absolute_error_ms"] == [90, 10]

def test_rate_transfer_preserves_difference_not_relative_change():
    # Cross multiply instead of rounding fractions.
    for start in range(1, 101):
        for end in range(101):
            item = dialogue.rate_transfer(
                f"通过率从{start}%到{end}%", "怎么检验我是否掌握百分点？"
            )
            if item is None:
                assert start == end or (start, end) in {(100, 0), (1, 100)}
                continue
            a, b = item["baseline_pct"], item["later_pct"]
            assert 0 < a <= 100 and 0 <= b <= 100
            assert b - a == end - start
            assert (b - a) * start != (end - start) * a


def test_rate_transfer_respects_the_requested_task_and_history(monkeypatch):
    prior = "图中通过率从50%到60%，我总弄混百分点。"
    for message in ("请解释", "我要自测，但不要出题", "更正，怎么验证？"):
        assert dialogue.rate_transfer(prior, message) is None
    for other in ("通过率从0%到80%", "通过率从50%到120%", prior + "第三组70%"):
        assert dialogue.rate_transfer(other, "换题自测百分点") is None
    state = exchange()
    state["history"][-1]["user"] = prior
    decision, calls = scripted_feedback(
        monkeypatch, state, "我是照着答案念的，怎么检验我会不会？",
        compose=dict(steps=["verify"]),
    )
    assert "60%" in decision.reply and "70%" in decision.reply
    assert not state["done"]
    new = data(calls[1])["evidence"]["transfer_item"]
    assert (new["baseline_pct"], new["later_pct"]) == (60, 70)
    valid = "从60%到70%，百分点差和相对变化率各是多少？"
    assert dialogue.ensure_rate_question(valid, new) == valid
    assert "记录单" not in dialogue.ensure_rate_question("请填记录单。" + valid, new)
