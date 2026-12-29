"""Local account lifecycle in a compact mobile viewport."""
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
    click("我的")
    click("账号安全")
    click("生成恢复码")
    page.locator(".accessForm [name=password]").fill(credentials["password"])
    click("生成并替换旧码")
    code = page.locator(".accessCode").inner_text()
    assert len(code) == 32
    click("关闭")
    click("退出登录")
    click("找回账号")
    for key, value in dict(name=credentials["name"], code=code, replacement="new-test-login",
                           confirm="new-test-login").items():
        page.locator(".accessForm [name=" + key + "]").fill(value)
    click("修改并重新登录")
    expect(page.locator(".accessForm")).to_have_count(0)
    page.locator("[name=name]").fill(credentials["name"])
    page.locator("[name=password]").fill("new-test-login")
    page.locator(".login .primary").click()
    click("我的")
    click("反馈问题")
    expect(page.locator(".accessForm textarea")).to_be_visible()
    assert not errors, errors
    print("Account creation, recovery, login and feedback passed.")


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
