"""Current map node to a scoped measurement and back, on two types of coach."""

import os
import json
import socket
import tempfile
import threading
import time
from pathlib import Path
from unittest.mock import patch

import httpx
import uvicorn
from playwright.sync_api import sync_playwright
from atlas import model
from atlas.web import app
from browser_node_library import scripted

real_decide = model.decide


def decide(state, turn, profile, attachment):
    if not state["plan"]:
        return scripted(state, turn, profile, attachment)
    if turn.topic_node:
        assert turn.topic_node == state["current"]
        return model.Decision(action="teach", reply="请记录目标频率和实测频率。"), []
    return real_decide(state, turn, profile, attachment)


def respond(req):
    payload = json.loads(req.content)
    if payload["max_tokens"] == 410:
        result = dict(
            intent="answer", instrument="tuning", retest=dict(source="tuning")
        )
    else:
        current = json.loads(payload["messages"][1]["content"])
        reading = current.get("evidence", current.get("coaching_pass", {})).get(
            "measurement", {}
        )
        if "pair" in reading:
            result = dict(action="teach", reply="偏差已经缩小，停手再拨一次。")
        else:
            result = dict(action="teach", reply="偏高，放松一点再读一次。")
    return httpx.Response(
        200, json=dict(choices=[dict(message=dict(content=json.dumps(result)))])
    )


def check(page, base, guide):
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.set_default_timeout(12000)
    req = page.context.request
    token = req.post(
        base + "/api/auth/register",
        data=dict(name="回到地图" + guide, password="test-only-12345"),
    ).json()["token"]
    auth = {"Authorization": "Bearer " + token}
    cid = req.post(
        base + "/api/coaches", headers=auth, data=dict(guide=guide) if guide else {}
    ).json()["id"]
    path = base + "/api/coaches/" + cid
    if not guide:
        assert req.post(
            path + "/turn",
            headers=auth,
            data=dict(text="学节拍", search=False, revision=0, request_id="first"),
        ).ok
    page.goto(base)
    page.evaluate("t=>localStorage.setItem('atlasToken',t)", token)
    page.reload()
    page.locator(".thread .row").first.click()
    bookmark = page.locator(".lessonBookmark")
    bookmark.click()
    title = page.locator(".dockTitle h3").inner_text()
    page.locator(".mapMore").click()
    panel = page.locator(".nodeReadings")
    panel.wait_for()
    assert panel.locator("a").first.get_attribute("href").startswith("https://")
    panel.get_by_text("跟着练", exact=True).click()
    send = page.get_by_label("发送", exact=True)
    send.click()
    page.get_by_text("请记录目标频率", exact=False).first.wait_for()
    for i, value in enumerate(["442", "440.1"]):
        page.locator("#text").fill("目标频率440 Hz，实测频率" + value + " Hz，请核对。")
        send.click()
        page.get_by_text("查看复算", exact=True).nth(i).wait_for()
    page.get_by_text("偏差已经缩小", exact=False).first.wait_for()
    proof = page.locator(".replyContext").last
    proof.locator("summary").click()
    assert proof.locator("strong").all_text_contents() == ["7.85音分", "0.39音分"]
    proof.locator(".readingProof").scroll_into_view_if_needed()
    page.wait_for_timeout(500)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    if root := os.getenv("ATLAS_SCREENSHOTS"):
        page.screenshot(path=str(Path(root) / ((guide or "custom") + "-pair.png")))
    bookmark.click()
    assert page.locator(".dockTitle h3").inner_text() == title
    assert not req.get(path, headers=auth).json()["done"]
    assert not errors, errors
    print("Passed", guide or "custom", title, flush=True)


if __name__ == "__main__":
    with (
        tempfile.TemporaryDirectory() as work,
        socket.socket() as sock,
        patch.object(model, "decide", decide),
        patch.object(
            model,
            "client",
            lambda: httpx.Client(
                base_url=model.BASE, transport=httpx.MockTransport(respond)
            ),
        ),
    ):
        os.environ["ATLAS_DB"] = work + "/feedback.db"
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
                for guide, width in [("", 360), ("uke", 390)]:
                    page = browser.new_page(viewport=dict(width=width, height=812))
                    check(page, "http://127.0.0.1:" + str(sock.getsockname()[1]), guide)
                    page.close()
                browser.close()
        finally:
            server.should_exit = True
            thread.join(timeout=5)
