"""Real HTTP + Chrome: failed ASR keeps a mixed draft and retries once by choice."""

import base64
import json
import os
from pathlib import Path
import socket
import tempfile
import threading
import time

import httpx
import uvicorn
from playwright.sync_api import sync_playwright

from atlas import media, model
from atlas.domain import Decision
from atlas.web import app
from test_mail_next import upload

OUT = Path(__file__).resolve().parents[1] / "docs/mobile/mail-20261227-next"
ATTEMPTS, TEACHING = [], []


def asr(request):
    ATTEMPTS.append(1)
    if len(ATTEMPTS) == 1:
        raise httpx.ReadTimeout("synthetic timeout", request=request)
    return httpx.Response(200, json=dict(text="本次合成口述"))


def teach(state, turn, profile, attachment):
    TEACHING.append(turn.request_id)
    assert len(attachment["attachments"]) == 2
    return Decision(action="teach", reply="已读取本次测试口述。"), []


def run(base):
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", args=["--mute-audio"])
        page = browser.new_page(viewport=dict(width=390, height=820), reduced_motion="reduce")
        errors, posts = [], []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.on("request", lambda req: posts.append(req.post_data_json) if req.method == "POST" and req.url.endswith("/turn") else None)
        page.set_default_timeout(12000)
        page.goto(base)
        auth = page.request.post(base+"/api/auth/register", data=dict(name="附件恢复", password="synthetic-1234")).json()
        headers = {"Authorization": "Bearer " + auth["token"]}
        coach = page.request.post(base+"/api/coaches", headers=headers, data=dict(guide="uke")).json()["id"]
        path = base+"/api/coaches/"+coach
        page.evaluate("t=>localStorage.setItem('atlasToken',t)", auth["token"])
        page.reload()
        page.locator(".thread .row").first.click()
        page.locator("#text").wait_for()
        page.evaluate("""audio=>attach([
          new File(['synthetic context'],'说明.txt',{type:'text/plain'}),
          new File([Uint8Array.from(atob(audio.data), c=>c.charCodeAt(0))],audio.name,{type:'audio/wav'})
        ])""", upload())
        page.locator("#text").fill("保留这次附件与文字草稿")
        page.get_by_label("发送",exact=True).click()
        try:
            page.locator(".uploadError").wait_for()
        except Exception:
            print(json.dumps(dict(errors=errors, posts=len(posts), attempts=len(ATTEMPTS), teaching=len(TEACHING),
                ui=page.locator("body").inner_text(), state=page.evaluate("({attached:attachment.map(f=>f.name),busy,cid})")),ensure_ascii=False))
            raise
        assert "2. 复测.wav" in page.locator(".uploadError").inner_text()
        assert page.locator("#text").input_value() == "保留这次附件与文字草稿"
        assert page.evaluate("attachment.map(f=>f.name)") == ["说明.txt", "复测.wav"]
        assert not TEACHING and len(ATTEMPTS) == 1 and len(posts) == 1
        page.wait_for_timeout(600)
        assert len(posts) == 1, "a failed attachment was automatically resent"
        page.screenshot(path=str(OUT/"attachment-failure.png"))
        page.get_by_label("发送",exact=True).click()
        page.get_by_text("已读取本次测试口述。",exact=True).wait_for()
        assert len(posts) == 2 and posts[0]["request_id"] == posts[1]["request_id"]
        assert len(TEACHING) == 1 and len(ATTEMPTS) == 2
        state = page.request.get(path, headers=headers).json()
        assert len(state["history"]) == 1
        assert page.evaluate("attachment.length") == 0
        page.screenshot(path=str(OUT/"attachment-recovered.png"))
        assert not errors, errors
        result = dict(asr_attempts=len(ATTEMPTS),turn_posts=len(posts),same_request=True,
                      teaching_calls=len(TEACHING),history_turns=len(state["history"]),automatic_resend=False)
        (OUT/"attachment-metrics.json").write_text(json.dumps(result,indent=2)+"\n", encoding="utf-8")
        print(json.dumps(result))
        browser.close()


if __name__ == "__main__":
    model.client = lambda: httpx.Client(base_url=model.BASE, transport=httpx.MockTransport(asr))
    model.decide = teach
    media.omni.workspace = lambda: None
    with tempfile.TemporaryDirectory() as temp, socket.socket() as sock:
        os.environ["ATLAS_DB"] = str(Path(temp)/"files.db")
        sock.bind(("127.0.0.1",0))
        server = uvicorn.Server(uvicorn.Config(app,log_level="error"))
        thread = threading.Thread(target=server.run, kwargs=dict(sockets=[sock]),daemon=True)
        thread.start()
        while not server.started:
            assert thread.is_alive()
            time.sleep(.05)
        try:
            run(f"http://127.0.0.1:{sock.getsockname()[1]}")
        finally:
            server.should_exit=True
            thread.join(timeout=5)
    print("Mail next files passed")
