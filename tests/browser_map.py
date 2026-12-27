"""Isolated Chrome checks for map navigation and gestures. No model calls."""

import base64
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import threading
import time

import uvicorn
from atlas import model
from atlas.api import db
from atlas.domain import Plan, blank, install
from atlas.web import app
from playwright.sync_api import sync_playwright


def capture_evidence(page):
    """Optional synthetic Chrome screenshots and a CDP screen recording."""
    target = Path(__file__).resolve().parents[1] / "docs/mobile/issue17-map"
    target.mkdir(parents=True, exist_ok=True)
    page.evaluate("enter('map12')")
    page.locator(".stage").click()
    page.locator(".orbit.selected").wait_for()
    page.wait_for_timeout(350)
    page.screenshot(path=str(target / "after-local.png"))
    cdp = page.context.new_cdp_session(page)
    with tempfile.TemporaryDirectory() as temp:
        frames = []

        def frame(event):
            path = Path(temp) / f"frame-{len(frames):04d}.jpg"
            path.write_bytes(base64.b64decode(event["data"]))
            frames.append((path, time.monotonic()))
            cdp.send("Page.screencastFrameAck", {"sessionId": event["sessionId"]})

        cdp.on("Page.screencastFrame", frame)
        cdp.send("Page.startScreencast", {"format": "jpeg", "quality": 85, "everyNthFrame": 1})
        page.wait_for_timeout(450)
        page.get_by_label("搜索节点").fill("节点3 ")
        page.locator(".mapMatches button").first.click()
        page.wait_for_timeout(350)
        page.locator(".mapSwitch").click()
        page.wait_for_timeout(350)
        page.screenshot(path=str(target / "after-all.png"))
        page.get_by_label("适应全图", exact=True).click()
        page.wait_for_timeout(350)
        page.screenshot(path=str(target / "after-fit.png"))
        page.get_by_label("定位当前").click()
        page.wait_for_timeout(350)
        page.get_by_role("button", name="学习路线").click()
        page.wait_for_timeout(350)
        page.get_by_label("返回", exact=True).click()
        page.wait_for_timeout(350)
        cdp.send("Page.stopScreencast")
        cdp.detach()
        if not frames:
            raise RuntimeError("Chrome did not produce screen recording frames")
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            raise RuntimeError("ffmpeg is required to encode the screen recording")
        lines = []
        for i, (path, stamp) in enumerate(frames):
            duration = max(.04, frames[i + 1][1] - stamp) if i + 1 < len(frames) else .5
            lines.extend([f"file '{path.as_posix()}'", f"duration {duration:.3f}"])
        lines.append(f"file '{frames[-1][0].as_posix()}'")
        manifest = Path(temp) / "frames.txt"
        manifest.write_text("\n".join(lines), encoding="utf-8")
        subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
                        "-i", str(manifest), "-vf", "fps=15,format=yuv420p", "-c:v", "libvpx-vp9",
                        str(target / "map-navigation.webm")], check=True)


def capture_mail_evidence(page, phase):
    """Capture the same synthetic long-title map before and after the changes."""
    target = Path(__file__).resolve().parents[1] / "docs/mobile/issue17-mail-map"
    target.mkdir(parents=True, exist_ok=True)
    page.evaluate("enter('map80')")
    page.locator(".stage").click()
    page.locator(".mapScreen .orbit.selected").wait_for()
    page.evaluate("mapView('n30', 'near', true)")
    page.wait_for_function("mapFocus === 'n30' && document.querySelector('.mapDock h3')?.textContent.startsWith('节点30 ')")
    for width in (320, 390):
        page.set_viewport_size({"width": width, "height": 820})
        page.wait_for_timeout(450)
        page.screenshot(path=str(target / f"{phase}-{width}.png"))
    if phase != "after":
        return
    page.emulate_media(reduced_motion="no-preference")
    cdp = page.context.new_cdp_session(page)
    with tempfile.TemporaryDirectory() as temp:
        frames = []

        def frame(event):
            path = Path(temp) / f"frame-{len(frames):04d}.jpg"
            path.write_bytes(base64.b64decode(event["data"]))
            frames.append((path, time.monotonic()))
            cdp.send("Page.screencastFrameAck", {"sessionId": event["sessionId"]})

        cdp.on("Page.screencastFrame", frame)
        cdp.send("Page.startScreencast", {"format": "jpeg", "quality": 85, "everyNthFrame": 1})
        page.wait_for_timeout(400)
        page.get_by_label("定位当前").click()
        page.wait_for_timeout(400)
        page.locator(".mapSwitch").click()
        page.wait_for_timeout(400)
        page.get_by_label("适应全图", exact=True).click()
        page.wait_for_timeout(400)
        page.get_by_label("定位当前").click()
        page.wait_for_timeout(400)
        page.get_by_role("button", name="学习路线").click()
        page.wait_for_timeout(400)
        page.get_by_label("返回", exact=True).click()
        page.wait_for_timeout(400)
        cdp.send("Page.stopScreencast")
        cdp.detach()
        if not frames or not shutil.which("ffmpeg"):
            raise RuntimeError("Chrome frames and ffmpeg are required for the map recording")
        lines = []
        for i, (path, stamp) in enumerate(frames):
            duration = max(.04, frames[i + 1][1] - stamp) if i + 1 < len(frames) else .5
            lines.extend([f"file '{path.as_posix()}'", f"duration {duration:.3f}"])
        lines.append(f"file '{frames[-1][0].as_posix()}'")
        manifest = Path(temp) / "frames.txt"
        manifest.write_text("\n".join(lines), encoding="utf-8")
        subprocess.run([shutil.which("ffmpeg"), "-y", "-loglevel", "error", "-f", "concat",
                        "-safe", "0", "-i", str(manifest), "-vf", "fps=15,format=yuv420p",
                        "-c:v", "libvpx-vp9", str(target / "map-motion.webm")], check=True)
    page.emulate_media(reduced_motion="reduce")


def seed():
    now = time.time()
    with db() as con:
        for count in (1, 3, 12, 40, 80):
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
                        "title": (f"节点{i} 阅读数据并解释不同来源之间的关系与变化"
                                  + ("核对单位与比较条件并说明限制" * 4 if i == 30 else "")),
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
    errors, writes, failures = [], [], []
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
    if os.environ.get("ATLAS_MAP_EVIDENCE") == "1":
        capture_evidence(page)
    if os.environ.get("ATLAS_MAP_MAIL_EVIDENCE") in ("before", "after"):
        capture_mail_evidence(page, os.environ["ATLAS_MAP_MAIL_EVIDENCE"])
        if os.environ.get("ATLAS_MAP_MAIL_EVIDENCE_ONLY") == "1":
            return
    writes.clear()

    def enter(cid):
        page.evaluate("(id) => enter(id)", cid)

    def back():
        assert page.evaluate("backInAtlas()")

    # Old case-only results may omit review; they never unlock the main route.
    enter("map3")
    # Content symbols are stable across status changes and missing fields.
    visuals = page.evaluate("""() => {
      const n=node('n1'), old={title:n.title, lesson:n.lesson}, guide=s.guide;
      const done=[...s.done], current=s.current;
      try {
        const symbol=(title, lesson, g) => {
          n.title=title; n.lesson=lesson; s.guide=g; return glyph('n1');
        };
        const values=[
          symbol('四拍节奏',null,'data'), symbol('换弦练习',null,'uke'),
          symbol('读图比较读数',null,'paper'), symbol('单位错误',null,'paper'),
          symbol('论据与结论',null,'pitch'), symbol('循环执行',null,'data'),
          symbol('陌生主题',null,null), symbol('陌生主题',{method:'isolate_variable'},null),
          symbol('陌生主题',null,'uke'), symbol('函数与变量',null,'uke'),
          symbol('控制变量实验',null,'data')
        ];
        n.title='四拍节奏'; n.lesson=null;
        const before=glyph('n1');
        s.done.push('n1'); s.current=null;
        return {values, before, after:glyph('n1'), svg:icon(glyph('n1')).includes('<path')};
      } finally {
        Object.assign(n,old); s.guide=guide; s.done=done; s.current=current;
      }
    }""")
    family = page.evaluate("mapGlyphs")
    assert len(family) == len(set(family)) == 10
    assert visuals["before"] in family
    assert visuals["values"] == [visuals["before"]] * 11, visuals
    assert visuals["after"] == visuals["before"] and visuals["svg"], visuals
    assert page.evaluate("""() => {
      const key=glyph('unseen_future_course_node');
      return mapGlyphs.includes(key) && !icon(key).includes('undefined') &&
        glyph(null)==='mapUnit' && glyph('')==='mapUnit';
    }""")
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

    # Discrete transitions use the new durations. Retargeting cancels the old
    # glide, while the OS and the manual switch settle immediately.
    enter("map40")
    page.locator(".stage").click()
    page.locator(".mapScreen .orbit.selected").wait_for()
    page.emulate_media(reduced_motion="no-preference")
    page.locator(".mapSwitch").click()
    assert page.locator(".graph").evaluate(
        "el => el.getAnimations().some(a => a.effect.getTiming().duration === 234)"
    )
    page.get_by_label("适应全图", exact=True).click()
    assert page.locator(".surface").evaluate(
        "el => el.getAnimations().some(a => a.effect.getTiming().duration === 294)"
    )
    retarget = page.evaluate("""() => {
      mapLocate('n39');
      const surface=document.querySelector('.surface'), old=surface.getAnimations()[0];
      mapLocate('n39');
      const same=surface.getAnimations()[0] === old;
      mapLocate('n1');
      const next=surface.getAnimations()[0];
      return [!!old, same, old?.playState, next?.effect.getTiming().duration,
        mapFocus, new URLSearchParams(location.hash.slice(5)).get('node'),
        document.querySelector('.mapDockText')?.getAnimations()[0]?.effect.getTiming().duration];
    }""")
    assert retarget == [True, True, "idle", 294, "n1", "n1", 210], retarget
    page.wait_for_function("!document.querySelector('.surface').getAnimations().length")
    page.get_by_label("放大", exact=True).click()
    assert page.locator(".surface").evaluate(
        "el => el.getAnimations().some(a => a.effect.getTiming().duration === 245)"
    )
    page.evaluate("mapLocate('n39')")
    canvas = page.locator(".graph").bounding_box()
    page.mouse.move(canvas["x"] + 5, canvas["y"] + 5)
    page.mouse.down()
    assert page.locator(".surface").evaluate("el => !el.getAnimations().length")
    before_drag = page.locator(".surface").get_attribute("style")
    page.mouse.move(canvas["x"] + 30, canvas["y"] + 25)
    assert page.locator(".surface").get_attribute("style") != before_drag
    assert page.locator(".surface").evaluate("el => !el.getAnimations().length")
    page.mouse.up()
    assert page.locator(".orbit.selected").get_attribute("data-node") == "n39"
    page.evaluate("mapLocate('n1')")
    page.emulate_media(reduced_motion="reduce")
    page.wait_for_function("!document.querySelector('.surface').getAnimations().length")
    assert page.locator(".orbit.selected").get_attribute("data-node") == "n1"
    page.emulate_media(reduced_motion="no-preference")
    page.get_by_label("暂停动效").click()
    page.evaluate("mapLocate('n1')")
    assert page.locator(".surface").evaluate("el => !el.getAnimations().length")
    assert page.locator(".mapDockText").evaluate("el => !el.getAnimations().length")
    page.get_by_label("开启动效").click()
    page.emulate_media(reduced_motion="reduce")
    guide = page.get_by_label("地图操作说明")
    guide.click()
    assert page.locator(".mapGuide").evaluate("el => el.open")
    assert page.locator(".mapGuide p").is_visible()
    assert page.locator(".mapGuide p").evaluate(
        "el => parseFloat(getComputedStyle(el).fontSize) >= 16"
    )
    guide.press("Enter")
    assert not page.locator(".mapGuide").evaluate("el => el.open")
    assert page.locator(".mapMeta [data-status]").is_visible()
    assert page.locator(".mapActions .primary").is_visible()
    back()

    # Selecting a long title resizes the dock; the canvas must not jump back to
    # the node that was selected when its ResizeObserver was first installed.
    enter("map80")
    page.evaluate("openCurrentMap()")
    page.locator(".atlasMap").wait_for()
    page.emulate_media(reduced_motion="no-preference")
    page.evaluate("node('n30').title = '节点30 ' + '核对不同来源和不同时间窗之间的比较依据。'.repeat(3); mapView('n1','all')")
    page.get_by_label("搜索节点").fill("节点30")
    page.locator(".mapMatches button").first.click()
    page.wait_for_timeout(350)
    for height in (820, 760):
        page.set_viewport_size({"width": 390, "height": height})
        page.wait_for_timeout(50)
        assert page.locator(".orbit.selected").get_attribute("data-node") == "n30"
        assert page.locator(".orbit.selected .mapBadge").evaluate("""el => {
          const r=el.getBoundingClientRect(), a=el.closest('.graph').getBoundingClientRect();
          return r.left+r.width/2>=a.left && r.left+r.width/2<=a.right &&
            r.top+r.height/2>=a.top && r.top+r.height/2<=a.bottom;
        }"""), "Resizing the summary lost the selected node"
    back()
    page.set_viewport_size({"width": 390, "height": 820})
    page.emulate_media(reduced_motion="reduce")

    # All sizes, including a completed stage and a wide, merged route.
    for count in (1, 3, 12, 40, 80):
        enter(f"map{count}")
        if count == 12:
            page.get_by_label("知识地图", exact=False).first.click()
            page.locator(".atlasMap").wait_for()
        page.evaluate("mapView(undefined, 'all')")
        # Overview opens at a readable scale. Fit is an explicit action.
        page.get_by_label("适应全图", exact=True).click()
        assert page.locator(".orbit").count() == count
        if count >= 3:
            assert page.evaluate("new Set(s.route.map(glyph)).size") > 1
        assert page.locator(".orbit.selected strong").evaluate(
            'e => getComputedStyle(e).color === "rgb(40, 39, 42)"'
        ), page.locator(".orbit.selected strong").evaluate("""e => [
          getComputedStyle(e).color, getComputedStyle(e.parentElement).color, e.outerHTML,
          e.closest('.atlasMap').className]""")
        assert page.locator(".mapBar button").evaluate_all(
            "els=>els.every(b=>b.ariaLabel && b.offsetWidth>=44 && b.offsetHeight>=44)"
        )
        assert page.locator(".surface").evaluate("""el => {
          const r=el.getBoundingClientRect(), a=el.parentElement.getBoundingClientRect();
          return r.width <= a.width+1 && r.height <= a.height+1;
        }""")
        if count >= 12:
            assert page.locator(".edges > path").count() >= count
            # Includes the diamond and the long edge n0 -> n9.
            assert page.evaluate("""() => {
              const l = layout(mapFocus, true);
              const expected = s.route.reduce((n, id) => n + node(id).requires.filter(p => l.points.has(p)).length, 0);
              const points = [...l.points.values()];
              const overlap = points.some((a,i) => points.slice(i+1).some(b =>
                a.x-a.nw/2 < b.x+b.nw/2 && b.x-b.nw/2 < a.x+a.nw/2 &&
                a.y < b.y+b.height && b.y < a.y+a.height));
              return !overlap && document.querySelectorAll('.edges > path').length === expected;
            }""")
        if count == 12:
            # An overview tap resolves to the nearest badge within 22 CSS px.
            point = page.locator('.orbit[data-node="n3"] .mapBadge').evaluate("""el => {
              const r=el.getBoundingClientRect(); return {x:r.left+r.width/2+18,y:r.top+r.height/2};
            }""")
            page.mouse.click(point["x"], point["y"])
            assert page.locator(".orbit.selected").get_attribute("data-node") == "n3"
            assert page.locator(".mapDock h3").inner_text().startswith("节点3 ")
            assert page.evaluate("new URLSearchParams(location.hash.slice(5)).get('node')") == "n3"
            # A node keeps its symbol across local/full view and hard reload.
            def node_symbols():
                return dict(page.locator(".orbit").evaluate_all("""els=>els.map(el=>[
                  el.dataset.node,el.querySelector('.mapSymbol path').getAttribute('d')])"""))

            symbols_before = node_symbols()
            page.get_by_role("button", name="局部地图", exact=True).click()
            assert all(symbols_before[k] == v for k, v in node_symbols().items())
            page.get_by_role("button", name="看全图", exact=True).click()
            assert node_symbols() == symbols_before
            page.reload()
            page.locator(".atlasMap").wait_for()
            assert page.locator(".orbit.selected").get_attribute("data-node") == "n3"
            assert all(symbols_before[k] == v for k, v in node_symbols().items())
            page.get_by_role("button", name="看全图", exact=True).click()
            assert node_symbols() == symbols_before
            # Five state badges change independently of each node's symbol.
            states = page.evaluate("""() => {
              const old=[s.current,s.done,s.skipped];
              const originals=new Map(s.route.map(id=>[id,paths[glyph(id)]]));
              try {
                s.current='n1'; s.done=['n0']; s.skipped=['n2'];
                const dom=document.createElement('div'); dom.innerHTML=graphView('n1',true);
                const get=id=>dom.querySelector('.orbit[data-node="'+id+'"]');
                return {
                  labels:['n0','n1','n2','n4','n3'].map(id=>get(id).querySelector('.nodeState').textContent),
                  symbols:[...dom.querySelectorAll('.mapSymbol')].map(e=>e.innerHTML),
                  stable:[...dom.querySelectorAll('.orbit')].every(el=>
                    el.querySelector('.mapSymbol path').getAttribute('d')===originals.get(el.dataset.node)),
                  selected:get('n1').getAttribute('aria-pressed')
                };
              } finally { [s.current,s.done,s.skipped]=old; }
            }""")
            assert [x.split(" · ")[0] for x in states["labels"]] == [
                "已通过", "正在练", "暂跳", "可开始", "待解锁"
            ], states["labels"]
            assert len(set(states["symbols"])) > 1
            assert states["stable"] and states["selected"] == "true"
            legacy = page.evaluate("""() => {
              const n=node('n3'), requires=n.requires;
              try {
                delete n.requires;
                return {status:statusOf('n3'), visible:graphView('n3',true).includes('data-node="n3"')};
              } finally { n.requires=requires; }
            }""")
            assert legacy == {"status": "待解锁", "visible": True}, legacy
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
        page.evaluate("window.mapTestSurface = document.querySelector('.surface')")
        page.locator(".mapMatches button").first.click()
        assert page.locator(".orbit.selected").get_attribute("data-node") == "n0"
        assert page.evaluate("window.mapTestSurface === document.querySelector('.surface')")
        page.get_by_role("button", name="学习路线").click()
        assert page.locator(".timeline .selected").get_attribute("data-node") == "n0"
        page.get_by_role("button", name="待巩固项").click()
        assert page.locator(".timeline .selected").count() == 1
        page.get_by_role("button", name="定位当前").first.click()
        back()

    # Each branch remains readable on a short phone.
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
    for key in ("节点1", "节点2"):
        page.get_by_label("搜索节点").fill(key)
        page.locator(".mapMatches button").first.click()
        page.wait_for_function("""() => {
          const el=document.querySelector('.orbit.selected strong');
          if (!el) return false;
          const r=el.getBoundingClientRect(), g=el.closest('.graph').getBoundingClientRect();
          const scale=new DOMMatrix(getComputedStyle(el.closest('.surface')).transform).a;
          return r.top>=g.top-1 && r.bottom<=g.bottom+1 && parseFloat(getComputedStyle(el).fontSize)*scale>=15.98;
        }""")
    back()
    page.set_viewport_size({"width": 390, "height": 820})

    # Real pointer drag and CDP touch events exercise the browser's pointer path.
    enter("map40")
    page.emulate_media(reduced_motion="no-preference")
    page.evaluate("mapView('n3')")
    before_trace = page.evaluate("JSON.stringify([s.revision,s.current,s.done])")
    page.get_by_label("追踪先修").click()
    assert page.locator(".orbit").count() == 4
    assert page.locator(".edges > path.linked").count() == 4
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
    page.get_by_label("适应全图", exact=True).click()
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

    page.get_by_label("适应全图", exact=True).click()
    page.wait_for_function("document.querySelector('.surface').getAnimations().length === 0")
    x, y = area["x"] + area["width"] / 2 + 65, area["y"] + area["height"] / 2 + 40
    def viewport():
        return page.locator(".surface").evaluate("""el => {
          const m = new DOMMatrix(getComputedStyle(el).transform), r = el.getBoundingClientRect();
          const cs=getComputedStyle(el);
          return {scale:m.a, x:r.left, y:r.top, matrix:cs.transform, origin:cs.transformOrigin,
            size:[el.offsetWidth,el.offsetHeight], scroll:[el.parentElement.scrollLeft,el.parentElement.scrollTop],
            style:el.style.transform};
        }""")
    before = viewport()
    page.evaluate("""() => {
      window.mapTouchLog=[];
      const g=document.querySelector('.graph');
      for (const kind of ['pointerdown','pointermove','pointerup','pointercancel'])
        g.addEventListener(kind,e=>mapTouchLog.push([kind,e.pointerId,e.clientX,e.clientY,
          g.getBoundingClientRect().toJSON(),document.querySelector('.surface').style.transform]),true);
    }""")
    touch("touchStart", [{"x": x - 20, "y": y, "id": 1}, {"x": x + 20, "y": y, "id": 2}])
    touch("touchMove", [{"x": x - 40, "y": y, "id": 1}, {"x": x + 40, "y": y, "id": 2}])
    touch("touchEnd", [])
    after = viewport()
    assert after["scale"] > before["scale"] * 1.5
    assert abs(after["x"] + (x - before["x"]) * after["scale"] / before["scale"] - x) < 3, (before, after, x, y, page.evaluate("mapTouchLog"))
    assert abs(after["y"] + (y - before["y"]) * after["scale"] / before["scale"] - y) < 3, (before, after, x, y, page.evaluate("mapTouchLog"))
    assert page.locator(".orbit.selected").get_attribute("data-node") == "n3"
    page.get_by_label("定位当前").click()
    selected = page.locator(".orbit.selected")
    selected.wait_for()
    page.wait_for_timeout(300)
    box = selected.bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + 25, y + 15, steps=5)
    page.mouse.up()
    assert selected.get_attribute("data-node") == "n1"
    assert not page.locator(".sheet").count()
    back()

    # Enlarged text and a short viewport, as when the keyboard occupies space.
    enter("map12")
    page.evaluate("mapView('n3', 'all')")
    page.evaluate("document.documentElement.style.fontSize = '20px'")
    for width in (320, 360, 390, 432):
        page.set_viewport_size({"width": width, "height": 480})
        page.get_by_label("搜索节点").fill("节点3")
        page.locator(".mapMatches button").first.click()
        assert page.locator(".atlasMap").evaluate("el => el.scrollWidth <= el.clientWidth"), width
        page.locator(".mapActions .primary").scroll_into_view_if_needed()
        assert page.locator(".mapActions .primary").evaluate("""el => {
          const r = el.getBoundingClientRect();
          return el.contains(document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2));
        }"""), width
    page.evaluate("document.documentElement.style.fontSize = ''")
    back()
    page.set_viewport_size({"width": 390, "height": 820})

    # Long labels remain complete in the preview at 125% font size.
    enter("map80")
    page.evaluate("document.documentElement.style.fontSize = '20px'")
    page.set_viewport_size({"width": 320, "height": 820})
    page.evaluate("mapView('n1', 'all')")
    page.get_by_label("搜索节点").fill("节点30")
    page.locator(".mapMatches button").first.click()
    assert page.locator(".mapDock h3").inner_text().endswith("核对单位与比较条件并说明限制")
    assert page.locator(".atlasMap").evaluate("el => el.scrollWidth <= el.clientWidth")
    assert page.locator(".mapDockContent").evaluate("el => el.scrollHeight > el.clientHeight")
    page.locator(".mapDockContent").evaluate("el => el.scrollTop = el.scrollHeight")
    page.get_by_label("地图操作说明").click()
    assert page.locator(".mapGuide[open] p").is_visible()
    page.wait_for_function("document.querySelector('.mapDockContent').scrollTop === 0")
    page.get_by_label("地图操作说明").press("Enter")
    assert page.locator(".mapActions .primary").is_visible()
    page.wait_for_function("""() => {
      const title=document.querySelector('.orbit.selected strong'), node=title?.closest('.orbit');
      if (!node) return false;
      const a=title.getBoundingClientRect(), b=node.getBoundingClientRect();
      return a.bottom <= b.bottom + 1 && a.left >= b.left - 1 && a.right <= b.right + 1;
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
    page.locator(".nodeDetailSheet").get_by_text("其他操作", exact=True).click()
    page.locator(".nodeDetailSheet").get_by_text("暂跳此节点", exact=True).click()
    page.get_by_text("取消", exact=True).click()
    assert page.locator(".orbit.selected").get_attribute("data-node") == "n1"
    assert page.locator(".nodeDetailSheet").is_visible()
    assert not writes
    # Cancel returns to the node detail; Android back closes it, then returns to chat.
    back()
    assert not page.locator(".nodeDetailSheet").count()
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
    page.locator(".nodeDetailSheet").get_by_text("其他操作", exact=True).click()
    page.route("**/api/coaches/map12", lambda route: route.abort())
    page.locator(".sheet .mapEntry").click()
    page.get_by_text("地图尚未读取，请检查网络。").wait_for()
    assert page.get_by_role("button", name="重新读取地图").is_visible()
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
    if page.locator(".nodeDetailSheet").is_visible():
        page.get_by_label("关闭", exact=True).click()
    else:
        failures.append("版本恢复后未返回原节点详情")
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
    page.locator(".nodeDetailSheet").wait_for()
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
    page.locator(".nodeDetailSheet").get_by_text("先修与待巩固", exact=True).click()
    assert page.locator('.nodeDetailSheet [data-nd="gap"]').count() == 1
    page.get_by_label("关闭", exact=True).click()
    page.locator(".orbit.selected").wait_for()
    back()
    assert not writes, writes
    assert not errors, errors
    assert not failures, failures

    # Explicit skip and undo use the real isolated API. Navigation above is read-only.
    enter("map3")
    page.locator(".stage").click()
    page.locator(".mapMore").click()
    page.locator(".nodeDetailSheet").get_by_text("其他操作", exact=True).click()
    page.locator(".nodeDetailSheet").get_by_text("暂跳此节点", exact=True).click()
    with page.expect_response(lambda r: r.request.method == "POST" and r.url.endswith("/map3/turn")) as skipped:
        page.get_by_text("确认暂跳", exact=True).click()
    assert skipped.value.ok and skipped.value.request.post_data_json["command"] == "skip"
    page.wait_for_function("s.skipped.includes('n1') && !busy")
    revision = page.evaluate("s.revision")
    deep_link = page.evaluate("location.hash.startsWith('#map?')")
    page.reload()
    page.locator(".inbox, .mapScreen").first.wait_for()
    if deep_link:
        page.locator(".mapScreen .orbit.selected").wait_for()
        assert page.locator(".orbit.selected").get_attribute("data-node") == "n1"
        page.get_by_label("返回", exact=True).click()
    enter("map3")
    page.wait_for_function("s.skipped.includes('n1')")
    page.get_by_label("更多工具").click()
    page.get_by_text("对话设置", exact=True).click()
    with page.expect_response(lambda r: r.request.method == "POST" and r.url.endswith("/map3/turn")) as undone:
        page.get_by_label("撤销路线调整").click()
    assert undone.value.ok and undone.value.request.post_data_json["command"] == "undo"
    page.wait_for_function("!s.skipped.includes('n1') && !busy")
    assert page.evaluate("s.revision") > revision
    assert len(writes) == 2 and not errors, (writes, errors)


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
