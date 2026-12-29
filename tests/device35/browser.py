"""Offline Chrome complement to the #32 Android runs. No device APIs or real media."""
import json
import os
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path

import httpx
import uvicorn
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs/device35"
COACH = ROOT / "services/coach"
VIDEO = "https://www.bilibili.com/video/BV1234567890/"  # same synthetic ID as test_learning_links
QUOTE = "「先看分母」\n第二行引用“节拍”，再解释依据。"
ATTACHMENT = ("合成附件.txt", "只用于合成测试。\n第二行")
ANSWER = "分母变大，分子不变，比例变小。"
A, B = "device35_a", "device35_b"
PASSWORD = "device35-test-only"


def seed(client, name, coach, exercise=False):
    reg = client.post("/api/auth/register", json={"name": name, "password": PASSWORD})
    headers = {"Authorization": "Bearer " + reg.raise_for_status().json()["token"]}
    cid = client.post("/api/coaches", headers=headers, json={}).raise_for_status().json()["id"]
    path = f"/api/coaches/{cid}/turn"
    state = client.post(path, headers=headers, json=dict(command="talk", text=coach, revision=0,
                        request_id="create")).raise_for_status().json()
    if exercise:
        state = client.post(path, headers=headers, json=dict(command="interview", text="",
                            revision=state["revision"], request_id="ask")).raise_for_status().json()
        assert state["history"][0]["learning_links"] == [{"source": 1, "kind": "video"}]
        return [cid, state["current"], state["exercise"]["id"], state["history"][0]["id"]]


def run(ctx, base, ids, turns):
    errors, posted, requests, rows = [], [], [], []
    mode = None

    def offline(route):
        url = route.request.url
        if url.startswith(base + "/"):
            if url.endswith("/turn"):
                posted.append(1)
            return route.continue_()
        if url == VIDEO and mode:
            requests.append(mode)
            if mode == "disconnected":
                return route.abort("internetdisconnected")
            return route.fulfill(status=mode, content_type="text/html; charset=utf-8", body=f"<p>合成视频页面 {mode}</p>")
        errors.append("unexpected non-local request")
        route.abort()

    ctx.route("**/*", offline)
    page = ctx.new_page()
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.set_default_timeout(6000)
    page.goto(base)
    page.locator(".login").wait_for()
    draft, answer = page.locator("#text"), page.locator("#answer")
    dialog = page.locator("dialog.readingImport")
    cancel = dialog.get_by_label("取消选文")
    select = dialog.locator(".choice").first

    def passed(case, **data):
        assert not turns and not posted and not errors, (turns, posted, errors)
        rows.append(dict(case=case, turns=0, **data))
        print("PASS", case, flush=True)

    def receive(text):
        return page.evaluate("text => window.AtlasReading.receive(text)", text)

    def login(name):
        page.locator('[name="name"]').fill(name)
        page.locator('[name="password"]').fill(PASSWORD)
        page.locator(".login .primary").click()
        page.locator(".thread .row").first.wait_for()
        assert page.evaluate("account.name") == name

    def logout():
        page.get_by_label("返回私教", exact=True).click()
        page.locator('nav [data-tab="3"]').click()
        with page.expect_response("**/api/logout") as response:
            page.get_by_text("退出登录", exact=True).click()
        assert response.value.ok
        page.locator(".login").wait_for()

    def unchanged(text, files=True):
        expect(draft).to_have_value(text)
        actual = page.evaluate("() => Promise.all(basket().map(async f => [f.name, await f.text()]))")
        assert actual == ([list(ATTACHMENT)] if files else []), actual
        expect(page.locator(".upload[data-file-index]")).to_have_count(int(files))

    assert receive(QUOTE)
    expect(dialog).to_have_count(0)
    login(A)
    assert dialog.locator("blockquote").text_content() == QUOTE
    cancel.click()
    page.locator(".thread .row").click()
    unchanged("", False)
    passed("logged-out-queued-then-cancelled")

    original = "合成草稿 A"
    draft.fill(original)
    page.get_by_label("更多工具", exact=True).click()
    with page.expect_file_chooser() as chooser:
        page.locator(".uploadTools").get_by_text("文件", exact=True).click()
    chooser.value.set_files(dict(name=ATTACHMENT[0], mimeType="text/plain", buffer=ATTACHMENT[1].encode()))
    unchanged(original)
    assert receive(QUOTE) and not receive("不覆盖第一段")
    assert dialog.locator("blockquote").text_content() == QUOTE
    cancel.click()
    unchanged(original)
    passed("attachment-cancel-and-pending-lock", files=1)
    assert receive(QUOTE)
    select.click()
    expected = original + "\n\n「" + QUOTE + "」\n"
    unchanged(expected)
    expect(draft).to_be_focused()
    assert draft.evaluate("e => [e.selectionStart,e.selectionEnd]") == [len(expected)] * 2
    page.screenshot(path=OUT / "chrome-attachment.png")
    passed("attachment-accepted-once", files=1, quote_chars=len(QUOTE), caret=len(expected))

    for n in range(1, 4):
        for w, h in [(640, 336), (320, 380), (360, 616)]:
            draft.focus()
            draft.evaluate("e => e.setSelectionRange(2, 5)")
            assert receive(QUOTE)
            page.set_viewport_size(dict(width=w, height=h))
            expect(cancel).to_be_in_viewport()
            expect(select).to_be_in_viewport()
            page.keyboard.press("Escape")
            expect(dialog).to_have_count(0)
            unchanged(expected)
            assert page.evaluate("[innerWidth,innerHeight]") == [w, h]
            selection = draft.evaluate("e => [e.selectionStart,e.selectionEnd]")
            assert selection == [2, 5], selection
            passed("resize-cancel", iteration=n, css=[w, h], escape=1, selection=selection,
                   focus=draft.evaluate("e => e===document.activeElement"), files=1)

    assert not receive("字" * 7601) and not receive("字" * 7599 + "😀")
    expect(dialog).to_have_count(0)
    unchanged(expected)
    passed("7601-utf16-rejected", files=1)
    draft.fill("稿" * 400)
    assert receive("字" * 7600)
    select.click()
    expect(dialog.locator("output")).to_have_text("草稿太长，请缩短选文")
    page.screenshot(path=OUT / "chrome-overflow.png")
    cancel.click()
    unchanged("稿" * 400)
    passed("8005-combined-rejected", files=1)
    draft.fill("稿" * 395)
    assert receive("字" * 7600)
    select.click()
    unchanged("稿" * 395 + "\n\n「" + "字" * 7600 + "」\n")
    passed("7600-accepted-exactly-8000", files=1)
    draft.fill(expected)
    logout()
    login(B)
    expect(dialog).to_have_count(0)
    page.locator(".thread .row").click()
    unchanged("", False)
    assert page.evaluate("cid") != ids[0]
    draft.fill("合成草稿 B")
    logout()
    login(A)
    expect(dialog).to_have_count(0)
    page.locator(".thread .row").click()
    unchanged("", False)
    assert page.evaluate("cid") == ids[0]
    passed("A-B-A-isolated", A_draft_after_logout="cleared", A_files_after_logout=0)

    page.locator(".continueLive").click()
    answer.fill(ANSWER)
    assert receive("作答期间不应追加")
    select.click()
    expect(dialog.locator("output")).to_have_text("请先完成当前操作")
    page.screenshot(path=OUT / "chrome-answer.png")
    cancel.click()
    expect(answer).to_have_value(ANSWER)
    assert page.evaluate("[cid,s.current,s.exercise.id]") == ids[:3]
    passed("active-answer-refuses-import")

    link = page.locator("a.studyLink")

    def anchor():
        return link.evaluate("""e => [cid,s.current,s.exercise.id,e.closest('article').dataset.messageId,
            Math.round(e.getBoundingClientRect().top),Math.round(document.querySelector('.conversation').scrollTop)]""")

    def settled():
        page.evaluate("""async () => {
            await new Promise(requestAnimationFrame);
            await Promise.allSettled(document.getAnimations()
                .filter(a => Number.isFinite(a.effect.getComputedTiming().endTime)).map(a => a.finished));
        }""")

    for mode in (200, 410, "disconnected", 415):
        page.locator('header [aria-label="返回"]').click()
        expect(link).to_contain_text("视频")
        expect(link).to_have_attribute("href", VIDEO)
        link.evaluate("e => e.scrollIntoView({block:'center',behavior:'instant'})")
        expect(link).to_be_in_viewport()
        settled()
        before = anchor()
        assert before[:4] == ids and before[5] > 0, before
        count = len(requests)
        with ctx.expect_page() as popup:
            link.click()
        external = popup.value
        if mode != "disconnected":
            expect(external.locator("p")).to_have_text(f"合成视频页面 {mode}")
        assert requests[count:] == [mode]
        external.close()
        page.bring_to_front()
        settled()
        after = anchor()
        print("anchor offset", before[4:], after[4:], flush=True)
        assert after == before
        expect(link).to_be_in_viewport()
        page.locator(".continueLive").click()
        expect(answer).to_have_value(ANSWER)
        assert page.evaluate("[cid,s.current,s.exercise.id]") == ids[:3]
        passed(f"mock-video-{mode}", same_coach_node_exercise_message=True, same_answer=True,
               link_top_before_after=[before[4], after[4]], scroll_top_before_after=[before[5], after[5]])
    return rows


def main():
    if not __debug__:
        raise SystemExit("Assertions must be enabled")
    sys.path.insert(0, str(COACH))
    with tempfile.TemporaryDirectory(prefix="browser35-") as tmp, socket.socket() as sock:
        os.environ["ATLAS_DB"] = str(Path(tmp) / "synthetic.sqlite3")
        from atlas import api, model
        from atlas.web import app
        from atlas.domain import Challenge, Decision
        assert Path(api.__file__).resolve().is_relative_to(COACH)

        def forbidden(*args, **kwargs):
            raise AssertionError("External models disabled")

        def decide(state, turn, *args, **kwargs):
            if turn.command == "interview":
                return Decision(action="assess", reply="合成题已建立。", exercise=Challenge(
                    kind="dialogue", title="合成未完成题", prompt="分母变大对比例有什么影响？",
                    criteria=["指出比较前后的分母", "说明分母变化对比例的影响"])), []
            return Decision(action="create", name=turn.text, reply="先看分母，再核对分子。\n\n" * 14 + "见 [1]。",
                            learning_links=[1], plan=dict(goal="合成比例练习", stage="基础",
                            nodes=[dict(id="ratio", title="比例与分母")])), [
                dict(title="合成视频页", url=VIDEO)]

        model.client, model.decide = forbidden, decide
        turns = []

        @app.middleware("http")
        async def count(request, call_next):
            if request.method == "POST" and request.url.path.endswith("/turn"):
                turns.append(1)
            return await call_next(request)

        sock.bind(("127.0.0.1", 0))
        base = f"http://127.0.0.1:{sock.getsockname()[1]}"
        server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 15
            while not server.started:
                assert thread.is_alive() and time.monotonic() < deadline
                time.sleep(.05)
            with httpx.Client(base_url=base, trust_env=False) as client:
                ids = seed(client, A, "合成私教甲", True)
                seed(client, B, "合成私教乙")
            assert len(turns) == 3
            turns.clear()
            with sync_playwright() as p:
                browser = p.chromium.launch(channel="chrome", args=["--mute-audio", "--no-proxy-server",
                    "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"])
                with browser.new_context(viewport=dict(width=360, height=616), is_mobile=True,
                                         has_touch=True, service_workers="block") as ctx:
                    rows = run(ctx, base, ids, turns)
                assert not turns
                results = dict(browser="Chrome " + browser.version, platform="desktop mobile viewport",
                               simulated_video=True, setup_turns=3, observed_turns=len(turns), passed=rows)
                (OUT / "chrome.json").write_text(json.dumps(results, indent=2, ensure_ascii=False) + "\n",
                                                 encoding="utf-8")
                browser.close()
        finally:
            server.should_exit = True
            thread.join(timeout=5)


if __name__ == "__main__":
    main()
