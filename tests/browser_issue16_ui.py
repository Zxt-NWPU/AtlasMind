"""Issue 16 UI checks using an isolated API and synthetic account."""
import os
from pathlib import Path
import socket
import tempfile
import threading
import time
import uuid

import uvicorn
from atlas import model
from atlas.domain import Decision
from atlas.web import app
from playwright.sync_api import sync_playwright


def scripted(state, turn, profile, media):
    return Decision(action="teach", reply="先让右手保持四拍。换弦时留意第四拍接第一拍。"), []


def run(page, base, before=False):
    req = page.context.request
    auth = req.post(base + "/api/auth/register", data={
        "name": "界面测试", "password": "only-for-test"
    }).json()
    headers = {"Authorization": "Bearer " + auth["token"]}
    coach = req.post(base + "/api/coaches", headers=headers, data={"guide": "uke"}).json()["id"]
    path = base + "/api/coaches/" + coach
    state = req.get(path, headers=headers).json()
    for text in ("我换弦时总停一拍。", "能先只练右手吗？", "我希望节拍连续。"):
        response = req.post(path + "/turn", headers=headers, data={
            "revision": state["revision"], "request_id": uuid.uuid4().hex, "text": text
        })
        assert response.ok, response.text()
        state = response.json()
    page.goto(base)
    page.evaluate("t => localStorage.setItem('atlasToken', t)", auth["token"])
    page.reload()
    page.locator(".thread .row").first.click()
    page.locator("#text").wait_for()
    folder = Path(__file__).resolve().parents[1] / "docs/mobile/issue16"
    folder.mkdir(parents=True, exist_ok=True)
    if before:
        page.set_viewport_size({"width": 390, "height": 820})
        page.screenshot(path=str(folder / "before-chat.png"), animations="disabled")
        page.get_by_label("更多工具").click()
        page.screenshot(path=str(folder / "before-tools.png"), animations="disabled")
        return
    page.set_viewport_size({"width": 390, "height": 820})
    page.screenshot(path=str(folder / "after-chat.png"), animations="disabled")
    page.get_by_label("更多工具").click()
    page.screenshot(path=str(folder / "after-tools.png"), animations="disabled")
    assert page.get_by_role("button", name="临场对练", exact=True).is_visible()
    assert page.get_by_role("button", name="反复练习", exact=True).is_visible()
    assert page.get_by_role("button", name="拍摄", exact=True).is_visible()
    assert page.get_by_role("button", name="录音", exact=True).is_visible()
    page.get_by_text("更多练法", exact=True).click()
    assert page.get_by_role("button", name="节拍诊断", exact=True).is_visible()
    page.get_by_label("关闭", exact=True).click()
    field = page.locator("#text")
    long_text = "我希望在换弦时保持节拍连续，并且用自己的话解释每一次停顿的原因。" * 35
    field.fill(long_text)
    for width in (320, 390, 432):
        for scale in (100, 150):
            page.set_viewport_size({"width": width, "height": 480})
            page.evaluate("scale => document.documentElement.style.fontSize = scale + '%'", scale)
            field.focus()
            assert field.input_value() == long_text
            assert page.evaluate("""() => {
              const app = document.querySelector('#app');
              const chat = document.querySelector('.conversation');
              const form = document.querySelector('.chatComposer');
              const send = form.querySelector('[aria-label="发送"]').getBoundingClientRect();
              return [app, chat, form].every(el => el.scrollWidth <= el.clientWidth + 1)
                && send.bottom <= innerHeight && send.right <= innerWidth;
            }"""), (width, scale)
    page.evaluate("document.documentElement.style.fontSize = ''")
    page.set_viewport_size({"width": 390, "height": 820})
    page.get_by_label("更多工具").click()
    with page.expect_file_chooser() as chooser:
        page.get_by_role("button", name="文件", exact=True).click()
    chooser.value.set_files({"name": "合成笔记.txt", "mimeType": "text/plain", "buffer": b"test notes"})
    page.get_by_label("知识地图", exact=False).click()
    page.screenshot(path=str(folder / "after-map.png"), animations="disabled")
    page.get_by_label("返回", exact=True).click()
    assert field.input_value() == long_text
    assert page.locator(".upload").get_by_text("合成笔记.txt").is_visible()
    posts, receipts = [], []
    def observe(request):
        if request.method == "POST" and request.url.endswith("/turn"):
            posts.append(request.post_data_json)
        elif "/turns/" in request.url:
            receipts.append(request.url.rsplit("/", 1)[-1])
    page.on("request", observe)
    page.route("**/api/coaches/" + coach + "/turn", lambda route: route.abort(), times=1)
    page.get_by_label("发送", exact=True).click()
    page.get_by_text("尚未执行，可手动恢复草稿或重试", exact=True).wait_for()
    assert len(posts) == 1 and posts[0]["request_id"] in receipts
    assert posts[0]["files"] and posts[0]["text"] == long_text
    page.get_by_role("button", name="恢复草稿", exact=True).click()
    assert field.input_value() == long_text
    assert page.locator(".upload").get_by_text("合成笔记.txt").is_visible()
    assert len(posts) == 1


def skill_result(page, base, guide, label, answers, expected):
    req = page.context.request
    auth = req.post(base + "/api/auth/register", data={
        "name": "专项" + guide + uuid.uuid4().hex[:6], "password": "only-for-test"
    }).json()
    headers = {"Authorization": "Bearer " + auth["token"]}
    coach = req.post(base + "/api/coaches", headers=headers, data={"guide": guide}).json()["id"]
    page.goto(base)
    page.evaluate("t => localStorage.setItem('atlasToken', t)", auth["token"])
    page.reload()
    page.locator(".thread .row").first.click()
    page.get_by_label("更多工具").click()
    page.get_by_text("更多练法", exact=True).click()
    page.get_by_role("button", name=label, exact=True).click()
    for answer in answers:
        page.locator("#answer").fill(answer)
        page.get_by_role("button", name="回答", exact=True).click()
    page.locator(".conversation .response .level").get_by_text(expected, exact=True).wait_for()
    state = req.get(base + "/api/coaches/" + coach, headers=headers).json()
    assert state["history"][-1]["skill_result"]["scope"] == "case_only"
    assert not state["done"] and not state["mastery"]
    page.get_by_label("返回私教").click()
    page.get_by_role("button", name="成长", exact=True).click()
    page.wait_for_load_state("networkidle")
    assert page.locator(".compareLine").count() == 0
    assert page.locator("[data-verified-badge].earned").count() == 0
    page.get_by_role("button", name="全部足迹", exact=True).click()
    page.locator(".entryRow").filter(has_text=expected).first.click()
    page.locator(".journalPost").wait_for()
    assert not page.get_by_role("button", name="查看作答依据", exact=True).count()


if __name__ == "__main__":
    import sys
    model.decide = scripted
    with tempfile.TemporaryDirectory() as work, socket.socket() as sock:
        os.environ["ATLAS_DB"] = work + "/ui.db"
        sock.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        while not server.started:
            assert thread.is_alive()
            time.sleep(.05)
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(channel="chrome")
                try:
                    base = "http://127.0.0.1:" + str(sock.getsockname()[1])
                    run(browser.new_page(viewport={"width": 390, "height": 820}), base, "--before" in sys.argv)
                    if "--before" not in sys.argv:
                        skill_result(browser.new_page(), base, "paper", "百分点", ["10%", "10个百分点"], "本题借助提示完成")
                        skill_result(browser.new_page(), base, "paper", "百分点", ["10个百分点"], "本题独立答对")
                        skill_result(browser.new_page(), base, "uke", "节拍诊断", ["连上了", "停了"], "节拍自述已记录，不代表演奏达标")
                finally:
                    browser.close()
        finally:
            server.should_exit = True
            thread.join(timeout=5)
    print("Issue 16 UI capture passed")
