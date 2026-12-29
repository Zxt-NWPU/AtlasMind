"""Exercise both sides of a feedback and announcement cycle in temporary stores."""
import os
import secrets
import socket
import threading
from contextlib import contextmanager
from pathlib import Path
from time import monotonic, sleep

import uvicorn
from playwright.sync_api import expect, sync_playwright

import operations
from browser_beta_review import local_api


@contextmanager
def console(path):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        origin = "http://127.0.0.1:" + str(sock.getsockname()[1])
        secret = secrets.token_urlsafe(32)
        server = uvicorn.Server(uvicorn.Config(operations.create_app(path, secret, origin), log_level="error"))
        runner = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        runner.start()
        try:
            deadline = monotonic() + 8
            while not server.started:
                assert runner.is_alive() and monotonic() < deadline
                sleep(.05)
            yield origin + "/#" + secret
        finally:
            server.should_exit = True
            runner.join(timeout=5)


def run(browser, base, desk):
    ops = browser.new_page(viewport=dict(width=1210, height=780))
    p = browser.new_page(viewport=dict(width=390, height=844), is_mobile=True, has_touch=True)
    errors = []
    for page in (ops, p):
        page.on("pageerror", lambda err: errors.append(str(err)))
        page.set_default_timeout(5500)
    def shot(name, page=p):
        if folder := os.getenv("ATLAS_SERVICE_SHOTS"):
            page.wait_for_timeout(530)
            page.screenshot(path=Path(folder)/(name+".png"))
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    def button(name, page=p):
        page.get_by_role("button", name=name, exact=True).click()
    p.goto(base)
    button("第一次来，创建账号")
    p.locator("[name=name]").fill("小禾同学")
    p.locator("[name=password]").fill("local-only-38")
    button("注册并进入")
    button("我的")
    p.locator(".passport").wait_for()
    ops.goto(desk)
    ops.locator("#stats strong").first.wait_for()
    ops.locator("[name=title]").fill("七日集章 · 春季练习")
    ops.locator("[name=body]").fill("和任意私教完成三次练习，领取星径勋章和三天 Plus 体验券。")
    ops.locator("[name=target]").select_option("activity")
    button("预览并发布", ops)
    button("确认", ops)
    ops.locator("[data-withdraw]").first.wait_for()
    shot("desk", ops)
    button("我的")
    expect(p.locator(".serviceBadge")).to_have_text("1")
    shot("profile")
    p.locator(".serviceBadge").click()
    p.locator(".careRow").first.wait_for()
    shot("news")
    p.locator(".careRow").first.click()
    expect(p.locator(".serviceBadge")).to_be_hidden()
    shot("notice")
    button("七日集章")
    button("立即参加")
    p.get_by_text("练一题读图", exact=True).wait_for()
    shot("activity")
    button("关闭")
    button("反馈问题")
    p.locator("[name=topic]").select_option("知识地图")
    p.locator("[name=note]").fill("想快速找到上一节课，能从当前节点回去吗？")
    shot("feedback")
    button("提交反馈")
    p.locator(".careThread").wait_for()
    button("关闭")
    button("反馈处理",ops)
    button("刷新", ops)
    ops.locator("[data-thread]").first.click()
    ops.locator("#reply textarea").fill("可以。选中当前节点后点「追踪」，再点上一个节点。")
    button("发送回复", ops)
    ops.get_by_text("知识地图 · 已回复", exact=True).wait_for()
    shot("operator",ops)
    button("我的")
    expect(p.locator(".serviceBadge")).to_have_text("1")
    p.locator(".serviceBadge").click()
    expect(p.locator('[data-tab="tickets"]')).to_have_attribute("aria-pressed","true")
    p.locator(".careRow").first.click()
    expect(p.locator(".careThread .staff")).to_have_count(1)
    shot("response")
    p.locator("[name=note]").fill("怎样再看完整路线？")
    button("继续反馈")
    expect(p.locator(".careThread article")).to_have_count(3)
    button("关闭")
    button("刷新", ops)
    ops.locator("#threads button").filter(has_text="待回复").click()
    ops.get_by_text("怎样再看完整路线？").wait_for()
    ops.locator("#reply textarea").fill("退出追踪，点右上方的「看全图」。")
    button("发送回复", ops)
    ops.get_by_text("知识地图 · 已回复", exact=True).wait_for()
    p.set_viewport_size(dict(width=320,height=568))
    button("消息中心")
    button("反馈")
    p.locator(".careRow").first.click()
    button("已解决")
    expect(p.locator(".careTools span")).to_have_text("已解决")
    button("反馈记录")
    button("帮助")
    p.locator(".careFaq summary").first.click()
    shot("small")
    button("关闭")
    button("广场投放",ops)
    ops.locator("#placement select").select_option("off")
    button("保存投放", ops)
    ops.get_by_text("投放已更新").wait_for()
    button("广场")
    p.locator(".quest").wait_for()
    expect(p.locator(".pilotAd")).to_have_count(0)
    for name, guide in [("模拟答辩","pitch"),("节拍诊断","uke")]:
        p.locator(".quest").click()
        button(name)
        p.wait_for_function("guide=>s?.guide===guide && s?.exercise && !busy", arg=guide)
        shot(guide)
        button("返回")
        button("返回私教")
        button("广场")
    assert not errors, errors
    print("Publish, mark read, campaign, feedback, staff replies, resolution and ad switch passed.")


if __name__ == "__main__":
    with local_api() as base, console(Path(os.environ["ATLAS_DB"])) as url, sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        try:
            run(browser, base, url)
        finally:
            browser.close()
