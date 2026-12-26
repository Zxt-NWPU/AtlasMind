"""Narrow viewport: authenticated creation to map, external link and targeted follow-up."""

import os
from pathlib import Path
import socket
import tempfile
import threading
import time
from unittest.mock import patch
import uvicorn
from playwright.sync_api import sync_playwright
from atlas import model
from atlas.web import app
from test_node_library import initial


def scripted(state, turn, profile, attachment):
    agent = model.Agent(state, turn)
    if state["plan"]:
        assert turn.topic_node == "rhythm"
        return agent.finish(
            dict(action="teach", reply="不出声地数完一拍，再接上下一拍。"), state, turn
        )
    obj = initial()
    agent.refs = [
        dict(title="休止符与起音位置", summary="节拍", url="https://example.org/rest"),
        dict(
            title="一段很长的中文资料标题，用四拍练习检验空拍之后的起音位置与下一轮动作是否保持一致",
            summary="练习",
            url="https://example.org/pulse",
        ),
    ]
    obj["node_sources"][0]["sources"] = [1, 2]
    return agent.finish(obj, state, turn)


def check(page, base):
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.set_default_timeout(10000)
    req = page.context.request
    token = req.post(
        base + "/api/auth/register",
        data={"name": "节点练习", "password": "test-only-12345"},
    ).json()["token"]
    auth = {"Authorization": "Bearer " + token}
    cid = req.post(base + "/api/coaches", headers=auth).json()["id"]
    path = base + "/api/coaches/" + cid
    start = req.post(
        path + "/turn",
        headers=auth,
        data=dict(revision=0, text="跟拍练习", search=False, request_id="first"),
    )
    assert start.ok, start.status
    page.goto(base)
    page.evaluate("t=>localStorage.setItem('atlasToken',t)", token)
    page.reload()
    page.locator(".thread .row").first.click()
    page.get_by_text("查看知识地图", exact=True).first.click()
    page.locator(".mapMore").click()
    panel = page.locator(".nodeReadings")
    panel.wait_for()

    def shot(name):
        page.wait_for_timeout(620)
        assert panel.evaluate(
            "el=>el.scrollWidth<=el.clientWidth+1 && document.documentElement.scrollWidth<=innerWidth"
        )
        if root := os.getenv("ATLAS_SCREENSHOTS"):
            page.screenshot(path=str(Path(root) / (name + ".png")))

    shot("readings")
    assert not panel.locator("details").evaluate("el=>el.open")
    page.context.route(
        "https://example.org/**", lambda route: route.fulfill(body="synthetic")
    )
    with page.expect_popup() as popup:
        panel.locator("a").first.click()
    external = popup.value
    external.wait_for_load_state()
    assert external.url == "https://example.org/rest" and external.evaluate(
        "window.opener===null"
    )
    external.close()
    panel.locator("summary").click()
    assert panel.locator("a").last.is_visible()
    shot("readings-expanded")
    panel.locator("summary").click()
    page.set_viewport_size({"width": 390, "height": 815})
    shot("readings-wide")
    panel.get_by_text("跟着练", exact=True).click()
    field = page.locator("#text")
    assert field.get_attribute("data-topic") == "rhythm"
    assert "休止后的再进入" in field.input_value()
    page.get_by_label("发送", exact=True).click()
    page.get_by_text("不出声地数完一拍", exact=False).first.wait_for()
    assert not req.get(path, headers=auth).json()["done"]
    assert not errors, errors


if __name__ == "__main__":
    with (
        tempfile.TemporaryDirectory() as work,
        socket.socket() as sock,
        patch.object(model, "decide", scripted),
    ):
        os.environ["ATLAS_DB"] = work + "/review.db"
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
                check(
                    browser.new_page(viewport={"width": 320, "height": 690}),
                    "http://127.0.0.1:" + str(sock.getsockname()[1]),
                )
                browser.close()
        finally:
            server.should_exit = True
            thread.join(timeout=5)
    print("Node reading flow passed")
