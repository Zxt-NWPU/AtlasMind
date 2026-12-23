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

from atlas import api, model, projects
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
            page.get_by_role("button", name="暂停小课").click()
            expect(page.locator("#status")).to_have_text("paused")
            page.reload()
            page.evaluate("args => mount(...args)", [token, target])
            page.get_by_role("button", name="继续小课").click()
            expect(page.locator("#status")).to_have_text("active")
            expect(page.locator("#prompt")).to_have_text(original["prompt"])
            assert (
                client.get(path + "/resume").json()["exercise"]["id"] == original["id"]
            )
            project_route = seed_project(client)
            page.evaluate(
                "route => { projectRoute = route; }",
                project_route.removeprefix("/api/"),
            )
            page.get_by_role("button", name="准备复验题").click()
            expect(page.locator("#status")).to_have_text("ready")
            project = client.get(project_route).json()["project"]
            expect(page.locator("#prompt")).to_have_text(
                project["transfer"]["question"]
            )
            assert (
                project["transfer"]["parent"] == "original_draft"
                and project["version"] == 2
            )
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
            == 3
        )
        reloaded = client.get(path).json()
        assert reloaded["exercise"]["id"] == original["id"]
        assert sum(row["command"] == "warmup" for row in reloaded["history"]) == 1
        assert (
            client.get(path + "/turns/" + launches[1]["request_id"]).json()["status"]
            == "completed"
        )


def seed_project(client):
    coach = client.post("/api/coaches", json={"guide": "pitch"}).json()["id"]
    path = "/api/coaches/" + coach
    offered = client.post(
        path + "/turn",
        json=dict(text="我想试一次完整答辩", revision=0, request_id="offer"),
    )
    assert offered.is_success
    with api.db() as con:
        state = api.read(con, "integration_demo", coach)
        state.update(done=state["route"][:1], current=state["route"][1])
        con.execute("UPDATE coaches SET state=? WHERE id=?", (api.packed(state), coach))
    result = client.post(
        path + "/projects", json=dict(revision=1, request_id="project", offer="offer")
    ).json()
    url = path + "/projects/" + result["project"]["id"]
    before = client.post(
        url,
        json=dict(
            revision=2,
            version=0,
            action="submit",
            request_id="original_draft",
            text="借书新生找不到入口",
        ),
    )
    assert before.json()["project"]["transfer_state"] == "needs_question"
    return url


if __name__ == "__main__":

    def unexpected(*_):
        raise AssertionError("The one-minute flow is local")

    model.decide = model.project_question = unexpected
    model.grade_project = lambda *_: projects.Feedback(
        marks=[
            dict(criterion=i, result="met", quote="借书新生", note="核对原稿")
            for i in range(2)
        ],
        next_step="换一个场景",
    )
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
            print("Warm-up, lesson recovery and project browser integration passed")
        finally:
            server.should_exit = True
            thread.join(10)
