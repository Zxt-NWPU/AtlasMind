"""Exercise authenticated downloads with a scripted coach on narrow Chrome."""

import os
from pathlib import Path
import socket
import tempfile
import threading
import time
from unittest.mock import patch
import uvicorn
from playwright.sync_api import sync_playwright
from atlas import model, review_kit
from atlas.domain import Decision
from atlas.web import app


def scripted(state, turn, profile, attachment):
    if "讲了120个词" in turn.text:
        agent = model.Agent(state, turn)
        agent.instruments = {"speech_pace": "核对口头表达语速"}
        agent.run(None, dict(name="measure", arguments='{"method":"speech_pace"}'))
        return agent.finish(
            dict(action="teach", reply="把停顿前的那句话再说一次。"), state, turn
        )
    if "做一个页面" in turn.text:
        return Decision(
            action="teach",
            reply="先完成第一步。",
            artifact=dict(
                kind="html",
                title="复盘页",
                content=("<h2>写下一个变化</h2><small>先听原来的录音，找出停顿位置。</small>"
                         "<table><tr><td>合成宽表格单元格</td><td>第二列</td></tr></table>"
                         "<pre>" + "长代码段 " * 300 + "</pre>"
                         "<script>parent.document.body.dataset.intruded='yes'</script>"),
            ),
        ), []
    decision = Decision(
        action="teach", reply="先想一个检查全绿却仍有遗漏的例子，明晚换个输入再试一次。"
    )
    sessions = review_kit.arrange(
        review_kit.Schedule(
            sessions=[
                dict(title="给回归测试补一个空输入", day=1, clock="19:30"),
                dict(title="换掉边界值，再预测结果", day=3, clock="19:30"),
            ]
        ),
        time.time(),
    )
    node = state["current"]
    decision._kit = dict(
        node=node,
        scope=state["scopes"][node],
        sources=[],
        items=dict(
            cards=[
                dict(
                    front="所有检查通过，能否说明边界条件都测过了？",
                    back="只能说明已经配置并运行的检查通过了。",
                ),
                dict(
                    front="怎样验证修复确实生效？",
                    back="用同一个失败输入对照改动前后的结果。",
                ),
            ],
            sessions=sessions,
        ),
    )
    return decision, []


def check(page, base):
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.set_default_timeout(10000)
    req = page.context.request
    token = req.post(
        base + "/api/auth/register",
        data={"name": "复习联调", "password": "test-only-12345"},
    ).json()["token"]
    req.post(
        base + "/api/coaches",
        headers={"Authorization": "Bearer " + token},
        data={"guide": "data"},
    )
    page.goto(base)
    page.evaluate("t=>localStorage.setItem('atlasToken',t)", token)
    page.reload()
    page.locator(".thread .row").first.click()
    page.locator("#text").fill("请把刚才的错因做成 Anki 卡，再帮我安排两次日历复习。")
    page.get_by_label("发送", exact=True).click()
    entries = page.locator(".reviewEntry")
    entries.first.wait_for()
    page.wait_for_timeout(960)

    def shot(name):
        if root := os.getenv("ATLAS_SCREENSHOTS"):
            page.screenshot(path=str(Path(root) / (name + ".png")))
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

    shot("chat")
    entries.first.click()
    page.locator(".reviewPick summary").first.click()
    page.get_by_label("选择第 2 项").uncheck()
    toggle = page.locator(".reviewAll")
    assert toggle.get_attribute("aria-checked") == "mixed"
    toggle.click()
    assert toggle.get_attribute("aria-checked") == "true"
    toggle.click()
    assert toggle.get_attribute("aria-checked") == "false"
    assert page.locator('[data-save="txt"]').is_disabled()
    toggle.click()
    page.get_by_label("选择第 2 项").uncheck()
    shot("cards")
    page.route(
        "**/export",
        lambda route: route.fulfill(status=409, json={"detail": "请刷新"}),
        times=1,
    )
    page.locator('[data-save="txt"]').click()
    page.locator("#notice").get_by_text("请刷新").or_(
        page.get_by_text("请刷新", exact=True)
    ).first.wait_for()
    assert not page.get_by_label("选择第 2 项").is_checked()
    for kind, ext in [("txt", "txt"), ("anki", "apkg"), ("calendar", "ics")]:
        if kind == "calendar":
            page.locator(".sheet .ic").first.click()
            entries.last.click()
            page.get_by_label("选择第 2 项").uncheck()
            page.evaluate("document.getElementById('notice').hidden=true")
            shot("calendar")
        with page.expect_download() as hit:
            page.locator(f'[data-save="{kind}"]').click()
        expected_name = {"txt": "复习卡.txt", "apkg": "复习卡.apkg", "ics": "复习日程.ics"}[ext]
        assert hit.value.suggested_filename == expected_name
        content = hit.value.path().read_bytes()
        if kind == "txt":
            assert "怎样验证" not in content.decode() and "已经配置" in content.decode()
        elif kind == "calendar":
            assert content.count(b"BEGIN:VEVENT") == 1
        else:
            assert content.startswith(b"PK")
    page.locator(".sheet .ic").first.click()
    page.evaluate(
        "window.AtlasDevice={editReview:(...a)=>window.eventArgs=a,"
        "saveReview:(...a)=>window.oldSaveArgs=a,saveReviewNamed:(...a)=>window.saveArgs=a}"
    )
    entries.last.click()
    page.get_by_label("选择第 2 项").uncheck()
    page.locator('[data-save="event"]').click()
    page.wait_for_function("window.eventArgs?.[2]-window.eventArgs?.[1]===600000")
    page.locator('[data-save="calendar"]').click()
    page.wait_for_function("window.saveArgs?.[0]==='ics' && window.saveArgs?.[2]==='复习日程.ics'")
    page.evaluate("window.AtlasDevice.saveReviewNamed=undefined")
    page.locator('[data-save="calendar"]').click()
    page.wait_for_function("window.oldSaveArgs?.[0]==='ics' && window.oldSaveArgs.length===2")
    page.locator(".sheet .ic").first.click()
    for i, txt in enumerate(
        ("讲了120个词，用时45秒", "对照上次，讲了120个词，用时60秒")
    ):
        page.locator("#text").fill(txt)
        page.get_by_label("发送", exact=True).click()
        page.get_by_text("查看复算", exact=True).nth(i).wait_for()
    panel = page.locator(".replyContext").last
    assert not panel.locator(".readingProof").is_visible()
    panel.locator("summary").click()
    assert panel.locator("strong").all_text_contents() == ["160词/分钟", "120词/分钟"]
    panel.locator(".readingProof").scroll_into_view_if_needed()
    page.wait_for_timeout(400)
    shot("proof")
    panel.locator("summary").click()
    page.locator("#text").fill("做一个页面")
    page.get_by_label("发送", exact=True).click()
    page.get_by_role("button", name="复盘页").first.click()
    frame = page.frame_locator("iframe")
    frame.locator("summary").wait_for()
    assert frame.locator("table").count() == 1 and frame.locator("pre").count() == 1
    assert page.locator("body").get_attribute("data-intruded") is None
    assert frame.locator("small").count() == 0
    assert not frame.locator("details").evaluate("d=>d.open")
    frame.locator("summary").click()
    assert frame.locator("details").evaluate(
        "d=>d.open && parseFloat(getComputedStyle(d).fontSize)>=16"
    )
    shot("generated")
    assert not errors, errors


if __name__ == "__main__":
    with (
        tempfile.TemporaryDirectory() as work,
        socket.socket() as sock,
        patch.object(model, "decide", scripted),
    ):
        os.environ["ATLAS_DB"] = work + "/review.db"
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
            with sync_playwright() as p:
                browser = p.chromium.launch(channel="chrome")
                check(
                    browser.new_page(viewport={"width": 320, "height": 690}),
                    "http://127.0.0.1:" + str(sock.getsockname()[1]),
                )
                browser.close()
        finally:
            server.should_exit = True
            thread.join(timeout=5)
    print(
        "Chrome review previews, error recovery, downloads and Android bridge mock passed"
    )
