"""Synthetic #19/#20/#23 checks. No external model or existing database is used."""
import json
import base64
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import threading
import time
from uuid import uuid4

import httpx
import uvicorn
from playwright.sync_api import sync_playwright
from atlas import model
from atlas.domain import Decision
from atlas.web import app

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "docs/mobile/mail-20261227-conversation"
CALLS = []


def benchmark(browser, base, token, name, baseline=False):
    """Compare the same synthetic thread with HEAD's four conversation scripts."""
    context = browser.new_context(viewport={"width": 390, "height": 820}, reduced_motion="reduce")
    if baseline:
        scripts = {f: subprocess.check_output(["git", "show", "HEAD:apps/reference/" + f], cwd=ROOT)
                   for f in ("app.js", "conversation.js", "history.js", "ui.js")}
        for filename, body in scripts.items():
            context.route("**/" + filename, lambda route, request, body=body: route.fulfill(
                body=body, content_type="application/javascript; charset=utf-8"))
    page = context.new_page()
    page.goto(base)
    page.evaluate("t => localStorage.setItem('atlasToken', t)", token)
    page.reload()
    page.locator(".thread .row").filter(has_text=name).first.click()
    page.locator("#text").wait_for()
    page.wait_for_timeout(300)
    samples = page.evaluate("""async () => {
      const main = document.querySelector('.conversation'), samples = [];
      for (let round=0; round<5; round++) {
        let last=0;
        for (let frame=0; frame<25; frame++) {
          await new Promise(resolve => requestAnimationFrame(t => {
            if (last) samples.push(t-last); last=t;
            main.scrollTop = (round%2 ? 24-frame : frame) * main.scrollHeight/24;
            resolve();
          }));
        }
      }
      return {frames:samples, rendered:main.querySelectorAll('.response').length};
    }""")
    latency = []
    for _ in range(10):
        start = time.perf_counter()
        page.locator("#text").fill("输入响应测试")
        latency.append((time.perf_counter() - start) * 1000)
    if os.getenv("ATLAS_MAIL_EVIDENCE"):
        EVIDENCE.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(EVIDENCE / ("baseline-chat.png" if baseline else "current-chat.png")))
    def percentiles(values):
        values = sorted(values)
        return {"n": len(values), "p50_ms": round(values[len(values)//2], 2),
                "p95_ms": round(values[min(len(values)-1, int(len(values)*.95))], 2)}
    result = {"version": "HEAD" if baseline else "working", "width": 390,
              "rendered": samples["rendered"], "frame": percentiles(samples["frames"]),
              "input": percentiles(latency)}
    context.close()
    return result


def scripted(state, turn, *_):
    CALLS.append((turn.command, turn.request_id))
    if turn.text == "合成阶段进度测试":
        model.activity.get()("已查阅「合成资料」")
        time.sleep(1.2)
        return Decision(action="teach", reply="阶段结束。"), [
            dict(title="合成资料", url="https://example.org/progress", summary="阶段记录")
        ]
    if turn.command == "interview":
        return Decision(action="assess", reply="先解释单位。", exercise={
            "title": "合成读数题", "kind": "project", "prompt": "说明读数单位",
            "criteria": ["明确单位"]}), []
    if turn.command == "submit":
        return Decision(action="review", reply="请补充单位。", outcome="retry",
                        marks=[dict(criterion=i, result="partial", reason="缺少单位")
                               for i, _ in enumerate(state["exercise"]["criteria"])]), []
    return Decision(action="teach", reply="合成反馈 [1] [2] [3]。" + "观察读数。" * 12), [
        dict(title="资料甲", url="https://example.org/a", summary="第一项"),
        dict(title="重复甲", url="https://example.org/a", summary="同一地址"),
        dict(title="资料乙", url="https://example.org/b", summary="第二项"),
        dict(title="不安全来源", url="http://example.org/private"),
        dict(title="带凭据来源", url="https://user:secret@example.net/private"),
        dict(title="本机来源", url="https://127.0.0.1/private"),
        dict(title="非标准端口", url="https://example.net:8443/private"),
    ]


def run(base, browser):
    with httpx.Client(base_url=base, timeout=30) as api:
        def post(path, data):
            result = api.post("/api/" + path, json=data)
            assert result.is_success, (result.status_code, result.text)
            result.raise_for_status()
            return result.json()

        auth = post("auth/register", dict(name="对话合成测试", password="test-only-123"))
        api.headers["Authorization"] = "Bearer " + auth["token"]
        coach = post("coaches", {"guide": "uke"})["id"]
        other = post("coaches", {"guide": "pitch"})["id"]
        path = "coaches/" + coach
        name = api.get("/api/" + path).json()["name"]
        other_name = api.get("/api/coaches/" + other).json()["name"]

        def state():
            r = api.get("/api/" + path)
            r.raise_for_status()
            return r.json()

        def turn(command="talk", **kwargs):
            return post(path + "/turn", dict(command=command, revision=state()["revision"],
                        request_id=uuid4().hex, **kwargs))

        initial = turn("interview")["exercise"]["id"]
        assessed = turn("submit", exercise_id=initial, text="读数是 12")["history"][-1]["id"]
        first = turn(text="第一条", quote_id=assessed)["history"][-1]["id"]
        # Keep the quotation off screen even if the top gesture loads a
        # second older page in addition to the explicit pagination button.
        for n in range(84):
            files = [{"name": f"记录{n}.txt", "data": base64.b64encode(
                f"合成附件 {n}".encode()).decode()}] if n % 10 == 0 else []
            turn(text=f"第 {n} 条合成记录", files=files)
        turn(text="回看引用", quote_id=first)

        if os.getenv("ATLAS_MAIL_BENCH"):
            metrics = [benchmark(browser, base, auth["token"], name, baseline=b)
                       for b in (True, False)]
            print("Synthetic benchmark", json.dumps(metrics, ensure_ascii=False))
            if os.getenv("ATLAS_MAIL_EVIDENCE"):
                EVIDENCE.mkdir(parents=True, exist_ok=True)
                (EVIDENCE / "benchmark.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")

        context = browser.new_context(viewport={"width": 390, "height": 820}, reduced_motion="reduce")
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        turn_posts = []
        history_reads = []
        page.on("request", lambda request: turn_posts.append(request.post_data_json)
                if request.method == "POST" and request.url.endswith("/turn") else None)
        page.on("request", lambda request: history_reads.append(request.url)
                if "/history?limit=20&before=" in request.url else None)
        page.goto(base)
        page.evaluate("t => localStorage.setItem('atlasToken', t)", auth["token"])
        page.reload()
        page.locator(".thread .row").filter(has_text=name).first.click()
        page.locator("#text").wait_for()
        targets = page.locator(".chatComposer .ic").evaluate_all(
            "items => items.map(el => {const r=el.getBoundingClientRect();return [r.width,r.height]})"
        )
        assert targets and all(width >= 44 and height >= 44 for width, height in targets), targets
        page.get_by_text("加载更早记录", exact=True).wait_for()
        assert page.locator(".response").count() <= 20
        page.get_by_text("加载更早记录", exact=True).click()
        page.wait_for_function("document.querySelectorAll('.response').length > 20")
        page.locator(".conversation").evaluate("el => el.scrollTop = 0")
        page.locator("#text").fill("旧消息时的新回复入口")
        before_new_reply_posts, before_new_reply_calls = len(turn_posts), len(CALLS)
        page.get_by_label("发送", exact=True).dblclick()
        page.locator(".wait").wait_for(state="detached")
        assert len(turn_posts) == before_new_reply_posts + 1
        assert len(CALLS) == before_new_reply_calls + 1
        new_reply = page.get_by_text("有新回复 · 查看", exact=True)
        new_reply.wait_for()
        assert page.locator(".conversation").evaluate(
            "el => el.scrollTop < el.scrollHeight - el.clientHeight - 80"
        )
        new_reply.click()
        assert new_reply.is_hidden()
        assert page.locator(".conversation").evaluate(
            "el => el.scrollTop >= el.scrollHeight - el.clientHeight - 2"
        )
        page.locator("#text").fill("合成阶段进度测试")
        page.get_by_label("发送", exact=True).click()
        page.locator(".wait.trace.live [role=status]").get_by_text(
            "已查阅「合成资料」", exact=True
        ).wait_for(timeout=5000)
        assert page.locator(".wait.trace.live section p").all_text_contents() == ["已查阅「合成资料」"]
        assert not page.locator(".wait.trace.live").evaluate("el => el.open")
        page.locator(".wait.trace.live").wait_for(state="detached", timeout=5000)
        final_context = page.locator(".fromCoach").last.locator(".replyContext")
        final_context.wait_for()
        assert final_context.count() == 1 and not final_context.evaluate("el => el.open")
        final_context.locator("summary").click()
        assert "已查阅「合成资料」" in final_context.inner_text()
        page.locator("#text").fill("手写草稿\n第二行")
        page.locator("#text").evaluate("el => el.setSelectionRange(2, 4)")
        page.locator(".fromCoach .messageMore").last.click()
        page.get_by_text("引用", exact=True).click()
        assert page.locator("#quoted").inner_text()
        page.get_by_label("返回私教").click()
        page.locator(".thread .row").filter(has_text=other_name).first.click()
        page.locator("#text").fill("另一位私教的草稿")
        page.get_by_label("返回私教").click()
        page.locator(".thread .row").filter(has_text=name).first.click()
        assert page.locator("#text").input_value() == "手写草稿\n第二行"
        assert page.locator("#text").evaluate("el => [el.selectionStart,el.selectionEnd]") == [2, 4]

        # The local inbox search matches the coach name and goal, not message text,
        # and clearing the query restores the list's saved scroll position.
        page.get_by_label("返回私教").click()
        inbox = page.locator(".inbox")
        inbox.evaluate("el => el.scrollTop = el.scrollHeight")
        saved_scroll = inbox.evaluate("el => el.scrollTop")
        page.get_by_label("搜索私教").click()
        query = page.get_by_label("搜索私教姓名或目标")
        row_info = page.evaluate("id => {const c=account.coaches.find(x=>x.id===id);return {name:c.name,goal:c.goal,last:c.last}}", coach)
        target = page.locator(".thread").filter(has_text=name).first
        query.fill(row_info["name"])
        assert target.is_visible()
        query.fill((row_info["goal"] or "学习目标")[:8])
        assert target.is_visible()
        if row_info["last"] and row_info["last"][:8] not in (row_info["name"] or "", row_info["goal"] or ""):
            query.fill(row_info["last"][:8])
            assert not target.is_visible()
        query.fill("")
        page.get_by_label("关闭搜索").click()
        assert inbox.evaluate("el => el.scrollTop") == saved_scroll
        page.locator(".thread .row").filter(has_text=name).first.click()

        # Storage is account-scoped as well as coach-scoped.
        second_account = api.post("/api/auth/register", json=dict(name="隔离账号合成", password="test-only-6789")).json()
        page.evaluate("t => localStorage.setItem('atlasToken', t)", second_account["token"])
        page.reload()
        page.locator(".emptyInbox").wait_for()
        assert page.locator(".thread").count() == 0
        page.evaluate("t => localStorage.setItem('atlasToken', t)", auth["token"])
        page.reload()
        page.locator(".thread .row").filter(has_text=name).first.click()
        assert page.locator("#text").input_value() == "手写草稿\n第二行"
        assert page.locator("#quoted").inner_text()

        # An absent request is not replayed on its own. The user may explicitly
        # retry the saved request ID; a committed response lost on the wire is
        # recovered from that same ID's receipt instead of sending twice.
        before_calls = len(CALLS)
        before_posts = len(turn_posts)
        page.locator("#text").fill("手动确认同编号恢复")
        page.route("**/turn", lambda route: route.abort(), times=1)
        page.get_by_label("发送", exact=True).click()
        page.get_by_text("尚未执行，可手动恢复草稿或重试", exact=True).wait_for()
        assert len(CALLS) == before_calls
        assert len(turn_posts) == before_posts + 1
        absent_id = turn_posts[-1]["request_id"]
        page.get_by_text("手动重试", exact=True).click()
        page.locator(".sheet").wait_for(state="detached")
        assert len(turn_posts) == before_posts + 2 and [x["request_id"] for x in turn_posts[-2:]] == [absent_id, absent_id]
        assert len(CALLS) == before_calls + 1
        assert state()["history"][-1]["user"] == "手动确认同编号恢复"

        before_calls = len(CALLS)
        before_posts = len(turn_posts)
        def commit_then_fail(route):
            response = route.fetch()
            assert response.status == 200
            route.fulfill(status=502, json={"detail": "合成连接中断"})
        page.route("**/turn", commit_then_fail, times=1)
        page.locator("#text").fill("已提交但响应丢失")
        page.get_by_label("发送", exact=True).click()
        page.wait_for_function("s.history.at(-1)?.user === '已提交但响应丢失'")
        assert len(turn_posts) == before_posts + 1 and turn_posts[-1]["request_id"] != absent_id
        assert len(CALLS) == before_calls + 1

        # Running and unknown receipts stay read-only and never offer an
        # automatic replay. Rechecking an actually absent request is explicit.
        for status, body in (("running", {"status": "running"}), ("unknown", None)):
            message = "合成" + status + "回执"
            before_calls = len(CALLS)
            before_posts = len(turn_posts)
            page.locator("#text").fill(message)
            page.route("**/turn", lambda route: route.abort(), times=1)
            if body is None:
                page.route("**/turns/*", lambda route: route.abort(), times=1)
            else:
                page.route("**/turns/*", lambda route, request, body=body: route.fulfill(json=body), times=1)
            page.get_by_label("发送", exact=True).click()
            expected = "正在处理，请稍后检查" if status == "running" else "结果尚不明确，请稍后检查"
            page.get_by_text(expected, exact=True).wait_for()
            assert len(turn_posts) == before_posts + 1
            assert len(CALLS) == before_calls
            assert page.get_by_text("手动重试", exact=True).count() == 0
            page.wait_for_timeout(120)
            assert len(turn_posts) == before_posts + 1
            page.unroute("**/turns/*")
            page.get_by_text("重新检查", exact=True).click()
            page.get_by_text("尚未执行，可手动恢复草稿或重试", exact=True).wait_for()
            page.get_by_text("恢复草稿", exact=True).click()
            assert page.locator("#text").input_value() == message

        # Old quotation read fails without moving the reader, then resolves by ID.
        page.locator("#text").fill("手写草稿\n第二行")
        quote = page.locator(f'blockquote button[data-quote="{first}"]').first
        quote.wait_for()
        quote.scroll_into_view_if_needed()
        quoted_turn = quote.get_attribute("data-quote")
        assert quoted_turn == first
        assert not page.evaluate("id => chatHistory.ids.has(id)", quoted_turn)
        reads_before = len(history_reads)
        old_anchor = page.evaluate("historyAnchor()")
        page.route("**/history?limit=20&before=*", lambda route: route.abort(), times=1)
        quote.click()
        page.locator("#notice").wait_for()
        assert len(history_reads) == reads_before + 1
        assert page.locator("#text").input_value() == "手写草稿\n第二行"
        after_anchor = page.evaluate("historyAnchor()")
        assert after_anchor["id"] == old_anchor["id"]
        assert abs(after_anchor["offset"] - old_anchor["offset"]) <= 2
        quote.click()
        page.get_by_text("返回刚才位置", exact=True).first.wait_for()
        assert page.locator(f'.response[data-message-id="{quoted_turn}"]').count() == 1
        page.get_by_text("返回刚才位置", exact=True).first.click()
        prior_ids = page.locator(".response").evaluate_all("rows => rows.map(row => row.dataset.messageId)")
        # Returning an anchored page can already trigger the armed top-scroll
        # loader. Activate the current visible control only if no page has
        # arrived and no load is running; do not click a detached/hidden control.
        page.evaluate("""count => {
          const button=document.querySelector('.historyControl button');
          if (document.querySelectorAll('.response').length <= count && !chatHistory.loading &&
              button && !button.disabled && button.getClientRects().length) button.click();
        }""", len(prior_ids))
        page.wait_for_function("n => document.querySelectorAll('.response').length > n", arg=len(prior_ids))
        visible_ids = page.locator(".response").evaluate_all("rows => rows.map(row => row.dataset.messageId)")
        assert len(visible_ids) == len(set(visible_ids))
        assert set(prior_ids).issubset(visible_ids)
        assert len(set(visible_ids) - set(prior_ids)) <= 20
        page.get_by_text("返回刚才位置", exact=True).count()

        # Sources with duplicate URLs retain their original citation numbers.
        message = page.locator(".response").filter(has=page.locator(".citation")).last
        cards = message.locator("a.studyLink")
        assert cards.count() == 2
        assert cards.first.get_attribute("href") == "https://example.org/a"
        assert cards.last.get_attribute("href") == "https://example.org/b"
        assert cards.first.get_attribute("rel") == "noopener noreferrer"
        page.context.route("https://example.org/a", lambda route: route.fulfill(body="lesson"))
        with page.context.expect_page() as opened:
            cards.first.click()
        external = opened.value
        external.wait_for_load_state()
        assert external.url == "https://example.org/a" and external.evaluate("!window.opener")
        external.close()
        page.locator(".citation").last.click()
        page.locator(".refList a").first.wait_for()
        assert page.locator(".refList a").count() == 2
        assert "1、2" in page.locator(".refList a").first.inner_text()
        assert "不安全来源" not in page.locator(".refList").inner_text()
        page.get_by_label("关闭").click()
        assert page.locator(".citation").last.evaluate("el => document.activeElement === el")

        # Revoking a quoted assessment must not erase handwritten text.
        # Follow the original quoted turn, then the assessment it quoted.
        page.locator("blockquote button").last.click()
        page.locator("blockquote button").first.click()
        page.locator(f'.response[data-message-id="{assessed}"]').click(button="right")
        page.get_by_text("引用", exact=True).click()
        assert page.locator("#quoted").inner_text()
        page.locator("#text").fill("撤回后保留的手写草稿")
        result = api.post("/api/" + path + "/evidence/" + assessed,
                          json=dict(revision=state()["revision"], action="withdraw"))
        result.raise_for_status()
        page.get_by_label("私教记忆").click()
        page.get_by_text("刷新对话", exact=True).click()
        page.locator(".sheet").wait_for(state="detached")
        page.locator("#text").wait_for()
        assert page.locator("#text").input_value() == "撤回后保留的手写草稿"
        assert not page.locator("#quoted").inner_text().strip()
        page.locator("#notice").wait_for(state="hidden")

        for width in (320, 360, 390, 412, 432):
            page.set_viewport_size(dict(width=width, height=720))
            page.locator("#text").fill("长中文和换行。\n" * 500)
            assert page.evaluate("document.querySelector('.conversation').scrollWidth <= document.querySelector('.conversation').clientWidth")
            page.evaluate("document.documentElement.style.fontSize = '125%'")
            assert page.evaluate("document.querySelector('.conversation').scrollWidth <= document.querySelector('.conversation').clientWidth")
            page.evaluate("document.documentElement.style.fontSize = ''")
            if os.getenv("ATLAS_MAIL_EVIDENCE") and width in (320, 390):
                EVIDENCE.mkdir(parents=True, exist_ok=True)
                page.screenshot(path=str(EVIDENCE / f"chat-{width}.png"))
        page.locator("#text").evaluate("""el => {
          el.value = '已有草稿';
          const clipboard = new DataTransfer();
          clipboard.setData('text/plain', '长文'.repeat(4500));
          el.dispatchEvent(new ClipboardEvent('paste', {clipboardData:clipboard,bubbles:true,cancelable:true}));
        }""")
        assert page.locator("#text").input_value().startswith("已有草稿长文")
        page.get_by_text("消息超过 8000 字，请精简后发送。草稿已保留。", exact=True).wait_for()
        posts_before_too_long = len(turn_posts)
        page.get_by_label("发送", exact=True).click()
        assert len(turn_posts) == posts_before_too_long
        assert page.locator("#text").input_value().startswith("已有草稿长文")
        assert not errors, errors
        context.close()
        print("#19 synthetic API, pagination, source focus, drafts and widths passed; model calls", len(CALLS))


if __name__ == "__main__":
    model.decide = scripted
    with tempfile.TemporaryDirectory() as work, socket.socket() as sock:
        os.environ["ATLAS_DB"] = work + "/mail-conversation.db"
        sock.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        while not server.started:
            assert thread.is_alive()
            time.sleep(.05)
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(channel="chrome")
                try:
                    run("http://127.0.0.1:" + str(sock.getsockname()[1]), browser)
                finally:
                    browser.close()
        finally:
            server.should_exit = True
            thread.join(timeout=5)
