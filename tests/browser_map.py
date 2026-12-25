"""Isolated Chrome checks for map navigation and gestures. No model calls."""

import json
import os
import socket
import tempfile
import threading
import time

import uvicorn
from atlas import model
from atlas.api import db
from atlas.domain import Plan, blank, install
from atlas.web import app
from playwright.sync_api import sync_playwright


def seed():
    now = time.time()
    with db() as con:
        for count in (1, 3, 12, 40):
            nodes = []
            for i in range(count):
                if i == 0:
                    deps = []
                elif i in (1, 2):
                    deps = ["n0"]
                elif i == 3:
                    deps = ["n1", "n2"]
                elif i < 9:
                    deps = ["n0"]
                elif i == 9:
                    deps = ["n0", "n3", "n5"]
                else:
                    deps = [f"n{i - 1}", "n1"] if i == 10 else [f"n{i - 1}"]
                nodes.append(
                    {
                        "id": f"n{i}",
                        "title": f"节点{i} 阅读数据并解释不同来源之间的关系与变化",
                        "requires": deps,
                        "lesson": {
                            "objective": "独立说明数据之间的关系",
                            "steps": ["先检查数据来源"],
                            "criteria": ["说清比较的依据"],
                            "minutes": 5,
                        },
                    }
                )
            state = blank()
            install(state, Plan(goal="数据练习", stage="第一阶段", nodes=nodes))
            state.update(
                name=f"私教{count}",
                routine={"days": [1], "clock": "20:00", "minutes": 10},
            )
            state["done"] = ["n0"]
            state["current"] = "n1" if count > 1 else None
            state["history"] = [
                {
                    "id": f"h{i}",
                    "command": "talk",
                    "user": "先前的草稿",
                    "reply": "继续比较数据来源。",
                    "at": now - 300 + i,
                }
                for i in range(16)
            ]
            state["history"].append(
                {
                    "id": "passed",
                    "command": "submit",
                    "user": f"完成比较{count}",
                    "reply": "比较依据清楚。",
                    "at": now - 172800,
                    "node": "n0",
                    "scope": state["scopes"]["n0"],
                    "outcome": "pass",
                }
            )
            if count == 3:
                state["history"].append(
                    dict(
                        id="contrast",
                        command="talk",
                        user="我要做对照",
                        at=now,
                        reply="两个班起点相同吗？",
                        steps=["已根据作答调整练习"],
                        lab=dict(
                            kind="paper",
                            title="对照两组数据",
                            fields=["组别读数", "比较条件"],
                        ),
                    )
                )
            cid = f"map{count}"
            con.execute(
                "INSERT INTO coaches VALUES(?,?,?,?)",
                (cid, "地图测试", json.dumps(state, ensure_ascii=False), now),
            )
            key = state["current"] or "n0"
            body = {
                "node": key,
                "scope": state["scopes"][key],
                "exercise": None,
                "attempt": "passed" if key == "n0" else None,
                "title": nodes[int(key[1:])]["title"],
                "text": "来练这一项",
                "review": key == "n0",
            }
            con.execute(
                "INSERT INTO letters VALUES(?,?,?,?,?,?)",
                (cid, "2026-01-01", f"letter{count}", now, 1, json.dumps(body)),
            )


def run(page):
    errors, writes = [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("request", lambda r: writes.append(r.url) if r.method == "POST" else None)
    page.set_default_timeout(8000)
    page.goto("/")
    auth = page.request.post(
        "/api/auth/register", data={"name": "地图测试", "password": "isolated-test"}
    ).json()
    seed()
    page.evaluate("(t) => localStorage.setItem('atlasToken', t)", auth["token"])
    page.reload()
    page.locator(".inbox").wait_for()
    writes.clear()

    def enter(cid):
        page.evaluate("(id) => enter(id)", cid)

    def back():
        assert page.evaluate("backInAtlas()")

    # Old case-only results may omit review; they never unlock the main route.
    enter("map3")
    page.emulate_media(reduced_motion="no-preference")
    animation = page.evaluate("""() => {
      const original = s.history;
      const latest = {id:'animation-check', node:'n0', outcome:'pass'};
      const sparks = row => {
        s.history = [row];
        animatedMapCompletions.delete(cid);
        return graphView('n0', true).includes('class="unlockSpark"');
      };
      try {
        return {
          main: sparks(latest),
          review: sparks({...latest, review:true}),
          caseOnly: sparks({...latest, skill_result:{scope:'case_only', case:'points', result:'pass'}})
        };
      } finally {
        s.history = original;
        animatedMapCompletions.delete(cid);
      }
    }""")
    assert animation == {"main": True, "review": False, "caseOnly": False}, animation
    page.emulate_media(reduced_motion="reduce")

    # All sizes, including a completed stage and a wide, merged route.
    for count in (1, 3, 12, 40):
        enter(f"map{count}")
        page.evaluate("mapView(undefined, 'all')")
        assert page.locator(".orbit").count() == count
        assert page.locator(".orbit.selected strong").evaluate(
            'e => getComputedStyle(e).color === "rgb(255, 255, 255)"'
        )
        assert page.locator(".mapBar button").evaluate_all(
            "els=>els.every(b=>b.ariaLabel && b.offsetWidth>=48 && b.offsetHeight>=48)"
        )
        assert page.locator(".surface").evaluate("""el => {
          const r=el.getBoundingClientRect(), a=el.parentElement.getBoundingClientRect();
          return r.width <= a.width+1 && r.height <= a.height+1;
        }""")
        if count >= 12:
            assert page.locator(".edges > path").count() >= count
        for width in (320, 360, 390, 432):
            page.set_viewport_size({"width": width, "height": 820})
            assert page.locator(".atlasMap").evaluate(
                "el => el.scrollWidth <= el.clientWidth"
            ), (count, width)
            assert page.locator(".mapActions .primary").is_visible()
            primary = page.locator(".mapActions .primary")
            primary.scroll_into_view_if_needed()
            assert primary.evaluate("""el => {
              const r = el.getBoundingClientRect();
              const hit = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2);
              return hit === el || el.contains(hit);
            }"""), (count, width, "primary covered")
        if count == 1:
            assert page.get_by_text("阶段已完成").is_visible()
        page.get_by_label("搜索节点").fill("节点0")
        page.locator(".mapMatches button").first.click()
        assert page.locator(".orbit.selected").get_attribute("data-node") == "n0"
        page.get_by_role("button", name="学习路线").click()
        assert page.locator(".timeline .selected").get_attribute("data-node") == "n0"
        page.get_by_role("button", name="待巩固项").click()
        assert page.locator(".timeline .selected").count() == 1
        page.get_by_role("button", name="定位当前").first.click()
        back()

    # On a short phone a small branch should not need a navigator over its labels.
    page.set_viewport_size({"width": 320, "height": 640})
    enter("map3")
    page.locator(".notebook textarea").first.fill("82 分和 74 分")
    page.locator(".notebook textarea").last.fill("两组前测成绩")
    page.locator(".notebook button").click()
    draft = page.locator("#text").input_value()
    assert "82 分和 74 分" in draft and "两组前测成绩" in draft
    page.locator(".lessonBookmark").click()
    page.get_by_label("就此节点提问").click()
    assert page.locator("#text").get_attribute("data-topic") == "n1"
    assert draft in page.locator("#text").input_value()
    page.locator("#text").fill("换个问题")
    assert page.locator("#text").get_attribute("data-topic") is None
    page.locator("#text").fill("")
    page.evaluate("mapView('n0')")
    assert page.locator(".orbit.branch").count() == 2
    assert page.locator(".miniMap").is_hidden()
    assert page.locator(".orbit.branch strong").evaluate_all("""els => els.every(el => {
        const r = el.getBoundingClientRect(), graph = el.closest('.graph').getBoundingClientRect();
        const scale = new DOMMatrix(getComputedStyle(el.closest('.surface')).transform).a;
        return r.top >= graph.top && r.bottom <= graph.bottom &&
          parseFloat(getComputedStyle(el).fontSize) * scale >= 15.98;
    })""")
    back()
    page.set_viewport_size({"width": 390, "height": 820})

    # Real pointer drag and CDP touch events exercise the browser's pointer path.
    enter("map40")
    page.emulate_media(reduced_motion="no-preference")
    page.evaluate("mapView('n3')")
    before_trace = page.evaluate("JSON.stringify([s.revision,s.current,s.done])")
    page.get_by_label("追踪先修").click()
    assert page.locator(".orbit").count() == 4
    assert page.locator(".aircraft animateMotion").count() == 1
    page.get_by_label("放大", exact=True).click()
    assert page.locator(".surface").evaluate("el => el.getAnimations().length > 0")
    page.get_by_label("适应全图", exact=True).click()
    page.get_by_label("上一个节点").click()
    assert page.locator(".orbit.selected").get_attribute("data-node") in ("n1", "n2")
    # Selection is logical immediately; the viewport still animates into place.
    page.wait_for_function("""() => {
      const els = [...document.querySelectorAll('.orbit.branch')];
      return els.length === 2 && els.every(el => {
        const r = el.getBoundingClientRect(), a = el.closest('.graph').getBoundingClientRect();
        return r.left >= a.left && r.right <= a.right;
      });
    }""")
    page.get_by_label("下一个节点").click()
    assert page.locator(".orbit.selected").get_attribute("data-node") == "n3"
    assert before_trace == page.evaluate(
        "JSON.stringify([s.revision,s.current,s.done])"
    )
    page.get_by_label("暂停动效").click()
    page.get_by_label("退出追踪").click()
    assert not page.locator(".aircraft").count()
    page.get_by_label("放大", exact=True).click()
    assert page.locator(".surface").evaluate("el => el.getAnimations().length === 0")
    page.get_by_label("适应全图", exact=True).click()
    page.get_by_label("开启动效").click()
    page.emulate_media(reduced_motion="reduce")
    page.evaluate("mapView('n0')")
    page.get_by_label("追踪后续").click()
    assert page.locator(".orbit").count() == 40
    assert not page.locator(".aircraft").count()
    page.get_by_label("下一个节点").click()
    assert page.locator(".orbit.selected").get_attribute("data-node") != "n0"
    page.evaluate("mapView('n3', 'all')")
    page.set_viewport_size({"width": 390, "height": 820})
    page.locator(".surface.compact").wait_for()
    page.get_by_label("搜索节点").fill("节点3 ")
    page.locator(".mapMatches button").first.click()
    mini = page.locator(".miniMap")
    mini.wait_for()
    layer = page.locator(".surface")
    initial = layer.get_attribute("style")
    mini.click(position={"x": 15, "y": 42})
    assert layer.get_attribute("style") != initial
    assert page.locator(".orbit.selected").get_attribute("data-node") == "n3"
    page.get_by_role("button", name="适应全图", exact=True).click()
    assert mini.is_hidden()
    area = page.locator(".graph").bounding_box()
    x, y = area["x"] + 55, area["y"] + 30
    before = page.locator(".surface").get_attribute("style")
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + 35, y + 25, steps=5)
    page.mouse.up()
    assert page.locator(".surface").get_attribute("style") != before
    assert page.locator(".orbit.selected").get_attribute("data-node") == "n3"
    cdp = page.context.new_cdp_session(page)

    def touch(kind, points):
        cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": points})

    before = page.locator(".surface").get_attribute("style")
    touch("touchStart", [{"x": x, "y": y, "id": 1}, {"x": x + 45, "y": y, "id": 2}])
    touch("touchMove", [{"x": x - 15, "y": y, "id": 1}, {"x": x + 75, "y": y, "id": 2}])
    touch("touchEnd", [])
    assert page.locator(".surface").get_attribute("style") != before
    assert page.locator(".orbit.selected").get_attribute("data-node") == "n3"
    back()

    # Enlarged text and a short viewport, as when the keyboard occupies space.
    enter("map12")
    page.evaluate("mapView('n3', 'all')")
    page.set_viewport_size({"width": 320, "height": 480})
    page.evaluate("document.documentElement.style.fontSize = '24px'")
    page.get_by_label("搜索节点").fill("节点3")
    page.locator(".mapMatches button").first.click()
    assert page.locator(".atlasMap").evaluate("el => el.scrollWidth <= el.clientWidth")
    page.locator(".mapActions .primary").scroll_into_view_if_needed()
    assert page.locator(".mapActions .primary").evaluate("""el => {
      const r = el.getBoundingClientRect();
      return el.contains(document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2));
    }""")
    page.evaluate("document.documentElement.style.fontSize = ''")
    back()
    page.set_viewport_size({"width": 390, "height": 820})

    # Letter -> map -> Android bridge. Keep the actual selected File and draft.
    with page.expect_response(
        lambda response: (
            response.request.method == "GET"
            and response.url.endswith("/api/coaches/map12/letters")
        )
    ) as letter_history:
        enter("map12")
    assert letter_history.value.ok
    # The initial coach view has summary-only letters. Wait for the background
    # history request to hydrate this state before using its rebuilt controls.
    page.wait_for_function("""() => cid === 'map12' && s.mail?.some(letter =>
      letter.id === 'letter12' && typeof letter.replyable === 'boolean' &&
      typeof letter.answerable === 'boolean')""")
    field = page.get_by_label("消息", exact=True)
    field.fill("保留消息草稿")
    page.evaluate(
        """() => attach([new File(['内容'], '附件.txt', {type:'text/plain'})])"""
    )
    page.locator('.letter[data-letter="letter12"] .letterMore summary').click()
    link = page.locator('.letter[data-letter="letter12"] .mapEntry')
    link.scroll_into_view_if_needed()
    top = page.locator("main").evaluate("el => el.scrollTop")
    link.click()
    page.locator(".orbit.selected").wait_for()
    assert page.evaluate("cid") == "map12"
    assert page.locator(".orbit.selected").get_attribute("data-node") == "n1"
    back()
    assert field.input_value() == "保留消息草稿"
    assert page.locator(".upload").count() == 1
    assert abs(page.locator("main").evaluate("el => el.scrollTop") - top) < 4
    page.locator(".stage").click()
    page.locator(".orbit.selected").wait_for()
    page.locator(".mapMore").click()
    page.locator(".lessonPane").get_by_text("暂跳", exact=True).click()
    page.get_by_text("取消", exact=True).click()
    assert page.locator(".orbit.selected").get_attribute("data-node") == "n1"
    assert not writes
    back()
    assert field.input_value() == "保留消息草稿"
    assert page.locator(".upload").count() == 1

    # Calendar entry targets the selected coach, even with identical titles.
    page.evaluate("weekPlan()")
    link = page.locator('.sheet .mapEntry[data-map-coach="map3"]').first
    link.click()
    page.locator(".orbit.selected").wait_for()
    assert page.evaluate("cid") == "map3"
    assert page.locator(".orbit.selected").get_attribute("data-node") == "n0"
    page.get_by_label("返回", exact=True).click()
    assert page.locator(".sheet").is_visible()
    page.get_by_label("关闭", exact=True).click()
    assert field.input_value() == "保留消息草稿"
    assert page.locator(".upload").count() == 1

    # Exercise -> map -> return, retaining the attempt and upload.
    page.evaluate("""() => {
      s.exercise = {id:'exercise-test', node:'n1', kind:'explain',
        title:'解释数据', prompt:'解释变化', criteria:['给出依据'], items:[]};
      exercise();
    }""")
    answer = page.get_by_label("练习作答")
    answer.fill("未提交的回答")
    page.evaluate(
        """() => attach([new File(['作品'], '作答.txt', {type:'text/plain'})])"""
    )
    page.locator(".mapEntry").click()
    page.locator(".orbit.selected").wait_for()
    back()
    assert answer.input_value() == "未提交的回答"
    assert page.locator(".upload").count() == 1

    # Node detail sheet, network failure and changed scope remain recoverable.
    page.evaluate("nodeLesson('n1')")
    page.route("**/api/coaches/map12", lambda route: route.abort())
    page.locator(".sheet .mapEntry").click()
    page.get_by_text("无法打开地图，请检查网络后重试").wait_for()
    assert page.locator(".sheet").is_visible()
    page.unroute("**/api/coaches/map12")
    with db() as con:
        raw = con.execute("SELECT state FROM coaches WHERE id='map12'").fetchone()[0]
        state = json.loads(raw)
        state["scopes"]["n1"] = "changed-scope"
        con.execute("UPDATE coaches SET state=? WHERE id='map12'", (json.dumps(state),))
    page.locator(".sheet .mapEntry").click()
    page.get_by_text("节点版本已更新，原记录仍可查看。").wait_for()
    page.get_by_text("查看这位私教的当前地图").click()
    page.locator(".orbit.selected").wait_for()
    back()
    assert page.locator(".sheet .lessonPane").is_visible()
    page.get_by_label("关闭", exact=True).click()
    page.evaluate("archive('all')")
    page.get_by_label("搜索记录").fill("完成比较12")
    page.locator(".entryRow").first.click()
    page.locator(".journalPost .mapEntry").click()
    page.locator(".orbit.selected").wait_for()
    assert page.locator(".orbit.selected").get_attribute("data-node") == "n0"
    back()
    assert page.locator(".journalPost").is_visible()
    page.get_by_label("返回", exact=True).click()
    assert page.get_by_label("搜索记录").input_value() == "完成比较12"

    # A single answer should point to a lesson, not a different coach with
    # the same node ID. Exercise the source -> chat -> map path as well.
    page.evaluate("growth()")
    page.locator(".compareLine").first.click()
    page.get_by_text("只有一次作答，暂时无法判断变化。", exact=True).wait_for()
    assert page.locator("#twoAttempts article").count() == 1
    page.get_by_text("查看下次练习", exact=True).click()
    page.locator(".lessonPane").wait_for()
    page.get_by_label("关闭", exact=True).click()
    enter("map12")
    page.evaluate("""() => {
      s.learning.n0.gaps = [{title:'比较依据',source:'passed'}];
      s.learning.n3 = {gaps:[{title:'单位换算',source:'passed'}]};
      openCurrentMap();
    }""")
    locate = page.get_by_role("button", name="待巩固项")
    locate.click()
    assert page.locator(".orbit.selected").get_attribute("data-node") == "n0"
    locate.click()
    assert page.locator(".orbit.selected").get_attribute("data-node") == "n3"
    locate.click()
    page.locator(".mapMore").click()
    page.locator(".mapGap").click()
    page.locator(".stage").click()
    page.locator(".orbit.selected").wait_for()
    back()
    assert not writes, writes
    assert not errors, errors


if __name__ == "__main__":

    def no_model(*args, **kwargs):
        raise AssertionError("Map navigation must not call the model")

    model.decide = no_model
    with tempfile.TemporaryDirectory() as work, socket.socket() as sock:
        os.environ["ATLAS_DB"] = work + "/map.db"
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
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(
                    channel="chrome", args=["--mute-audio"]
                )
                context = browser.new_context(
                    base_url=f"http://127.0.0.1:{sock.getsockname()[1]}",
                    viewport={"width": 390, "height": 820},
                    has_touch=True,
                    reduced_motion="reduce",
                )
                run(context.new_page())
                browser.close()
        finally:
            server.should_exit = True
            thread.join(timeout=5)
    print("Browser map passed")
