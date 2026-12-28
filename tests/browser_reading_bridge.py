"""System selection, cold start, small window and unsent draft safety."""
import os
import socket
import tempfile
import threading
import time
from pathlib import Path

import uvicorn
from playwright.sync_api import sync_playwright, expect
from atlas.web import app


def run(page, base):
    page.set_default_timeout(6000)
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    credentials = {"name": "小荷练习", "password": "synthetic-4321"}
    token = page.request.post(base + "/api/auth/register", data=credentials).json()["token"]
    headers = {"Authorization": "Bearer " + token}

    turns = []
    page.on("request", lambda r: turns.append(r.url) if "/turn" in r.url else None)
    page.goto(base)
    page.locator(".login .primary").wait_for()
    receive = "text => window.AtlasReading.receive(text)"
    sample = "通过率从50%到60% <img src=x>"
    assert page.evaluate(receive, sample)
    expect(page.locator("dialog.readingImport")).to_have_count(0)
    page.locator('[name="name"]').fill(credentials["name"])
    page.locator('[name="password"]').fill(credentials["password"])
    page.locator(".login .primary").click()
    dialog = page.locator(".readingImport")
    expect(dialog.locator("blockquote")).to_have_text(sample)
    expect(dialog.locator("blockquote img")).to_have_count(0)
    dialog.locator(".choice").last.click()
    draft = page.locator("#text")
    expect(draft).to_have_value("「" + sample + "」\n")
    page.set_viewport_size({"width": 320, "height": 380})
    assert page.evaluate(receive, "换一个分母")
    assert not page.evaluate(receive, "覆盖请求")
    dialog.locator(".choice").first.click()
    expect(draft).to_have_value("「" + sample + "」\n\n「换一个分母」\n")
    before = draft.input_value()
    assert page.evaluate(receive, "撤销")
    dialog.get_by_role("button", name="取消选文").click()
    assert draft.input_value() == before
    assert not page.evaluate(receive, "字" * 7601)
    assert len(page.request.get(base + "/api/coaches", headers=headers).json()["coaches"]) == 1
    assert not turns and not errors, (turns, errors)
    print("Cold selection, resize, same coach, cancellation and unsent drafts passed.")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as work, socket.socket() as sock:
        os.environ["ATLAS_DB"] = str(Path(work) / "beta.db")
        sock.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        while not server.started:
            assert thread.is_alive()
            time.sleep(0.05)
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(channel="chrome", args=["--mute-audio"])
                context = browser.new_context(viewport={"width": 360, "height": 740},
                                        has_touch=True, is_mobile=True)
                run(context.new_page(), "http://127.0.0.1:" + str(sock.getsockname()[1]))
                browser.close()
        finally:
            server.should_exit = True
            thread.join(timeout=5)
