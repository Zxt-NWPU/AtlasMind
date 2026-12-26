"""Exercise the real skill API and the phone layout in an isolated profile."""

import os
from pathlib import Path
import socket
import threading
import time
import tempfile
import uvicorn
from playwright.sync_api import sync_playwright
from atlas.web import app
from atlas import model


def run(page, base, guide, width):
    page.set_default_timeout(12000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    api = page.context.request
    login = api.post(
        base + "/api/auth/register",
        data=dict(name=f"学员{width}", password="testing-only"),
    ).json()
    headers = {"Authorization": "Bearer " + login["token"]}
    cid = api.post(
        base + "/api/coaches", headers=headers, data=dict(guide=guide)
    ).json()["id"]
    path = base + "/api/coaches/" + cid
    page.goto(base)
    page.evaluate("t=>localStorage.setItem('atlasToken',t)", login["token"])
    page.reload()
    page.locator(".thread .row").first.click()
    page.wait_for_function("chatHistory?.ready")

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    def shot(name):
        assert page.evaluate("document.body.scrollWidth <= innerWidth")
        if folder := os.getenv("SKILL_SHOTS"):
            page.screenshot(
                path=str(Path(folder) / (name + ".png")), animations="disabled"
            )

    page.get_by_label("更多工具").click()
    page.locator(".chatMenu summary").filter(has_text="更多练法").click()
    click(dict(paper="百分点", uke="节拍诊断", pitch="模拟答辩")[guide])
    page.locator("#answer").wait_for()
    shot(guide)
    if guide == "pitch":
        assert page.get_by_text("模拟答辩 ·", exact=False).count()
        assert page.get_by_role("button", name="附件").count()
        assert not errors, errors
        return
    assert not page.get_by_role("button", name="附件").count()
    expected = ["个百分点", "%"] if guide == "paper" else ["连上了", "停了", "没试"]
    assert page.locator(".caseChoices button").all_text_contents() == expected
    if guide == "paper":
        page.locator("#answer").fill("10%")
        click("回答")
        page.locator(".coachAnswer").wait_for()
        assert page.locator("#helped").is_checked()
        page.locator("#answer").fill("10个百分点")
        assert page.locator("#answer").input_value() == "10个百分点"
        # Typing stays editable; only an explicit shortcut may dismiss the keyboard.
        assert page.locator("#answer").evaluate("el => el === document.activeElement")
    else:
        page.locator("#answer").fill("连上了")
        click("回答")
        page.locator(".coachAnswer").wait_for()
        assert "右手" in page.locator(".livePaper>h2").inner_text()
        page.locator("#answer").fill("停了")
    shot(guide + "-retry")
    click("回答")
    again = "换一题" if guide == "paper" else "再试一次"
    page.get_by_role("button", name=again, exact=True).wait_for()
    shot(guide + "-result")
    state = api.get(path, headers=headers).json()
    assert not state["done"] and not state["mastery"]
    assert state["history"][-1]["skill_result"]["result"] == (
        "assisted" if guide == "paper" else "pass"
    )
    click(again)
    page.locator("#answer").wait_for()
    if guide == "paper":
        assert "65%" in page.locator(".caseChart").inner_text()
    assert not errors, errors


if __name__ == "__main__":

    def unexpected(*args):
        raise AssertionError("No model requested by a fixed entry")

    model.decide = unexpected
    with tempfile.TemporaryDirectory() as work, socket.socket() as sock:
        os.environ["ATLAS_DB"] = work + "/skills.db"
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
                for guide, width in [("paper", 390), ("uke", 320), ("pitch", 432)]:
                    page = browser.new_page(viewport={"width": width, "height": 810})
                    try:
                        run(
                            page,
                            "http://127.0.0.1:" + str(sock.getsockname()[1]),
                            guide,
                            width,
                        )
                    except Exception:
                        if folder := os.getenv("SKILL_SHOTS"):
                            page.screenshot(path=str(Path(folder) / "failure.png"))
                        raise
                    page.close()
                browser.close()
        finally:
            server.should_exit = True
            thread.join(timeout=5)
    print("Skill journeys passed")
