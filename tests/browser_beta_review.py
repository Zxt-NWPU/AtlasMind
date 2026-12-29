"""Rehearse the three anonymous demos against a temporary API in Chrome."""

import argparse
from contextlib import contextmanager
from io import BytesIO
import json
import os
from pathlib import Path
import re
import secrets
import socket
import tempfile
import threading
import time
from unittest.mock import patch

import httpx
from PIL import Image
from playwright.sync_api import sync_playwright
import uvicorn

from atlas import model, web
from browser_issue16_skills import assert_case, button, start, submit, turn_click


DRAFT = "8 名学生用时缩短，说明大家更喜欢新版。"
REVISION = "8 人完成同一任务的用时中位数从 12 分钟降至 8 分钟，尚未测量偏好。"
CRITERIA = ["引用记录中可核对的事实", "缩小主张并指出一个尚未验证的条件"]


def scripted_defense(request):
    """Only the two exact defense submissions have a scripted model response."""
    data = json.loads(json.loads(request.content)["messages"][1]["content"])
    assert data["teaching_skill"]["case"] == "defense" and data["criteria"] == CRITERIA
    if not data["dialogue"]:
        assert data["answer"] == DRAFT
        reply = dict(
            action="continue", anchor_index=1, probe="measurement",
            feedback="你记录了完成时间。偏好需要单独核对。",
            adjustment=dict(strategy="contrast", why="区分用时与偏好", next_step="核对指标"),
        )
    else:
        assert [x["answer"] for x in data["dialogue"]] == [DRAFT]
        assert data["answer"] == REVISION
        reply = dict(
            action="finish", feedback="改稿保留了用时变化，删去了“更喜欢”的推断。",
            marks=[
                dict(criterion=0, result="met", reason="「从 12 分钟降至 8 分钟」与记录相符。"),
                dict(criterion=1, result="met", reason="「尚未测量偏好」点明了未知项。"),
            ],
            adjustment=dict(strategy="transfer", why="还缺学生的选择", next_step="怎样直接了解这 8 人的偏好？"),
        )
    return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(reply)}}]})


def capture(page, name, focus, frames):
    """Keep full, unedited viewports in memory until all selected journeys pass."""
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert focus.evaluate("""el => {
      const r = el.getBoundingClientRect();
      return r.top >= 0 && r.bottom <= innerHeight && r.left >= 0 && r.right <= innerWidth
        && el.contains(document.elementFromPoint(r.left + r.width/2, r.top + r.height/2));
    }"""), name
    assert not re.search(r"https?://|[A-Za-z]:[\\/]|@|Bearer |github|学校|大学|账号|密码",
                         page.locator("body").inner_text(), re.I)
    raw = page.screenshot(caret="hide")
    with Image.open(BytesIO(raw)) as image:
        size = page.viewport_size
        assert image.format == "PNG" and image.size == (2 * size["width"], 2 * size["height"])
        image.verify()
    with Image.open(BytesIO(raw)) as image:
        assert not image.text and not image.getexif()
    frames[name] = raw


def detail(page):
    button(page, "练习记录").click()
    page.locator(".practiceRecordRow").first.click()
    panel = page.locator(".practiceDetail")
    panel.wait_for()
    return panel


def defense(page, frames):
    first = start(page, "模拟答辩")["exercise"]
    assert first["criteria"] == CRITERIA and "从 12 分钟降到 8 分钟" in first["prompt"]
    page.locator("#answer").fill(DRAFT)
    assert page.locator("#answer").input_value() == DRAFT
    capture(page, "defense-draft", page.locator(".livePaper"), frames)
    button(page, "返回").click()
    page.get_by_role("button", name=re.compile("继续对练")).click()
    assert page.locator("#answer").input_value() == DRAFT
    follow = turn_click(page, "回答")["exercise"]
    assert follow["criteria"] == CRITERIA and "直接说明学生偏好" in follow["prompt"]
    assert page.locator(".replyLead q").inner_text() == "说明大家更喜欢新版"
    row = assert_case(submit(page, REVISION, "答完这问就点评"), "defense", "pass")
    assert [m["title"] for m in row["marks"] if m["result"] == "met"] == CRITERIA
    panel = detail(page)
    assert REVISION in panel.inner_text() and "更喜欢" in panel.inner_text()
    capture(page, "defense-revision", panel.locator(".rubric"), frames)
    button(page, "回看整轮问答").click()
    assert page.locator(".roundLog p").all_text_contents() == [DRAFT, REVISION]


def chart(page, metric, values, answer, helped, name, frames):
    figure = page.locator(".caseChart")
    assert metric in figure.locator("figcaption").inner_text()
    assert figure.locator("strong").all_text_contents() == values
    assert page.locator("#answer").input_value() == ""
    page.locator("#answer").fill(answer)
    if helped:  # The unit shortcut can replace an accidental suffix before submission.
        button(page, "%").click()
        assert page.locator("#answer").input_value() == "10%"
    button(page, "个百分点").click()
    assert page.locator("#answer").input_value() == answer + "个百分点"
    assert page.locator("#helped").is_checked() == helped
    capture(page, name, page.locator(".livePaper"), frames)
    return assert_case(turn_click(page, "回答"), "points", "assisted" if helped else "pass")


def paper(page, frames):
    start(page, "百分点")
    correction = submit(page, "10%")["exercise"]
    assert correction["assisted"] and correction["path"][0]["answer"] == "10%"
    assert "单位" in page.locator(".coachAnswer").inner_text()
    assert page.locator(".replyLead q").inner_text() == "10%"
    first = chart(page, "第七天留存率", ["40%", "50%"], "10", True, "paper-unit", frames)
    fresh = turn_click(page, "换一题")["exercise"]
    assert not fresh["path"] and not fresh.get("assisted")
    second = chart(page, "第三十天回访率", ["50%", "65%"], "15", False, "paper-new", frames)
    assert first["skill_result"]["card"] != second["skill_result"]["card"]
    button(page, "练习记录").click()
    assert page.locator(".practiceRecordRow em").all_text_contents() == ["本题独立完成", "本题受助完成"]


    page.locator(".sheet").get_by_role("button", name="关闭", exact=True).first.click()
    transfer = turn_click(page, "独立复验")["exercise"]
    assert transfer["transfer"] and not transfer.get("hint")
    follow = submit(page, "7个百分点")["exercise"]
    assert not follow.get("input_options") and "不变" in follow["prompt"]
    result = submit(page, "不变")
    assert assert_case(result, "points", "pass")["skill_result"]["transfer"]
    assert not result.get("independent_check")


def rhythm(page, frames):
    original = start(page, "节拍诊断")["exercise"]
    for choice, question, advice, name in [
        ("停了", "只数第四拍和下一组第一拍", "只跟着点击声数拍，先不加右手", "rhythm-count"),
        ("连上了", "只做右手下扫", "留在闷弦下扫，先让右手接过第一拍", "rhythm-hand"),
    ]:
        if choice == "连上了":
            repeat = turn_click(page, "再试一次")["exercise"]
            assert repeat["prompt"] == original["prompt"] and not repeat["path"]
        button(page, "没试").click()
        assert page.locator("#answer").input_value() == "没试"
        button(page, choice).click()
        assert page.locator("#answer").input_value() == choice
        follow = turn_click(page, "回答")["exercise"]
        assert question in follow["prompt"] and follow["path"][0]["answer"] == choice
        button(page, "停了").click()
        row = assert_case(turn_click(page, "回答"), "rhythm", "pass")
        assert advice in row["reply"] and "不代表演奏达标" in detail(page).inner_text()
        button(page, "回看整轮问答").click()
        log = page.locator(".roundLog")
        assert log.locator("p").all_text_contents() == [choice, "停了"]
        assert question in log.inner_text() and advice in log.inner_text()
        capture(page, name, log, frames)
        button(page, "关闭").click()


@contextmanager
def local_api():
    with tempfile.TemporaryDirectory() as work, socket.socket() as sock, patch.dict(
        os.environ, ATLAS_DB=str(Path(work) / "review.db")
    ):
        sock.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(web.app, log_level="error"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 15
            while not server.started:
                assert thread.is_alive() and time.monotonic() < deadline
                time.sleep(0.05)
            yield "http://127.0.0.1:" + str(sock.getsockname()[1])
        finally:
            server.should_exit = True
            thread.join(timeout=5)


def rehearse(browser, api, base, guide, journey, width, height, frames):
    login = api.post(base + "/api/auth/register", data=dict(
        name="模拟学员" + guide, password=secrets.token_urlsafe()
    )).json()
    auth = {"Authorization": "Bearer " + login["token"]}
    cid = api.post(base + "/api/coaches", headers=auth, data=dict(guide=guide)).json()["id"]
    origin = dict(origin=base, localStorage=[dict(name="atlasToken", value=login["token"])])
    errors = []
    with browser.new_context(
        storage_state=dict(cookies=[], origins=[origin]), locale="zh-CN",
        viewport=dict(width=width, height=height), is_mobile=True, has_touch=True,
        device_scale_factor=2, reduced_motion="reduce", service_workers="block",
    ) as context:
        context.route("**/*", lambda r: r.continue_() if r.request.url.startswith(base + "/") else r.abort())
        page = context.new_page()
        page.set_default_timeout(12000)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(base)
        page.locator(".thread .row").first.click()
        page.wait_for_function("chatHistory?.ready")
        started = time.perf_counter()
        journey(page, frames)
        state = api.get(base + "/api/coaches/" + cid, headers=auth).json()
        assert not state.get("exercise") and not state["done"] and not state["mastery"]
        rows = [r for r in state["history"] if r.get("outcome")]
        assert [r["outcome"] for r in rows] == {
            "pitch": ["pass"], "paper": ["assisted", "pass", "pass"], "uke": ["pass", "pass"]
        }[guide]
        assert not errors, errors
        elapsed = time.perf_counter() - started
        print(f"{journey.__name__} {width}x{height} {elapsed:.2f}s")
        assert elapsed < 60


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    if not __debug__:
        parser.error("Run without optimization so all assertions are active.")
    parser.add_argument("--output", type=Path, help="Save six PNGs to a NEW directory after all checks pass")
    output = parser.parse_args().output
    if output and output.exists():
        parser.error("Output directory already exists. Choose a fresh path.")
    assert web.ROOT == Path(__file__).resolve().parents[1]
    assert Path(model.__file__).resolve().parent == web.ROOT / "services/coach/atlas"
    frames = {}
    with (
        patch.object(model, "client", side_effect=lambda: httpx.Client(
            base_url="https://offline.invalid", transport=httpx.MockTransport(scripted_defense)
        )) as client,
        patch.object(httpx.HTTPTransport, "handle_request", side_effect=AssertionError("Unexpected network")),
        local_api() as base, sync_playwright() as p,
    ):
        browser = p.chromium.launch(channel="chrome")
        print("Chrome", browser.version)
        api = p.request.new_context()
        try:
            rehearse(browser, api, base, "pitch", defense, 432, 864, frames)
            rehearse(browser, api, base, "paper", paper, 432, 864, frames)
            rehearse(browser, api, base, "uke", rhythm, 320, 640, frames)
            assert client.call_count == 2 and len(set(frames.values())) == 6
        finally:
            api.dispose()
            browser.close()
    if output:
        output.mkdir(parents=True)
        for name, raw in frames.items():
            (output / (name + ".png")).write_bytes(raw)
    print("3 journeys passed, 6 distinct frames, 2 scripted defense calls")


if __name__ == "__main__":
    main()
