"""Creation, exploration, goal revisions and deletion with synthetic API decisions."""

import json
import os
from pathlib import Path
import socket
import tempfile
import threading
import time
from unittest.mock import patch

import uvicorn
from playwright.sync_api import sync_playwright

from atlas import api, model
from atlas.domain import Decision
from atlas.web import app


CALLS = []
REVISION_GATE = threading.Event()
PLAN = dict(goal="独立阅读图表并核对比较条件", stage="从实际图例开始", nodes=[
    dict(id="read_1", title="识别图例与单位"),
    dict(id="read_2", title="核对比较条件", requires=["read_1"]),
])


def scripted(state, turn, *_):
    if not state["plan"]:
        if len(state["history"]) < 2:
            action = "ask"
            decision = Decision(action=action, reply=("你从哪一步开始？" if not state["history"] else "每天大约能留多少时间？"))
        else:
            action = "create"
            decision = Decision(action=action, reply="按你的起点安排这两步。", name="同名私教", plan=PLAN)
    else:
        action = "revise"
        assert REVISION_GATE.wait(timeout=20), "revision reply was not released"
        decision = Decision(action=action, reply="先核对这个新建议。", plan=dict(
            goal="换成手机摄影基础练习", stage="先看光线", nodes=[dict(id="photo_1", title="观察光线方向")]
        ))
    CALLS.append(dict(action=action, text=turn.text, history=len(state["history"])))
    return decision, []


def check(page, base, browser):
    page.set_default_timeout(12000)
    request = page.context.request
    credentials = {"name": "创建收尾合成", "password": "only-for-test-12345"}
    auth = request.post(base + "/api/auth/register", data=credentials).json()
    headers = {"Authorization": "Bearer " + auth["token"]}
    page.goto(base)
    page.evaluate("t=>localStorage.setItem('atlasToken',t)", auth["token"])
    page.reload()
    errors, creates, turns = [], [], []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("request", lambda r: creates.append(r.url) if r.method == "POST" and r.url == base + "/api/coaches" else None)
    page.on("request", lambda r: turns.append(r.url) if r.method == "POST" and r.url.endswith("/turn") else None)
    out = Path(__file__).resolve().parents[1] / "docs/mobile/mail-20261227-materials-final"
    out.mkdir(parents=True, exist_ok=True)

    def send(text):
        page.locator("#text").fill(text)
        with page.expect_response(lambda r: r.url.endswith("/turn")) as result:
            page.get_by_label("发送", exact=True).click()
        assert result.value.ok, result.value.text()
        page.wait_for_function("!busy")

    page.get_by_role("button", name="创建我的第一位私教", exact=True).click()
    page.locator("#text").wait_for()
    coach = page.evaluate("cid")
    assert len(creates) == 1 and not turns and not CALLS
    send("我想学读图，现在只知道横轴和纵轴")
    assert [row["action"] for row in CALLS] == ["ask"]
    state = request.get(base + "/api/coaches/" + coach, headers=headers).json()
    assert state["plan"] is None and state["revision"] == 1
    page.get_by_label("返回私教", exact=True).click()
    page.locator(".thread .row").first.click()
    page.locator(".response .reply").get_by_text("你从哪一步开始？", exact=True).wait_for()
    assert page.evaluate("cid") == coach
    assert len(creates) == 1 and len(turns) == 1 and len(CALLS) == 1

    # A separate browser context authenticates and reopens the existing thread;
    # reading it causes neither a new coach nor a repeated opening turn.
    fresh = browser.new_context(viewport={"width": 390, "height": 820}, reduced_motion="reduce")
    try:
        login = fresh.request.post(base + "/api/auth/login", data=credentials).json()
        other = fresh.new_page()
        other.goto(base)
        other.evaluate("t=>localStorage.setItem('atlasToken',t)", login["token"])
        other.reload()
        other.locator(".thread .row").first.click()
        other.locator(".response .reply").get_by_text("你从哪一步开始？", exact=True).wait_for()
        assert other.evaluate("cid") == coach and len(CALLS) == 1
        assert len(fresh.request.get(base + "/api/coaches", headers=headers).json()["coaches"]) == 1
    finally:
        fresh.close()

    send("我会读单位，但不知道不同图例能不能直接比较")
    assert [row["action"] for row in CALLS] == ["ask", "ask"]
    assert request.get(base + "/api/coaches/" + coach, headers=headers).json()["plan"] is None
    send("每天十分钟，希望能独立解释一张图")
    assert [row["action"] for row in CALLS] == ["ask", "ask", "create"]
    assert len(creates) == 1 and len(turns) == 3
    assert request.get(base + "/api/coaches/" + coach, headers=headers).json()["plan"]["goal"] == PLAN["goal"]
    goal = page.locator(".replyContext").filter(has=page.get_by_text("核对学习目标", exact=True))
    goal.locator("summary").click()
    assert PLAN["goal"] in goal.inner_text() and "识别图例与单位" in goal.inner_text()
    page.locator("#text").fill("先保留我自己的最新草稿")
    goal.get_by_role("button", name="用原话调整目标", exact=True).click()
    assert page.locator("#text").input_value() == "先保留我自己的最新草稿\n我想调整学习目标："

    # Hold a completed old suggestion while the user edits the now-empty composer.
    page.locator("#text").fill("我改口了，想换目标学摄影")
    page.get_by_label("发送", exact=True).click()
    page.wait_for_function("busy && document.querySelector('#text').value === ''")
    latest = "最新草稿：先保留读图课程，我还想补充起点"
    page.locator("#text").fill(latest)
    REVISION_GATE.set()
    page.locator(".trial").wait_for()
    assert page.evaluate("sessionStorage.getItem('draft:'+cid)") == latest
    assert page.evaluate("s.plan.goal") == PLAN["goal"]
    assert page.evaluate("s.pending.goal") == "换成手机摄影基础练习"
    page.get_by_role("button", name="修改目标", exact=True).click()
    page.wait_for_function("!busy && !s.pending")
    assert page.locator("#text").input_value() == latest + "\n我想把学习目标改为："
    assert page.evaluate("s.plan.goal") == PLAN["goal"]
    assert [row["action"] for row in CALLS] == ["ask", "ask", "create", "revise"]

    # Two actual server states share the same name but have distinct long goals.
    second = request.post(base + "/api/coaches", headers=headers, data={"guide": "paper"}).json()["id"]
    first_goal = "读图课程：" + "独立核对图例单位并解释观察结果" * 4
    second_goal = "摄影课程：" + "观察光线方向并比较不同取景方法" * 4
    with api.db() as con:
        for key, title in ((coach, first_goal), (second, second_goal)):
            current = json.loads(con.execute("SELECT state FROM coaches WHERE id=?", (key,)).fetchone()[0])
            current["name"] = "同名私教"
            current["plan"]["goal"] = title
            con.execute("UPDATE coaches SET state=? WHERE id=?", (json.dumps(current, ensure_ascii=False), key))
    page.get_by_label("返回私教", exact=True).click()
    page.locator(".thread").nth(1).wait_for()
    for width in (320, 390):
        page.set_viewport_size({"width": width, "height": 820})
        rows = page.locator(".thread")
        assert rows.count() == 2
        assert rows.filter(has_text="读图课程：").count() == 1
        assert rows.filter(has_text="摄影课程：").count() == 1
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        for i in range(2):
            line = rows.nth(i).locator(".line").bounding_box()
            clock = rows.nth(i).locator("time").bounding_box()
            menu = rows.nth(i).get_by_label("管理私教", exact=True).bounding_box()
            assert clock["x"] + clock["width"] <= line["x"] + line["width"] + 1
            assert menu["x"] + menu["width"] <= width and menu["width"] >= 40
        page.screenshot(path=str(out / f"same-name-{width}.png"), animations="disabled")

    target = page.locator(".thread").filter(has_text="读图课程：")
    target.get_by_label("管理私教", exact=True).click()
    page.get_by_role("button", name="删除私教", exact=True).click()
    dialog = page.get_by_role("dialog", name="删除私教？")
    assert "同名私教的对话、地图、收藏和作品" in dialog.inner_text()
    dialog.get_by_role("button", name="取消", exact=True).click()
    assert page.locator(".thread").count() == 2
    assert len(request.get(base + "/api/coaches", headers=headers).json()["coaches"]) == 2

    target.get_by_label("管理私教", exact=True).click()
    page.get_by_role("button", name="删除私教", exact=True).click()
    page.route("**/manage", lambda route: route.abort(), times=1)
    page.get_by_role("button", name="移至最近删除", exact=True).click()
    page.locator(".manageError").get_by_role("button", name="重新核对列表", exact=True).wait_for()
    page.wait_for_function("!busy")
    assert page.locator(".thread").count() == 2
    assert page.get_by_role("button", name="移至最近删除", exact=True).is_enabled()
    assert len(request.get(base + "/api/coaches", headers=headers).json()["coaches"]) == 2
    page.locator("#notice").wait_for(state="hidden")
    page.screenshot(path=str(out / "delete-failed-390.png"), animations="disabled")
    page.get_by_role("button", name="移至最近删除", exact=True).click()
    page.wait_for_function("!busy && document.querySelectorAll('.thread').length===1")
    remaining = request.get(base + "/api/coaches", headers=headers).json()["coaches"]
    assert [item["id"] for item in remaining] == [second]
    assert request.get(base + "/api/trash", headers=headers).json()[0]["id"] == coach
    assert not errors, errors


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as work, socket.socket() as sock, patch.object(model, "decide", scripted):
        os.environ["ATLAS_DB"] = work + "/creation-final.db"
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
                    context = browser.new_context(viewport={"width": 390, "height": 820}, reduced_motion="reduce")
                    try:
                        check(context.new_page(), "http://127.0.0.1:" + str(sock.getsockname()[1]), browser)
                    finally:
                        context.close()
                finally:
                    browser.close()
        finally:
            server.should_exit = True
            thread.join(timeout=5)
    print("Creation final passed: exploration revisit, ask/ask/create, goal drafts, same names, delete recovery")
