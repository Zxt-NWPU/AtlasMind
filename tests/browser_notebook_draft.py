"""Cold-start regression for the two fields of an inline conversation notebook.

Uses a disposable SQLite database, synthetic accounts and a scripted model.
Chrome is closed and reopened with the same temporary profile between checks.
"""

import json
import os
from pathlib import Path
import socket
import tempfile
import threading
import time
from urllib.parse import urlsplit

import uvicorn
from playwright.sync_api import sync_playwright

import atlas.web as service
from atlas import model
from atlas.api import db
from atlas.domain import Decision, Plan, blank, install


PASSWORD = "testing-only"
LAB = {"kind": "paper", "title": "对照两组数据", "fields": ["组别读数", "比较条件"]}
SENTINEL = "notebook-test-old-session"


def scripted(state, turn, profile, media):
    decision = Decision(action="teach", reply="合成反馈，先核对两组的比较条件。")
    if turn.text == "打开新记录单":
        decision._lab = dict(LAB)
    return decision, []


def seed_coach(owner, cid, name):
    state = blank()
    install(state, Plan(goal="读图", stage="数据比较", nodes=[
        {"id": "n1", "title": "拆解坐标与图例"}
    ]))
    state.update(name=name, history=[{
        "id": "same-lab-id", "command": "talk", "user": "我要比较两组",
        "reply": "请先记录两组数据。", "at": time.time(), "lab": dict(LAB),
    }])
    with db() as con:
        con.execute("INSERT INTO coaches VALUES(?,?,?,?)",
                    (cid, owner, json.dumps(state, ensure_ascii=False), time.time()))


def register(api, base, owner, coaches):
    response = api.post(base + "/api/auth/register",
                        data={"name": owner, "password": PASSWORD})
    assert response.ok, response.text()
    token = response.json()["token"]
    for cid, name in coaches:
        seed_coach(owner, cid, name)
    return token


def history_count(api, base, token, cid):
    response = api.get(base + "/api/coaches/" + cid,
                       headers={"Authorization": "Bearer " + token})
    assert response.ok, response.text()
    return len(response.json()["history"])


def launch(playwright, profile, posts):
    context = playwright.chromium.launch_persistent_context(
        user_data_dir=str(profile), channel="chrome", headless=True,
        viewport={"width": 390, "height": 820}, locale="zh-CN",
        args=["--no-first-run", "--disable-default-apps"],
    )

    def observe(request):
        if request.method == "POST" and urlsplit(request.url).path.endswith("/turn"):
            posts.append(request.url)

    context.on("request", observe)
    return context, context.pages[0] if context.pages else context.new_page()


def close_all(context):
    browser = context.browser
    for page in list(context.pages):
        page.close()
    context.close()
    assert browser is None or not browser.is_connected(), "Chrome still connected"


def open_coach(page, name):
    row = page.locator(".thread .row").filter(has_text=name)
    row.wait_for()
    row.click()
    page.get_by_role("button", name="返回私教", exact=True).wait_for()
    page.locator(".notebook textarea").first.wait_for()
    assert page.locator(".notebook").get_attribute("data-id") == "same-lab-id"


def fields(page):
    return page.locator(".notebook textarea")


def values(page):
    return [field.input_value() for field in fields(page).all()]


def fill(page, first, second):
    fields(page).nth(0).fill(first)
    fields(page).nth(1).fill(second)


def run(playwright, api, base, root):
    token = register(api, base, "记录单测试甲", [("coach-a", "读图私教甲"),
                                               ("coach-b", "读图私教乙")])
    other = register(api, base, "记录单测试乙", [("coach-c", "读图私教丙")])
    posts, failures, passed = [], [], []

    def check(label, ok, detail=""):
        if ok:
            passed.append(label)
            print("PASS", label)
        else:
            failures.append(label + (" " + detail if detail else ""))
            print("FAIL", failures[-1])

    profile = root / "chrome-profile"
    context, page = launch(playwright, profile, posts)
    page.goto(base)
    page.evaluate("token => localStorage.setItem('atlasToken', token)", token)
    page.reload()
    open_coach(page, "读图私教甲")
    original = ["甲组 82 分，乙组 74 分。\n逐字保留 82/74。", "同一批次，前测条件一致。"]
    fill(page, *original)
    before = history_count(api, base, token, "coach-a")
    page.evaluate("key => sessionStorage.setItem(key, 'old-tab')", SENTINEL)
    close_all(context)

    context, page = launch(playwright, profile, posts)
    page.goto(base)
    check("同 profile 登录保留", page.evaluate("localStorage.getItem('atlasToken')") == token)
    check("原 sessionStorage 已消失", page.evaluate("k => sessionStorage.getItem(k)", SENTINEL) is None)
    open_coach(page, "读图私教甲")
    check("重开后同一私教的同一题卡仍在", page.locator(".notebook summary").inner_text().strip() == "对照两组数据")
    actual = values(page)
    for i in range(2):
        check(f"冷启动第 {i + 1} 栏逐字恢复", actual[i] == original[i], f"实际 {actual[i]!r}")
    check("恢复不发送、不新增历史", not posts and history_count(api, base, token, "coach-a") == before)

    # Reuse the same row ID in two coaches and in a second account.
    fill(page, *original)
    page.get_by_label("返回私教", exact=True).click()
    open_coach(page, "读图私教乙")
    check("同账号另一私教的同编号题卡为空", values(page) == ["", ""])
    second = ["乙私教独立读数", "乙私教独立条件"]
    fill(page, *second)
    page.get_by_label("返回私教", exact=True).click()
    open_coach(page, "读图私教甲")
    check("返回原私教不被另一私教覆盖", values(page) == original)
    check("切私教不发送", not posts)

    # Empty values must not be replaced by an older version on restart.
    fields(page).nth(0).fill("")
    close_all(context)
    context, page = launch(playwright, profile, posts)
    page.goto(base)
    open_coach(page, "读图私教甲")
    check("清空一栏后重开不复活旧值", values(page) == ["", original[1]])
    check("清空与重开不发送", not posts and history_count(api, base, token, "coach-a") == before)

    # Putting text into the composer is a local action until Send is pressed.
    fill(page, *original)
    page.locator("#text").fill("保留已有输入")
    page.get_by_role("button", name="放入消息", exact=True).click()
    text = page.locator("#text").input_value()
    check("放入消息保留原输入和两栏", text.startswith("保留已有输入\n") and all(x in text for x in original))
    check("放入消息不提交", not posts and history_count(api, base, token, "coach-a") == before)
    with page.expect_response(lambda r: r.request.method == "POST" and r.url.endswith("/coach-a/turn")) as sent:
        page.get_by_label("发送", exact=True).click()
    assert sent.value.ok, sent.value.text()
    page.get_by_text("合成反馈，先核对两组的比较条件。", exact=True).wait_for()
    check("显式发送后旧题卡离开", page.locator(".notebook").count() == 0)
    page.locator("#text").fill("打开新记录单")
    with page.expect_response(lambda r: r.request.method == "POST" and r.url.endswith("/coach-a/turn")) as opened:
        page.get_by_label("发送", exact=True).click()
    assert opened.value.ok, opened.value.text()
    page.locator(".notebook textarea").first.wait_for()
    check("新题卡不继承旧值", values(page) == ["", ""])
    check("仅两次显式发送产生 turn", len(posts) == 2 and history_count(api, base, token, "coach-a") == before + 2)

    fill(page, "甲账号私密读数", "甲账号私密条件")
    page.get_by_label("返回私教", exact=True).click()
    page.get_by_role("button", name="我的", exact=True).click()
    page.get_by_text("退出登录", exact=True).click()
    page.get_by_role("heading", name="欢迎回来").wait_for()
    page.get_by_label("昵称", exact=True).fill("记录单测试乙")
    page.get_by_label("密码", exact=True).fill(PASSWORD)
    page.get_by_role("button", name="登录", exact=True).click()
    open_coach(page, "读图私教丙")
    check("同 profile 切账号后同编号题卡为空", values(page) == ["", ""])
    check("切账号没有自动提交", len(posts) == 2 and history_count(api, base, other, "coach-c") == 1)
    denied = api.get(base + "/api/coaches/coach-a", headers={"Authorization": "Bearer " + other})
    check("另一账号不能读取原私教", denied.status == 404)
    close_all(context)
    print(f"Checks passed: {len(passed)}; failed: {len(failures)}")
    if failures:
        raise AssertionError("\n".join(failures))


def main():
    calls = []

    def record_model(*args, **kwargs):
        calls.append(1)
        return scripted(*args, **kwargs)

    model.decide = record_model
    with tempfile.TemporaryDirectory(prefix="atlas-notebook-test-") as folder, socket.socket() as sock:
        root = Path(folder)
        os.environ["ATLAS_DB"] = str(root / "test.db")
        sock.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(service.app, log_level="error"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        while not server.started:
            assert thread.is_alive(), "temporary service failed to start"
            time.sleep(0.05)
        try:
            with sync_playwright() as playwright:
                api = playwright.request.new_context()
                run(playwright, api, f"http://127.0.0.1:{sock.getsockname()[1]}", root)
                api.dispose()
            assert len(calls) == 2, f"expected two explicit model calls, got {len(calls)}"
        finally:
            server.should_exit = True
            thread.join(timeout=5)


if __name__ == "__main__":
    main()
