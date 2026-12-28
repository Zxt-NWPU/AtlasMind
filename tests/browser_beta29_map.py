"""Isolated Beta 29 map restoration and stale-action regression checks."""

import json
import os
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path

import uvicorn
from atlas import model
from atlas.api import db
from atlas.web import app
from browser_map import seed as seed_maps
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "docs/mobile/beta29-map"
MODEL_CALLS = []


def no_model(*_args, **_kwargs):
    MODEL_CALLS.append("unexpected")
    raise AssertionError("Map-only interactions must not call a model")


def add_same_name_coach():
    with db() as con:
        raw = con.execute("SELECT state FROM coaches WHERE id='map12'").fetchone()[0]
        state = json.loads(raw)
        key_map = {node["id"]: "x" + node["id"][1:] for node in state["plan"]["nodes"]}
        for item in state["plan"]["nodes"]:
            item["id"] = key_map[item["id"]]
            item["requires"] = [key_map[key] for key in item.get("requires", [])]
            item["title"] = "同名节点 · " + item["title"]
            if item["id"] == "x1":
                item["title"] = "节点1 阅读数据并解释不同来源之间的关系与变化"
        state["route"] = [key_map[key] for key in state["route"]]
        state["done"] = [key_map[key] for key in state.get("done", [])]
        state["skipped"] = [key_map[key] for key in state.get("skipped", [])]
        state["current"] = key_map[state["current"]]
        state["scopes"] = {key_map[key]: "twin-" + value for key, value in state["scopes"].items()}
        state["history"] = []
        state["name"] = "私教12"
        con.execute(
            "INSERT INTO coaches VALUES(?,?,?,?)",
            ("mapTwin", "地图测试", json.dumps(state, ensure_ascii=False), time.time()),
        )


def mutate_state(coach, change):
    with db() as con:
        raw = con.execute("SELECT state FROM coaches WHERE id=?", (coach,)).fetchone()[0]
        state = json.loads(raw)
        change(state)
        state["revision"] += 1
        con.execute("UPDATE coaches SET state=? WHERE id=?",
                    (json.dumps(state, ensure_ascii=False), coach))


def open_map(page, coach):
    page.evaluate("id => enter(id)", coach)
    page.locator("#text").wait_for()
    page.get_by_label("知识地图", exact=False).first.click()
    page.locator(".atlasMap").wait_for()


def stable_viewport(page, expected_node):
    """Wait for the new surface to paint the same idle transform on consecutive frames."""
    return page.evaluate("""async expected => {
      const deadline = performance.now() + 5000;
      let previous, last;
      do {
        await new Promise(requestAnimationFrame);
        const layer = document.querySelector('.surface');
        const selected = layer?.querySelector('.orbit.selected')?.dataset.node;
        const transform = layer && getComputedStyle(layer).transform;
        const target = layer?.style.transform;
        const moving = layer?.getAnimations().some(a => a.pending || a.playState === 'running');
        const view = mapCaptureViewport?.();
        last = {expected, selected, mode:mapMode, current:s.current, transform, target, moving, view};
        const ready = !moving && selected === expected && view?.node === expected &&
          target && Math.abs(new DOMMatrixReadOnly(target).a - view.scale) < 1e-5;
        const key = ready && JSON.stringify([transform, view]);
        if (key && previous === key) return view;
        previous = key;
      } while (performance.now() < deadline);
      throw Error('Map viewport did not settle: ' + JSON.stringify(last));
    }""", expected_node)


def ask_and_return_after(page, change, returned_text, expected_scale=None):
    fold = page.locator(".dockFold")
    if fold.count() and fold.get_attribute("aria-expanded") == "false":
        fold.click()
    stable_viewport(page, page.evaluate("mapFocus"))
    page.get_by_label("就此节点提问", exact=True).click()
    page.locator("#text").wait_for()
    snapshot = page.evaluate("mapReturns.at(-1)?.viewport.snapshot")
    if expected_scale is not None:
        assert snapshot and abs(snapshot["scale"] - expected_scale) < 0.02, snapshot
    change()
    assert page.evaluate("backInAtlas()")
    page.wait_for_function("mapReturns.length === 0 && document.querySelector('.atlasMap')")
    if returned_text == "标题已更新":
        page.locator(".mapDock h3").filter(has_text=returned_text).wait_for()
    elif returned_text == "待解锁":
        page.locator(".mapDock [data-status]").filter(has_text=returned_text).wait_for()
    else:
        page.get_by_text(returned_text, exact=False).first.wait_for()


def run(base, evidence, capture_stale=False, capture_version=False):
    evidence.mkdir(parents=True, exist_ok=True)
    MODEL_CALLS.clear()
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", args=["--mute-audio"])
        context = browser.new_context(
            base_url=base,
            viewport={"width": 390, "height": 820},
            reduced_motion="reduce",
            has_touch=True,
        )
        page = context.new_page()
        page.set_default_timeout(10000)
        registration = page.request.post(base + "/api/auth/register", data={
            "name": "地图测试", "password": "isolated-beta29"
        })
        assert registration.ok, registration.text()
        auth = registration.json()
        seed_maps()
        add_same_name_coach()
        page.goto("/")
        page.evaluate("t => localStorage.setItem('atlasToken', t)", auth["token"])
        page.reload()
        page.locator(".inbox").wait_for()
        assert page.evaluate("t => localStorage.getItem('atlasToken') === t", auth["token"])
        writes = []
        errors = []
        page.on("request", lambda req: writes.append(req.url) if req.method == "POST" else None)
        page.on("pageerror", lambda err: errors.append(str(err)))
        layout_evidence = []

        for count in (1, 12, 40):
            page.goto(base + "/")
            page.locator(".inbox").wait_for()
            open_map(page, f"map{count}")
            page.locator(".mapSwitch").click()
            page.wait_for_function("mapMode === 'all'")
            metrics = page.evaluate("""() => ({
              nodes: document.querySelectorAll('.surface .orbit').length,
              selected: document.querySelector('.surface .orbit.selected')?.dataset.node,
              current: s.current,
              scrollWidth: document.documentElement.scrollWidth,
              viewportWidth: innerWidth
            })""")
            assert metrics["nodes"] == count, (count, metrics)
            assert metrics["selected"] and metrics["scrollWidth"] <= metrics["viewportWidth"] + 1, (count, metrics)
            layout_evidence.append({"count": count, **metrics})

        # Reproduce a user changing the selected node while its explicit
        # practice action is waiting for the latest server snapshot.
        page.goto(base + "/")
        page.locator(".inbox").wait_for()
        open_map(page, "map12")
        map12_n1_title = page.evaluate("node('n1').title")
        page.locator(".mapSwitch").click()
        page.wait_for_function("mapMode === 'all'")
        assert page.evaluate("mapFocus === 'n1' && s.current === 'n1'")
        page.evaluate("""() => {
          const original = window.api;
          let release;
          const gate = new Promise(resolve => { release = resolve; });
          window.__releaseMapRead = release;
          window.__mapReadObserved = false;
          window.__holdMapRead = true;
          window.api = async (path, ...args) => {
            const result = await original(path, ...args);
            if (window.__holdMapRead && path === 'coaches/map12') {
              window.__holdMapRead = false;
              window.__mapReadObserved = true;
              await gate;
            }
            return result;
          };
        }""")
        page.locator(".mapDock .primary").click()
        page.wait_for_function("window.__mapReadObserved === true")
        page.locator('.orbit[data-node="n2"]').click()
        page.wait_for_function("mapFocus === 'n2'")
        page.locator('.orbit[data-node="n1"]').click()
        page.wait_for_function("mapFocus === 'n1'")
        if capture_stale:
            page.screenshot(path=str(evidence / "before-stale-action.png"), animations="disabled")
        fresh_check = page.evaluate("async () => await mapActionReady('n1')")
        assert fresh_check is True, "a new selection must be allowed to validate while the old response is pending"
        page.evaluate("window.__releaseMapRead()")
        page.wait_for_timeout(400)
        if capture_stale:
            page.screenshot(path=str(evidence / "after-stale-action.png"), animations="disabled")
        assert page.locator(".atlasMap").count() == 1, "late action left the map"
        assert page.evaluate("mapFocus === 'n1' && s.current === 'n1'")
        assert not writes, writes
        assert not MODEL_CALLS, MODEL_CALLS

        # Also release the old check FIRST. Its finally must not clear a newer
        # request, or a double tap can bypass the in-flight guard.
        overlap = page.evaluate("""async () => {
          const original = window.api;
          const reads = [];
          window.api = async (path, ...args) => {
            if (path !== 'coaches/map12') return original(path, ...args);
            const response = original(path, ...args);
            if (reads.length < 2) await new Promise(resolve => reads.push(resolve));
            return response;
          };
          try {
            const old = mapActionReady('n1');
            document.querySelector('.orbit[data-node="n2"]').click();
            document.querySelector('.orbit[data-node="n1"]').click();
            const fresh = mapActionReady('n1');
            const owner = mapOrigin.checking;
            if (reads.length !== 2) throw new Error('Both map reads must be in flight');
            reads[0]();
            const stale = await old;
            const retained = !!owner && mapOrigin.checking === owner;
            const duplicate = await mapActionReady('n1');
            reads[1]();
            const current = await fresh;
            return {stale, retained, duplicate, current, cleared: mapOrigin.checking === null};
          } finally {
            window.api = original;
            reads.forEach(release => release());
          }
        }""")
        assert overlap == {
            "stale": False, "retained": True, "duplicate": False, "current": True, "cleared": True,
        }, overlap
        assert page.evaluate("mapFocus === 'n1' && s.current === 'n1'")
        assert not writes and not MODEL_CALLS

        # Changing title and prerequisites keeps the selected ID and zoom.
        page.locator('.orbit[data-node="n2"]').click()
        stable_viewport(page, "n2")
        for _ in range(2):
            page.get_by_label("放大", exact=True).click()
            stable_viewport(page, "n2")
        page.evaluate("mapLocate('n2')")
        before_anchor = stable_viewport(page, "n2")
        before_zoom = before_anchor["scale"]
        assert before_zoom > 1.5, before_zoom
        page.locator(".dockFold").click()
        assert page.locator(".dockFold").get_attribute("aria-expanded") == "false"
        if capture_version:
            page.screenshot(path=str(evidence / "before-version-return.png"), animations="disabled")
        ask_and_return_after(page, lambda: mutate_state("map12", lambda state: next(
            item for item in state["plan"]["nodes"] if item["id"] == "n2"
        ).update(title="标题已更新 · 节点 ID 保持不变")), "标题已更新", before_zoom)
        after_anchor = stable_viewport(page, "n2")
        after_zoom = after_anchor["scale"]
        assert page.evaluate("mapFocus === 'n2' && s.current === 'n1'")
        assert page.locator('.orbit.selected').get_attribute("data-node") == "n2"
        assert "标题已更新" in page.locator(".mapDock h3").inner_text()
        assert abs(after_zoom - before_zoom) < 0.02, (before_zoom, after_zoom)
        assert before_anchor["node"] == after_anchor["node"] == "n2"
        assert abs(after_anchor["screenX"] - before_anchor["screenX"]) <= 2, (before_anchor, after_anchor)
        assert abs(after_anchor["screenY"] - before_anchor["screenY"]) <= 2, (before_anchor, after_anchor)
        assert page.locator(".dockFold").get_attribute("aria-expanded") == "true"
        if capture_version:
            page.screenshot(path=str(evidence / "after-version-return.png"), animations="disabled")

        # A folded panel stays folded across an unchanged-version action return.
        page.locator(".dockFold").click()
        assert page.locator(".dockFold").get_attribute("aria-expanded") == "false"
        page.evaluate("askNode(mapFocus)")
        page.locator("#text").wait_for()
        assert page.evaluate("backInAtlas()")
        page.wait_for_function("mapReturns.length === 0 && document.querySelector('.mapDock')")
        assert page.locator(".dockFold").get_attribute("aria-expanded") == "false"
        assert page.locator(".dockFold").get_attribute("aria-label").startswith("展开节点面板")

        # Prerequisite changes are visible without changing the actual current node.
        page.locator(".dockFold").click()
        ask_and_return_after(page, lambda: mutate_state("map12", lambda state: next(
            item for item in state["plan"]["nodes"] if item["id"] == "n2"
        ).update(requires=["n1"])), "待解锁")
        assert page.evaluate("mapFocus === 'n2' && s.current === 'n1'")
        assert "待解锁" in page.locator(".mapDock [data-status]").inner_text()
        original = stable_viewport(page, "n2")
        assert abs(original["scale"] - after_zoom) < 0.02, (after_anchor, original)

        # A version first observed by an explicit action must refresh in place.
        assert page.evaluate("mapMode === 'all'") and original["scale"] > 1.5, original
        mutate_state("map12", lambda state: next(
            item for item in state["plan"]["nodes"] if item["id"] == "n2"
        ).update(title="操作时改名"))
        page.get_by_label("就此节点提问", exact=True).click()
        page.locator(".mapDock h3").filter(has_text="操作时改名").wait_for()
        refreshed = stable_viewport(page, "n2")
        assert page.evaluate("mapMode === 'all' && mapFocus === 'n2' && s.current === 'n1'"), refreshed
        assert refreshed["node"] == "n2" and abs(refreshed["scale"] - original["scale"]) < .02, (original, refreshed)
        for axis in ("screenX", "screenY"):
            assert abs(refreshed[axis] - original[axis]) <= 2, (original, refreshed)
        assert not page.locator("#text").count() and not writes and not MODEL_CALLS

        # A removed selected node is not substituted by a similarly named node.
        page.get_by_label("搜索节点", exact=True).fill("节点11")
        page.locator(".mapMatches button").first.click()
        assert page.evaluate("mapFocus === 'n11'")
        ask_and_return_after(page, lambda: mutate_state("map12", lambda state: (
            state["plan"]["nodes"].__setitem__(slice(None), [
                item for item in state["plan"]["nodes"] if item["id"] != "n11"
            ]),
            state["route"].remove("n11"),
            state["scopes"].pop("n11", None),
        )), "原选节点已移除")
        assert page.evaluate("mapFocus === 'n1' && s.current === 'n1'")
        assert page.locator('.orbit.selected').get_attribute("data-node") == "n1"
        assert page.get_by_text("原选节点已移除，已定位到当前学习节点。", exact=True).is_visible()
        assert not writes and not MODEL_CALLS

        # A stale direct link has one actionable recovery, keyed by the coach
        # and node IDs in the URL rather than by a title match.
        page.goto(base + "/")
        page.goto(base + "/#map?coach=map12&node=n11&scope=removed-scope")
        dialog = page.get_by_role("dialog", name="节点已变化")
        dialog.wait_for()
        actions = dialog.locator(".mapRecoveryActions button")
        assert actions.count() == 1
        assert actions.first.get_attribute("aria-label") == "查看这位私教的当前地图" or \
            "查看这位私教的当前地图" in actions.first.inner_text()
        actions.first.click()
        page.locator(".atlasMap").wait_for()
        assert page.locator(".mapRecoverySheet").count() == 0
        assert page.evaluate("cid === 'map12' && mapFocus === 'n1'")

        # Same visible node title under another coach still follows that coach's
        # explicit URL/node IDs and returns to that original chat.
        page.goto(base + "/")
        page.locator(".inbox").wait_for()
        open_map(page, "mapTwin")
        assert page.evaluate("cid === 'mapTwin' && mapFocus === 'x1' && s.current === 'x1'")
        assert page.evaluate("node('x1').title") == map12_n1_title
        assert "coach=mapTwin" in page.url and "node=x1" in page.url

        # A route-only removal leaves the plan and scope intact. Neither can
        # authorize the old selection, even when it was also the trace goal.
        page.get_by_label("搜索节点", exact=True).fill("节点11")
        page.locator('.mapMatches button[data-node="x11"]').click()
        stable_viewport(page, "x11")
        page.get_by_label("追踪先修", exact=True).click()
        assert page.evaluate("mapMode === 'trace' && mapFocus === 'x11'")
        ask_and_return_after(page, lambda: mutate_state(
            "mapTwin", lambda state: state["route"].remove("x11")
        ), "原选节点已移除")
        assert page.evaluate("!!node('x11') && !!s.scopes.x11 && !s.route.includes('x11')")
        assert page.evaluate("mapFocus === 'x1' && s.current === 'x1' && mapMode === 'near'")
        assert page.locator(".orbit.selected").get_attribute("data-node") == "x1"
        assert page.evaluate("new URLSearchParams(location.hash.slice(5)).get('node')") == "x1"
        recovered = stable_viewport(page, "x1")
        assert recovered["node"] == "x1", recovered
        assert not page.locator(".nodeDetailSheet").count() and not writes and not MODEL_CALLS
        page.goto(base + "/")
        page.locator(".inbox").wait_for()

        # Width, text scale, and rotation must not alter the selected/current split.
        open_map(page, "map12")
        for width, size in ((320, "125%"), (390, "125%"), (432, "125%")):
            page.set_viewport_size({"width": width, "height": 760})
            page.evaluate("size => document.documentElement.style.fontSize = size", size)
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), width
            assert page.evaluate("mapFocus === 'n1' && s.current === 'n1'")
        page.set_viewport_size({"width": 820, "height": 390})
        page.wait_for_timeout(60)
        assert page.evaluate("mapFocus === 'n1' && s.current === 'n1'")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
        assert not writes and not MODEL_CALLS
        assert not errors, errors
        (evidence / "layout-results.json").write_text(
            json.dumps(layout_evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        context.close()
        browser.close()


if __name__ == "__main__":
    model.decide = no_model
    with tempfile.TemporaryDirectory() as temp, socket.socket() as sock:
        os.environ["ATLAS_DB"] = str(Path(temp) / "beta29-map.db")
        sock.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        while not server.started:
            assert thread.is_alive()
            time.sleep(.05)
        try:
            stale = "--capture-stale" in sys.argv
            version = "--capture-version" in sys.argv
            run(
                f"http://127.0.0.1:{sock.getsockname()[1]}",
                EVIDENCE if stale or version else Path(temp) / "evidence",
                capture_stale=stale,
                capture_version=version,
            )
        finally:
            server.should_exit = True
            thread.join(timeout=5)
    print("Beta 29 map recovery checks passed")
