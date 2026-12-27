"""Issue 17 navigation checks against an isolated API and desktop Chrome."""
import base64
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from uuid import uuid4

import uvicorn
from playwright.sync_api import sync_playwright
from atlas import model
from atlas.api import db
from atlas.domain import Challenge, Decision
from atlas.web import app
from browser_map import seed

EVIDENCE = Path(__file__).resolve().parents[1] / "docs/mobile/issue17-mail-navigation"
MODEL_CALLS = []


def scripted(state, turn, *_args):
    MODEL_CALLS.append(turn.command)
    assert turn.command == "interview", turn.command
    return Decision(action="assess", reply="合成练习已准备。",
                    exercise=Challenge(kind="dialogue", title="比较两组数据",
                                       prompt="解释两组读数的差异。",
                                       criteria=["说明单位", "比较数据"])), []


def setup(page, base):
    page.goto(base)
    auth = page.request.post(base + "/api/auth/register", data={
        "name": "地图测试", "password": "isolated-test"
    }).json()
    seed()
    page.evaluate("t => localStorage.setItem('atlasToken', t)", auth["token"])
    page.reload()
    page.locator(".thread .row").filter(has_text="私教12").first.click()
    page.locator("#text").wait_for()
    return auth


def capture(page, phase, save=False):
    if save:
        EVIDENCE.mkdir(parents=True, exist_ok=True)
    page.set_viewport_size({"width": 390, "height": 820})
    if save:
        page.screenshot(path=str(EVIDENCE / (phase + "-chat.png")), animations="disabled")
    page.get_by_label("知识地图", exact=False).first.click()
    page.locator(".atlasMap").wait_for()
    if save:
        page.screenshot(path=str(EVIDENCE / (phase + "-map.png")), animations="disabled")


def capture_mail(page, phase):
    """Use the same synthetic long-title node and failed read for both phases."""
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    back(page, "返回私教")
    page.locator(".thread .row").filter(has_text="私教80").first.click()
    map_from_chat(page)
    page.get_by_label("搜索节点").fill("节点30")
    page.locator(".mapMatches button").first.click()
    for width in (320, 390):
        page.set_viewport_size({"width": width, "height": 820})
        page.wait_for_timeout(450)
        page.screenshot(path=str(EVIDENCE / f"{phase}-{width}-map.png"))
    back(page)
    page.locator("#text").wait_for()
    page.route("**/api/coaches/map80", lambda route: route.abort())
    page.get_by_label("知识地图", exact=False).first.click()
    page.get_by_role("dialog", name="无法打开地图").wait_for()
    for width in (320, 390):
        page.set_viewport_size({"width": width, "height": 820})
        page.screenshot(path=str(EVIDENCE / f"{phase}-{width}-failure.png"))
    help_row = page.locator(".sheet .mapRecoveryHelp summary")
    if phase == "after" and help_row.count():
        page.set_viewport_size({"width": 320, "height": 820})
        help_row.click()
        page.screenshot(path=str(EVIDENCE / "after-320-help.png"))
    page.unroute("**/api/coaches/map80")
    page.get_by_role("button", name="重新读取地图").click()
    page.locator(".atlasMap").wait_for()
    back(page)
    back(page, "返回私教")
    page.set_viewport_size({"width": 390, "height": 820})
    page.locator(".thread .row").filter(has_text="私教12").first.click()
    page.locator("#text").wait_for()


def record_navigation(page, recovery=False):
    """Record a short, read-only Chrome navigation with synthetic data."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg is required for --evidence")
    cdp = page.context.new_cdp_session(page)
    with tempfile.TemporaryDirectory() as work:
        frames = []

        def frame(event):
            path = Path(work) / f"frame-{len(frames):04d}.jpg"
            path.write_bytes(base64.b64decode(event["data"]))
            frames.append((path, time.monotonic()))
            cdp.send("Page.screencastFrameAck", {"sessionId": event["sessionId"]})

        cdp.on("Page.screencastFrame", frame)
        cdp.send("Page.startScreencast", {"format": "jpeg", "quality": 85, "everyNthFrame": 1})
        page.wait_for_timeout(400)
        if recovery:
            page.route("**/api/coaches/map12", lambda route: route.abort())
            page.get_by_label("知识地图", exact=False).first.click()
            dialog = page.get_by_role("dialog", name="无法打开地图")
            dialog.wait_for()
            page.wait_for_timeout(400)
            dialog.get_by_text("查看说明", exact=True).click()
            page.wait_for_timeout(400)
            page.unroute("**/api/coaches/map12")
            dialog.get_by_role("button", name="重新读取地图").click()
            page.locator(".atlasMap").wait_for()
            page.wait_for_timeout(400)
        else:
            map_from_chat(page)
        page.wait_for_timeout(300)
        page.get_by_label("搜索节点").fill("节点3 阅读")
        page.locator(".mapMatches button").first.click()
        page.wait_for_timeout(300)
        page.locator(".mapDock .mapMore").click()
        page.locator(".nodeDetailSheet").wait_for()
        page.wait_for_timeout(400)
        back(page, "关闭")
        page.wait_for_timeout(250)
        back(page)
        page.locator("#text").wait_for()
        page.wait_for_timeout(400)
        cdp.send("Page.stopScreencast")
        cdp.detach()
        assert frames
        lines = []
        for i, (path, stamp) in enumerate(frames):
            duration = max(.04, frames[i + 1][1] - stamp) if i + 1 < len(frames) else .5
            lines.extend([f"file '{path.as_posix()}'", f"duration {duration:.3f}"])
        lines.append(f"file '{frames[-1][0].as_posix()}'")
        manifest = Path(work) / "frames.txt"
        manifest.write_text("\n".join(lines), encoding="utf-8")
        subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
                        "-i", str(manifest), "-vf", "fps=15,format=yuv420p", "-c:v", "libvpx-vp9",
                        str(EVIDENCE / ("recovery-return.webm" if recovery else "navigation.webm"))], check=True)


def back(page, label="返回"):
    page.get_by_label(label, exact=True).first.click()


def map_from_chat(page):
    page.get_by_label("知识地图", exact=False).first.click()
    page.locator(".atlasMap").wait_for()


def change_route(cid):
    # Only the temporary synthetic database is touched.
    with db() as con:
        row = con.execute("SELECT state FROM coaches WHERE id=?", (cid,)).fetchone()
        state = json.loads(row[0])
        state["revision"] += 1
        state["scopes"]["n1"] = uuid4().hex
        con.execute("UPDATE coaches SET state=? WHERE id=?", (json.dumps(state), cid))


def remove_leaf(cid, key):
    with db() as con:
        row = con.execute("SELECT state FROM coaches WHERE id=?", (cid,)).fetchone()
        state = json.loads(row[0])
        state["revision"] += 1
        state["plan"]["nodes"] = [n for n in state["plan"]["nodes"] if n["id"] != key]
        state["route"].remove(key)
        state["scopes"].pop(key, None)
        con.execute("UPDATE coaches SET state=? WHERE id=?", (json.dumps(state), cid))


def run(page, base, auth):
    page.set_default_timeout(10000)
    writes, errors = [], []
    page.on("request", lambda r: writes.append((r.method, r.url)) if r.method != "GET" else None)
    page.on("pageerror", lambda error: errors.append(str(error)))
    capture(page, "after")
    back(page)
    page.locator("#text").wait_for()

    # The letter's own expanded section opens its node and is restored on return.
    letter = page.locator(".letter").first
    letter.locator("summary").click()
    letter.get_by_role("button", name="在地图中查看").click()
    page.locator(".atlasMap").wait_for()
    assert "coach=map12" in page.url
    back(page)
    assert page.locator(".letterMore[open]").count() == 1

    # Draft, quote and actual selected file survive two levels of navigation.
    page.locator(".messageMore").last.click()
    page.get_by_role("button", name="引用", exact=True).click()
    page.locator("#text").fill("保留的聊天草稿")
    page.get_by_label("更多工具").click()
    with page.expect_file_chooser() as chooser:
        page.get_by_role("button", name="文件", exact=True).click()
    chooser.value.set_files({"name": "合成资料.txt", "mimeType": "text/plain",
                             "buffer": "合成测试资料".encode()})
    page.locator("#attached .upload").wait_for()
    map_from_chat(page)
    page.get_by_label("搜索节点").fill("节点3 阅读")
    page.locator(".mapMatches button").first.click()
    page.wait_for_url("**node=n3**")
    assert "node=n3" in page.url
    page.get_by_label("详情与其他操作", exact=True).click() if page.get_by_label(
        "详情与其他操作", exact=True).count() else page.get_by_role(
            "button", name="查看详情", exact=True).click()
    page.locator(".nodeDetailSheet").wait_for()
    page.go_back()
    page.locator(".nodeDetailSheet").wait_for(state="detached")
    assert page.locator(".atlasMap").count() == 1
    page.locator(".mapDock .mapMore").click()
    page.locator(".nodeDetailSheet").wait_for()
    back(page, "关闭")
    assert page.locator(".atlasMap").count() == 1
    page.get_by_label("定位当前").click()
    page.get_by_label("放大").click()
    before = page.locator(".surface").get_attribute("style")
    selected = page.locator(".orbit.selected").get_attribute("data-node")
    page.get_by_label("就此节点提问").click()
    page.locator("#text").wait_for()
    assert not page.url.endswith("#map") and "#map?" not in page.url
    assert "节点1" in page.locator("#text").input_value()
    assert "保留的聊天草稿" in page.locator("#text").input_value()
    assert page.locator("#attached .upload").count() == 1
    assert page.locator("#quoted").inner_text().strip()
    assert page.locator("#text").get_attribute("data-topic") == "n1"
    # Android's bridge follows the same back controls.
    assert page.evaluate("backInAtlas()")
    page.locator(".atlasMap").wait_for()
    assert page.locator(".surface").get_attribute("style") == before
    assert page.locator(".orbit.selected").get_attribute("data-node") == selected
    back(page)
    page.locator("#text").wait_for()
    assert "保留的聊天草稿" in page.locator("#text").input_value()
    assert page.locator("#attached .upload").count() == 1
    assert page.locator("#quoted").inner_text().strip()
    assert page.locator("#text").get_attribute("data-topic") == "n1"
    assert not writes and not MODEL_CALLS, (writes, MODEL_CALLS)

    # The layout can scroll vertically with a large font and a short viewport.
    map_from_chat(page)
    for width in (320, 360, 390, 432):
        page.set_viewport_size({"width": width, "height": 500})
        page.evaluate("document.documentElement.style.fontSize = '125%'")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
        for selector in (".mapTools", ".mapDock", ".mapBar"):
            el = page.locator(selector)
            assert el.evaluate("e => e.scrollWidth <= e.clientWidth + 1"), (width, selector)
        page.get_by_label("定位当前").scroll_into_view_if_needed()
        box = page.get_by_label("定位当前").bounding_box()
        assert box and box["width"] >= 44 and box["height"] >= 44, (width, box)
    page.evaluate("document.documentElement.style.fontSize = ''")
    page.set_viewport_size({"width": 390, "height": 820})
    page.get_by_label("看全图", exact=False).click()
    page.get_by_label("适应全图").click()
    url = page.url
    page.go_back()
    page.locator("#text").wait_for()
    assert page.locator("#text").input_value().startswith("帮我讲讲")
    assert not writes and not MODEL_CALLS
    draft = page.locator("#text").input_value()
    page.locator("#text").fill("很长的中文草稿需要完整折行，" * 20)
    for width in (320, 360, 390, 432):
        page.set_viewport_size({"width": width, "height": 500})
        page.evaluate("document.documentElement.style.fontSize = '125%'")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
        send = page.get_by_label("发送", exact=True).bounding_box()
        assert send and 0 <= send["x"] and send["x"] + send["width"] <= width + 1, (width, send)
        assert 0 <= send["y"] and send["y"] + send["height"] <= 500, (width, send)
    page.evaluate("document.documentElement.style.fontSize = ''")
    page.set_viewport_size({"width": 390, "height": 820})
    page.locator("#text").fill(draft)

    # A valid link opens read-only after reload. An obsolete scope offers recovery.
    page.goto(url)
    page.locator(".atlasMap").wait_for()
    page.reload()
    page.locator(".atlasMap").wait_for()
    back(page)
    page.locator(".inbox").wait_for()
    change_route("map12")
    page.goto(url)
    page.get_by_text("节点版本已更新，原记录仍可查看。").wait_for()
    page.get_by_role("button", name="查看这位私教的当前地图").click()
    page.locator(".atlasMap").wait_for()
    back(page)
    page.locator(".inbox").wait_for()
    assert not writes and not MODEL_CALLS

    # A failed read leaves the source intact and can be retried.
    page.locator(".thread .row").filter(has_text="私教12").first.click()
    page.locator("#text").fill("断网草稿")
    page.route("**/api/coaches/map12", lambda route: route.abort())
    page.get_by_label("知识地图", exact=False).first.click()
    page.get_by_role("dialog", name="无法打开地图").wait_for()
    assert page.locator("#text").input_value() == "断网草稿"
    page.unroute("**/api/coaches/map12")
    page.get_by_role("button", name="重新读取地图").click()
    page.locator(".atlasMap").wait_for()
    back(page)
    page.locator("#text").wait_for()
    assert page.locator("#text").input_value() == "断网草稿"
    # Recovery must actually leave a chat source when the user chooses home.
    page.route("**/api/coaches/map12", lambda route: route.abort())
    page.get_by_label("知识地图", exact=False).first.click()
    page.get_by_role("dialog", name="无法打开地图").wait_for()
    page.get_by_role("button", name="返回私教列表").click()
    page.locator(".inbox").wait_for()
    assert not page.evaluate("location.hash.startsWith('#map?')")
    page.unroute("**/api/coaches/map12")
    page.locator(".thread .row").filter(has_text="私教12").first.click()
    page.locator("#text").wait_for()
    assert page.locator("#text").input_value() == "断网草稿"
    assert not writes and not MODEL_CALLS
    assert not errors, errors


def mail_recovery(page, base):
    """Exercise recovery controls through the real page, without writes."""
    writes = []
    def observe(request):
        if request.method != "GET":
            writes.append((request.method, request.url))
    page.on("request", observe)

    # A slow read shows progress. Failure remains next to its original entry.
    back(page, "返回私教")
    page.get_by_role("button", name="成长", exact=True).click()
    entry = page.locator('button.mapEntry[data-coach="map3"]')
    entry.wait_for()
    pending = []
    page.route("**/api/coaches/map3", lambda route: pending.append(route))
    entry.click()
    page.get_by_text("正在读取地图…").wait_for()
    assert pending
    pending.pop().abort()
    notice = page.locator(".mapRecovery").filter(has_text="地图尚未读取")
    notice.wait_for()
    notice.get_by_text("查看说明", exact=True).click()
    assert notice.locator("details").get_attribute("open") is not None
    notice.get_by_text("查看说明", exact=True).click()
    assert notice.locator("details").get_attribute("open") is None
    page.unroute("**/api/coaches/map3")
    notice.get_by_role("button", name="重新读取地图").click()
    page.locator(".atlasMap").wait_for()
    back(page)
    page.get_by_role("heading", name="成长", exact=True).wait_for()
    page.get_by_role("button", name="私教", exact=True).click()
    page.locator(".thread .row").filter(has_text="私教12").first.click()
    page.locator("#text").fill("核对失败时保留这段草稿")

    # Retrying a failed route check only reads; it never executes the action.
    map_from_chat(page)
    page.route("**/api/coaches/map12", lambda route: route.abort())
    page.get_by_label("就此节点提问").click()
    notice = page.locator(".mapRecovery").filter(has_text="无法核对路线")
    notice.wait_for()
    notice.get_by_text("查看说明", exact=True).click()
    for width in (320, 360, 390, 432):
        page.set_viewport_size({"width": width, "height": 500})
        page.evaluate("document.documentElement.style.fontSize='125%'")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
        panel = page.get_by_role("dialog", name="无法核对路线")
        assert panel.evaluate("el => el.scrollWidth <= el.clientWidth + 1"), width
        notice.get_by_role("button", name="重试核对").scroll_into_view_if_needed()
        assert notice.get_by_role("button", name="重试核对").evaluate(
            "el => el.getBoundingClientRect().height >= 44"), width
    page.evaluate("document.documentElement.style.fontSize=''")
    page.set_viewport_size({"width": 390, "height": 820})
    page.unroute("**/api/coaches/map12")
    pending = []
    page.route("**/api/coaches/map12", lambda route: pending.append(route))
    notice.get_by_role("button", name="重试核对").click()
    page.wait_for_timeout(150)
    assert pending and notice.get_by_role("button", name="重试核对").is_disabled()
    pending.pop().continue_()
    page.unroute("**/api/coaches/map12")
    notice.wait_for(state="detached")
    assert page.locator(".atlasMap").count() == 1 and page.locator("#text").count() == 0
    page.get_by_label("就此节点提问").click()
    page.locator("#text").wait_for()
    assert "核对失败时保留这段草稿" in page.locator("#text").input_value()

    # A failed return keeps the original map and offers a real retry.
    pending = []
    page.route("**/api/coaches/map12", lambda route: pending.append(route))
    assert page.evaluate("backInAtlas()")
    page.get_by_text("正在返回地图…").wait_for()
    assert pending
    pending.pop().abort()
    dialog = page.get_by_role("dialog", name="无法刷新地图")
    dialog.wait_for()
    dialog.get_by_text("查看说明", exact=True).click()
    page.unroute("**/api/coaches/map12")
    dialog.get_by_role("button", name="重试返回地图").click()
    page.locator(".atlasMap").wait_for()
    back(page)
    page.locator("#text").wait_for()
    assert "核对失败时保留这段草稿" in page.locator("#text").input_value()

    # The alternate recovery exits both levels to the preserved source.
    map_from_chat(page)
    page.get_by_label("就此节点提问").click()
    page.locator("#text").wait_for()
    page.route("**/api/coaches/map12", lambda route: route.abort())
    assert page.evaluate("backInAtlas()")
    dialog = page.get_by_role("dialog", name="无法刷新地图")
    dialog.wait_for()
    dialog.get_by_role("button", name="返回原来源").click()
    page.locator("#text").wait_for()
    assert "核对失败时保留这段草稿" in page.locator("#text").input_value()
    assert page.locator(".atlasMap").count() == 0
    page.unroute("**/api/coaches/map12")

    # Discrete positioning can be interrupted by a back action. Reduced motion
    # and the manual switch both leave controls available immediately.
    page.emulate_media(reduced_motion="no-preference")
    map_from_chat(page)
    page.get_by_label("搜索节点").fill("节点11 阅读")
    page.locator(".mapMatches button").first.click()
    page.get_by_label("定位当前").click()
    back(page)
    page.locator("#text").wait_for()
    map_from_chat(page)
    page.get_by_label("暂停动效").click()
    assert page.locator("html.stillMap").count() == 1
    page.get_by_label("定位当前").click()
    assert page.locator(".surface").evaluate("e => e.getAnimations().length") == 0
    page.get_by_label("开启动效").click()
    page.emulate_media(reduced_motion="reduce")
    page.get_by_label("定位当前").click()
    assert page.locator(".surface").evaluate("e => e.getAnimations().length") == 0
    assert page.locator(".mapDock").is_visible()
    back(page)
    page.locator("#text").wait_for()
    assert not writes, writes
    page.remove_listener("request", observe)


def mail_empty_and_link(page, base):
    # Modify only the isolated map1 fixture. A missing plan is not a stale node.
    with db() as con:
        row = con.execute("SELECT state FROM coaches WHERE id='map1'").fetchone()
        state = json.loads(row[0])
        state.update(plan=None, route=[], current=None, done=[], skipped=[], scopes={})
        con.execute("UPDATE coaches SET state=? WHERE id='map1'", (json.dumps(state),))
    writes = []
    def observe(request):
        if request.method != "GET":
            writes.append(request.url)
    page.on("request", observe)
    page.goto(base + "/#map?coach=map1&node=n0&scope=old")
    dialog = page.get_by_role("dialog", name="暂无知识地图")
    dialog.wait_for()
    assert dialog.get_by_text("这位私教还没有可查看的学习路线。").is_visible()
    assert dialog.locator("details").count() == 0
    dialog.get_by_role("button", name="返回原页面").click()
    page.locator("#text").wait_for()
    assert "#map?" not in page.url
    page.goto(base + "/#map?coach=bad%20id&node=n0")
    dialog = page.get_by_role("dialog", name="地图链接无效")
    dialog.wait_for()
    page.keyboard.press("Escape")
    dialog.wait_for(state="detached")
    assert "#map?" not in page.url
    back(page, "返回私教")
    page.locator(".thread .row").filter(has_text="私教12").first.click()
    page.locator("#text").wait_for()
    page.locator("#text").fill("列表读取失败后仍保留草稿")
    page.route("**/api/coaches/map12", lambda route: route.abort())
    page.route("**/api/coaches", lambda route: route.abort())
    page.get_by_label("知识地图", exact=False).first.click()
    page.get_by_role("dialog", name="无法打开地图").get_by_role("button", name="返回私教列表").click()
    dialog = page.get_by_role("dialog", name="无法读取私教列表")
    dialog.wait_for()
    assert page.locator("#text").input_value() == "列表读取失败后仍保留草稿"
    page.unroute("**/api/coaches")
    dialog.get_by_role("button", name="重试返回列表").click()
    page.locator(".inbox").wait_for()
    page.unroute("**/api/coaches/map12")
    page.locator(".thread .row").filter(has_text="私教12").first.click()
    page.locator("#text").wait_for()
    assert not writes, writes
    page.remove_listener("request", observe)


def growth_and_races(page):
    writes = []
    def observe(request):
        if request.method != "GET":
            writes.append(request.url)
    page.on("request", observe)
    back(page, "返回私教")
    page.get_by_role("button", name="成长", exact=True).click()
    page.get_by_role("button", name="全部足迹").click()
    search = page.get_by_label("搜索记录")
    search.fill("完成比较12")
    page.locator(".entryRow").first.click()
    page.locator(".journalPost").wait_for()
    page.get_by_role("button", name="在地图中查看").click()
    page.locator(".atlasMap").wait_for()
    assert "node=n0" in page.url and "coach=map12" in page.url
    back(page)
    page.locator(".journalPost").wait_for()
    back(page)
    assert page.get_by_label("搜索记录").input_value() == "完成比较12"
    back(page)
    page.get_by_role("heading", name="成长", exact=True).wait_for()
    page.get_by_role("button", name=re.compile("日程")).click()
    page.locator(".mapReviewRow").first.wait_for()
    page.locator(".sheet .mapEntry").first.click()
    page.locator(".atlasMap").wait_for()
    back(page)
    page.get_by_role("dialog", name="复习日程").wait_for()
    back(page, "关闭")

    # Two different coaches, one delayed read. The later click wins.
    pending = []
    page.route("**/api/coaches/map12", lambda route: pending.append(route))
    page.locator('button.mapEntry[data-coach="map12"]').click()
    page.wait_for_timeout(100)
    assert pending
    page.locator('button.mapEntry[data-coach="map3"]').click()
    page.locator(".atlasMap").wait_for()
    pending.pop().continue_()
    page.wait_for_timeout(150)
    assert "coach=map3" in page.url and page.locator(".atlasMap").count() == 1
    back(page)
    page.unroute("**/api/coaches/map12")
    assert not writes, writes
    page.remove_listener("request", observe)


def skip_and_undo(page, base, auth):
    headers = {"Authorization": "Bearer " + auth["token"]}
    path = base + "/api/coaches/map3"
    sent = []
    def observe(request):
        if request.method == "POST" and request.url == path + "/turn":
            sent.append(request.post_data_json)
    page.on("request", observe)
    page.locator('button.mapEntry[data-coach="map3"]').click()
    page.locator(".atlasMap").wait_for()
    page.get_by_label("详情与其他操作").click()
    page.locator(".nodeDetailSheet").get_by_text("其他操作", exact=True).click()
    page.get_by_role("button", name="暂跳此节点").click()
    page.get_by_role("button", name="取消", exact=True).click()
    page.locator(".nodeDetailSheet").get_by_text("其他操作", exact=True).click()
    page.get_by_role("button", name="暂跳此节点").click()
    with page.expect_response(lambda r: r.url == path + "/turn" and r.request.method == "POST") as result:
        page.get_by_role("button", name="确认暂跳").click()
    assert result.value.ok, result.value.text()
    page.locator("#text").wait_for()
    assert "n1" in page.request.get(path, headers=headers).json()["skipped"]
    page.get_by_label("更多工具").click()
    page.locator(".sheet").get_by_text("对话设置", exact=True).click()
    with page.expect_response(lambda r: r.url == path + "/turn" and r.request.method == "POST") as result:
        page.get_by_role("button", name="撤销路线调整").click()
    assert result.value.ok, result.value.text()
    page.wait_for_function("document.querySelector('#text') && !document.querySelector('.sheet')")
    assert "n1" not in page.request.get(path, headers=headers).json()["skipped"]
    back(page, "返回私教")
    page.locator(".atlasMap").wait_for()
    back(page)
    page.get_by_role("heading", name="成长", exact=True).wait_for()
    assert [r["command"] for r in sent] == ["skip", "undo"], sent
    assert len({r["request_id"] for r in sent}) == 2
    page.remove_listener("request", observe)
    assert not MODEL_CALLS


def exercise_and_skip(page, base, auth):
    headers = {"Authorization": "Bearer " + auth["token"]}
    path = base + "/api/coaches/map12"
    state = page.request.get(path, headers=headers).json()
    model.decide = scripted
    response = page.request.post(path + "/turn", headers=headers, data={
        "command": "interview", "revision": state["revision"], "request_id": uuid4().hex
    })
    assert response.ok, response.text()
    exercise_id = response.json()["exercise"]["id"]
    writes = []
    def observe(request):
        if request.method != "GET":
            writes.append(request.url)
    page.on("request", observe)
    page.reload()
    page.locator(".thread .row").filter(has_text="私教12").first.click()
    page.get_by_label("更多工具").click()
    page.get_by_role("button", name="小课续练").click()
    page.locator(".studyPanel").wait_for()
    page.locator(".studyPanel").get_by_role("button", name="在地图中查看").click()
    page.locator(".atlasMap").wait_for()
    back(page)
    page.locator(".studyPanel").wait_for()
    page.locator(".studyPanel").get_by_role("button", name="在地图中查看").click()
    page.locator(".atlasMap").wait_for()
    back(page)
    page.locator(".studyPanel").wait_for()
    page.get_by_role("button", name="打开原练习").click()
    page.get_by_label("对练回答").fill("练习草稿保留")
    with page.expect_file_chooser() as chooser:
        page.get_by_label("附件", exact=True).click()
    chooser.value.set_files({"name": "练习资料.txt", "mimeType": "text/plain",
                             "buffer": "练习附件".encode()})
    page.locator("#attached .upload").wait_for()
    page.get_by_role("button", name="在地图中查看").click()
    page.locator(".atlasMap").wait_for()
    back(page)
    page.get_by_label("对练回答").wait_for()
    assert page.get_by_label("对练回答").input_value() == "练习草稿保留"
    assert page.locator("#attached .upload").count() == 1
    assert page.request.get(path, headers=headers).json()["exercise"]["id"] == exercise_id
    back(page)
    page.locator(".continueLive").wait_for()
    page.locator(".continueLive").click()
    page.get_by_role("button", name="在地图中查看").click()
    page.locator(".atlasMap").wait_for()
    change_route("map12")
    page.get_by_label("就此节点提问").click()
    page.get_by_text("路线已变化，请核对地图后再操作").wait_for()
    back(page)
    page.get_by_label("对练回答").wait_for()
    assert page.get_by_label("对练回答").input_value() == "练习草稿保留"
    assert page.locator("#attached .upload").count() == 1
    assert page.request.get(path, headers=headers).json()["exercise"]["id"] == exercise_id
    page.get_by_role("button", name="在地图中查看").click()
    page.get_by_text("节点版本已更新，原记录仍可查看。").wait_for()
    page.get_by_role("button", name="查看这位私教的当前地图").click()
    page.locator(".atlasMap").wait_for()
    back(page)
    page.get_by_label("对练回答").wait_for()
    assert page.get_by_label("对练回答").input_value() == "练习草稿保留"
    back(page)
    map_from_chat(page)
    assert MODEL_CALLS == ["interview"]
    back(page)
    assert not writes, writes
    page.remove_listener("request", observe)


def invalid_and_account(page, base, auth):
    headers = {"Authorization": "Bearer " + auth["token"]}
    map_from_chat(page)
    page.get_by_label("搜索节点").fill("节点11 阅读")
    page.locator(".mapMatches button").first.click()
    page.wait_for_url("**node=n11**")
    url = page.url
    back(page)
    remove_leaf("map12", "n11")
    page.goto(url)
    page.get_by_text("节点版本已更新，原记录仍可查看。").wait_for()
    page.get_by_role("button", name="查看这位私教的当前地图").click()
    page.locator(".atlasMap").wait_for()
    assert "node=n11" not in page.url
    back(page)
    page.locator("#text").wait_for()
    back(page, "返回私教")
    page.locator(".inbox").wait_for()

    outsider = page.request.post(base + "/api/auth/register", data={
        "name": "隔离账号", "password": "isolated-test"
    }).json()
    page.get_by_role("button", name="我的", exact=True).click()
    page.get_by_role("button", name="退出登录").click()
    page.get_by_label("昵称").fill("隔离账号")
    page.get_by_label("密码", exact=True).fill("isolated-test")
    page.get_by_role("button", name="登录", exact=True).click()
    page.locator(".inbox").wait_for()
    page.goto(url)
    page.get_by_role("dialog", name="无法打开地图").wait_for()
    assert page.locator(".atlasMap").count() == 0
    page.get_by_role("button", name="返回私教列表").click()
    page.locator(".inbox").wait_for()
    assert outsider["token"] != auth["token"] and MODEL_CALLS == ["interview"]


if __name__ == "__main__":
    model.decide = scripted
    with tempfile.TemporaryDirectory() as work, socket.socket() as sock:
        os.environ["ATLAS_DB"] = work + "/navigation.db"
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
                page = browser.new_page(viewport={"width": 390, "height": 820}, reduced_motion="reduce")
                base = "http://127.0.0.1:" + str(sock.getsockname()[1])
                auth = setup(page, base)
                if "--mail-before" in sys.argv:
                    capture_mail(page, "before")
                else:
                    if "--mail-evidence" in sys.argv:
                        capture_mail(page, "after")
                        page.emulate_media(reduced_motion="no-preference")
                        record_navigation(page, recovery=True)
                        page.emulate_media(reduced_motion="reduce")
                    if "--evidence" in sys.argv:
                        EVIDENCE.mkdir(parents=True, exist_ok=True)
                        record_navigation(page)
                    run(page, base, auth)
                    mail_recovery(page, base)
                    mail_empty_and_link(page, base)
                    growth_and_races(page)
                    skip_and_undo(page, base, auth)
                    exercise_and_skip(page, base, auth)
                    invalid_and_account(page, base, auth)
                browser.close()
        finally:
            server.should_exit = True
            thread.join(timeout=5)
    print("Issue 17 navigation checks passed")
