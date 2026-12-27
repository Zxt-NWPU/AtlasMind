"""Isolated Chrome checks for the daily plan. No model calls or user database."""

import json
import os
import socket
import tempfile
import threading
import time

import uvicorn
from atlas import model
from atlas.web import app
from playwright.sync_api import sync_playwright


def run(page, base):
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.set_default_timeout(6000)
    request = page.context.request
    auth = request.post(
        base + "/api/auth/register",
        data={"name": "今日测试", "password": "only-for-test"},
    ).json()
    headers = {"Authorization": "Bearer " + auth["token"]}
    created = request.post(
        base + "/api/coaches", headers=headers, data={"guide": "uke"}
    ).json()
    coach = created["id"]
    state = request.get(base + "/api/coaches/" + coach, headers=headers).json()
    tasks = request.get(base + "/api/today?minutes=10", headers=headers).json()
    assert tasks and tasks[0]["node"] == state["current"]
    # This suite exercises the legacy entry. The launch suite uses the live contract.
    tasks = [{k: v for k, v in t.items() if k != "launch"} for t in tasks]
    def legacy_today(route):
        response = route.fetch()
        route.fulfill(response=response, json=[
            {k: v for k, v in t.items() if k != "launch"} for t in response.json()
        ])
    page.route("**/api/today?*", legacy_today)
    page.goto(base)
    page.evaluate("token => localStorage.setItem('atlasToken', token)", auth["token"])
    page.reload()
    page.get_by_text("成长", exact=True).first.click()
    page.locator(".agendaItem").first.wait_for()

    # Check the first task and controls at narrow widths and with larger text.
    for width in (320, 360, 390, 432):
        page.set_viewport_size({"width": width, "height": 700})
        page.evaluate("document.documentElement.style.fontSize = '125%'")
        box = page.locator(".dashboard > .schedule")
        assert box.evaluate("e => e.scrollWidth <= e.clientWidth")
        button = box.locator(".agendaItem").first
        button.scroll_into_view_if_needed()
        bounds = button.bounding_box()
        assert (
            bounds and bounds["x"] >= 0 and bounds["x"] + bounds["width"] <= width + 1
        )
        assert button.is_enabled()
    page.evaluate("document.documentElement.style.fontSize = ''")
    page.set_viewport_size({"width": 390, "height": 820})

    page.route(
        "**/api/today?*",
        lambda route: route.fulfill(json=[{**tasks[0], "reason":"上次练习节奏不稳"}, {**tasks[0], "title": "折叠任务", "reason":"下一步"}]),
        times=1,
    )
    page.evaluate("void loadAgenda(10)")
    page.get_by_text("其他任务 · 1", exact=True).wait_for()
    assert page.locator(".agendaItem:visible").count() == 1
    page.get_by_text("其他任务 · 1", exact=True).click()
    assert page.locator(".agendaItem:visible").count() == 2
    page.get_by_label("为什么安排这项", exact=True).first.click()
    page.locator(".agendaBasis[open]").first.wait_for()
    assert "上次练习节奏不稳" in page.locator(".agendaRationale").first.inner_text()
    assert page.locator(".otherTasks .agendaBasis").count() == 0

    # An ongoing challenge remains reachable if the budget omitted it.
    page.evaluate("account.coaches[0].challenge = '进行中的练习'")
    page.route("**/api/today?*", lambda route: route.fulfill(json=[]), times=1)
    page.evaluate("void loadAgenda(5)")
    page.get_by_text("进行中的练习", exact=True).wait_for()
    assert page.get_by_text("继续练习", exact=True).is_visible()
    page.evaluate("void growth()")
    page.wait_for_function("!account.coaches[0].challenge")
    page.locator(".agendaItem").first.wait_for()

    # A missing node must not open another coach or start a turn.
    missing = {**state, "plan": {**state["plan"], "nodes": []}}
    page.route(
        "**/api/coaches/" + coach, lambda route: route.fulfill(json=missing), times=1
    )
    page.locator(".agendaItem").first.click()
    page.get_by_text("路线已更新，请重新查看。", exact=False).wait_for()
    assert page.locator(".dashboard").count() == 1
    page.get_by_text("重新安排", exact=True).click()
    page.locator(".agendaItem").first.wait_for()

    # Hold responses, then deliver them in the wrong order.
    held = []
    page.route("**/api/today?*", lambda route: held.append(route))

    def wait_held(n):
        for _ in range(100):
            if len(held) >= n:
                return
            page.wait_for_timeout(30)
        raise AssertionError(f"Expected {n} requests, got {len(held)}")

    def deliver(i, title):
        held[i].fulfill(json=[{**tasks[0], "title": title}])

    for minutes in (5, 10, 5):
        page.get_by_text(f"{minutes} 分钟", exact=True).click()
    wait_held(3)
    deliver(2, "最新五分钟")
    page.get_by_text("最新五分钟", exact=True).wait_for()
    deliver(0, "过期五分钟")
    deliver(1, "过期十分钟")
    assert page.get_by_text("最新五分钟", exact=True).count() == 1
    assert page.get_by_text("过期五分钟", exact=True).count() == 0
    assert page.evaluate("localStorage.getItem('daily:今日测试')") == "5"

    page.evaluate("void loadAgenda(5); void loadAgenda(5)")
    wait_held(5)
    deliver(4, "同时间最新")
    page.get_by_text("同时间最新", exact=True).wait_for()
    deliver(3, "同时间过期")
    assert page.get_by_text("同时间过期", exact=True).count() == 0

    page.evaluate("void loadAgenda(10)")
    wait_held(6)
    page.get_by_text("私教", exact=True).first.click()
    page.locator("#agenda").wait_for(state="detached")
    held[5].fulfill(json=tasks)
    assert page.locator("#agenda").count() == 0
    page.get_by_text("成长", exact=True).first.click()
    wait_held(7)
    held[6].abort()
    page.get_by_text("重新安排", exact=True).click()
    wait_held(8)
    held[7].fulfill(json=[{"title": "旧数据缺字段"}])
    page.get_by_text("重新安排", exact=True).click()
    wait_held(9)
    held[8].fulfill(json=tasks)
    page.locator(".agendaItem").first.wait_for()

    # A changed revision must stay on the growth page and offer refresh.
    path = "**/api/coaches/" + coach
    page.route(
        path,
        lambda route: route.fulfill(json={**state, "revision": state["revision"] + 1}),
    )
    page.locator(".agendaItem").first.click()
    page.get_by_text("重新安排", exact=True).wait_for()
    assert page.locator(".dashboard").count() == 1
    page.unroute(path)

    # Check evidence scope and criterion, including missing and fixed practice records.
    assert page.evaluate("""() => {
      const t = {node:'a', source:'r1', focus:'节奏'};
      const d = {scopes:{a:'v1'}, history:[{id:'r1', node:'a', scope:'v1',
        outcome:'retry', user:'原回答', reference:{quotable:true}, marks:[{title:'节奏',result:'partial'}]}]};
      if (agendaProof(t,d)?.answer !== '原回答') return false;
      delete t.source;
      if (agendaProof(t,d)) return false;
      t.source = 'r1';
      d.history[0].reference.quotable = false;
      if (agendaProof(t,d)) return false;
      d.history[0].reference.quotable = true;
      d.history[0].scope = 'old';
      if (agendaProof(t,d)) return false;
      d.history[0].scope = 'v1'; d.history[0].exercise = {rehearsal:true};
      return !agendaProof(t,d);
    }""")

    # Explicit review sends one bound request. A stalled recovery GET must time
    # out, release busy and leave the request and draft available for inspection.
    review = {
        **{k: v for k, v in tasks[0].items() if k != "launch"},
        "review": True,
        "targeted": False,
        "warmup": False,
    }
    page.evaluate("void loadAgenda(10)")
    wait_held(10)
    held[9].fulfill(json=[review])
    opening = []
    page.route(path, lambda route: opening.append(route))
    posts = []

    def reject_turn(route):
        posts.append(json.loads(route.request.post_data))
        route.abort()

    def wait_posts(n):
        for _ in range(200):
            if len(posts) >= n:
                return
            page.wait_for_timeout(30)
        raise AssertionError(f"Expected {n} posts, got {len(posts)}")

    page.route("**/api/coaches/" + coach + "/turn", reject_turn)
    page.evaluate("id => sessionStorage.setItem('draft:' + id, '保留草稿')", coach)
    page.locator(".agendaItem").first.click()
    page.locator(".agendaItem").first.click()
    for _ in range(100):
        if opening:
            break
        page.wait_for_timeout(30)
    assert len(opening) == 1
    opening[0].fulfill(json={**state, "done": [review["node"]]})
    page.locator(".chat").wait_for()
    wait_posts(1)
    for _ in range(200):
        if len(opening) >= 2:
            break
        page.wait_for_timeout(30)
    assert len(opening) == 2
    page.wait_for_function("!busy", timeout=16000)
    assert len(posts) == 1
    assert posts[0]["review_node"] == review["node"] and posts[0]["request_id"]
    assert posts[0]["revision"] == state["revision"]
    assert page.get_by_label("消息", exact=True).input_value() == "保留草稿"
    receipt = request.get(base + "/api/coaches/" + coach + "/turns/" + posts[0]["request_id"], headers=headers)
    assert receipt.json()["status"] == "absent"
    opening[1].abort()
    page.unroute(path)
    page.get_by_text("重新检查", exact=True).click()
    page.get_by_text("恢复草稿", exact=True).click()
    assert len(posts) == 1 and page.get_by_label("消息", exact=True).input_value() == "保留草稿"

    # Legacy launch fallback can use a source when the coach explicitly authorizes it.
    key = review["node"]
    criterion = "换弦时节拍不断"
    detail = {
        **state,
        "done": [key],
        "learning": {key: {"gaps": [{"title": criterion, "source": "r2", "count": 2}]}},
        "history": [
            {
                "id": "r2",
                "node": key,
                "scope": state["scopes"][key],
                "user": "在第三拍停了一下",
                "outcome": "retry",
                "reference": {"status": "active", "quotable": True},
                "marks": [
                    {"title": criterion, "result": "partial", "reason": "有停顿"}
                ],
                "command": "submit",
                "reply": "换弦前一拍准备好手指。",
            }
        ],
    }
    page.route(path, lambda route: route.fulfill(json=detail))
    page.evaluate("void growth()")
    wait_held(11)
    held[10].fulfill(
        json=[{**review, "targeted": True, "focus": criterion, "source": "r2"}]
    )
    page.locator(".agendaBasis summary").click()
    page.locator(".agendaEvidence").get_by_text(
        "在第三拍停了一下", exact=False
    ).wait_for()
    assert len(posts) == 1
    page.locator(".agendaItem").first.click()
    page.locator(".chat").wait_for()
    wait_posts(2)
    page.wait_for_function("!busy")
    assert len(posts) == 2 and criterion in posts[-1]["text"]
    assert posts[-1]["review_node"] == key
    assert posts[-1]["request_id"] != posts[0]["request_id"]
    page.get_by_text("恢复草稿", exact=True).click()
    assert len(posts) == 2

    # A server that accepts a connection but never responds must also release
    # busy. Shorten only the production POST timeout for this browser check.
    page.evaluate("""() => {
      const timeout = window.setTimeout;
      window.todayTestTimeout = timeout;
      window.setTimeout = (fn, ms, ...args) => timeout(fn, ms === 120000 ? 500 : ms, ...args);
    }""")
    stalled = []
    stalled_routes = []
    def hold_turn(route):
        stalled_routes.append(route)
        stalled.append(json.loads(route.request.post_data))
    page.route("**/api/coaches/" + coach + "/turn", hold_turn)
    page.evaluate("void growth()")
    wait_held(12)
    held[11].fulfill(json=[review])
    page.locator(".agendaItem").first.click()
    for _ in range(100):
        if stalled:
            break
        page.wait_for_timeout(30)
    assert len(stalled) == 1
    page.wait_for_function("!busy", timeout=8000)
    page.get_by_text("恢复草稿", exact=True).wait_for()
    assert len(stalled) == 1
    receipt = request.get(base + "/api/coaches/" + coach + "/turns/" + stalled[0]["request_id"], headers=headers)
    assert receipt.json()["status"] == "absent"
    page.get_by_text("恢复草稿", exact=True).click()
    assert len(stalled) == 1

    # Leaving the page also cancels the wait without resending the request.
    page.evaluate("window.setTimeout = window.todayTestTimeout")
    page.evaluate("void growth()")
    wait_held(13)
    held[12].fulfill(json=[review])
    page.locator(".agendaItem").first.click()
    for _ in range(100):
        if len(stalled) == 2:
            break
        page.wait_for_timeout(30)
    assert len(stalled) == 2
    page.get_by_label("返回私教", exact=True).click()
    page.wait_for_function("!busy", timeout=4000)
    assert len(stalled) == 2
    assert request.get(base + "/api/coaches/" + coach + "/turns/" + stalled[1]["request_id"],
                       headers=headers).json()["status"] == "absent"
    assert page.evaluate("""() => {
      const t = {node:'a', basis:{criterion:'节奏',source:'r2',reason:'repeat_gap'}};
      const d = {scopes:{a:'v1'},history:[{id:'r2', node:'a', scope:'v1', user:'原作',
        outcome:'retry',reference:{quotable:true},marks:[{title:'节奏',result:'missing'}]}]};
      if (agendaProof(t,d)?.answer !== '原作') return false;
      t.basis.source = 'stale';
      return !agendaProof(t,d);
    }""")
    # Resolve the two intentionally stalled routes before closing Chrome.
    for route in stalled_routes:
        route.abort()
    assert not errors, errors


if __name__ == "__main__":

    def no_model(*args, **kwargs):
        raise AssertionError("Unexpected model call")

    model.decide = no_model
    with tempfile.TemporaryDirectory() as work, socket.socket() as sock:
        os.environ["ATLAS_DB"] = work + "/today.db"
        sock.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
        thread = threading.Thread(
            target=server.run, kwargs={"sockets": [sock]}, daemon=True
        )
        thread.start()
        while not server.started:
            assert thread.is_alive()
            time.sleep(0.05)
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(channel="chrome")
                try:
                    page = browser.new_page(viewport={"width": 390, "height": 820})
                    run(page, "http://127.0.0.1:" + str(sock.getsockname()[1]))
                finally:
                    browser.close()
        finally:
            server.should_exit = True
            thread.join(timeout=5)
    print("Today browser checks passed")
