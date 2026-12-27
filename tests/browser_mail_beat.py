"""BeatLab timing controls with a disposable coach and browser-only audio/haptic mocks."""

import json
import os
import socket
import tempfile
import threading
import time
from unittest.mock import patch

import uvicorn
from playwright.sync_api import sync_playwright

from atlas import api, model
from atlas.web import app
from test_node_readings import fixture_state


def no_model(*_args, **_kwargs):
    raise AssertionError("BeatLab must not call a model")


def run(page, base):
    req = page.context.request
    auth = req.post(base + "/api/auth/register", data={
        "name": "节拍静态反馈合成", "password": "isolated-beat-only"
    }).json()
    headers = {"Authorization": "Bearer " + auth["token"]}
    coach = req.post(base + "/api/coaches", headers=headers).json()["id"]
    state = fixture_state()
    state["name"] = "节拍测试私教"
    with api.db() as con:
        con.execute("UPDATE coaches SET state=? WHERE id=?", (json.dumps(state), coach))
    page.goto(base)
    page.evaluate("t => localStorage.setItem('atlasToken',t)", auth["token"])
    page.reload()
    page.locator(".thread .row").filter(has_text="节拍测试私教").click()
    writes = []
    page.on("request", lambda r: writes.append(r.url) if r.method == "POST" else None)
    page.evaluate("""() => {
      window.hapticLog = [];
      window.audioClosed = 0;
      Object.defineProperty(Navigator.prototype, "vibrate", { configurable:true,
        value: ms => { window.hapticLog.push({ms,at:performance.now()}); return true; }});
      class Param { setValueAtTime(){} exponentialRampToValueAtTime(){} }
      class Osc { constructor(){this.frequency={value:0};} connect(){} start(){} stop(){} }
      class FakeAudioContext {
        constructor(){ this.destination={}; }
        get currentTime(){ return performance.now()/1000; }
        createOscillator(){ return new Osc(); }
        createGain(){ return {gain:new Param(),connect(){}}; }
        async resume(){}
        close(){ window.audioClosed++; }
      }
      window.AudioContext = FakeAudioContext;
    }""")
    page.emulate_media(reduced_motion="reduce")
    page.get_by_label("更多工具").click()
    page.locator(".chatMenu details").filter(has_text="更多练法").locator("summary").click()
    page.get_by_role("button", name="训练室", exact=True).click()
    page.get_by_role("button", name="节拍器", exact=True).click()
    haptic = page.locator("#beatHaptic")
    haptic.click()
    assert haptic.get_attribute("aria-pressed") == "true"
    page.get_by_role("button", name="开始跟拍", exact=True).click()
    page.wait_for_function("window.hapticLog.length >= 2", timeout=5000)
    page.locator(".beatDots i.pulse").wait_for()
    assert page.locator(".beatDots i.pulse").evaluate("e=>getComputedStyle(e).transform") == "none"
    slider = page.get_by_label("节拍速度")
    slider.focus()
    slider.press("End")
    assert slider.input_value() == "200"
    page.wait_for_function("window.hapticLog.length >= 5", timeout=4000)
    log = page.evaluate("window.hapticLog")
    assert 28 in [x["ms"] for x in log] and 14 in [x["ms"] for x in log], log
    assert any(.12 < (b["at"] - a["at"]) / 1000 < .65 for a, b in zip(log[2:], log[3:])), log
    page.get_by_role("button", name="停止跟拍", exact=True).click()
    assert page.evaluate("window.hapticLog.at(-1).ms") == 0
    assert page.evaluate("window.audioClosed") == 1
    assert not writes, writes


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as work, socket.socket() as sock:
        os.environ["ATLAS_DB"] = work + "/beat.db"
        sock.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        while not server.started:
            assert thread.is_alive()
            time.sleep(.05)
        try:
            with patch.object(model, "decide", side_effect=no_model):
                with sync_playwright() as p:
                    browser = p.chromium.launch(channel="chrome")
                    try:
                        run(browser.new_page(viewport={"width": 320, "height": 740}),
                            "http://127.0.0.1:" + str(sock.getsockname()[1]))
                    finally:
                        browser.close()
        finally:
            server.should_exit = True
            thread.join(timeout=5)
    print("Issue 22 beat timing and reduced-motion checks passed")
