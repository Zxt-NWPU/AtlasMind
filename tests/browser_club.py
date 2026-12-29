"""Campaign and pass interactions without ad platforms or payments."""
import os
import socket
import tempfile
import threading
import time
from pathlib import Path

import uvicorn
from playwright.sync_api import sync_playwright, expect
from atlas.web import app


def run(page, base):
    page.set_default_timeout(6000)
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    credentials = {"name": "小荷练习", "password": "synthetic-4321"}
    page.goto(base)
    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    click("第一次来，创建账号")
    page.locator("[name=name]").fill(credentials["name"])
    page.locator("[name=password]").fill(credentials["password"])
    click("注册并进入")
    page.set_viewport_size(dict(width=360,height=790))
    click("广场")
    expect(page.locator(".quest")).to_be_visible()
    page.locator(".quest").click()
    click("立即参加")
    expect(page.get_by_text("练一题读图", exact=True)).to_be_visible()
    click("关闭")
    page.locator(".pilotAd").scroll_into_view_if_needed()
    page.locator(".sponsor").click()
    expect(page.locator(".beatLab")).to_be_visible()
    click("关闭")
    click("隐藏这条广告")
    expect(page.locator(".pilotAd")).to_have_count(0)
    click("我的")
    page.locator(".passport").click()
    click("免费体验七天")
    expect(page.locator(".weekPlot i")).to_have_count(7)
    click("关闭")
    click("广场")
    expect(page.locator(".quest")).to_be_visible()
    expect(page.locator(".pilotAd")).to_have_count(0)
    page.locator(".quest").click()
    click("练一题读图")
    expect(page.locator("#answer")).to_be_visible()
    from browser_issue16_skills import submit, turn_click
    for i, value in enumerate((10, 15, 4)):
        if i:
            turn_click(page, "换一题")
        result = submit(page, str(value)+"个百分点")
        assert result["history"][-1]["outcome"] == "pass"
    click("返回私教")
    click("我的")
    expect(page.get_by_text("待领取", exact=True)).to_be_visible()
    click("活动与勋章")
    click("领取勋章")
    expect(page.locator(".badgeList img")).to_have_count(1)
    click("关闭")
    page.locator(".passport").click()
    expect(page.locator(".weekPlot b").last).to_have_text("3")
    expiry = page.evaluate("account.club.until")
    page.locator(".giftRow").click()
    click("顺延三天")
    expect(page.locator(".giftHistory")).to_be_visible()
    expect(page.locator(".giftRow")).to_have_count(0)
    assert page.evaluate("account.club.until") == expiry + 3 * 86400
    assert not errors, errors
    print("Enrollment, ad dismissal, trial, report and live drill passed.")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as work, socket.socket() as sock:
        os.environ["ATLAS_DB"] = str(Path(work) / "beta.db")
        sock.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        while not server.started:
            assert thread.is_alive()
            time.sleep(0.05)
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(channel="chrome", args=["--mute-audio"])
                context = browser.new_context(viewport={"width": 360, "height": 740},
                                        has_touch=True, is_mobile=True)
                run(context.new_page(), "http://127.0.0.1:" + str(sock.getsockname()[1]))
                browser.close()
        finally:
            server.should_exit = True
            thread.join(timeout=5)
