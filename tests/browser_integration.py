"""Isolated browser contract. The reference app keeps its existing layout."""

import json
import os
import socket
import tempfile
import threading
import time
from pathlib import Path

import httpx
import uvicorn
from fastapi.responses import FileResponse
from playwright.sync_api import expect, sync_playwright

from atlas import model
from atlas.web import app


@app.get("/practice-integration-test")
def fixture_page():
    return FileResponse(
        Path(__file__).parent / "fixtures" / "practice_integration.html"
    )


app.routes.insert(0, app.routes.pop())


def verify(base):
    with httpx.Client(base_url=base) as client:
        token = client.post(
            "/api/auth/register",
            json={"name": "integration_demo", "password": "example-only-password"},
        ).json()["token"]
        client.headers["Authorization"] = "Bearer " + token
        target = client.post("/api/coaches", json={"guide": "uke"}).json()["id"]
        path = "/api/coaches/" + target
        original = client.post(
            path + "/turn",
            json={"command": "interview", "revision": 0, "request_id": "original"},
        ).json()["exercise"]
        requests = []
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="chrome")
            page = browser.new_page(viewport={"width": 390, "height": 820})
            page.on(
                "request",
                lambda req: (
                    requests.append(
                        (req.url.split("/api/")[-1], req.method, req.post_data)
                    )
                    if "/api/" in req.url
                    else None
                ),
            )
            page.goto(base + "/practice-integration-test")
            page.evaluate("args => mount(...args)", [token, target])
            page.get_by_label("消息").fill("今天只有一分钟，这周先练换弦")
            page.get_by_role("button", name="发送").click()
            page.get_by_role("button", name="确认限时").click()
            expect(page.get_by_role("button", name="撤销限时")).to_be_visible()
            page.get_by_role("button", name="确认重点").click()
            expect(page.get_by_role("button", name="撤销重点")).to_be_visible()
            page.get_by_role("button", name="查看今日安排").click()
            expect(page.locator("#status")).to_have_text("1 分钟")
            selected = client.get("/api/today?minutes=30").json()[0]["launch"]
            page.get_by_role("button", name="开始练习").click()
            expect(page.locator("#prompt")).to_contain_text("保留原题")
            page.get_by_label("作答").fill("先找第一拍")
            page.get_by_role("button", name="记录动作").click()
            expect(page.locator("#status")).to_have_text("已记录")
            page.reload()
            page.evaluate("args => mount(...args)", [token, target])
            page.get_by_role("button", name="重新读取").click()
            expect(page.locator("#prompt")).to_have_text(original["prompt"])
            browser.close()
        launches = [
            json.loads(body)
            for url, method, body in requests
            if url.endswith("/launch") and method == "POST"
        ]
        assert (
            len(launches) == 2
            and launches[0]["launch"] == launches[1]["launch"] == selected
        )
        assert launches[1]["response"] == "先找第一拍"
        assert (
            sum(
                url.endswith("/turn") for url, method, _ in requests if method == "POST"
            )
            == 1
        )
        reloaded = client.get(path).json()
        assert reloaded["exercise"]["id"] == original["id"]
        assert reloaded["history"][-1]["command"] == "warmup"
        assert (
            client.get(path + "/turns/" + launches[1]["request_id"]).json()["status"]
            == "completed"
        )


if __name__ == "__main__":

    def unexpected(*_):
        raise AssertionError("The one-minute flow is local")

    model.decide = unexpected
    with tempfile.TemporaryDirectory() as work, socket.socket() as sock:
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
            verify("http://127.0.0.1:" + str(sock.getsockname()[1]))
            print("One-minute browser integration passed")
        finally:
            server.should_exit = True
            thread.join(10)
