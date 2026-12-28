"""Issue 29: real chat, map shelf and node reading round trips; no external services."""

import json
import os
import socket
import tempfile
import threading
import time
from pathlib import Path
from unittest.mock import patch

import uvicorn
from atlas import model, public_sources
from atlas.api import db
from atlas.web import app
from browser_beta29_map import add_same_name_coach
from browser_map import seed
from playwright.sync_api import sync_playwright
from test_node_readings import add_reading

# Coach ID, actual learning node, node to browse. map1 is already complete.
CASES = (("map12", "n1", "n2"), ("mapTwin", "x1", "x2"),
         ("map1", None, "n0"), ("map40", "n1", "n30"))
SIZE = {"width": 390, "height": 820}


def states():
    with db() as con:
        return {key: json.loads(raw) for key, raw in con.execute("SELECT id,state FROM coaches")}


def prepare():
    seed()
    add_same_name_coach()
    data = states()
    # Give both same-name coaches identical labels, independent IDs and real reading rows.
    template = [dict(row) for row in data["map12"]["history"]]
    titles = [n["title"] for n in data["map12"]["plan"]["nodes"]]
    stamp = time.time() - 60
    with db() as con:
        for index, (coach, current, focus) in enumerate(CASES):
            state = data[coach]
            nodes = state["plan"]["nodes"]
            if coach == "mapTwin":
                for item, title in zip(nodes, titles):
                    item["title"] = title
                state["history"] = template
            if len(nodes) == 12:
                nodes[2]["title"] = "节点2 " + "LongIdentifier" * 6
            root = focus[0] + "0"
            for row in state["history"]:
                row["id"] = coach + "-" + row["id"]
                if row.get("outcome"):
                    row.update(node=root, scope=state["scopes"][root], at=stamp - index)
            for key in sorted({root, focus}):
                add_reading(state, coach + "-" + key, key, f"目标频率440 Hz，实测频率{441 + index} Hz")
            assert state["current"] == current
            con.execute("UPDATE coaches SET state=? WHERE id=?", (json.dumps(state), coach))


def settle(page):
    page.evaluate("""async () => {
      await document.fonts.ready;
      const frame = () => new Promise(requestAnimationFrame);
      await frame();
      await Promise.allSettled(document.getAnimations().filter(
        a => Number.isFinite(a.effect.getComputedTiming().endTime)).map(a => a.finished));
      await frame();
    }""")


def snapshot(page):
    settle(page)
    return page.evaluate("""() => {
      const el = $('.orbit.selected');
      const q = new URLSearchParams(location.hash.slice(5));
      const box = el?.getBoundingClientRect(), panel = $('.nodeDetailSheet .panel');
      return {coach:cid, current:s?.current, draft:$('#text')?.value,
        anchor:historyAnchor(), main:$('main').scrollTop, panel:panel?.scrollTop,
        opened:[...document.querySelectorAll('.nodeDetailSheet details[open] summary')].map(e=>e.innerText),
        turn:$('[data-reading-turn]')?.dataset.readingTurn,
        search:$('.mapFind input')?.value, tab:$('.shelfTabs [aria-pressed=true]')?.innerText,
        map:el && {coach:q.get('coach'), node:q.get('node'), scopeOK:q.get('scope')===s.scopes[mapFocus],
          selected:el.dataset.node, current:s.current, mode:mapMode,
          expanded:$('.dockFold').getAttribute('aria-expanded'), dock:$('.mapDockContent').scrollTop,
          scale:new DOMMatrixReadOnly(getComputedStyle($('.surface')).transform).a,
          x:Math.round(box.x+box.width/2), y:Math.round(box.y+box.height/2)}};
    }""")


def recent(page, coach, key):
    url = f"/api/coaches/{coach}/nodes/{key}/readings?limit=3"
    with page.expect_response(lambda r: r.url.endswith(url)) as response:
        page.locator(".nodeRecent summary").click()
    assert response.value.ok and response.value.json()["node"] == key
    button = page.locator(f'[data-reading-turn="{coach}-{key}"]')
    button.wait_for()
    page.locator(".nodeReadingRound summary").click()
    return button


def source(page, kind, coach, focus):
    page.locator(".inbox").wait_for()
    page.evaluate("v=>document.documentElement.style.fontSize=v", "125%" if kind == "chat" else "")
    if kind == "chat":
        i = page.evaluate("id=>account.coaches.findIndex(c=>c.id===id)", coach)
        page.locator(f'.thread[data-coach-index="{i}"] .row').click()
        assert page.locator("#text").input_value() == ""
        page.locator("#text").fill("未提交的合成草稿 " + coach)
        page.wait_for_function("chatHistory?.ready")
        settle(page)
        page.locator(".conversation").evaluate("e=>e.scrollTop=(e.scrollHeight-e.clientHeight)*.43")
        return page.locator(".lessonBookmark")
    if kind == "shelf":
        page.get_by_role("button", name="地图", exact=True).click()
        page.locator(".shelfTabs").get_by_text("在学", exact=True).click()
        page.get_by_label("查找地图").fill("数据")
        i = page.evaluate("id=>account.coaches.filter(c=>c.goal&&c.total).findIndex(c=>c.id===id)", coach)
        return page.locator(f'.shelfCard[data-index="{i}"]')
    page.get_by_role("button", name="成长", exact=True).click()
    page.locator(f'.growthNodePair:has([data-map-coach="{coach}"]) .compareLine').click()
    page.get_by_role("button", name="查看下次练习").click()
    recent(page, coach, focus)
    page.locator(".nodeDetailSheet").get_by_text("其他操作", exact=True).click()
    return page.locator(f'.nodeDetailSheet .mapEntry[data-map-coach="{coach}"][data-map-node="{focus}"]')


def check(page, kind, coach, current, focus, count):
    entry = source(page, kind, coach, focus)
    entry.evaluate("e=>e.scrollIntoView({block:'center'})")
    before = snapshot(page)
    if kind == "chat":
        assert before["anchor"]["id"].startswith(coach + "-") and before["main"] > 0, before
    entry.click()
    page.locator(".orbit.selected").wait_for()
    start = focus if kind == "recent" else current or focus
    assert page.evaluate("[cid,s.current,mapFocus]") == [coach, current, start]
    initial = snapshot(page)["map"]
    assert initial["selected"] == initial["node"] == start and initial["scopeOK"], initial
    if kind == "chat":
        page.locator(".mapSwitch").click()
        assert page.locator(".surface .orbit").count() == count
    if start != focus:
        page.get_by_label("搜索节点").fill("节点" + focus[1:] + " ")
        page.locator(f'.mapMatches button[data-node="{focus}"]').click()
    page.get_by_label("放大", exact=True).click()
    if kind == "chat":
        zoom = snapshot(page)["map"]["scale"]
        for size in ({"width": 820, "height": 390}, SIZE):
            page.set_viewport_size(size)
            assert snapshot(page)["map"]["scale"] == zoom
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
            assert page.evaluate("[cid,s.current,mapFocus]") == [coach, current, focus]
    page.emulate_media(reduced_motion="no-preference")
    assert page.locator(".dockFold").evaluate("""e=>Array.from({length:6},()=>{
      e.click();return e.getAttribute('aria-expanded');
    })""") == ["false", "true"] * 3
    settle(page)
    page.emulate_media(reduced_motion="reduce")
    page.locator(".mapDockContent").evaluate("e=>e.scrollTop=e.scrollHeight")
    page.locator(".mapDock .mapMore").click()
    visit = recent(page, coach, focus)
    visit.evaluate("e=>e.scrollIntoView({block:'center'})")
    detail = snapshot(page)
    m = detail["map"]
    assert (m["coach"], m["node"], m["selected"], m["current"]) == (coach, focus, focus, current), m
    assert m["scopeOK"] and m["expanded"] == "true" and m["scale"] > 1, m
    if kind == "chat" and count > 1:
        assert m["dock"] > 0, m
    visit.click()
    page.locator(f'.litReply[data-message-id="{coach}-{focus}"]').wait_for()
    assert page.evaluate("[cid,s.current]") == [coach, current]
    assert page.locator("#text").input_value() == "未提交的合成草稿 " + coach
    # Two back presses in one task must not start two reads or skip the map.
    reads = []

    def observe(req):
        if req.url.endswith("/api/coaches/" + coach):
            reads.append(req.url)

    page.on("request", observe)
    assert page.evaluate("[backInAtlas(),backInAtlas()]") == [True, True]
    page.wait_for_function("mapOrigin && !mapReturns.length && document.querySelector('.nodeDetailSheet')")
    restored = snapshot(page)
    page.remove_listener("request", observe)
    assert len(reads) == 1, reads
    assert detail == restored, (detail, restored)
    # The first back closes the detail, the second restores the initial source.
    assert page.evaluate("[backInAtlas(),backInAtlas()]") == [True, True]
    page.wait_for_function("!mapOrigin && !mapUrlUndo && !location.hash.startsWith('#map?')")
    after = snapshot(page)
    assert before == after, (before, after)
    print(json.dumps({"case": [coach, kind], "source": before, "initial": initial, "detail": detail,
                      "restored": restored, "returned": after}, ensure_ascii=False), flush=True)
    if kind == "chat":
        page.get_by_label("返回私教", exact=True).click()
    else:
        if kind == "recent":
            page.get_by_label("关闭", exact=True).click()
            page.get_by_label("返回", exact=True).click()
        page.get_by_role("button", name="私教", exact=True).click()


def run(page, base):
    auth = page.request.post("/api/auth/register", data={"name": "地图测试", "password": "isolated-test"})
    assert auth.ok
    prepare()
    saved = states()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))

    def guard(route):
        req = route.request
        if req.method == "GET" and req.url.startswith(base + "/"):
            return route.continue_()
        errors.append((req.method, req.url))
        route.abort()

    page.context.route("**/*", guard)
    page.goto("/")
    page.evaluate("t=>localStorage.setItem('atlasToken',t)", auth.json()["token"])
    page.reload()
    for coach, current, focus in CASES:
        kinds = ("chat", "shelf", "recent") if coach in ("map12", "mapTwin") else ("chat",)
        for kind in kinds:
            target = focus[0] + "0" if kind == "recent" else focus
            check(page, kind, coach, current, target, len(saved[coach]["route"]))
            assert not errors, errors
            assert saved == states(), coach


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp, socket.socket() as sock, \
         patch.object(model, "decide", side_effect=AssertionError("model forbidden")) as decide, \
         patch.object(public_sources, "lookup", side_effect=AssertionError("network forbidden")) as lookup:
        os.environ["ATLAS_DB"] = str(Path(tmp) / "sources.db")
        sock.bind(("127.0.0.1", 0))
        base = f"http://127.0.0.1:{sock.getsockname()[1]}"
        server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            while not server.started:
                assert thread.is_alive()
                time.sleep(.05)
            with sync_playwright() as p:
                browser = p.chromium.launch(channel="chrome", headless=True)
                page = browser.new_page(base_url=base, viewport=SIZE, reduced_motion="reduce", has_touch=True)
                page.set_default_timeout(10000)
                run(page, base)
                browser.close()
            decide.assert_not_called()
            lookup.assert_not_called()
        finally:
            server.should_exit = True
            thread.join(timeout=5)
    print("Beta 29 map sources passed; writes=0, model calls=0")
