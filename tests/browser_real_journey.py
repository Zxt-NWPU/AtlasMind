"""Real mobile UI, HTTP and SQLite. Only model responses are scripted."""

import os
import socket
import tempfile
import threading
import time
from pathlib import Path

import uvicorn
from playwright.sync_api import sync_playwright
from atlas.web import app
from atlas import model, reading
from atlas.domain import Decision
from test_reading import complete


def run(page, base):
    page.set_default_timeout(7500)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    request = page.context.request
    auth = request.post(
        base + "/api/auth/register",
        data={"name": "资料小测", "password": "testing-only"},
    ).json()
    headers = {"Authorization": "Bearer " + auth["token"]}
    coach = request.post(
        base + "/api/coaches", headers=headers, data={"guide": "pitch"}
    ).json()
    path = base + "/api/coaches/" + coach["id"]
    page.goto(base)
    page.evaluate("t=>localStorage.setItem('atlasToken',t)", auth["token"])
    page.reload()
    page.locator(".thread .row").first.click()
    page.wait_for_function("chatHistory?.ready")

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    def shot(name):
        assert page.evaluate("document.body.scrollWidth <= innerWidth")
        if out := os.getenv("READING_SHOTS"):
            page.screenshot(
                path=str(Path(out) / (name + ".png")), animations="disabled"
            )

    page.get_by_label("更多工具").click()
    with page.expect_file_chooser() as chooser:
        click("文件")
    chooser.value.set_files(
        {
            "name": "访谈资料.txt",
            "mimeType": "text/plain",
            "buffer": "第一次访谈\n\n现场共有六位新生，四位迷路。".encode(),
        }
    )
    page.locator("#text").fill("看看这份资料")
    click("发送")
    click("用这份资料考我")
    click("出一道题")
    page.get_by_label("我的回答").fill("遇到困难的有四位")
    assert not page.locator(".readingPage mark").count()
    shot("question")
    click("关闭")
    click("用这份资料考我")
    assert page.get_by_label("我的回答").input_value() == "遇到困难的有四位"
    attempts = []

    def lost(route):
        attempts.append(route.request.method)
        res = route.fetch()
        assert res.ok
        route.abort()

    page.route(path + "/reading", lost, times=1)
    click("提交回答")
    click("重新查看")
    excerpt = page.locator("details.readingExcerpt")
    assert not excerpt.evaluate("el => el.open")
    excerpt.get_by_text("查看原文片段", exact=True).click()
    assert excerpt.evaluate("el => el.open")
    page.locator("blockquote mark").get_by_text("四位迷路", exact=True).wait_for()
    passage = excerpt.locator("blockquote").inner_text()
    assert "第 2 段" in passage
    assert "现场共有六位新生，四位迷路。" in passage
    assert attempts == ["POST"]
    assert not request.get(path, headers=headers).json()["done"]
    shot("feedback")
    page.reload()
    click("成长")
    click("阶段回看")
    page.locator("#reflectReading").wait_for()
    reflection = page.locator("#reflectReading").inner_text()
    assert "现场有多少位新生遇到困难？" in reflection
    shot("reflection")
    page.locator("#reflectReading").click()
    page.locator(".readingPage article h3").get_by_text("现场有多少位新生遇到困难？", exact=True).wait_for()
    assert "人数正确，还缺具体经历。" in page.locator(".readingPage").inner_text()
    excerpt = page.locator("details.readingExcerpt")
    assert not excerpt.evaluate("el => el.open")
    excerpt.get_by_text("查看原文片段", exact=True).click()
    assert excerpt.evaluate("el => el.open")
    page.locator("blockquote mark").get_by_text("四位迷路", exact=True).wait_for()
    passage = excerpt.locator("blockquote").inner_text()
    assert "第 2 段" in passage
    assert "现场共有六位新生，四位迷路。" in passage
    shot("reflection-expanded")
    assert not errors, errors


if __name__ == "__main__":
    model.decide = lambda *_: (Decision(action="teach", reply="已收到访谈材料。"), [])
    reading.complete = complete
    with tempfile.TemporaryDirectory() as work, socket.socket() as sock:
        os.environ["ATLAS_DB"] = work + "/reading.db"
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
                page = browser.new_page(viewport={"width": 360, "height": 780})
                try:
                    run(page, "http://127.0.0.1:" + str(sock.getsockname()[1]))
                except Exception:
                    if out := os.getenv("READING_SHOTS"):
                        page.screenshot(path=str(Path(out) / "failure.png"))
                    raise
                finally:
                    browser.close()
        finally:
            server.should_exit = True
            thread.join(timeout=5)
    print("Reading journey passed")
