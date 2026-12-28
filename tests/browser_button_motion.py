"""Press, cancel, retry and settle using synthetic accounts and isolated media."""

import os
import socket
import tempfile
import threading
import time

import uvicorn
from playwright.sync_api import expect, sync_playwright
from atlas.web import app


def exercise(page, base, width):
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.set_default_timeout(10000)
    page.goto(base, timeout=30000)
    find = page.locator
    ink = find("body > .actionInk")
    reduced = width == 320
    # Simulate an in-flight failure, then a fresh login. No external services.
    find("[name=name]").fill("长中文测试同学")
    find("[name=password]").fill("synthetic-4321")
    page.evaluate("""() => {
      const request = window.fetch;
      window.loginCount = 0;
      window.fetch = (url, ...args) => {
        if (url !== "/api/auth/login") return request(url, ...args);
        window.loginCount++;
        return new Promise(resolve => {
          window.rejectLogin = () => resolve(new Response('{"detail":"请重新登录"}',{status:503}));
        });
      };
    }""")
    login = find(".login button.primary")
    login.click()
    expect(login).to_be_disabled()
    expect(login.locator(".actionWait")).to_have_count(1)
    login.evaluate("b => b.form.requestSubmit()")
    assert page.evaluate("loginCount") == 1
    page.evaluate("rejectLogin()")
    expect(login).to_be_enabled()
    expect(login.locator(".actionWait")).to_have_count(0)
    expect(find("#notice")).to_have_text("请重新登录")

    account = page.request.post(
        base + "/api/auth/register",
        data=dict(name="枫叶" + str(width), password="synthetic-4321"),
    ).json()
    for guide in ("lens", "data"):
        response = page.request.post(
            base + "/api/coaches",
            headers={"Authorization": "Bearer " + account["token"]},
            data=dict(guide=guide),
        )
        assert response.ok
    page.evaluate("token=>localStorage.setItem('atlasToken',token)", account["token"])
    page.reload()
    expect(find(".thread")).to_have_count(2)
    page.wait_for_timeout(650)
    # A press must not open the tool. A cancelled drag must leave no ink.
    timer = find(".toolRail button").first
    timer.scroll_into_view_if_needed()
    box = timer.bounding_box()
    x, y = box["x"] + 20, box["y"] + 20
    page.mouse.move(x, y)
    page.mouse.down()
    assert ink.count() == (0 if reduced else 1)
    expect(find(".clockLab")).to_have_count(0)
    page.mouse.move(x, y - 90, steps=3)
    expect(ink).to_have_count(0)
    page.mouse.up()
    expect(find(".clockLab")).to_have_count(0)
    timer.press("Enter")
    expect(find(".sheet")).to_have_count(1)
    find("[data-mins='10']").tap()
    expect(find("#elapsed")).to_have_text("10:00")
    button = find("#startClock")
    button.press("Space")
    expect(button).to_have_text("暂停")
    assert button.evaluate("b=>b.getAnimations().some(a=>a.effect.getKeyframes().some(k=>k.translate))") != reduced
    button.click()
    expect(button).to_have_text("继续")
    find(".sheet .ic").first.click()
    # Reorder by coach ID and check that cancelling delete keeps both rows.
    name = find(".thread .line strong").last.inner_text()
    find(".thread .ic").last.click()
    find(".choice[data-coach]:not(.danger)").click()
    expect(find(".thread.fixedThread strong")).to_have_text(name)
    expect(find(".thread strong").first).to_have_text(name)
    find(".thread .ic").first.click()
    find(".choice.danger").click()
    find(".removeRow button").first.click()
    expect(find(".thread")).to_have_count(2)
    find("nav [data-tab='1']").click()
    find(".guideTasks summary").click()
    option = find("[data-task]").first
    option.click()
    expect(option).to_have_attribute("aria-pressed", "true")
    second = find("[data-task]").nth(1)
    second.click()
    expect(find(".guideGrid .guideTile")).to_have_count(2)
    find(".guideTasks summary").click()
    expect(find(".chosenTopics button")).to_have_count(2)
    expect(find("#spotlight")).to_be_hidden()
    find(".guideTile .tileBody").first.click()
    find(".guidePage").wait_for()
    find("header button").first.click()
    expect(find(".chosenTopics button")).to_have_count(2)
    expect(find(".guideGrid .guideTile")).to_have_count(2)
    find(".chosenTopics button").last.click()
    expect(find(".guideGrid .guideTile")).to_have_count(1)
    find(".guideTasks summary").click()
    expect(option).to_have_attribute("aria-pressed", "true")
    option.click()
    expect(option).to_have_attribute("aria-pressed", "false")
    find("nav [data-tab='0']").click()
    find(".thread .row").first.click()
    find("#text").fill("这一段中文草稿在取消时不能丢。")
    mic = find('[aria-label="语音输入"]')
    page.evaluate("""() => {
      navigator.mediaDevices.getUserMedia = async () => {throw new Error("denied")};
    }""")
    mic.click()
    expect(find("#notice")).to_contain_text("麦克风")
    expect(find(".recordLive")).to_have_count(0)
    page.evaluate("""() => {
      window.stops = 0;
      navigator.mediaDevices.getUserMedia = async () => ({
        getTracks:()=>[{stop:()=>window.stops++}]
      });
      window.MediaRecorder = class {
        start(){ this.state = "recording" }
        stop(){ this.state = "inactive"; this.onstop() }
      };
    }""")
    mic.click()
    expect(find(".recordLive")).to_have_count(1)
    pulse = find(".recordLive i").evaluate("i=>getComputedStyle(i,'::after').animationName")
    assert pulse == ("none" if reduced else "voicePulse")
    find(".sheet .ic").first.click()
    page.wait_for_function("stops===1")
    expect(find("#text")).to_have_value("这一段中文草稿在取消时不能丢。")
    find('[aria-label="更多工具"]').click()
    page.wait_for_timeout(950)
    assert find(".uploadTools button").evaluate_all(
        "bs => bs.length>=3 && bs.every(b=>b.scrollWidth<=b.clientWidth+1 && b.offsetHeight>=44)"
    )
    expect(ink).to_have_count(0)
    assert not errors, errors
    print("Passed button interactions", width, flush=True)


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
