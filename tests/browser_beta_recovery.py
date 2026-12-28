"""Isolated mobile startup and failure recovery. No live inference or real accounts."""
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
    token = page.request.post(base + "/api/auth/register", data=credentials).json()["token"]
    headers = {"Authorization": "Bearer " + token}

    def count():
        return len(page.request.get(base + "/api/coaches", headers=headers).json()["coaches"])

    def fail(route):
        route.fulfill(status=503, json={"detail": "正在恢复"})

    # Retrying a failed configuration read never replays registration or login.
    auth_posts = []
    page.on("request", lambda r: auth_posts.append(r.url) if "/api/auth/" in r.url else None)
    page.route("**/api/config", fail, times=1)
    page.add_init_script("Object.defineProperty(crypto, 'randomUUID', {value:undefined})")
    page.goto(base)
    retry = page.get_by_role("button", name="重新加载")
    expect(retry).to_be_visible()
    if os.getenv("ATLAS_SCREENSHOTS"):
        page.screenshot(path=str(Path(os.environ["ATLAS_SCREENSHOTS"]) / "startup.png"))
    retry.click()
    page.locator('[name="name"]').fill(credentials["name"])
    page.locator('[name="password"]').fill(credentials["password"])
    page.route("**/api/coaches", fail, times=1)
    page.locator(".login .primary").click()
    expect(retry).to_be_visible()
    retry.click()
    expect(page.locator(".emptyInbox")).to_be_visible()
    assert len(auth_posts) == 1

    page.route("**/api/guides", fail)
    page.reload()
    page.locator(".emptyInbox .lite").click()
    expect(page.locator("#notice")).to_contain_text("广场暂不可用")
    attempts = []

    def drop_reply(route):
        if route.request.method != "POST":
            route.continue_()
            return
        attempts.append(route.request.post_data_json["request_id"])
        assert route.fetch().ok
        route.abort()

    page.route("**/api/coaches", drop_reply)
    page.locator(".emptyInbox .primary").click()
    expect(page.locator("#text")).to_be_visible()
    assert len(attempts) == count() == 1
    assert page.evaluate("sessionStorage.pendingCoach") is None
    page.get_by_label("返回私教", exact=True).click()
    page.get_by_text("翻卡复习", exact=True).click()
    expect(page.locator("#notice")).to_contain_text("体验卡组暂不可用")
    expect(page.locator(".sheet")).to_have_count(0)
    page.unroute("**/api/guides")
    page.get_by_text("翻卡复习", exact=True).click()
    expect(page.locator(".sheet .choice")).to_have_count(3)
    page.get_by_label("关闭", exact=True).click()
    page.route("**/api/coach-creations/*", fail, times=1)
    page.locator('header [aria-label="创建私教"]').click()
    expect(page.locator("#notice")).to_contain_text("创建结果待确认")
    assert count() == len(attempts) == 2
    page.reload()
    page.locator('header [aria-label="创建私教"]').click()
    expect(page.locator("#text")).to_be_visible()
    assert count() == 2
    assert len(attempts) == 3 and attempts[1] == attempts[2] != attempts[0]

    # Manually opening the new row also acknowledges an uncertain creation.
    page.get_by_label("返回私教", exact=True).click()
    page.route("**/api/coach-creations/*", fail, times=1)
    page.locator('header [aria-label="创建私教"]').click()
    expect(page.locator("#notice")).to_contain_text("创建结果待确认")
    page.reload()
    expect(page.locator(".thread")).to_have_count(3)
    receipt = page.request.get(base + "/api/coach-creations/" + attempts[-1], headers=headers).json()
    index = page.evaluate("id => account.coaches.findIndex(c => c.id === id)", receipt["id"])
    assert index >= 0
    page.locator(".thread .row").nth(index).click()
    page.wait_for_function("!sessionStorage.pendingCoach")
    assert count() == 3 and len(attempts) == 4

    # A second tab must not keep an old session open after local logout.
    page.locator("#text").fill("测试草稿不应留在退出后的页面")
    second = page.context.new_page()
    second.goto(base)
    expect(second.locator(".thread")).to_have_count(3)
    page.get_by_label("返回私教", exact=True).click()
    page.locator('nav [data-tab="3"]').click()
    page.route("**/api/logout", fail)
    page.get_by_text("退出登录", exact=True).click()
    expect(page.locator(".login")).to_be_visible()
    expect(page.locator("#notice")).to_contain_text("服务器未确认")
    expect(second.locator(".login")).to_be_visible()
    for tab in [page, second]:
        assert tab.evaluate("!token && !account && !localStorage.atlasToken && !sessionStorage.pendingCoach")
        assert not tab.locator(".thread, #text").count()
    second.close()
    page.evaluate("localStorage.atlasToken='expired'")
    page.reload()
    expect(page.locator(".login")).to_be_visible()
    assert not page.evaluate("!!localStorage.atlasToken")
    # An online logout revokes this exact token, even from the startup error screen.
    page.unroute("**/api/logout")
    page.evaluate("t => localStorage.atlasToken = t", token)
    page.route("**/api/config", fail, times=1)
    page.reload()
    expect(retry).to_be_visible()
    with page.expect_response("**/api/logout") as revoked:
        page.get_by_text("退出登录", exact=True).click()
    assert revoked.value.ok
    expect(page.locator(".login")).to_be_visible()
    assert page.request.get(base + "/api/coaches", headers=headers).status == 401
    assert not errors, errors
    print("Startup recovery, optional catalog, create receipt, cross-tab logout and expiration passed.")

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
