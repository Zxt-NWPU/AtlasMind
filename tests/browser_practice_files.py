"""Chrome file picker to authenticated temporary server. No model or cloud call."""

import os
import socket
import tempfile
import threading
import time
import json
from unittest.mock import patch

import uvicorn
from playwright.sync_api import sync_playwright
from atlas import model
from atlas.domain import Decision
from atlas.web import app

FILES = [
    (
        "练习.musicxml",
        "application/vnd.recordare.musicxml+xml",
        "核对小节时值",
        "meter",
        "<score-partwise><part><measure><attributes><divisions>1</divisions><time><beats>4</beats><beat-type>4</beat-type></time></attributes><note><rest/><duration>4</duration></note></measure></part></score-partwise>",
    ),
    (
        "拍点.txt",
        "text/plain",
        "查看 Audacity 点标签",
        "recording",
        "0\t0\tprivate-tag\n0.45\t0.45\tb\n1\t1\tc",
    ),
    (
        "题录.json",
        "application/json",
        "核对 Zotero 文献",
        "bibliography",
        '[{"type":"book","title":"合成文献","note":"private-tag"}]',
    ),
]


def scripted(state, turn, profile, attachment):
    assert "private-tag" not in str(attachment)
    info = json.loads(attachment["excerpt"])
    assert info.get("checked") or info.get("count") or info.get("points")
    return Decision(action="teach", reply="已收到 " + attachment["practice_tool"]), []


def check(page, base):
    page.set_default_timeout(12000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    req = page.context.request
    auth = req.post(
        base + "/api/auth/register",
        data={"name": "附件联调", "password": "test-only-12345"},
    ).json()
    headers = {"Authorization": "Bearer " + auth["token"]}
    coach = req.post(
        base + "/api/coaches", headers=headers, data={"guide": "uke"}
    ).json()["id"]
    page.goto(base)
    page.evaluate("t=>localStorage.setItem('atlasToken',t)", auth["token"])
    page.reload()
    page.locator(".thread .row").first.click()
    for n, (name, mime, text, key, body) in enumerate(FILES, 1):
        page.get_by_label("更多工具").click()
        with page.expect_file_chooser() as event:
            page.get_by_role("button", name="文件", exact=True).click()
        picker = event.value
        assert "." + name.split(".")[-1] in picker.element.get_attribute(
            "accept"
        ).split(",")
        picker.set_files(dict(name=name, mimeType=mime, buffer=body.encode()))
        page.locator(".upload").get_by_text(name).wait_for()
        page.locator("#text").fill(text)
        page.get_by_label("发送", exact=True).click()
        page.get_by_text("已收到 " + key, exact=True).first.wait_for()
        result = req.get(base + "/api/coaches/" + coach, headers=headers).json()
        assert (
            result["revision"] == n and result["history"][-1]["media"]["name"] == name
        )
        assert "private-tag" not in str(result["history"][-1])
    assert not errors, errors


if __name__ == "__main__":
    with (
        tempfile.TemporaryDirectory() as work,
        socket.socket() as sock,
        patch.object(model, "decide", scripted),
    ):
        os.environ["ATLAS_DB"] = work + "/practice.db"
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
                try:
                    check(
                        browser.new_page(viewport={"width": 360, "height": 780}),
                        "http://127.0.0.1:" + str(sock.getsockname()[1]),
                    )
                finally:
                    browser.close()
        finally:
            server.should_exit = True
            thread.join(timeout=5)
    print("3 practice attachments passed in Chrome")
