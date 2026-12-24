"""Isolated Chrome and API checks for temporary adjustment offers."""
import os
import socket
import tempfile
import threading
import time
import uuid

import uvicorn
from atlas import model
from atlas.web import app
from playwright.sync_api import sync_playwright


def run(page, base):
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    req = page.context.request
    auth = req.post(base + "/api/auth/register", data={
        "name": "调整测试", "password": "only-for-test"
    }).json()
    headers = {"Authorization": "Bearer " + auth["token"]}

    def post(path, body):
        return req.post(base + "/api/" + path, headers=headers, data=body)

    def get(path):
        return req.get(base + "/api/" + path, headers=headers).json()

    coach = post("coaches", {"guide": "uke"}).json()["id"]
    other = post("coaches", {"guide": "pitch"}).json()["id"]
    path = "coaches/" + coach

    def turn(revision, command, **kw):
        result = post(path + "/turn", dict(revision=revision,
            request_id=uuid.uuid4().hex, command=command, **kw))
        assert result.ok, result.text()
        return result.json()

    state = get(path)
    state = turn(state["revision"], "rehearse", rehearsal={"task": {
        "title": "固定练习", "prompt": "保持四拍", "criteria": ["拍子不断"]
    }})
    exercise = state["exercise"]
    target = state["plan"]["nodes"][0]["title"]
    state = turn(state["revision"], "talk",
        text="今天只有一分钟，这周先练" + target + "，明晚八点再提醒我")
    offers = state["history"][-1]["adjustment_offers"]
    assert [o["kind"] for o in offers] == ["minutes", "focus", "reminder"], offers
    page.goto(base)
    page.evaluate("t => localStorage.setItem('atlasToken', t)", auth["token"])
    page.evaluate("localStorage.setItem('daily:调整测试', '30')")
    page.reload()
    page.get_by_role("button", name="成长", exact=True).click()
    page.locator('[data-budget="30"]').click()
    assert page.evaluate("localStorage.getItem('daily:调整测试')") == "30"
    page.evaluate("id => enter(id)", coach)
    page.get_by_text("查看调整", exact=True).click()
    assert page.locator(".adjustmentEntry").count() == 3
    assert page.locator(".adjustmentEntry small").filter(has_text="账号今日安排").is_visible()
    for width in (320, 360, 390, 432):
        page.set_viewport_size({"width": width, "height": 760})
        page.evaluate("document.documentElement.style.fontSize = '125%'")
        assert page.locator(".adjustmentSheet").evaluate(
            "e => {e.querySelector('.adjustmentEntry p').textContent = '很长的中文目标'.repeat(30); return e.scrollWidth <= e.clientWidth}"
        )
    page.evaluate("document.documentElement.style.fontSize = ''")
    def entry(kind):
        return page.locator(".adjustmentEntry").filter(has=page.get_by_text(kind, exact=True))

    posts = []
    page.on("request", lambda r: posts.append(r.post_data_json) if
        r.method == "POST" and r.url.endswith("/adjustment") else None)
    # A second click in the same event loop must not send a second request.
    entry("今日时限").get_by_text("确认此项").evaluate("b => {b.click(); b.click()}")
    entry("今日时限").get_by_text("已生效").wait_for()
    assert len(posts) == 1 and posts[0]["offer"] == offers[0]["id"]
    entry("周内重点").get_by_text("确认此项").click()
    entry("周内重点").get_by_text("已生效").wait_for()
    assert posts[-1]["offer"] == offers[1]["id"]
    entry("单次来信").get_by_text("确认此项").click()
    entry("单次来信").get_by_text("已生效").wait_for()
    item = get("today?minutes=30")[0]
    assert item["minutes"] == 1 and item["launch"]["budget"] == 30
    launch = {"revision": item["revision"], "request_id": uuid.uuid4().hex,
        "launch": item["launch"]}
    ready = post(path + "/launch", launch)
    assert ready.ok, ready.text()
    done = post(path + "/launch", {**launch, "response": "第一拍停了"})
    assert done.ok, done.text()
    # A different client changes the revision before undo.
    latest = get(path)
    assert post(path + "/remember", {"revision": latest["revision"], "remember": "周末练"}).ok
    page.locator("#text").fill("保留这份草稿")
    entry("今日时限").get_by_text("撤销此项").click()
    page.get_by_text("状态已变化，请重新选择。", exact=True).wait_for()
    assert page.locator("#text").input_value() == "保留这份草稿"
    entry("今日时限").get_by_text("撤销此项").click()
    entry("今日时限").get_by_text("已撤销").wait_for()
    assert get(path)["exercise"]["id"] == exercise["id"]
    assert get(path)["done"] == state["done"]
    assert page.evaluate("localStorage.getItem('daily:调整测试')") == "30"
    assert get("today?minutes=30")[0]["launch"]["budget"] == 30
    assert not post("coaches/" + other + "/adjustment", {
        "revision": get("coaches/" + other)["revision"], "undo": offers[1]["id"]
    }).ok
    entry("周内重点").get_by_text("撤销此项").click()
    entry("周内重点").get_by_text("已撤销").wait_for()
    entry("单次来信").get_by_text("撤销此项").click()
    entry("单次来信").get_by_text("已撤销").wait_for()
    # A newer offer replaces an unconfirmed one of the same kind.
    current = get(path)
    first = turn(current["revision"], "talk", text="今天只有五分钟")
    second = turn(first["revision"], "talk", text="今天只有十分钟")
    latest_id = second["history"][-1]["adjustment_offers"][0]["id"]
    assert second["history"][-2]["adjustment_offers"][0]["status"] == "expired"
    page.get_by_label("关闭", exact=True).click()
    page.evaluate("id => enter(id)", coach)
    page.get_by_text("查看调整", exact=True).click()
    assert page.get_by_text("已过期", exact=True).count() >= 1
    active = page.locator(".adjustmentEntry").filter(
        has=page.get_by_text("10 分钟", exact=True)).first
    # An uncertain POST and failed reread must not show success or retry a write.
    page.route("**/api/coaches/" + coach + "/adjustment", lambda r: r.abort(), times=1)
    page.route("**/api/coaches/" + coach, lambda r: r.abort(), times=1)
    active.get_by_text("确认此项").click()
    page.get_by_text("无法核对最新状态，请重新读取。", exact=False).wait_for()
    page.get_by_text("重新读取", exact=True).click()
    page.get_by_text("已重新读取，请重新选择。", exact=True).wait_for()
    assert get(path)["history"][-1]["adjustment_offers"][0]["status"] == "confirmable"
    assert get(path)["history"][-1]["adjustment_offers"][0]["id"] == latest_id
    page.get_by_label("关闭", exact=True).click()
    page.evaluate("id => enter(id)", other)
    page.get_by_label("私教记忆", exact=True).click()
    page.get_by_text("学习调整", exact=True).click()
    assert page.get_by_text("暂无学习调整。", exact=True).is_visible()
    assert not errors, errors


if __name__ == "__main__":
    def scripted(*args, **kwargs):
        raise AssertionError("Unexpected paid model call")

    model.decide = scripted
    with tempfile.TemporaryDirectory() as work, socket.socket() as sock:
        os.environ["ATLAS_DB"] = work + "/adjustments.db"
        sock.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        while not server.started:
            assert thread.is_alive()
            time.sleep(0.05)
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(channel="chrome")
                try:
                    run(browser.new_page(viewport={"width": 390, "height": 820}),
                        "http://127.0.0.1:" + str(sock.getsockname()[1]))
                finally:
                    browser.close()
        finally:
            server.should_exit = True
            thread.join(timeout=5)
    print("Adjustment browser checks passed")
