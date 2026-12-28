"""Issue 16 skill journeys. Real local API, synthetic accounts and scripted pitch model."""

import json
import os
from pathlib import Path
import re
import socket
import tempfile
import threading
import time

import httpx
from playwright.sync_api import sync_playwright
import uvicorn

from atlas import model
from atlas.web import app


def script_model():
    calls = []

    def handle(request):
        body = json.loads(request.content)
        payload = json.loads(body["messages"][1]["content"])
        assert payload["teaching_skill"]["case"] == "defense", payload
        calls.append(payload)
        adjustment = dict(strategy="contrast", why="区分记录和偏好", next_step="缩小结论范围")
        if not payload["dialogue"]:
            reply = dict(action="continue", feedback="用时和偏好需要分别核对。",
                         anchor_index=1, probe="measurement", adjustment=adjustment)
        else:
            reply = dict(action="finish", feedback="改稿保留了读数和结论边界。",
                         adjustment=adjustment, marks=[
                             dict(criterion=0, result="met", reason="引用了「8名学生」"),
                             dict(criterion=1, result="met", reason="说明「尚未测量偏好」"),
                         ])
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(reply, ensure_ascii=False)}}]})

    model.client = lambda: httpx.Client(base_url="https://script.invalid", transport=httpx.MockTransport(handle))
    return calls


def button(page, name):
    return page.get_by_role("button", name=name, exact=True)


def turn_click(page, name):
    with page.expect_response(lambda r: r.request.method == "POST" and r.url.endswith("/turn")) as response:
        button(page, name).click()
    r = response.value
    assert r.ok, (r.status, r.text())
    result = r.json()
    page.wait_for_function("!busy")
    return result


def shot(page, name):
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    if folder := os.getenv("ISSUE16_SKILL_SHOTS"):
        page.screenshot(path=str(Path(folder) / (name + ".png")), animations="disabled")


def coach(browser, base, guide, width, label):
    context = browser.new_context(viewport={"width": width, "height": 810})
    api = context.request
    login = api.post(base + "/api/auth/register", data=dict(name="专项测试" + label, password="testing-only")).json()
    headers = {"Authorization": "Bearer " + login["token"]}
    cid = api.post(base + "/api/coaches", headers=headers, data=dict(guide=guide)).json()["id"]
    path = base + "/api/coaches/" + cid
    page = context.new_page()
    page.set_default_timeout(15000)
    errors, posts = [], []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("request", lambda r: posts.append(r.post_data_json) if r.method == "POST" and r.url.endswith("/turn") else None)
    page.goto(base)
    page.evaluate("t => localStorage.setItem('atlasToken', t)", login["token"])
    page.reload()
    page.locator(".thread .row").first.click()
    page.wait_for_function("chatHistory?.ready")
    return context, page, lambda: api.get(path, headers=headers).json(), posts, errors


def start(page, name):
    page.get_by_label("更多工具").click()
    page.locator(".chatMenu summary").filter(has_text="更多练法").click()
    return turn_click(page, name)


def submit(page, text, label="回答"):
    page.locator("#answer").fill(text)
    return turn_click(page, label)


def assert_case(state, case, outcome):
    row = state["history"][-1]
    assert row["skill_result"]["case"] == case and row["skill_result"]["scope"] == "case_only", row
    assert row["outcome"] == outcome, row
    assert not state["done"] and not state["mastery"] and not state["reviews"]
    return row


def paper_journey(browser, base):
    context, page, read, posts, errors = coach(browser, base, "paper", 390, "读图")
    try:
        state = start(page, "百分点")
        assert "40%" in state["exercise"]["prompt"] and "50%" in state["exercise"]["prompt"]
        assert page.locator(".caseChoices button").all_text_contents() == state["exercise"]["input_options"]
        shot(page, "paper-390")
        page.locator("#answer").fill("10%")
        button(page, "返回").click()
        page.get_by_role("button", name=re.compile("继续对练")).click()
        assert page.locator("#answer").input_value() == "10%"
        state = turn_click(page, "回答")
        assert state["exercise"]["assisted"] and state["exercise"]["path"][0]["answer"] == "10%"
        assert "单位" in page.locator(".coachAnswer").inner_text()
        page.locator("#answer").fill("10个百分点")
        turn_click(page, "给我提示")
        assert page.locator("#answer").input_value() == "10个百分点"
        turn_click(page, "再提示一点")
        assert page.locator("#answer").input_value() == "10个百分点"
        shot(page, "paper-hints-390")
        state = turn_click(page, "回答")
        assert_case(state, "points", "assisted")
        assert_case(read(), "points", "assisted")
        state = turn_click(page, "换一题")
        assert "65%" in state["exercise"]["prompt"]
        assert page.locator("#answer").input_value() == ""
        state = submit(page, "15个百分点")
        assert_case(state, "points", "pass")
        button(page, "练习记录").click()
        assert page.get_by_text("本题独立完成", exact=True).count()
        assert page.get_by_text("本题受助完成", exact=True).count()
        button(page, "关闭").click()
        button(page, "返回私教").click()
        button(page, "成长").click()
        page.locator(".dashboard").wait_for()
        assert not page.get_by_text("前后对照", exact=True).count()
        page.locator(".shortcuts button").filter(has_text="挑战").click()
        page.locator(".archive .entryRow").first.click()
        assert "本关通过" not in page.locator(".journalPost").inner_text()
        assert "本题独立答对" in page.locator(".journalPost").inner_text()
        assert not errors, errors
    finally:
        context.close()


def relative_journey(browser, base):
    context, page, read, _, errors = coach(browser, base, "paper", 432, "增长率")
    try:
        state = start(page, "增长率")
        assert "40%" in state["exercise"]["prompt"] and "50%" in state["exercise"]["prompt"]
        state = submit(page, "25%")
        assert_case(state, "relative", "pass")
        assert_case(read(), "relative", "pass")
        assert not errors, errors
    finally:
        context.close()


def rhythm_journey(browser, base):
    context, page, read, _, errors = coach(browser, base, "uke", 320, "节拍")
    try:
        page.add_style_tag(content="html {font-size:125% !important}")
        state = start(page, "节拍诊断")
        shot(page, "rhythm-320-large")
        page.set_viewport_size({"width": 320, "height": 430})
        page.locator("#answer").fill("这是用于核对长中文输入和键盘区域的观察记录。" * 25)
        button(page, "回答").scroll_into_view_if_needed()
        box = button(page, "回答").bounding_box()
        assert box and 0 <= box["y"] and box["y"] + box["height"] <= 431
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.set_viewport_size({"width": 320, "height": 810})
        state = submit(page, "停了")
        assert "第四拍" in state["exercise"]["prompt"]
        state = submit(page, "停了")
        row = assert_case(state, "rhythm", "pass")
        assert "只跟着点击声" in row["reply"]
        button(page, "再试一次").click()
        page.locator("#answer").wait_for()
        assert page.locator("#answer").input_value() == ""
        submit(page, "连上了")
        assert "右手" in page.locator(".livePaper>h2").inner_text()
        state = submit(page, "停了")
        row = assert_case(state, "rhythm", "pass")
        assert "闷弦下扫" in row["reply"]
        button(page, "再试一次").click()
        page.locator("#answer").wait_for()
        submit(page, "连上了")
        submit(page, "连上了")
        assert "左手" in page.locator(".livePaper>h2").inner_text()
        state = submit(page, "停了")
        row = assert_case(state, "rhythm", "pass")
        assert "左手提前" in row["reply"]
        button(page, "练习记录").click()
        page.get_by_role("button", name=re.compile("隔离动作与节拍停顿")).first.click()
        page.locator(".practiceDetail").wait_for()
        assert page.get_by_text("记录范围", exact=True).count() == 0
        assert "左手提前" in page.locator(".practiceDetail").inner_text()
        assert_case(read(), "rhythm", "pass")
        assert not errors, errors
    finally:
        context.close()


def pitch_journey(browser, base):
    context, page, read, _, errors = coach(browser, base, "pitch", 432, "答辩")
    try:
        state = start(page, "模拟答辩")
        assert "大家更喜欢新版" in state["exercise"]["prompt"]
        shot(page, "pitch-432")
        # Browser font and reduced viewport simulate large text and an IME area.
        page.add_style_tag(content="html {font-size:125% !important}")
        page.set_viewport_size({"width": 432, "height": 430})
        page.locator("#answer").fill("这是一段用于检查长中文换行与草稿保留的答辩说明。" * 30)
        button(page, "回答").scroll_into_view_if_needed()
        box = button(page, "回答").bounding_box()
        assert box and 0 <= box["y"] < 430 and box["y"] + box["height"] <= 431, box
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.set_viewport_size({"width": 432, "height": 810})
        state = submit(page, "8名学生，证明大家喜欢新版")
        assert "直接说明学生偏好" in state["exercise"]["prompt"]
        assert page.locator("#answer").input_value() == ""
        state = submit(page, "8名学生用时缩短，尚未测量偏好。", "答完这问就点评")
        assert_case(state, "defense", "pass")
        button(page, "练习记录").click()
        page.get_by_role("button", name=re.compile("模拟评委质疑与改稿")).first.click()
        button(page, "回看整轮问答").click()
        assert "证明大家喜欢新版" in page.locator(".roundLog").inner_text()
        assert "尚未测量偏好" in page.locator(".roundLog").inner_text()
        assert_case(read(), "defense", "pass")
        assert not errors, errors
    finally:
        context.close()


def option_and_network_journey(browser, base):
    # Frozen server choices only edit the draft, even during connection recovery.
    context, page, read, posts, errors = coach(browser, base, "paper", 390, "选项恢复")
    try:
        issued = start(page, "百分点")
        assert issued["exercise"]["input_options"] == ["个百分点", "%"]
        before = len(posts)
        page.locator("#answer").fill("10")
        button(page, "%").click()
        assert page.locator("#answer").input_value() == "10%"
        button(page, "个百分点").click()
        assert page.locator("#answer").input_value() == "10个百分点"
        assert not page.locator("#answer").evaluate("el => el === document.activeElement")
        assert len(posts) == before and not read()["exercise"].get("path")
        # A lost connection keeps the original request identity and draft.
        context.set_offline(True)
        button(page, "回答").click()
        page.get_by_text("结果尚不明确，请稍后检查").wait_for()
        assert len(posts) == before + 1
        request_id = posts[-1]["request_id"]
        context.set_offline(False)
        page.wait_for_timeout(250)
        assert len(posts) == before + 1
        button(page, "重新检查").click()
        button(page, "手动重试").wait_for()
        assert read()["exercise"]["id"] == posts[-1]["exercise_id"]
        # Only an explicit retry sends again. The server commits once, and the
        # browser then loses that response, so recovery must read its receipt.
        committed = []

        def lose_response(route):
            response = route.fetch()
            assert response.ok
            committed.append(route.request.post_data_json["request_id"])
            route.abort("failed")

        receipts = []
        page.on("request", lambda r: receipts.append(r.url) if "/turns/" in r.url else None)
        page.route("**/api/coaches/*/turn", lose_response, times=1)
        button(page, "手动重试").click()
        page.wait_for_function("s?.history.at(-1)?.skill_result?.case === 'points'")
        assert len(committed) == 1 and committed[0] == request_id and len(posts) == before + 2, (committed, request_id, [p["request_id"] for p in posts], before)
        assert any(committed[0] in url for url in receipts)
        assert_case(read(), "points", "pass")
        assert not errors, errors
    finally:
        context.close()


def rhythm_options_and_legacy(browser, base):
    # Server action choices and legacy-field omission, backed by real turns.
    context, page, read, posts, errors = coach(browser, base, "uke", 320, "动作选项")
    try:
        issued = start(page, "节拍诊断")
        assert issued["exercise"]["input_options"] == ["连上了", "停了", "没试"]
        before = len(posts)
        button(page, "停了").click()
        button(page, "连上了").click()
        assert page.locator("#answer").input_value() == "连上了"
        assert len(posts) == before and not read()["exercise"].get("path")
        with page.expect_response(lambda r: r.request.method == "POST" and r.url.endswith("/turn")) as response:
            button(page, "回答").evaluate("el => { el.click(); el.click(); }")
        assert response.value.ok
        page.locator(".coachAnswer").wait_for()
        assert len(posts) == before + 1
        assert page.locator("#answer").input_value() == ""
        assert page.locator(".caseChoices button").all_text_contents() == read()["exercise"]["input_options"]
        assert_case(submit(page, "停了"), "rhythm", "pass")
        assert_case(read(), "rhythm", "pass")
        assert not errors, errors
    finally:
        context.close()

    context, page, read, _, errors = coach(browser, base, "paper", 390, "旧题")
    try:
        def omit_new_fields(route):
            response = route.fetch()
            data = response.json()
            for key in ("case_kind", "comparison", "path", "input_options"):
                data["exercise"].pop(key, None)
            route.fulfill(response=response, json=data)

        page.route("**/api/coaches/*/turn", omit_new_fields, times=1)
        start(page, "百分点")
        # Without case_kind the existing generic dialogue card opens the question.
        page.get_by_role("button", name=re.compile("继续对练")).click()
        assert "40%" in page.locator(".livePaper>h2").inner_text()
        assert not page.locator(".caseChart, .caseChoices button").count()
        assert_case(submit(page, "10个百分点"), "points", "pass")
        assert_case(read(), "points", "pass")
        assert not errors, errors
    finally:
        context.close()


if __name__ == "__main__":
    calls = script_model()
    with tempfile.TemporaryDirectory() as work, socket.socket() as sock:
        os.environ["ATLAS_DB"] = work + "/issue16-skills.db"
        sock.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        while not server.started:
            assert thread.is_alive()
            time.sleep(0.05)
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(channel="chrome")
                base = "http://127.0.0.1:" + str(sock.getsockname()[1])
                for journey in (paper_journey, relative_journey, rhythm_journey, pitch_journey,
                                option_and_network_journey, rhythm_options_and_legacy):
                    journey(browser, base)
                browser.close()
            assert len(calls) == 2, calls
        finally:
            server.should_exit = True
            thread.join(timeout=5)
    print("Issue 16 skill journeys passed (Chrome, local API, scripted model)")
