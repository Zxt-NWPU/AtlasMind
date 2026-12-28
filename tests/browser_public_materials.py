"""Public material contracts through a temporary API and Chrome, with no model/network."""

import json
import os
from pathlib import Path
import socket
import tempfile
import threading
import time
from unittest.mock import patch

import uvicorn
from playwright.sync_api import sync_playwright

from atlas import model
from atlas.domain import Decision
from atlas.web import app


CALLS = []
SOURCES = [
    dict(title="合成资料目录", url="https://example.org/catalog", summary="只提供目录入口。",
         kind="directory_entry", read_status="listing_only"),
    dict(title="合成文档摘录", url="https://example.org/excerpt", summary="仅提供一段摘录。",
         kind="document_excerpt", read_status="excerpt_only"),
    dict(title="合成出版信息", url="https://example.org/metadata", summary="出版字段。",
         kind="metadata_record", read_status="metadata_only"),
    dict(title="旧版普通来源", url="https://example.org/old", summary="旧版摘要。"),
]

FILES = [
    ("点标签.txt", "text/plain", "查看 Audacity 点标签", "recording",
     "0\t0\tprivate-material-secret\n0.5\t0.5\tb\n1\t1\tc"),
    ("时值.musicxml", "application/vnd.recordare.musicxml+xml", "核对小节时值", "meter",
     '<score-partwise><part><measure><attributes><divisions>2</divisions><time><beats>4</beats><beat-type>4</beat-type></time></attributes><note><rest/><duration>3</duration></note></measure><measure implicit="yes"><note><rest/><duration>2</duration></note></measure></part></score-partwise>'),
    ("中文题录.json", "application/json", "核对 Zotero 文献", "bibliography",
     json.dumps([{"type": "book", "title": "合成甲", "DOI": "10.7777/AAA", "note": "private-material-secret"},
                 {"type": "book", "title": "合成乙", "DOI": "https://doi.org/10.7777/aaa"},
                 {"type": "book", "title": "合成丙"}], ensure_ascii=False)),
]


def scripted(state, turn, profile, material):
    CALLS.append(turn.text)
    assert "private-material-secret" not in str(material)
    return Decision(action="teach", reply="合成附件检查已保存。"), SOURCES


def check(page, base):
    page.set_default_timeout(12000)
    request = page.context.request
    auth = request.post(base + "/api/auth/register", data={
        "name": "公开附件联调", "password": "test-only-12345"
    }).json()
    headers = {"Authorization": "Bearer " + auth["token"]}
    coach = request.post(base + "/api/coaches", headers=headers,
                         data={"guide": "uke"}).json()["id"]
    path = base + "/api/coaches/" + coach
    page.goto(base)
    page.evaluate("t=>localStorage.setItem('atlasToken',t)", auth["token"])
    page.reload()
    page.locator(".thread .row").first.click()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    output = Path(__file__).resolve().parents[1] / "docs/mobile/mail-20261227-materials-final"
    output.mkdir(parents=True, exist_ok=True)

    def choose(files):
        page.get_by_label("更多工具").click()
        with page.expect_file_chooser() as event:
            page.get_by_role("button", name="文件", exact=True).click()
        event.value.set_files(files)

    for n, (name, mime, text, kind, content) in enumerate(FILES, 1):
        choose(dict(name=name, mimeType=mime, buffer=content.encode()))
        page.locator("#text").fill(text)
        with page.expect_response(lambda response: response.url == path + "/turn") as sent:
            page.get_by_label("发送", exact=True).click()
        assert sent.value.ok, sent.value.text()
        facts = page.locator(f'.materialFacts[data-material-kind="{kind}"]').last
        facts.wait_for()
        assert not facts.get_attribute("open")
        facts.locator("summary").click()
        # The opened content can enter the viewport on the following layout
        # frame. Verify the actual last result row before reading innerText.
        facts.locator("li").last.wait_for(state="visible")
        public = request.get(path, headers=headers).json()
        row = public["history"][-1]
        assert public["revision"] == n
        assert row["media"]["practice_result"]["kind"] == kind
        assert "excerpt" not in row["media"]
        assert "private-material-secret" not in str(row)
        rendered = facts.inner_text()
        if kind == "recording":
            assert "3 个点标签" in rendered and "第 1 点 → 第 2 点" in rendered
            assert "第 2 点 → 第 3 点" in rendered and "未分析录音或演奏" in rendered
        elif kind == "meter":
            assert "已核对 1 小节" in rendered and "跳过 1 小节" in rendered
            assert "预期 4，记录 3/2" in rendered
            assert "弱起" in rendered and "错误" not in rendered
        else:
            assert "第 2 条与第 1 条 DOI 相同" in rendered and "第 3 条缺少 DOI" in rendered
            assert "原条目未合并或删除" in rendered
            assert "10.7777" not in rendered
        facts.scroll_into_view_if_needed()
        page.screenshot(path=str(output / f"{kind}-390.png"), animations="disabled")

    context = page.locator("article.response .replyContext").last
    context.locator("summary").click()
    context.get_by_role("button", name="查看资料", exact=False).click()
    refs = page.locator(".refList")
    assert "资料目录 · 仅目录信息" in refs.inner_text()
    assert "文档摘录 · 局部摘录，非全文" in refs.inner_text()
    assert "出版或发行记录 · 仅元数据" in refs.inner_text()
    assert refs.locator("a").last.locator(".sourceBoundary").count() == 0
    assert "完整正文" not in refs.inner_text()
    for width in (320, 390):
        page.set_viewport_size({"width": width, "height": 820})
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        page.screenshot(path=str(output / f"sources-{width}.png"), animations="disabled")
    page.get_by_label("关闭", exact=True).click()

    # A real rejected mixed batch identifies both bad entries, retains all files
    # and handwritten input, and never calls the scripted model or advances state.
    choose([
        dict(name="可读中文.md", mimeType="text/markdown", buffer="保留这份独立文档".encode()),
        dict(name="倒序点标签.txt", mimeType="text/plain", buffer=b"1\t1\ta\n0\t0\tb"),
        dict(name="损坏时值.musicxml", mimeType="application/xml", buffer=b"<broken>"),
    ])
    page.locator("#text").fill("请核对 Audacity 点标签；保留我的手写草稿")
    before_calls = len(CALLS)
    with page.expect_response(lambda response: response.url == path + "/turn") as rejected:
        page.get_by_label("发送", exact=True).click()
    assert rejected.value.status == 422
    rejection = rejected.value.json()["detail"]["file_errors"]
    assert [entry["index"] for entry in rejection] == [2, 3]
    page.locator(".uploadError").first.wait_for()
    assert page.locator(".uploadError").count() == 2
    assert "倒序点标签.txt" in page.locator(".uploadError").first.inner_text()
    assert "损坏时值.musicxml" in page.locator(".uploadError").last.inner_text()
    assert page.locator(".upload").count() == 3
    assert page.locator("#text").input_value() == "请核对 Audacity 点标签；保留我的手写草稿"
    assert len(CALLS) == before_calls
    assert request.get(path, headers=headers).json()["revision"] == 3
    page.set_viewport_size({"width": 320, "height": 820})
    assert page.locator(".uploadError").first.bounding_box()["width"] > 250
    assert page.locator(".uploadError").first.bounding_box()["height"] < 140
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    page.locator("#notice").wait_for(state="hidden")
    page.screenshot(path=str(output / "file-errors-320.png"), animations="disabled")
    page.locator('.upload[data-file-index="0"]').get_by_role("button").first.click()
    page.get_by_text("保留这份独立文档", exact=True).wait_for()
    page.get_by_label("关闭", exact=True).click()
    assert page.locator(".upload").count() == 3
    assert not errors, errors


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as work, socket.socket() as sock, patch.object(model, "decide", scripted):
        os.environ["ATLAS_DB"] = work + "/public-materials.db"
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
                    check(browser.new_page(viewport={"width": 390, "height": 820}, reduced_motion="reduce"),
                          "http://127.0.0.1:" + str(sock.getsockname()[1]))
                finally:
                    browser.close()
        finally:
            server.should_exit = True
            thread.join(timeout=5)
    print("Public material contracts passed: real API reports, source boundaries, mixed-file rejection")
