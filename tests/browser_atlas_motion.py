"""Exercise native controls and drag alternatives without account data or inference."""

import os
import socket
import tempfile
import threading
import time

import uvicorn
from playwright.sync_api import expect, sync_playwright
from atlas.web import app


def drag(page, selector, dx=0, dy=0):
    box = page.locator(selector).bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    if page.viewport_size["width"] == 390:
        session = page.context.new_cdp_session(page)
        for i in range(10):
            session.send("Input.dispatchTouchEvent", {
                "type": "touchMove" if i else "touchStart",
                "touchPoints": [{"x": x + i * dx / 9, "y": y + i * dy / 9}],
            })
        session.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
        session.detach()
        return
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + dx, y + dy, steps=9)
    page.mouse.up()


def exercise(page, base, width):
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.set_default_timeout(7000)
    page.set_default_navigation_timeout(30000)
    page.goto(base)
    page.locator(".login .field button").click()
    expect(page.locator("[name=password]")).to_have_attribute("type", "text")
    page.locator(".login .field button").click()
    expect(page.locator("[name=password]")).to_have_attribute("type", "password")
    token = page.request.post(
        base + "/api/auth/register",
        data=dict(name="风筝" + str(width), password="synthetic-4321"),
    ).json()["token"]
    auth = {"Authorization": "Bearer " + token}
    coach = page.request.post(
        base + "/api/coaches", headers=auth, data=dict(guide="lens")
    ).json()
    path = base + "/api/coaches/" + coach["id"]
    before = page.request.get(path, headers=auth).json()
    page.evaluate("token=>localStorage.setItem('atlasToken',token)", token)
    page.reload()
    page.locator(".thread").first.wait_for()
    expect(page.locator(".atlasNav button")).to_have_count(5)
    timing = page.evaluate("""() => {
      return [1,4].map(x => {
        document.querySelector(".atlasNav").dataset.position = String(x);
        document.querySelector(".atlasNav .on").dataset.tab = "3";
        page("<header></header><main></main>", Island.nav(0));
        return ["header","main"].map(sel => document.querySelector(sel).getAnimations()
          .find(a=>a instanceof Animation && !(a instanceof CSSAnimation))?.effect.getTiming().duration || 0);
      });
    }""")
    assert timing == ([[0,0],[0,0]] if width == 320 else [[226,226],[322,322]]), timing
    page.reload()
    page.locator(".thread").first.wait_for()
    drag(page, ".atlasNav", dx=width * 0.33)
    expect(page.locator(".atlasNav .on")).to_have_attribute("data-tab", "3")
    page.locator('nav [data-tab="4"]').click()
    expect(page.locator(".shelfCard")).to_have_count(1)
    expect(page.locator(".stepPath .dropPin")).to_have_count(1)
    page.locator(".shelfTabs button").last.click()
    expect(page.locator(".shelfCard")).to_have_count(0)
    page.locator(".shelfTabs button").first.click()
    search = page.locator(".mapFind input")
    search.fill("没有命中的中文目标")
    expect(page.locator(".shelfCard")).to_have_count(0)
    search.fill(before["name"])
    page.locator(".shelfCard").click()
    fold = page.locator(".dockFold")
    expect(fold).to_have_attribute("aria-expanded", "true")
    graph = page.locator(".graph")
    previous_height = graph.bounding_box()["height"]
    fold.click()
    page.wait_for_timeout(480)
    expect(page.locator(".mapDockContent")).to_be_hidden()
    expect(page.locator(".mapActions .primary")).to_be_hidden()
    assert graph.bounding_box()["height"] > previous_height + 45
    page.locator(".orbit:not(.selected)").first.click()
    expect(fold).to_have_attribute("aria-expanded", "false")
    selected = fold.inner_text()
    drag(page, ".dockFold", dy=-75)
    expect(fold).to_have_attribute("aria-expanded", "true")
    expect(page.locator(".dockTitle h3")).to_have_text(selected)
    assert page.locator(".mapActions").evaluate("el=>el.scrollWidth<=el.clientWidth+1")
    page.locator(".mapScreen header button").first.click()
    expect(search).to_have_value(before["name"])
    for tab in [2, 3, 4, 0, 1]:
        page.locator(f'nav [data-tab="{tab}"]').click()
        expect(page.locator(".atlasNav .on")).to_have_attribute("data-tab", str(tab))
        # Content scrolls behind the islands. Outside the painted controls the
        # list must remain reachable, including the last row on a short phone.
        page.wait_for_function("""()=> {
            const nav=document.querySelector('.atlasNav'), main=document.querySelector('main');
            const bar=nav.getBoundingClientRect(), bounds=main.getBoundingClientRect();
            const hit=document.elementFromPoint(bounds.left+3,bar.top+bar.height/2);
            return bounds.bottom>=bar.bottom && main.contains(hit) &&
                   parseFloat(getComputedStyle(main).paddingBottom)>=bounds.bottom-bar.top;
        }""")
        overflow = page.evaluate("""[...document.querySelectorAll('#app,main,nav')].map(
            el=>[el.tagName, el.scrollWidth-el.clientWidth]).filter(item=>item[1]>1)""")
        assert not overflow, (width, tab, overflow)
    page.locator("main").evaluate("main=>main.scrollTop=main.scrollHeight")
    last=page.locator(".guideTile").last.bounding_box()
    assert last["y"]+last["height"] <= page.locator(".atlasNav").bounding_box()["y"]
    page.locator("main").evaluate("main=>main.scrollTop=0")
    caption = page.locator(".arcOpen")
    first = caption.text_content()
    drag(page, ".arcRail", dx=-97)
    expect(caption).not_to_have_text(first)
    second = caption.text_content()
    caption.press("ArrowLeft")
    expect(caption).to_have_text(first)
    page.locator('[aria-label="下一位教练"]').click()
    expect(caption).to_have_text(second)
    caption.click()
    page.locator(".guidePage").wait_for()
    page.locator("header button").first.click()
    expect(caption).to_have_text(second)
    page.locator("#guideQuery").fill("尤克里里")
    expect(page.locator(".coachStage")).to_be_hidden()
    expect(page.locator("#spotlight")).to_be_hidden()
    expect(page.locator(".guideTile")).to_have_count(1)
    page.locator("#guideQuery").fill("")
    expect(page.locator("#spotlight")).to_be_visible()
    expect(caption).to_be_visible()
    page.locator('nav [data-tab="0"]').click()
    page.locator(".thread .row").first.click()
    page.locator("#text").focus()
    session = page.context.new_cdp_session(page)
    session.send("Input.imeSetComposition", {
        "text": "gou tu", "selectionStart": 6, "selectionEnd": 6,
    })
    session.send("Input.insertText", {"text": "构图"})
    session.detach()
    expect(page.locator("#text")).to_have_value("构图")
    draft = "这张照片背景太杂，能帮我看看吗？\n" * 6
    page.locator("#text").fill(draft)
    tools = page.locator('[aria-label="更多工具"]')
    tools.click()
    page.wait_for_timeout(460)
    drag(page, ".sheetGrip", dy=156)
    expect(page.locator(".sheet")).to_have_count(0)
    tools.click()
    page.locator(".sheet .ic").first.press("Escape")
    expect(page.locator(".sheet")).to_have_count(0)
    expect(page.locator("#text")).to_have_value(draft)
    page.locator(".lessonBookmark").click()
    title = page.locator(".mapDock h3")
    current = title.text_content()
    expect(page.locator(".routeStepper button").first).to_be_disabled()
    drag(page, ".dockTitle", dx=-98)
    expect(title).not_to_have_text(current)
    page.locator(".routeStepper button").first.click()
    expect(title).to_have_text(current)
    page.locator(".mapScreen header button").first.click()
    expect(page.locator("#text")).to_have_value(draft)
    state = page.request.get(path, headers=auth).json()
    assert state["current"] == before["current"] and not state["done"]
    assert not errors, errors
    print("Passed", width, flush=True)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as work, socket.socket() as sock:
        os.environ["ATLAS_DB"] = work + "/motion.db"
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
                browser = p.chromium.launch(channel="chrome", args=["--mute-audio"])
                for width in (320, 390, 430):
                    page = browser.new_page(
                        viewport=dict(width=width, height=740 if width == 320 else 844),
                        reduced_motion="reduce" if width == 320 else "no-preference",
                        is_mobile=True,
                        has_touch=True,
                    )
                    exercise(page, "http://127.0.0.1:" + str(sock.getsockname()[1]), width)
                    page.close()
                browser.close()
        finally:
            server.should_exit = True
            thread.join(timeout=5)
