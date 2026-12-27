"""Node reading and growth return checks with a temporary database and Chrome."""

from copy import deepcopy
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
from atlas import api, domain, measurement_log, model, public_sources
from atlas.web import app
from test_node_readings import add_reading, fixture_state


def check(page, base):
    req = page.context.request
    auth = req.post(base + "/api/auth/register", data={
        "name": "地图合成学习者", "password": "isolated-test"
    }).json()
    headers = {"Authorization": "Bearer " + auth["token"]}
    coach = req.post(base + "/api/coaches", headers=headers).json()["id"]
    state = fixture_state()
    state["name"] = "合成地图"
    state["_library"] = {
        state["scopes"]["a"]: [
            dict(title="调音资料：核对目标频率与实测频率的差异" * 3,
                 host="example.org", url="https://example.org/tuning", focus="核对目标频率"),
            dict(title="第二份资料", host="example.org", url="https://example.org/second", focus="再测一次"),
        ]
    }
    add_reading(state, "changed", "a", "目标频率441 Hz，实测频率444 Hz")
    entry = measurement_log.inspect("speech_pace", "讲了120个词，用时60秒")
    decision = domain.Decision(action="teach", reply="语速记录")
    decision._readings = dict(node="b", scope=state["scopes"]["b"], items=[entry])
    domain.apply(state, domain.Turn(request_id="pace", revision=state["revision"],
                 topic_node="b", text="讲了120个词，用时60秒"), decision, {})
    for i in range(110):
        row = deepcopy(state["history"][-1])
        row["id"] = f"hidden{i}"
        state["history"].append(row)
        state.setdefault("_evidence_visibility", {})[row["id"]] = {"all": {"action": "withdraw"}}

    def store():
        with api.db() as con:
            con.execute("UPDATE coaches SET state=? WHERE id=?", (json.dumps(state, ensure_ascii=False), coach))

    store()
    page.goto(base)
    page.evaluate("t => localStorage.setItem('atlasToken', t)", auth["token"])
    page.reload()
    page.get_by_role("button", name="成长", exact=True).click()
    page.get_by_label("查看合成地图的当前地图").click()
    page.locator(".atlasMap").wait_for()
    writes, errors = [], []
    page.on("request", lambda r: writes.append(r.url) if r.method == "POST" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.set_default_timeout(10000)

    def select(key):
        page.get_by_label("搜索节点").fill("核对音准" if key != "empty" else "空节点")
        page.locator(f'.mapMatches button[data-node="{key}"]').click()
        page.locator(".mapMore").click()
        page.locator(".nodeDetailSheet").wait_for()

    def close():
        page.get_by_label("关闭", exact=True).click()

    select("a")
    panel = page.locator(".nodeDetailSheet")
    resources = panel.locator(".nodeReadings")
    assert resources.locator("a").first.get_attribute("href") == "https://example.org/tuning"
    assert not resources.locator("details").evaluate("el => el.open")
    page.context.route("https://example.org/**", lambda r: r.fulfill(body="合成来源"))
    with page.expect_popup() as opened:
        resources.locator("a").first.click()
    popup = opened.value
    popup.wait_for_load_state()
    assert popup.evaluate("window.opener === null")
    popup.close()
    resources.locator("summary").click()
    assert resources.locator("a").last.is_visible()
    for width in (320, 390):
        page.set_viewport_size({"width": width, "height": 820})
        page.evaluate("document.documentElement.style.fontSize='20px'")
        assert panel.evaluate("el => el.scrollWidth <= el.clientWidth + 1")
        if os.environ.get("ATLAS_NODE_READING_SHOTS"):
            target = Path(__file__).resolve().parents[1] / "docs/mobile/mail-20261227-map-learning"
            target.mkdir(parents=True, exist_ok=True)
            panel.screenshot(path=str(target / f"resources-{width}.png"), animations="disabled")
    page.evaluate("document.documentElement.style.fontSize=''")
    recent = panel.locator(".nodeRecent")
    with page.expect_response(lambda r: f"/nodes/a/readings?limit=3" in r.url) as response:
        recent.locator("summary").click()
    assert response.value.ok
    recent.get_by_text("本次", exact=False).first.wait_for()
    rounds = recent.locator(".nodeReadingRound")
    assert rounds.count() == 3
    assert "本次" in rounds.first.inner_text() and "上次" not in rounds.first.inner_text()
    rounds.first.get_by_text("读数依据").click()
    assert "441 Hz" in rounds.first.inner_text() and "444 Hz" in rounds.first.inner_text()
    assert "上次" in rounds.nth(1).inner_text()
    rounds.nth(1).get_by_text("读数依据").click()
    assert "上次原始输入" in rounds.nth(1).inner_text()
    if os.environ.get("ATLAS_NODE_READING_SHOTS"):
        panel.screenshot(path=str(target / "recent-390.png"), animations="disabled")
    assert not writes

    # A delayed response must not replace a different node's panel.
    close()
    select("a")
    pending = []
    page.route("**/nodes/a/readings?limit=3", lambda route: pending.append(route))
    page.locator(".nodeRecent summary").click()
    for _ in range(50):
        if pending:
            break
        page.wait_for_timeout(20)
    assert pending
    old_response = pending[0].fetch()
    close()
    select("b")
    page.locator(".nodeRecent summary").click()
    page.locator(".nodeRecentBody").get_by_text("语速", exact=False).first.wait_for()
    pending[0].fulfill(response=old_response)
    page.unroute("**/nodes/a/readings?limit=3")
    assert "目标频率" not in page.locator(".nodeRecentBody").inner_text()
    close()

    # Legacy/failed reads leave the resources and the local draft usable.
    select("a")
    page.route("**/nodes/a/readings?limit=3", lambda route: route.fulfill(status=404, json={"detail":"旧接口"}))
    page.locator(".nodeRecent summary").click()
    page.locator(".nodeRecentBody").get_by_text("读数依据").first.wait_for(state="attached")
    assert page.locator(".nodeReadings a").first.is_visible()
    page.unroute("**/nodes/a/readings?limit=3")
    close()
    page.get_by_label("返回", exact=True).click()
    page.get_by_role("button", name="私教", exact=True).click()
    page.locator(".thread .row").filter(has_text="合成地图").first.click()
    field = page.locator("#text")
    field.fill("我已有的中文草稿")
    page.get_by_label("知识地图", exact=False).first.click()
    page.locator(".atlasMap").wait_for()
    select("a")
    page.evaluate("online=false")
    page.locator(".nodeReadings").get_by_text("跟着练", exact=True).click()
    field.wait_for()
    assert field.get_attribute("data-topic") == "a"
    assert "我已有的中文草稿" in field.input_value()
    assert not writes
    original = field.input_value()
    field.fill(original.replace("核对音准", "修改主题"))
    assert field.get_attribute("data-topic") is None
    field.fill(original)
    # Re-selecting the reading restores the topic without sending.
    page.get_by_label("知识地图", exact=False).first.click()
    page.locator(".atlasMap").wait_for()
    select("a")
    page.locator(".nodeReadings").get_by_text("跟着练", exact=True).click()
    assert field.get_attribute("data-topic") == "a"
    with page.expect_response(lambda r: r.request.method == "POST" and r.url.endswith("/turn")) as sent:
        page.get_by_label("发送", exact=True).click()
    assert sent.value.ok and sent.value.request.post_data_json["topic_node"] == "a"
    assert not req.get(base + "/api/coaches/" + coach, headers=headers).json()["done"]

    # Two real domain submissions on the same node make a growth comparison.
    growth_state = fixture_state()
    growth_state["name"] = "成长回跳合成私教"
    def turn(command="talk", **kwargs):
        return domain.Turn(request_id="growth" + str(growth_state["revision"]),
                           revision=growth_state["revision"], command=command,
                           text="我的调音说明", **kwargs)
    domain.apply(growth_state, turn(), domain.Decision(
        action="assess", reply="核对目标频率", exercise=dict(
            kind="explain", title="调音说明", prompt="说明目标频率与实测频率",
            criteria=["核对频率"])), {})
    for _ in range(2):
        domain.apply(growth_state, turn("submit", exercise_id=growth_state["exercise"]["id"]),
                     domain.Decision(action="review", reply="补充频率", outcome="retry"), {})
    growth_coach = req.post(base + "/api/coaches", headers=headers).json()["id"]
    with api.db() as con:
        con.execute("UPDATE coaches SET state=? WHERE id=?",
                    (json.dumps(growth_state, ensure_ascii=False), growth_coach))
    page.reload()
    page.get_by_role("button", name="成长", exact=True).click()
    page.locator(".growthNodePair .mapEntry").first.click()
    page.locator(".atlasMap").wait_for()
    assert page.evaluate("cid") == growth_coach
    assert page.locator(".orbit.selected").get_attribute("data-node") == "a"
    page.get_by_label("返回", exact=True).click()
    page.locator(".growthNodePair").first.wait_for()
    assert not errors, errors


if __name__ == "__main__":
    def scripted(*_args, **_kwargs):
        return domain.Decision(action="teach", reply="先核对原始读数。"), []

    with tempfile.TemporaryDirectory() as work, socket.socket() as sock, \
         patch.object(model, "decide", scripted), \
         patch.object(public_sources, "lookup", side_effect=AssertionError("network forbidden")):
        os.environ["ATLAS_DB"] = work + "/nodes.db"
        sock.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
        thread = threading.Thread(target=server.run, kwargs={"sockets":[sock]}, daemon=True)
        thread.start()
        while not server.started:
            assert thread.is_alive()
            time.sleep(.05)
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(channel="chrome")
                try:
                    check(browser.new_page(viewport={"width":390, "height":820}),
                          "http://127.0.0.1:" + str(sock.getsockname()[1]))
                finally:
                    browser.close()
        finally:
            server.should_exit = True
            thread.join(timeout=5)
    print("Node reading browser checks passed")
