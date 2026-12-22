"""Exercise the real client + SQLite on a temporary loopback port with scripted decisions."""

import os
import socket
import tempfile
import threading
import time
import uvicorn
from playwright.sync_api import sync_playwright
from atlas.web import app
from atlas import model
from atlas.domain import Decision


def decide(state, t, profile, attachment):
    if not state["plan"]:
        if not state["history"]:
            return Decision(action="ask", reply="你上次卡在哪里？"), []
        return Decision(
            action="create",
            reply="开始看数据。",
            name="小析",
            plan=dict(
                goal="独立分析销售报表",
                stage="检查表结构",
                nodes=[
                    dict(id="a", title="加载表格"),
                    dict(id="b", title="绘制图表", requires=["a"]),
                ],
            ),
        ), []
    if t.command == "submit":
        return Decision(
            action="review",
            outcome="pass" if t.picks == [1, 0] else "retry",
            reply="导入后才能读取行数。",
        ), []
    return Decision(
        action="assess",
        reply="把步骤排好。",
        exercise=dict(
            kind="order",
            title="读表",
            prompt="先做哪一步？",
            items=["查看行数", "打开表格"],
            criteria=["先打开"],
        ),
        artifact=dict(
            kind="html",
            title="翻卡",
            content="<details><summary>为什么？</summary>读入后才能统计。</details><script>parent.alert(1)</script>",
        ),
    ), []


def run(page):
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.set_default_timeout(6000)

    def hit(text):
        page.get_by_text(text, exact=True).first.click()

    def label(text):
        page.get_by_label(text, exact=True).first.click()

    def send(txt):
        page.get_by_label("消息", exact=True).fill(txt)
        label("发送")
        page.locator(".wait").wait_for(state="detached")

    hit("第一次来，创建账号")
    page.locator("input[name=name]").fill("测试用户")
    page.locator("input[name=password]").fill("only-for-test")
    hit("注册并进入")
    hit("创建我的第一位私教")
    send("我想练习数据分析")
    hit("你上次卡在哪里？")
    send("读取销售表")
    hit("查看知识地图")
    hit("看全图")
    label("放大")
    hit("学习路线")
    hit("回到对话")
    send("给我一个排序挑战和一张翻卡")
    page.locator(".file").first.click()
    frame = page.frame_locator("iframe")
    frame.locator("summary").click()
    assert frame.locator("script").count() == 0
    label("返回")
    for order in [(0, 1), (1, 0)]:
        hit("进入挑战")
        assert "先打开" not in page.locator("body").inner_text()
        for i in order:
            page.locator("#options button").nth(i).click()
        hit("提交给私教")
        page.locator(".wait").wait_for(state="detached")
    hit("本关通过")
    assert "绘制图表" in page.locator(".stage").inner_text()
    page.reload()
    page.locator(".row").first.click()
    hit("本关通过")
    for width in (320, 360, 412):
        page.set_viewport_size({"width": width, "height": 700})
        page.locator(".stage").click()
        assert page.evaluate(
            "document.querySelector('main').scrollWidth<=document.querySelector('main').clientWidth"
        )
        hit("回到对话")
    assert not errors, errors


if __name__ == "__main__":
    model.decide = decide
    with tempfile.TemporaryDirectory() as work, socket.socket() as sock:
        os.environ["ATLAS_DB"] = work + "/test.db"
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
            with sync_playwright() as w:
                b = w.chromium.launch(channel="chrome")
                page = b.new_page(
                    viewport={"width": 390, "height": 820}, reduced_motion="reduce"
                )
                page.goto("http://127.0.0.1:" + str(sock.getsockname()[1]))
                run(page)
                b.close()
        finally:
            server.should_exit = True
            thread.join(timeout=5)
        print("Browser flow passed")
