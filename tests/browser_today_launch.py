"""Exercise server launches with an isolated database and scripted model."""
import json
import os
import socket
import tempfile
import threading
import time
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import patch

import uvicorn
import httpx
import pytest
from playwright.sync_api import sync_playwright
from atlas import api, model
from atlas.domain import Decision
from atlas.review import BEIJING
from atlas.web import app


def decide(*_):
    return Decision(action="assess", reply="先试这道题。", exercise=dict(
        kind="order", title="四拍排序", prompt="排好两个动作。",
        items=["下扫", "准备"], criteria=["顺序正确"], answer_key=[1, 0],
    )), []


def verify_limits_and_day(request, base):
    """Real HTTP calls at both duration bounds and Beijing midnight."""
    auth = request.post(base + "/api/auth/register", data={
        "name": "时间边界测试", "password": "only-for-test"
    }).json()
    headers = {"Authorization": "Bearer " + auth["token"]}
    coach = request.post(base + "/api/coaches", headers=headers, data={"guide": "uke"}).json()["id"]
    path = base + "/api/coaches/" + coach
    now = [datetime(2026, 12, 21, 23, 59, 59, tzinfo=BEIJING).timestamp()]
    def post(suffix, data):
        response = request.post(path + suffix, headers=headers, data=data)
        assert response.ok, response.text()
        return response.json()
    def propose(text, rid):
        state = request.get(path, headers=headers).json()
        state = post("/turn", {"command": "talk", "text": text, "revision": state["revision"], "request_id": rid})
        offer = state["history"][-1]["adjustment_offers"][0]
        return post("/adjustment", {"revision": state["revision"], "offer": offer["id"], "request_id": rid + "_confirm"}), offer
    with patch.object(api, "time", SimpleNamespace(time=lambda: now[0], monotonic=time.monotonic)):
        state, low = propose("今天只有1分钟", "low")
        assert low["minutes"] == 1
        old = request.get(base + "/api/today?minutes=30", headers=headers).json()[0]
        assert old["launch"]["minutes"] == 1 and old["launch"]["day"] == "2026-12-21"
        now[0] += 2
        stale = request.post(path + "/launch", headers=headers, data={
            "revision": old["revision"], "request_id": "after_midnight", "launch": old["launch"]
        })
        assert stale.status == 409 and stale.json()["detail"]["code"] == "launch_stale"
        state, high = propose("今天有120分钟", "high")
        assert high["minutes"] == 120
        today = request.get(base + "/api/today?minutes=30", headers=headers).json()[0]
        assert today["launch"]["day"] == "2026-12-22" and today["launch"]["budget"] == 30
        state, zero = propose("今天没空", "zero")
        assert zero["minutes"] == 0 and request.get(base + "/api/today?minutes=30", headers=headers).json() == []
        post("/adjustment", {"revision": state["revision"], "undo": zero["id"], "request_id": "undo_zero"})
        assert request.get(base + "/api/today?minutes=30", headers=headers).json()


def verify_live_contract(base, real_decide):
    """Run the existing six-kind contract scenario through the live HTTP server."""
    from test_practice_integration import test_reference_launch_contract

    with pytest.MonkeyPatch.context() as patches, httpx.Client(base_url=base) as client:
        patches.delenv("ATLAS_CONTRACT_SAMPLE", raising=False)
        patches.setattr(model, "decide", real_decide)
        auth = client.post("/api/auth/register", json={
            "name": "六类启动测试", "password": "only-for-test"
        }).json()
        client.headers["Authorization"] = "Bearer " + auth["token"]
        test_reference_launch_contract((client, None), patches)


def run(page, base):
    page.set_default_timeout(8000)
    req = page.context.request
    auth = req.post(base + "/api/auth/register", data={"name": "热身测试", "password": "only-for-test"}).json()
    headers = {"Authorization": "Bearer " + auth["token"]}
    coach = req.post(base + "/api/coaches", headers=headers, data={"guide": "uke"}).json()["id"]
    path = base + "/api/coaches/" + coach
    lesson = req.get(base + "/api/today?minutes=30", headers=headers).json()[0]
    opened = req.post(path + "/launch", headers=headers, data={
        "revision": lesson["revision"], "request_id": "real_lesson", "launch": lesson["launch"]
    }).json()
    assert opened["response_type"] == "action" and opened["kind"] == "lesson" and opened["lesson"]
    assert req.get(path + "/turns/real_lesson", headers=headers).json()["status"] == "absent"
    original = req.post(path + "/turn", headers=headers, data={
        "command": "interview", "revision": 0, "request_id": "original", "text": ""
    }).json()
    exercise_id = original["exercise"]["id"]
    page.goto(base)
    page.evaluate("t => localStorage.setItem('atlasToken', t)", auth["token"])
    page.reload()
    page.get_by_text("成长", exact=True).first.click()
    page.get_by_text("30 分钟", exact=True).click()
    page.locator(".agendaItem").first.wait_for()
    # Confirm the offer in the coach conversation.
    page.get_by_text("私教", exact=True).first.click()
    page.locator(".row").first.click()
    page.locator(".conversation").wait_for()
    page.get_by_label("消息", exact=True).fill("今天只有一分钟")
    page.get_by_label("发送", exact=True).click()
    page.locator(".wait").wait_for(state="detached")
    page.locator(".adjustmentLink").click()
    page.get_by_text("确认限时", exact=True).click()
    page.get_by_text("撤销此项", exact=True).wait_for()
    offered = req.get(path, headers=headers).json()
    offer = offered["history"][-1]["adjustment_offers"][0]
    page.get_by_label("关闭", exact=True).click()
    page.get_by_label("返回私教", exact=True).click()
    page.get_by_text("成长", exact=True).first.click()
    page.locator('.agendaItem').first.wait_for()
    assert page.get_by_text("30 分钟", exact=True).get_attribute("aria-pressed") == "true"
    assert page.locator(".agendaTask").first.get_by_text("1 分钟", exact=False).is_visible()
    posts = []
    def watch(route):
        posts.append(json.loads(route.request.post_data))
        route.continue_()
    page.route("**/api/coaches/" + coach + "/launch", watch)
    page.get_by_text("开始热身", exact=True).click()
    page.get_by_text("短热身 · 1 分钟", exact=True).wait_for()
    page.locator(".launchWarmup textarea").fill("第二组第一拍停了，" * 40)
    for width in (320, 360, 390, 432):
        page.set_viewport_size({"width": width, "height": 700})
        page.evaluate("document.documentElement.style.fontSize='125%'")
        assert page.locator(".launchWarmup").evaluate("e => e.scrollWidth <= e.clientWidth")
    page.locator(".launchWarmup textarea").fill("第二组第一拍停了")
    page.locator(".launchWarmup").evaluate("form => { form.requestSubmit(); form.requestSubmit(); }")
    page.locator(".launchWarmup").wait_for(state="detached")
    assert len(posts) == 2 and posts[0]["request_id"] != posts[1]["request_id"]
    assert posts[0]["launch"] == posts[1]["launch"]
    assert posts[1]["launch"]["minutes"] == 1 and posts[1]["launch"]["budget"] == 30
    saved = req.get(path, headers=headers).json()
    assert saved["exercise"]["id"] == exercise_id and saved["done"] == original["done"]
    assert saved["history"][-1]["command"] == "warmup"
    page.get_by_text("私教", exact=True).first.click()
    page.locator(".row").first.click()
    page.get_by_label("私教记忆", exact=True).click()
    page.get_by_text("学习调整", exact=True).click()
    page.get_by_text("撤销此项", exact=True).click()
    page.get_by_text("已撤销此项。", exact=True).wait_for()
    page.get_by_label("关闭", exact=True).click()
    page.get_by_label("返回私教", exact=True).click()
    page.get_by_text("成长", exact=True).first.click()
    page.locator(".agendaItem").first.wait_for()
    assert page.get_by_text("30 分钟", exact=True).get_attribute("aria-pressed") == "true"
    saved = req.get(path, headers=headers).json()
    assert saved["exercise"]["id"] == exercise_id
    assert any(o["id"] == offer["id"] and o["status"] == "revoked"
               for r in saved["history"] for o in r.get("adjustment_offers", []))

    # Resume uses the lightweight response and the original exercise.
    resume = req.get(base + "/api/today?minutes=30", headers=headers).json()[0]
    assert resume["launch"]["kind"] == "resume"
    page.locator(".agendaItem").first.click()
    page.locator("#options, .livePaper").first.wait_for()
    assert page.evaluate("s.exercise.id") == exercise_id
    def back_from_exercise():
        page.get_by_label("返回", exact=True).first.click()
        page.locator(".agendaItem").first.wait_for()
    back_from_exercise()

    # Exercise legacy and malformed response handling separately from the live API.
    endpoint = "**/api/coaches/" + coach + "/launch"
    def selection(kind):
        return {"coach": coach, "revision": saved["revision"], "launch": {
            **resume["launch"], "kind": kind
        }}
    def open_task(task):
        page.evaluate("task => { void openServerLaunch(task, {onBack: () => growth()}); }", task)
    for kind in ("practice", "review", "letter"):
        seen = []
        def full(route):
            seen.append(json.loads(route.request.post_data))
            route.fulfill(json={**saved, "response_type": "coach", "launch_kind": kind})
        page.route(endpoint, full, times=1)
        open_task(selection(kind))
        page.locator("#options, .livePaper").first.wait_for()
        assert seen[0]["launch"]["kind"] == kind and seen[0]["request_id"]
        back_from_exercise()
    page.route(endpoint, lambda route: route.fulfill(json={
        **opened, "revision": saved["revision"]
    }), times=1)
    open_task(selection("lesson"))
    page.locator(".sheet .lessonSteps").wait_for()
    old = page.locator(".agendaItem").first.element_handle()
    page.get_by_label("关闭", exact=True).click()
    page.wait_for_function("el => !el.isConnected", arg=old)
    page.locator(".agendaItem").first.wait_for()

    page.route(endpoint, lambda route: route.fulfill(json={**opened, "lesson": None}), times=1)
    open_task(selection("lesson"))
    page.get_by_text("这一步暂无详细练法。", exact=False).wait_for()
    old = page.locator(".agendaItem").first.element_handle()
    page.get_by_label("关闭", exact=True).click()
    page.wait_for_function("el => !el.isConnected", arg=old)
    page.locator(".agendaItem").first.wait_for()

    # A conflicting ID is checked and cannot be retried as the same operation.
    page.route(endpoint, lambda route: route.fulfill(status=409, json={
        "detail": {"code": "request_conflict", "message": "请求编号冲突"}
    }), times=1)
    open_task(selection("practice"))
    page.get_by_text("请求编号冲突，请返回刷新后重新选择。", exact=True).wait_for()
    assert not page.locator("[data-retry]").count()
    old = page.locator(".agendaItem").first.element_handle()
    page.locator("[data-back]").click()
    page.wait_for_function("el => !el.isConnected", arg=old)
    page.locator(".agendaItem").first.wait_for()

    # A stale selection refreshes without retrying the POST.
    attempts = []
    def stale(route):
        attempts.append(json.loads(route.request.post_data))
        route.fulfill(status=409, json={"detail": {"code": "launch_stale", "message": "练习安排已变化，请刷新"}})
    page.route(endpoint, stale, times=1)
    open_task(selection("practice"))
    page.wait_for_function("!launchOpening.size")
    assert len(attempts) == 1
    page.evaluate("() => growth()")
    page.locator(".agendaItem").first.wait_for()

    # Unknown outcome keeps the original request ID. Only a manual retry after
    # an absent receipt can send it again.
    attempts.clear()
    def drop(route):
        attempts.append(json.loads(route.request.post_data))
        route.abort()
    page.route(endpoint, drop, times=1)
    page.evaluate("""task => {
      void openServerLaunch(task, {onBack: () => growth()});
      void openServerLaunch(task, {onBack: () => growth()});
    }""", selection("practice"))
    page.locator("[data-check]").wait_for()
    receipt = "**/api/coaches/" + coach + "/turns/*"
    page.route(receipt, lambda route: route.fulfill(json={"status": "unknown"}), times=1)
    page.locator("[data-check]").click()
    page.get_by_text("结果尚不明确，请稍后检查", exact=True).wait_for()
    assert len(attempts) == 1 and not page.locator("[data-retry]").count()
    page.route(receipt, lambda route: route.fulfill(json={"status": "absent"}), times=1)
    page.locator("[data-check]").click()
    page.locator("[data-retry]").wait_for()
    def retry(route):
        attempts.append(json.loads(route.request.post_data))
        route.fulfill(json={**saved, "response_type": "coach", "launch_kind": "practice"})
    page.route(endpoint, retry, times=1)
    page.locator("[data-retry]").click()
    page.locator("#options, .livePaper").first.wait_for()
    assert len(attempts) == 2 and attempts[0] == attempts[1]

    # A completed receipt reloads the saved coach without another launch.
    back_from_exercise()
    attempts.clear()
    page.route(endpoint, drop, times=1)
    open_task(selection("practice"))
    page.locator("[data-check]").wait_for()
    page.route(receipt, lambda route: route.fulfill(json={"status": "completed"}), times=1)
    request_id = attempts[0]["request_id"]
    page.route("**/api/coaches/" + coach, lambda route: route.fulfill(json={
        **saved, "revision": saved["revision"] + 1,
        "history": [*saved["history"], {**saved["history"][-1], "id": request_id}],
    }), times=1)
    page.locator("[data-check]").click()
    page.locator("#options, .livePaper").first.wait_for()
    assert len(attempts) == 1

    back_from_exercise()
    warm = selection("warmup")
    page.route(endpoint, lambda route: route.fulfill(json={
        "response_type": "action", "kind": "warmup", "minutes": 1, "revision": warm["revision"],
        "prompt": "描述这次实际动作。" * 30,
    }), times=1)
    open_task(warm)
    page.locator(".launchWarmup textarea").fill("保留这次试做草稿")
    page.route(endpoint, lambda route: route.fulfill(status=409, json={
        "detail": {"code": "launch_stale", "message": "练习安排已变化，请刷新"}
    }), times=1)
    page.get_by_text("记录试做", exact=True).click()
    page.locator(".launchWarmup").wait_for(state="detached")
    assert page.evaluate("task => sessionStorage.getItem(launchDraft(task))", warm) == "保留这次试做草稿"


if __name__ == "__main__":
    real_decide = model.decide
    model.decide = decide
    with tempfile.TemporaryDirectory() as work, socket.socket() as sock:
        os.environ["ATLAS_DB"] = work + "/launch.db"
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
                try:
                    page = browser.new_page(viewport={"width": 390, "height": 820})
                    base = "http://127.0.0.1:" + str(sock.getsockname()[1])
                    run(page, base)
                    verify_limits_and_day(page.context.request, base)
                    verify_live_contract(base, real_decide)
                finally:
                    browser.close()
        finally:
            server.should_exit = True
            thread.join(timeout=5)
    print("Launch browser checks passed")
