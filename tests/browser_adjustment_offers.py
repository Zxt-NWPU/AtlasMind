"""Isolated Chrome and API checks for temporary adjustment offers."""
import os
import socket
import tempfile
import threading
import time
import uuid

import uvicorn
from atlas import api, model
from types import SimpleNamespace

from atlas.web import app
from playwright.sync_api import sync_playwright

clock = [time.time()]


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
    page.goto(base)
    page.evaluate("t => localStorage.setItem('atlasToken', t)", auth["token"])
    page.evaluate("localStorage.setItem('daily:调整测试', '30')")
    page.reload()
    page.get_by_role("button", name="成长", exact=True).click()
    page.locator('[data-budget="30"]').click()
    assert page.evaluate("localStorage.getItem('daily:调整测试')") == "30"
    def enter_coach(name):
        if page.get_by_label("返回私教").count():
            page.get_by_label("返回私教").click()
        elif not page.locator("main.inbox").count():
            page.get_by_role("button", name="私教", exact=True).click()
        page.locator("main.inbox").wait_for()
        page.locator(".thread .row").filter(has_text=name).first.click()
        page.locator("#text").wait_for()

    def source_link(row_id):
        return page.locator('.response[data-message-id="' + row_id + '"] .adjustmentLink')

    enter_coach(state["name"])
    page.locator("#text").fill("今天只有一分钟，这周先练" + target + "，明晚八点再提醒我")
    page.locator("#text").press("Control+Enter")
    page.wait_for_function("!busy && !document.querySelector('#text').value")
    state = get(path)
    offers = state["history"][-1]["adjustment_offers"]
    source = state["history"][-1]["id"]
    assert [o["kind"] for o in offers] == ["minutes", "focus", "reminder"], offers
    source_link(source).click()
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
    # The server commits, but the browser loses the response. Read the same ID.
    def commit_then_disconnect(route):
        result = route.fetch()
        assert result.ok
        route.abort()

    page.route("**/api/coaches/" + coach + "/adjustment", commit_then_disconnect, times=1)
    entry("今日时限").get_by_text("确认限时").click()
    entry("今日时限").get_by_text("已生效").wait_for()
    assert len(posts) == 1 and posts[0]["offer"] == offers[0]["id"]
    assert get(path + "/turns/" + posts[0]["request_id"])["status"] == "completed"
    assert posts[0]["revision"] == state["revision"]
    entry("周内重点").get_by_text("确认重点").click()
    entry("周内重点").get_by_text("已生效").wait_for()
    assert posts[-1]["offer"] == offers[1]["id"]
    assert posts[-1]["revision"] == posts[0]["revision"] + 1
    entry("单次来信").get_by_text("确认来信").click()
    entry("单次来信").get_by_text("已生效").wait_for()
    item = get("today?minutes=30")[0]
    assert item["minutes"] == 1 and item["launch"]["budget"] == 30
    launch_posts = []
    page.on("request", lambda r: launch_posts.append(r.post_data_json) if
        r.method == "POST" and r.url.endswith("/launch") else None)
    page.get_by_text("返回原消息", exact=True).click()
    assert page.locator('.litReply').get_attribute('data-message-id') == source
    page.get_by_label("返回私教").click()
    page.get_by_role("button", name="成长", exact=True).click()
    page.locator('[data-budget="30"]').click()
    page.get_by_text("开始热身", exact=True).click()
    page.locator(".launchWarmup textarea").fill("第一拍停了")
    page.get_by_role("button", name="记录试做").click()
    page.get_by_text("开始热身", exact=True).wait_for()
    assert len(launch_posts) == 2, launch_posts
    assert all(p["launch"] == item["launch"] for p in launch_posts)
    assert launch_posts[-1]["response"] == "第一拍停了"
    # A second coach's limit participates in the account-wide minimum.
    other_path = "coaches/" + other
    other_state = get(other_path)
    proposed = post(other_path + "/turn", dict(revision=other_state["revision"],
        request_id=uuid.uuid4().hex, text="今天只有五分钟")).json()
    other_offer = proposed["history"][-1]["adjustment_offers"][0]["id"]
    assert post(other_path + "/adjustment", dict(revision=proposed["revision"],
        request_id=uuid.uuid4().hex, offer=other_offer)).ok
    # A different client changes the revision before undo.
    enter_coach(state["name"])
    source_link(source).click()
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
    assert get("today?minutes=30")[0]["minutes"] <= 5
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
    enter_coach(state["name"])
    source_link(second["history"][-2]["id"]).click()
    assert page.get_by_text("已过期", exact=True).count() >= 1
    page.get_by_label("关闭", exact=True).click()
    source_link(second["history"][-1]["id"]).click()
    active = page.locator(".adjustmentEntry").filter(
        has=page.get_by_text("10 分钟", exact=True)).first
    # An absent request is only retried after an explicit choice.
    page.route("**/api/coaches/" + coach + "/adjustment", lambda r: r.abort(), times=1)
    page.route("**/api/coaches/" + coach, lambda r: r.abort(), times=1)
    active.get_by_text("确认限时").click()
    page.get_by_text("尚未执行，可手动恢复草稿或重试", exact=True).wait_for()
    count = len(posts)
    page.get_by_text("重新检查", exact=True).click()
    page.get_by_text("手动重试", exact=True).wait_for()
    assert len(posts) == count
    assert get(path)["history"][-1]["adjustment_offers"][0]["status"] == "confirmable"
    page.get_by_label("关闭", exact=True).click()
    assert get(path)["history"][-1]["adjustment_offers"][0]["id"] == latest_id
    enter_coach(other_state["name"])
    page.get_by_label("私教记忆", exact=True).click()
    page.get_by_text("学习调整", exact=True).click()
    assert page.get_by_text("已生效", exact=True).is_visible()
    page.get_by_label("关闭", exact=True).click()
    # The same confirmed limit expires on the next Beijing calendar day.
    clock[0] += 86400
    after = get(other_path)
    assert after["history"][-1]["adjustment_offers"][0]["status"] == "expired"
    assert not after.get("adjustments", {}).get("minutes")
    assert get("today?minutes=30")[0]["launch"]["budget"] == 30
    stale = post(path + "/launch", {"revision": item["revision"],
        "request_id": uuid.uuid4().hex, "launch": item["launch"]})
    assert stale.status == 409
    for text, minutes in (("今天有120分钟", 120), ("今天没空", 0)):
        r = post(other_path + "/turn", dict(revision=after["revision"],
            request_id=uuid.uuid4().hex, text=text))
        assert r.ok, r.text()
        after = r.json()
        candidate = after["history"][-1]["adjustment_offers"][0]
        assert candidate["minutes"] == minutes
        r = post(other_path + "/adjustment", dict(revision=after["revision"],
            request_id=uuid.uuid4().hex, offer=candidate["id"]))
        assert r.ok, r.text()
        after = r.json()
    assert get("today?minutes=30") == []
    assert post(other_path + "/adjustment", dict(revision=after["revision"],
        request_id=uuid.uuid4().hex, undo=candidate["id"])).ok
    assert get("today?minutes=30")[0]["launch"]["budget"] == 30
    assert not errors, errors


if __name__ == "__main__":
    def scripted(*args, **kwargs):
        raise AssertionError("Unexpected paid model call")

    model.decide = scripted
    api.time = SimpleNamespace(time=lambda: clock[0], monotonic=time.monotonic)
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
