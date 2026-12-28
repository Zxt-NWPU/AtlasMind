"""Isolated real-API Chrome checks for history and request recovery."""
import os
import socket
import tempfile
import threading
import time
import uuid

import httpx
import uvicorn
from atlas import model
from atlas.domain import Decision
from atlas.web import app
from playwright.sync_api import sync_playwright


def scripted(state, turn, profile, media):
    if turn.command == "submit":
        return Decision(action="review", reply="拍子已达标", outcome="pass",
            marks=[dict(criterion=0, result="met", reason="四拍连续")]), []
    if turn.text == "出一道固定题":
        return Decision(action="assess", reply="先试四拍。", exercise={
            "title": "固定四拍", "prompt": "保持四拍", "kind": "project",
            "criteria": ["拍子不断"]}), []
    return Decision(action="teach", reply="脚本反馈，保留原文。"), []


def run(page, base):
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.set_default_timeout(10000)
    with httpx.Client(base_url=base, timeout=30) as client:
        auth = client.post("/api/auth/register", json={
            "name": "分页测试", "password": "only-for-test"}).json()
        client.headers["Authorization"] = "Bearer " + auth["token"]

        def get(path):
            response = client.get("/api/" + path)
            response.raise_for_status()
            return response.json()

        def post(path, data):
            response = client.post("/api/" + path, json=data)
            response.raise_for_status()
            return response.json()

        coach = post("coaches", {"guide": "uke"})["id"]
        other = post("coaches", {"guide": "pitch"})["id"]
        path = "coaches/" + coach
        def turn(rev, command="talk", **kwargs):
            return post(path + "/turn", dict(revision=rev, command=command,
                request_id=uuid.uuid4().hex, **kwargs))

        state = turn(0, "talk", text="出一道固定题")
        original = state["exercise"]["id"]
        state = turn(state["revision"], "submit", exercise_id=original,
            text="四拍连续", helped=False)
        first = state["history"][-1]["id"]
        for n in range(44):
            state = turn(state["revision"], text="今天只有五分钟")
        offer_source = state["history"][2]["id"]
        page.goto(base)
        page.evaluate("t => localStorage.setItem('atlasToken', t)", auth["token"])
        page.reload()
        page.wait_for_function("!!account")
        def enter_coach(name):
            if page.get_by_label("返回私教").count():
                page.get_by_label("返回私教").click()
            elif not page.locator("main.inbox").count():
                page.get_by_role("button", name="私教", exact=True).click()
            page.locator("main.inbox").wait_for()
            page.locator(".thread .row").filter(has_text=name).first.click()
            page.locator("#text").wait_for()

        def attach_file(name, content):
            page.get_by_label("更多工具").click()
            with page.expect_file_chooser() as chooser:
                page.get_by_role("button", name="文件", exact=True).click()
            chooser.value.set_files({"name": name, "mimeType": "text/plain", "buffer": content})

        enter_coach(state["name"])
        page.wait_for_function("chatHistory?.ready")
        assert page.locator(".conversation .response").count() == 20
        assert page.evaluate("s.history.length") == 46
        page.locator("#text").fill("分页时保留草稿")
        attach_file("笔记.txt", b"notes")
        # Append after the first page. Cursor remains valid and the new turn is included.
        new = turn(state["revision"], text="今天只有十分钟")
        new_id = new["history"][-1]["id"]
        def scrambled(route):
            response = route.fetch()
            data = response.json()
            data["items"] = list(reversed(data["items"])) + data["items"][:1]
            route.fulfill(json=data)

        page.route("**/history?limit=20&before=*", scrambled, times=1)
        page.get_by_text("加载更早记录", exact=True).click()
        page.wait_for_function("s.history.at(-1).id === '" + new_id + "'")
        assert page.locator(".conversation .response").count() == 41
        assert page.locator("#text").input_value() == "分页时保留草稿"
        assert page.locator(".upload").get_by_text("笔记.txt").is_visible()
        page.get_by_text("加载更早记录", exact=True).click()
        page.wait_for_function("chatHistory.before === null")
        assert page.locator(".conversation .response").count() == 47
        assert page.evaluate("new Set([...document.querySelectorAll('.conversation .response')].map(e => e.dataset.messageId)).size") == 47

        # Returning on the same device retains the full window and draft.
        enter_coach(state["name"])
        page.wait_for_function("chatHistory?.ready")
        assert page.locator(".conversation .response").count() == 47
        assert page.locator("#text").input_value() == "分页时保留草稿"
        assert page.locator(".upload").get_by_text("笔记.txt").is_visible()

        original_device = page

        def cold_device():
            context = original_device.context.browser.new_context(viewport={"width": 390, "height": 820})
            client_page = context.new_page()
            client_page.on("pageerror", lambda e: errors.append(str(e)))
            client_page.set_default_timeout(10000)
            client_page.goto(base)
            client_page.evaluate("t => localStorage.setItem('atlasToken', t)", auth["token"])
            client_page.reload()
            client_page.wait_for_function("!!account")
            return context, client_page

        # A fresh device has no persisted reading window. Locate the hidden proposal.
        device, page = cold_device()
        enter_coach(state["name"])
        page.wait_for_function("chatHistory?.ready")
        assert page.locator(".conversation .response").count() == 20
        assert page.locator('.response[data-message-id="' + offer_source + '"]').count() == 0
        page.get_by_label("私教记忆").click()
        page.get_by_text("学习调整", exact=True).click()
        page.get_by_text("查看原消息", exact=True).last.click()
        assert page.locator(".litReply").get_attribute("data-message-id") == offer_source
        page.get_by_text("返回刚才位置", exact=True).click()
        assert page.locator(".conversation .response").count() == 20
        # Trigger buttons without scrolling into the automatic pagination threshold.
        older = page.get_by_text("加载更早记录", exact=True)
        older.evaluate("b => b.click()")
        page.wait_for_function("chatHistory.before === 7 && !chatHistory.loading")
        older.evaluate("b => b.click()")
        page.wait_for_function("chatHistory.before === null")
        assert page.locator(".conversation .response").count() == 47

        original_menu = page.locator('.messageMore[data-kind="coach"][data-turn="' + first + '"]')
        sent = []
        page.on("request", lambda r: sent.append(r.post_data_json)
            if r.method == "POST" and r.url.endswith("/turn") else None)
        original_menu.click()
        page.get_by_text("引用", exact=True).click()
        assert page.locator("#quoted").inner_text()
        page.locator("#text").fill("引用核对")
        page.get_by_label("发送", exact=True).click()
        page.wait_for_function("!busy && !document.querySelector('#text').value")
        assert sent[-1]["quote_id"] == first
        # New messages must join a restored window, even when it was fully paged.
        latest_id = get(path)["history"][-1]["id"]
        current_page, page = page, original_device
        enter_coach(state["name"])
        page.wait_for_function("chatHistory?.ready")
        assert page.locator('.response[data-message-id="' + latest_id + '"]').count() == 1
        assert page.locator(".conversation .response").count() == 48
        assert page.locator("#text").input_value() == "分页时保留草稿"
        page = current_page
        original_menu.click()
        page.locator('[data-msg-action="save"]').click()
        page.wait_for_function("!document.querySelector('[data-msg-action=save]:disabled')")
        assert any(b["turn"] == first for b in get("coaches")["bookmarks"])
        page.get_by_text("练习详情", exact=True).click()
        assert page.get_by_role("heading", name="练习详情").is_visible()
        page.get_by_label("关闭", exact=True).click()
        page.get_by_label("更多工具").click()
        page.get_by_text("反复练习", exact=True).click()
        page.locator(".rehearsalList .choice").filter(has_text="固定四拍").click()
        page.wait_for_function("!!s.exercise")
        assert sent[-1]["rehearsal"]["attempt_id"] == first
        assert page.evaluate("s.exercise.prompt") == "保持四拍"
        assert page.evaluate("s.exercise.id") != original

        # An uncommitted assessment preserves its exact answer and attachment.
        page.locator("#answer").fill("暂存的四拍答案")
        with page.expect_file_chooser() as chooser:
            page.get_by_role("button", name="附上作品").click()
        chooser.value.set_files({"name": "作答.txt", "mimeType": "text/plain", "buffer": b"answer"})
        page.route("**/api/coaches/" + coach + "/turn", lambda r: r.abort(), times=1)
        page.get_by_role("button", name="提交给私教").click()
        page.get_by_text("尚未执行，可手动恢复草稿或重试", exact=True).wait_for()
        # A new tab has no sessionStorage from the first tab.
        page = page.context.new_page()
        page.set_default_timeout(10000)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(base)
        page.wait_for_function("!!account")
        enter_coach(state["name"])
        page.get_by_text("检查未完成请求", exact=True).click()
        page.get_by_text("恢复草稿", exact=True).click()
        assert page.locator("#answer").input_value() == "暂存的四拍答案"
        assert page.locator(".upload").get_by_text("作答.txt").is_visible()

        # A second client ends the original exercise before this answer is sent.
        latest = get(path)
        turn(latest["revision"], "end_review", exercise_id=latest["exercise"]["id"])
        page.get_by_role("button", name="提交给私教").click()
        page.get_by_role("heading", name="原题已变化").wait_for()
        assert page.locator(".historyRecovery textarea").input_value() == "暂存的四拍答案"
        page.get_by_text("转到聊天草稿", exact=True).click()
        assert "暂存的四拍答案" in page.locator("#text").input_value()
        assert page.locator(".upload").get_by_text("作答.txt").is_visible()
        page.locator(".upload").filter(has_text="作答.txt").get_by_role("button", name="移除").click()

        # Return to chat, lose a turn response after the server has committed.
        page.locator("#text").fill("已提交但响应丢失")
        posts = []
        page.on("request", lambda r: posts.append(r.post_data_json)
            if r.method == "POST" and r.url.endswith("/turn") else None)
        def committed(route):
            response = route.fetch()
            assert response.ok
            route.abort()
        page.route("**/api/coaches/" + coach + "/turn", committed, times=1)
        page.locator("#text").press("Control+Enter")
        page.wait_for_function("!busy && !document.querySelector('#text').value")
        assert len(posts) == 1
        assert get(path + "/turns/" + posts[0]["request_id"])["status"] == "completed"

        # A mocked unknown receipt never authorizes a resend. Payload and file survive reload.
        page.locator("#text").fill("待核查草稿")
        attach_file("保留.txt", b"test material")
        page.route("**/api/coaches/" + coach + "/turn", lambda r: r.abort(), times=1)
        page.route("**/api/coaches/" + coach + "/turns/*",
            lambda r: r.fulfill(json={"status": "unknown"}), times=1)
        page.locator("#text").press("Control+Enter")
        page.get_by_text("结果尚不明确，请稍后检查", exact=True).wait_for()
        assert len(posts) == 2
        page.get_by_label("关闭", exact=True).click()
        page.reload()
        page.wait_for_function("!!account")
        enter_coach(state["name"])
        page.get_by_text("检查未完成请求", exact=True).click()
        page.get_by_text("尚未执行，可手动恢复草稿或重试", exact=True).wait_for()
        page.get_by_text("恢复草稿", exact=True).click()
        assert page.locator("#text").input_value() == "待核查草稿"
        assert page.locator(".upload").get_by_text("保留.txt").is_visible()
        assert len(posts) == 2
        assert get(path + "/turns/" + posts[1]["request_id"])["status"] == "absent"

        # A 409 for an ID used by another payload is never treated as success.
        def collide(route):
            payload = route.request.post_data_json
            post(path + "/turn", {**payload, "text": "同编号的另一条消息"})
            route.continue_()
        page.route("**/api/coaches/" + coach + "/turn", collide, times=1)
        page.locator("#text").fill("保留冲突草稿")
        page.locator("#text").press("Control+Enter")
        page.get_by_text("状态已变化，已保留草稿，请重新选择。", exact=True).wait_for()
        assert page.locator("#text").input_value() == "保留冲突草稿"
        assert len(posts) == 3
        assert get(path)["history"][-1]["user"] == "同编号的另一条消息"

        # The Send button retries a confirmed-absent request with the same ID.
        page.route("**/api/coaches/" + coach + "/turn",
            lambda r: r.fulfill(status=502, json={"detail": "网关失败"}), times=1)
        page.locator("#text").fill("手动重试这句")
        page.get_by_label("发送", exact=True).click()
        page.locator("#notice").get_by_text("网关失败", exact=True).wait_for()
        assert len(posts) == 4
        page.get_by_label("发送", exact=True).click()
        page.wait_for_function("!busy && !document.querySelector('#text').value")
        assert len(posts) == 5 and posts[3]["request_id"] == posts[4]["request_id"]
        assert get(path + "/turns/" + posts[4]["request_id"])["status"] == "completed"

        # Different coach has its own page and cannot resolve the first coach's turn.
        enter_coach(get("coaches/" + other)["name"])
        page.wait_for_function("chatHistory?.ready")
        assert page.locator(".conversation .response").count() == 0
        assert page.locator('.response[data-message-id="' + first + '"]').count() == 0

        # A cold legacy client pages locally without a restored window.
        device.close()
        device, page = cold_device()
        page.on("request", lambda r: posts.append(r.post_data_json)
            if r.method == "POST" and r.url.endswith("/turn") else None)
        page.route("**/api/coaches/" + coach + "/history?*", lambda r: r.fulfill(status=404), times=2)
        enter_coach(state["name"])
        page.wait_for_function("chatHistory?.ready && chatHistory.legacy")
        assert page.locator(".conversation .response").count() == 20
        page.get_by_text("加载更早记录", exact=True).evaluate("b => b.click()")
        assert page.locator(".conversation .response").count() == 40

        # A request and its recovery reads can all stall without leaving busy
        # locked forever. Only the real network timeout is accelerated here.
        page.evaluate("""() => {
          window.normalRecoveryTimeout = window.setTimeout;
          window.setTimeout = (fn, ms, ...args) => window.normalRecoveryTimeout(
            fn, [20000, 180000].includes(ms) ? 100 : ms, ...args);
        }""")
        held = []
        turn_url = "**/api/coaches/" + coach + "/turn"
        receipt_url = "**/api/coaches/" + coach + "/turns/*"
        state_url = "**/api/coaches/" + coach
        page.route(turn_url, lambda route: held.append(route))
        page.route(receipt_url, lambda route: held.append(route))
        page.route(state_url, lambda route: held.append(route))
        count = len(posts)
        page.locator("#text").fill("无响应也保留的草稿")
        page.get_by_label("发送", exact=True).click()
        page.get_by_text("结果尚不明确，请稍后检查", exact=True).wait_for()
        page.wait_for_function("!busy")
        assert len(posts) == count + 1
        assert page.locator("#text").input_value() == "无响应也保留的草稿"
        assert page.get_by_text("手动重试", exact=True).count() == 0
        assert page.evaluate("historyPending().length") == 1
        # Release deliberately stalled routes after checking the client timeout.
        for route in held:
            route.abort()
        page.unroute(turn_url)
        page.unroute(receipt_url)
        page.unroute(state_url)
        page.evaluate("window.setTimeout = window.normalRecoveryTimeout")
        page.get_by_label("关闭", exact=True).click()

        # Explicit logout clears request bodies and feature drafts for this
        # device. The recovery index must not leak into another login.
        page.evaluate("""() => {
          for (const prefix of ['launch:', 'launchDraft:', 'launchConflict:',
            'studyRequest:', 'portfolio:', 'portfolioStart:'])
            sessionStorage.setItem(prefix + 'logout-test', 'private draft');
        }""")
        page.get_by_label("返回私教", exact=True).click()
        page.get_by_role("button", name="我的", exact=True).click()
        page.get_by_text("退出登录", exact=True).click()
        page.get_by_role("heading", name="欢迎回来").wait_for()
        assert page.evaluate("""() => ![...Object.keys(sessionStorage),
          ...Object.keys(localStorage)].some(k => /^(recover:|draft:|practice:|launch:|launchDraft:|launchConflict:|studyRequest:|portfolio:|portfolioStart:)/.test(k))""")
        assert page.evaluate("recoveryMemory.size") == 0
        device.close()
        assert not errors, errors


if __name__ == "__main__":
    model.decide = scripted
    with tempfile.TemporaryDirectory() as work, socket.socket() as sock:
        os.environ["ATLAS_DB"] = work + "/history.db"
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
                    context = browser.new_context(viewport={"width": 390, "height": 820})
                    run(context.new_page(), "http://127.0.0.1:" + str(sock.getsockname()[1]))
                    context.close()
                finally:
                    browser.close()
        finally:
            server.should_exit = True
            thread.join(timeout=5)
    print("History and recovery browser checks passed")
