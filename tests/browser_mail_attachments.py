"""Issue #21 attachment and preview checks using a temporary coach and Chrome."""

import io
import json
import os
import socket
import tempfile
import threading
import time
from pathlib import Path
from unittest.mock import patch

import uvicorn
from PIL import Image
from playwright.sync_api import sync_playwright

from atlas import api, model
from atlas.web import app
from test_node_readings import fixture_state


def image_bytes(size=(4, 3)):
    out = io.BytesIO()
    Image.new("RGB", size, "white").save(out, format="PNG")
    return out.getvalue()


def check(page, base):
    req = page.context.request
    auth = req.post(base + "/api/auth/register", data={
        "name": "附件与阅读合成", "password": "test-only-12345"
    }).json()
    headers = {"Authorization": "Bearer " + auth["token"]}
    coach = req.post(base + "/api/coaches", headers=headers).json()["id"]
    state = fixture_state()
    state["name"] = "长文档与混合附件"
    state["history"][-1]["_kit"] = {
        "node":"a", "scope":state["scopes"]["a"], "sources":[],
        "items":{
            "cards":[
                {"front":"先说出判断，再查看根据。", "back":"根据是合成来源中的明确字段。"},
                {"front":"目录是否等同于已读正文？", "back":"不是，目录只能说明存在入口。"},
            ],
            "sessions":[
                {"title":"复习题录日期", "start":int(time.time())+3600, "end":int(time.time())+4200},
                {"title":"复核引用版本", "start":int(time.time())+86400, "end":int(time.time())+87000},
            ],
        },
    }
    with api.db() as con:
        con.execute("UPDATE coaches SET state=? WHERE id=?",
                    (json.dumps(state, ensure_ascii=False), coach))
    page.goto(base)
    page.evaluate("t=>localStorage.setItem('atlasToken',t)", auth["token"])
    page.reload()
    page.locator(".thread .row").filter(has_text="长文档与混合附件").click()
    page.set_default_timeout(12000)
    errors, writes = [], []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("request", lambda request: writes.append(request.url) if request.method == "POST" else None)

    # Reordering cards leaves selected source indexes intact and desktop downloads keep Chinese names.
    page.locator(".reviewEntry").first.click()
    card_panel = page.locator(".reviewList")
    card_panel.locator('[value="1"]').uncheck()
    page.locator(".reviewShuffle").click()
    assert card_panel.locator('[value="0"]').is_checked()
    assert not card_panel.locator('[value="1"]').is_checked()
    with page.expect_download() as exported:
        page.locator('[data-save="anki"]').click()
    assert exported.value.suggested_filename == "复习卡.apkg"
    page.get_by_label("关闭", exact=True).click()

    def select_file(files, label="文件"):
        page.get_by_label("更多工具").click()
        with page.expect_file_chooser() as chooser:
            page.get_by_role("button", name=label, exact=True).click()
        chooser.value.set_files(files)

    # A mixed selection stays in exact send order, while the tray shows categories.
    long_text = "\n\n".join(f"第 {i} 段 · 合成材料正文，逐项核对结论与来源。" for i in range(180))
    png = image_bytes()
    portrait = image_bytes((3, 4))
    select_file([
        {"name":"同名资料.txt", "mimeType":"text/plain", "buffer":"第一份材料".encode()},
        {"name":"合成图.png", "mimeType":"image/png", "buffer":png},
        {"name":"同名资料.txt", "mimeType":"text/plain", "buffer":"第二份不同长度的材料".encode()},
        {"name":"长文档.md", "mimeType":"text/markdown", "buffer":long_text.encode()},
    ])
    page.locator(".uploadGroup").first.wait_for()
    groups = page.locator(".uploadGroup")
    assert groups.count() == 2
    assert groups.nth(0).get_attribute("aria-label") == "文档"
    assert groups.nth(1).get_attribute("aria-label") == "图片"
    order = [int(x) for x in page.locator(".uploadOrder").all_text_contents()]
    assert sorted(order) == [1, 2, 3, 4]
    assert page.locator(".upload").count() == 4

    def clear_tray():
        while page.locator(".upload").count():
            page.locator(".upload .ic").first.click()

    # Same name and byte count asks the user before keeping the second copy.
    clear_tray()
    select_file([
        {"name":"相同文件.txt", "mimeType":"text/plain", "lastModified":1700000000000, "buffer":b"same"},
        {"name":"相同文件.txt", "mimeType":"text/plain", "lastModified":1700000000000, "buffer":b"same"},
    ])
    review = page.locator(".uploadReview")
    review.wait_for()
    duplicate = review.locator("[data-duplicate]")
    assert duplicate.count() == 1 and not duplicate.is_checked()
    duplicate.check()
    review.get_by_role("button", name="添加选中附件").click()
    assert page.locator(".upload").count() == 2
    clear_tray()

    # Total limit errors identify the item that exceeded the remaining budget.
    select_file([
        {"name":"七兆甲.txt", "mimeType":"text/plain", "buffer":b"a" * (7 * 1024 * 1024 + 500000)},
        {"name":"七兆乙.txt", "mimeType":"text/plain", "buffer":b"b" * (7 * 1024 * 1024 + 500000)},
        {"name":"超过总量.txt", "mimeType":"text/plain", "buffer":b"c" * (2 * 1024 * 1024)},
    ])
    review = page.locator(".uploadReview")
    review.get_by_text("超过总量.txt", exact=False).wait_for()
    assert "16 MB" in review.inner_text()
    review.get_by_role("button", name="添加选中附件").click()
    assert page.locator(".upload").count() == 2
    clear_tray()

    # Bad items are called out by filename and reason, while valid picks remain selectable.
    select_file([
        {"name":"超限.txt", "mimeType":"text/plain", "buffer":b"x" * (8 * 1024 * 1024 + 1)},
        {"name":"不支持.exe", "mimeType":"application/octet-stream", "buffer":b"x"},
        {"name":"可用.txt", "mimeType":"text/plain", "buffer":b"ok"},
    ])
    review = page.locator(".uploadReview")
    review.get_by_text("超限.txt", exact=False).wait_for()
    review.get_by_text("不支持.exe", exact=False).wait_for()
    assert review.get_by_text("可用.txt", exact=False).is_visible()
    review.get_by_role("button", name="添加选中附件").click()
    assert page.locator(".upload").count() == 1
    clear_tray()

    select_file([
        {"name":"合成图.png", "mimeType":"image/png", "buffer":png},
        {"name":"竖版合成图.png", "mimeType":"image/png", "buffer":portrait},
        {"name":"长文档.md", "mimeType":"text/markdown", "buffer":long_text.encode()},
    ])

    # Text preview paginates and restores each file by content hash, not its name.
    file_button = page.locator(".upload").filter(has_text="长文档.md").get_by_role("button").first
    file_button.click()
    page.locator(".fileReading").wait_for()
    reading = page.locator(".fileReading")
    assert reading.locator(".fileReadingPages output").inner_text() == "1 / 3", reading.locator(".fileReadingPages output").inner_text()
    reading.get_by_role("button", name="下一段").click()
    assert reading.locator("output").inner_text() == "2 / 3"
    page.get_by_label("关闭", exact=True).click()
    page.locator(".upload").filter(has_text="长文档.md").get_by_role("button").first.click()
    page.wait_for_function("document.querySelector('.fileReadingPages output')?.textContent === '2 / 3'")
    assert page.locator(".fileReadingPages output").inner_text() == "2 / 3"

    # A photo preview exposes single-hand zoom and still closes back to the tray.
    page.get_by_label("关闭", exact=True).click()
    page.locator(".upload").filter(has_text="竖版合成图.png").get_by_role("button").first.click()
    zoom = page.locator(".imageZoom")
    assert page.locator(".imagePreview img").evaluate("e=>e.naturalWidth/e.naturalHeight") == .75
    zoom.get_by_label("放大图片").click()
    assert zoom.locator("output").inner_text() == "150%"
    page.get_by_label("关闭", exact=True).click()
    assert page.locator(".upload").count() == 3

    # A rejected batch keeps every source available for individual review/removal.
    page.route("**/turn", lambda route: route.fulfill(
        status=422, json={"detail":"无法读取材料，请检查格式和大小"}
    ), times=1)
    page.locator("#text").fill("逐项核对这些文件")
    page.get_by_label("发送", exact=True).click()
    page.get_by_text("无法读取材料，请检查格式和大小", exact=True).wait_for()
    assert page.locator(".upload").count() == 3
    page.locator(".upload").filter(has_text="长文档.md").get_by_role("button").first.click()
    assert "第 80 段" in page.locator(".fileReadingScroll").inner_text()
    page.get_by_label("关闭", exact=True).click()

    # Cancelling a native picker has no change/input event and leaves draft intact.
    page.locator("#text").fill("保留中的草稿")
    page.evaluate("""() => {
      const original = HTMLInputElement.prototype.click;
      HTMLInputElement.prototype.click = function() {
        if (this.type === 'file') { this.dispatchEvent(new Event('cancel')); return; }
        return original.call(this);
      };
    }""")
    page.get_by_label("更多工具").click()
    page.get_by_role("button", name="文件", exact=True).click()
    page.wait_for_timeout(100)
    assert page.locator("#text").input_value() == "保留中的草稿"
    assert page.locator(".upload").count() == 3

    # Crossing 320/390 CSS px with long names leaves all tray actions in bounds.
    target = Path(__file__).resolve().parents[1] / "docs/mobile/mail-20261227-map-learning"
    target.mkdir(parents=True, exist_ok=True)
    for width in (320, 390):
        page.set_viewport_size({"width":width, "height":820})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert page.locator("#attached").evaluate("e=>e.scrollWidth <= e.clientWidth + 1")
        if os.environ.get("ATLAS_MAIL_ATTACHMENT_SHOTS"):
            page.locator("#attached").screenshot(path=str(target / f"attachments-{width}.png"))
    assert writes and all("/export" in url or "/turn" in url for url in writes), writes
    assert not errors, errors


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as work, socket.socket() as sock:
        os.environ["ATLAS_DB"] = work + "/attachments.db"
        sock.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
        thread = threading.Thread(target=server.run, kwargs={"sockets":[sock]}, daemon=True)
        thread.start()
        while not server.started:
            assert thread.is_alive()
            time.sleep(.05)
        try:
            with patch.object(model, "decide", side_effect=AssertionError("preview and attachment changes must not call model")):
                with sync_playwright() as p:
                    browser = p.chromium.launch(channel="chrome")
                    try:
                        check(browser.new_page(viewport={"width":390,"height":820}),
                              "http://127.0.0.1:" + str(sock.getsockname()[1]))
                    finally:
                        browser.close()
        finally:
            server.should_exit = True
            thread.join(timeout=5)
    print("Issue 21 attachment checks passed")
