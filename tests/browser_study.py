"""Exercise the reference small-lesson controls against an isolated API."""
import json
import os
import socket
import tempfile
import threading
import time

import uvicorn
from playwright.sync_api import sync_playwright
from atlas import model
from atlas.domain import Challenge, Decision
from atlas.web import app


def scripted(state, turn, *_args):
    if turn.command == "hint":
        return Decision(action="teach", reply=f"提示第 {turn.hint_level} 级：留意动作。"), []
    if turn.command == "submit":
        if turn.text == "展开第二步":
            result = Decision(action="teach", reply="接着观察下一步。", adjustment={
                "strategy": "clarify", "why": "需要观察下一步", "next_step": "描述下一拍"
            })
            result._follow = {"question": "下一组第一拍怎样接上？", "anchor": "展开第二步"}
            return result, []
        marks = [{"criterion": i, "result": "met", "reason": "动作清楚"}
                 for i, _ in enumerate(state["exercise"]["criteria"])]
        return Decision(action="review", reply="已完成这次点评。", outcome="pass", marks=marks), []
    if turn.command == "talk" and turn.text.startswith("请针对当前节点直接出一道"):
        node = next(n for n in state["plan"]["nodes"] if n["id"] == state["current"])
        return Decision(action="assess", reply="开始第二题。", exercise=Challenge(
            kind="dialogue", title="第二道对练题", prompt="你怎样保持四拍？",
            criteria=node["lesson"]["criteria"])), []
    raise AssertionError("Unexpected model call: " + turn.command)


def run(page, base):
    # Only the OS bridge is simulated. Use the real session and authenticated API.
    page.add_init_script("""window.AtlasDevice = {
      lessonState() {
        const state = JSON.parse(sessionStorage.demoNotice || '{}');
        if (state.activity) sessionStorage.demoNotice = JSON.stringify({...state, open:false});
        return JSON.stringify(state);
      },
      allowLesson(id) { window.lessonNotices.event(window.deny ? 'denied' : 'approved', id); },
      showLesson(coach,activity,round,revision,ttl) {
        if (ttl <= 0 || ttl > 900000) throw Error('invalid TTL');
        sessionStorage.demoNotice = JSON.stringify({coach, activity, round, revision});
        return true;
      },
      clearLesson() { delete sessionStorage.demoNotice; }
    }""")
    page.set_default_timeout(8000)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("response", lambda response: errors.append(response.url)
            if response.status == 404 and response.url.split("?")[0].endswith((".js", ".css")) else None)
    request = page.context.request
    auth = request.post(base + "/api/auth/register", data={
        "name": "小课隔离测试", "password": "only-for-test"
    }).json()
    headers = {"Authorization": "Bearer " + auth["token"]}
    coach = request.post(base + "/api/coaches", headers=headers, data={"guide": "uke"}).json()["id"]
    path = base + "/api/coaches/" + coach
    original = request.post(path + "/turn", headers=headers, data={
        "command": "interview", "revision": 0, "request_id": "open_original"
    }).json()
    exercise = original["exercise"]
    assert exercise and exercise["criteria"]
    revision = original["revision"]
    for level in (1, 2):
        response = request.post(path + "/turn", headers=headers, data={
            "command": "hint", "revision": revision, "request_id": "hint" + str(level),
            "exercise_id": exercise["id"], "hint_level": level,
        })
        assert response.ok, response.text()
        revision = response.json()["revision"]

    page.goto(base)
    page.evaluate("t => localStorage.setItem('atlasToken', t)", auth["token"])
    page.reload()
    page.locator(".row").filter(has_text=original["name"]).first.click()
    page.get_by_label("更多工具").click()
    page.get_by_text("小课续练", exact=True).click()
    page.get_by_text("选择这次只练的一项标准", exact=True).wait_for()
    label = page.locator(".studyPanel label span").first
    original_label = label.text_content()
    label.evaluate("el => el.textContent = '长中文标准需要在窄屏完整折行，'.repeat(30)")
    for width in (320, 360, 390, 432):
        page.set_viewport_size({"width": width, "height": 700})
        page.evaluate("document.documentElement.style.fontSize = '125%'")
        panel = page.locator(".studyPanel")
        assert panel.evaluate("e => e.scrollWidth <= e.clientWidth")
        button = page.get_by_text("开始小课", exact=True)
        button.scroll_into_view_if_needed()
        bounds = button.bounding_box()
        assert bounds and bounds["x"] >= 0 and bounds["x"] + bounds["width"] <= width + 1
    label.evaluate("(el, text) => el.textContent = text", original_label)
    if len(exercise["criteria"]) > 1:
        page.locator("[name=studyCriterion]").nth(1).check()
    chosen = int(page.locator("[name=studyCriterion]:checked").input_value())
    posts = []

    def watch(route):
        posts.append(json.loads(route.request.post_data))
        route.continue_()

    page.route("**/api/coaches/" + coach + "/turn", watch)
    # Another tab changes the session before the selected action is sent.
    for action in ("start", "stop"):
        latest = request.get(path + "/resume", headers=headers).json()
        changed = request.post(path + "/turn", headers=headers, data={
            "command": "talk", "lesson_action": action, "revision": latest["revision"],
            "request_id": "other_tab_" + action
        })
        assert changed.ok, changed.text()
    page.get_by_text("开始小课", exact=True).click()
    page.get_by_text("原题或小课状态已变化，请重新选择。", exact=True).wait_for()
    assert not posts
    if len(exercise["criteria"]) > 1:
        page.locator("[name=studyCriterion]").nth(chosen).check()
    page.get_by_text("开始小课", exact=True).click()
    page.get_by_text("暂停小课", exact=True).wait_for()
    assert posts[-1]["lesson_action"] == "start" and posts[-1]["lesson_criterion"] == chosen
    state = request.get(path + "/resume", headers=headers).json()
    assert state["lesson_session"]["task"] == exercise["id"]
    assert state["lesson_session"]["hint_level"] == 2
    page.evaluate("window.deny = true")
    page.get_by_text("通知栏续练", exact=True).click()
    page.get_by_text("未开启续练通知", exact=True).wait_for()
    page.evaluate("window.deny = false")
    page.get_by_text("通知栏续练", exact=True).click()
    page.get_by_text("关闭续练通知", exact=True).wait_for()
    assert page.evaluate("JSON.parse(sessionStorage.demoNotice).coach") == coach
    page.set_viewport_size({"width": 320, "height": 710})
    assert page.locator(".studyPanel").evaluate("e => e.scrollWidth <= e.clientWidth")
    if os.environ.get("ATLAS_STUDY_SHOT"):
        page.locator("#notice").wait_for(state="hidden")
        page.screenshot(path=os.environ["ATLAS_STUDY_SHOT"])
    page.evaluate("sessionStorage.demoNotice = JSON.stringify({...JSON.parse(sessionStorage.demoNotice),open:true})")
    page.reload()
    page.locator("#options, .livePaper, #answer").first.wait_for()
    assert page.evaluate("s.exercise.id") == exercise["id"] and len(posts)==1
    # A foreign coach and an obsolete revision must never open a practice.
    page.evaluate("""async () => {
      const saved = JSON.parse(sessionStorage.demoNotice);
      sessionStorage.demoNotice = JSON.stringify({...saved,coach:"f".repeat(32),open:true});
      await lessonNotices.event('open');
      if (sessionStorage.demoNotice) throw Error('foreign notification retained');
      sessionStorage.demoNotice = JSON.stringify({...saved,revision:saved.revision+1,open:true});
      await lessonNotices.event('open');
      if (sessionStorage.demoNotice) throw Error('stale response consumed');
      sessionStorage.demoNotice = JSON.stringify({...saved,open:false});
      await lessonNotices.event('resume');
    }""")
    assert page.evaluate("s.exercise.id") == exercise["id"] and len(posts)==1
    page.get_by_label("返回", exact=True).first.click()
    page.get_by_label("更多工具").click()
    page.get_by_text("小课续练", exact=True).click()
    page.get_by_text("暂停小课", exact=True).click()
    page.get_by_text("继续小课", exact=True).wait_for()
    page.wait_for_function("!sessionStorage.demoNotice")
    page.set_viewport_size({"width": 390, "height": 820})
    page.get_by_text("继续小课", exact=True).click()
    page.get_by_text("暂停小课", exact=True).wait_for()
    page.get_by_text("结束小课", exact=True).click()
    page.get_by_text("小课 · 已结束", exact=True).wait_for()
    state = request.get(path + "/resume", headers=headers).json()
    full = request.get(path, headers=headers).json()
    assert state["exercise"]["id"] == exercise["id"] and state["exercise"]["assisted"]
    assert full["done"] == original["done"]
    assert [p["lesson_action"] for p in posts] == ["start", "pause", "resume", "stop"]
    assert page.evaluate("s.revision") == state["revision"]

    # Disconnect before execution. A retry is explicit and uses the same ID.
    ids = []
    def drop(route):
        ids.append(json.loads(route.request.post_data)["request_id"])
        route.abort()
    page.route("**/api/coaches/" + coach + "/turn", drop, times=1)
    page.get_by_text("开始小课", exact=True).click()
    page.get_by_text("重试这次操作", exact=True).wait_for()
    assert request.get(path + "/turns/" + ids[0], headers=headers).json()["status"] == "absent"
    page.get_by_text("重试这次操作", exact=True).click()
    page.get_by_text("暂停小课", exact=True).wait_for()
    assert posts[-1]["request_id"] == ids[0]

    # Disconnect after commit. The receipt resolves the result without a second POST.
    def commit_then_drop(route):
        ids.append(json.loads(route.request.post_data)["request_id"])
        assert route.fetch().ok
        route.abort()
    page.route("**/api/coaches/" + coach + "/turn", commit_then_drop, times=1)
    page.get_by_text("暂停小课", exact=True).click()
    page.get_by_text("继续小课", exact=True).wait_for()
    assert request.get(path + "/turns/" + ids[-1], headers=headers).json()["status"] == "completed"
    assert page.evaluate("s.revision") == request.get(path + "/resume", headers=headers).json()["revision"]
    assert len(ids) == 2 and not page.get_by_text("重试这次操作", exact=True).count()
    page.get_by_text("打开原练习", exact=True).click()
    page.locator("#options, .livePaper, #answer").first.wait_for()
    assert page.evaluate("s.exercise.id") == exercise["id"]

    # Finish A, generate B through the formal page, then pause B after a step.
    page.get_by_label("对练回答").fill("完成第一题")
    page.get_by_text("答完这问就点评", exact=True).click()
    page.get_by_label("更多工具").wait_for()
    page.get_by_label("更多工具").click()
    page.get_by_text("挑战这一关", exact=True).click()
    page.locator(".continueLive").wait_for()
    second = request.get(path + "/resume", headers=headers).json()["exercise"]
    assert second["id"] != exercise["id"]
    page.get_by_label("更多工具").click()
    page.get_by_text("小课续练", exact=True).click()
    page.get_by_text("开始小课", exact=True).click()
    page.get_by_text("打开原练习", exact=True).wait_for()
    page.get_by_text("打开原练习", exact=True).click()
    page.get_by_text("给我提示", exact=False).click()
    page.get_by_text("再提示一点", exact=False).click()
    page.get_by_label("对练回答").fill("展开第二步")
    page.get_by_text("回答", exact=True).click()
    page.get_by_text("下一组第一拍怎样接上？", exact=True).wait_for()
    page.get_by_label("返回", exact=True).first.click()
    page.get_by_label("更多工具").click()
    page.get_by_text("小课续练", exact=True).click()
    page.get_by_text("暂停小课", exact=True).click()
    page.get_by_text("继续小课", exact=True).wait_for()
    paused = request.get(path + "/resume", headers=headers).json()
    assert paused["lesson_session"]["task"] == second["id"]
    assert paused["lesson_session"]["exercise"] == paused["exercise"]["id"] != second["id"]
    assert paused["lesson_session"]["turns"] == 1 and paused["lesson_session"]["helped"]
    assert paused["exercise"]["path"][0]["hint_detail"]
    page.reload()
    page.get_by_text("私教", exact=True).first.click()
    page.locator(".row").first.click()
    page.get_by_label("更多工具").click()
    page.get_by_text("小课续练", exact=True).click()
    page.get_by_text("继续小课", exact=True).click()
    page.get_by_text("暂停小课", exact=True).wait_for()
    resumed = request.get(path + "/resume", headers=headers).json()
    assert resumed["exercise"] == paused["exercise"]
    assert resumed["lesson_session"]["exercise"] == paused["exercise"]["id"]
    page.get_by_text("打开原练习", exact=True).click()
    page.get_by_label("对练回答").wait_for()
    assert page.evaluate("s.exercise.id") == paused["exercise"]["id"]

    # A confirmed one-minute warmup must leave B and its answered path intact.
    page.get_by_label("返回", exact=True).first.click()
    page.get_by_label("消息", exact=True).fill("今天只有一分钟")
    page.get_by_label("发送", exact=True).click()
    page.locator(".wait").wait_for(state="detached")
    page.locator(".adjustmentLink").click()
    page.get_by_text("确认限时", exact=True).click()
    page.get_by_text("撤销此项", exact=True).wait_for()
    page.get_by_label("关闭", exact=True).click()
    page.get_by_label("返回私教", exact=True).click()
    page.get_by_text("成长", exact=True).first.click()
    page.get_by_text("30 分钟", exact=True).click()
    page.locator(".agendaItem").first.wait_for()
    launches = []
    def watch_launch(route):
        launches.append(json.loads(route.request.post_data))
        route.continue_()
    page.route("**/api/coaches/" + coach + "/launch", watch_launch)
    def submit_and_refresh():
        old = page.locator(".agendaItem").first.element_handle()
        page.get_by_text("记录试做", exact=True).click()
        page.wait_for_function("el => !el.isConnected", arg=old)
        page.get_by_text("开始热身", exact=True).wait_for()
    page.get_by_text("开始热身", exact=True).click()
    page.get_by_text("短热身 · 1 分钟", exact=True).wait_for()
    page.locator(".launchWarmup textarea").fill("保留第二题的试做草稿")
    current = request.get(path + "/resume", headers=headers).json()
    changed = request.post(path + "/turn", headers=headers, data={
        "command": "talk", "lesson_action": "pause", "revision": current["revision"],
        "request_id": "pause_elsewhere"
    })
    assert changed.ok, changed.text()
    submit_and_refresh()
    assert len(launches) == 2
    page.get_by_text("开始热身", exact=True).click()
    page.get_by_text("短热身 · 1 分钟", exact=True).wait_for()
    assert page.locator(".launchWarmup textarea").input_value() == "保留第二题的试做草稿"
    submit_and_refresh()
    assert len(launches) == 4
    assert all(p["launch"] == launches[0]["launch"] for p in launches)
    assert launches[0]["launch"]["minutes"] == 1 and launches[0]["launch"]["budget"] == 30
    final = request.get(path + "/resume", headers=headers).json()
    assert final["exercise"] == paused["exercise"]

    # A committed warmup with a lost response is resolved through its receipt.
    page.get_by_text("开始热身", exact=True).click()
    page.locator(".launchWarmup textarea").fill("第二题仍保留")
    lost = []
    def save_then_drop(route):
        lost.append(json.loads(route.request.post_data))
        assert route.fetch().ok
        route.abort()
    page.route("**/api/coaches/" + coach + "/launch", save_then_drop, times=1)
    submit_and_refresh()
    assert len(lost) == 1
    assert request.get(path + "/turns/" + lost[0]["request_id"], headers=headers).json()["status"] == "completed"
    assert request.get(path + "/resume", headers=headers).json()["exercise"] == paused["exercise"]

    # A late resume response must not reopen a sheet over another coach.
    other = request.post(base + "/api/coaches", headers=headers, data={"guide": "pitch"}).json()["id"]
    other_name = request.get(base + "/api/coaches/" + other, headers=headers).json()["name"]
    page.get_by_text("私教", exact=True).first.click()
    name = request.get(path, headers=headers).json()["name"]
    page.locator(".row").filter(has_text=name).first.click()
    page.get_by_label("更多工具").click()
    held = []
    page.route("**/api/coaches/" + coach + "/resume", lambda route: held.append(route))
    page.get_by_text("小课续练", exact=True).click()
    for _ in range(100):
        if held:
            break
        page.wait_for_timeout(30)
    assert held
    page.get_by_label("关闭", exact=True).click()
    page.get_by_label("返回私教", exact=True).click()
    page.locator(".row").filter(has_text=other_name).first.click()
    page.get_by_label("更多工具").wait_for()
    held[0].fulfill(response=held[0].fetch())
    assert page.evaluate("cid") == other
    assert not page.locator(".studyPanel").count()
    assert not errors, errors


if __name__ == "__main__":
    model.decide = scripted
    with tempfile.TemporaryDirectory() as work, socket.socket() as sock:
        os.environ["ATLAS_DB"] = work + "/study.db"
        sock.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        while not server.started:
            assert thread.is_alive()
            time.sleep(0.05)
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(channel="chrome")
                try:
                    run(browser.new_page(viewport={"width": 390, "height": 820}),
                        "http://127.0.0.1:" + str(sock.getsockname()[1]))
                finally:
                    browser.close()
        finally:
            server.should_exit = True
            thread.join(timeout=5)
    print("Study browser checks passed")
