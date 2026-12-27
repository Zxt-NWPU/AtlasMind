"""Isolated node-detail UI checks. No production database or model is used."""

from copy import deepcopy
import base64
import json
import os
from pathlib import Path
import socket
import shutil
import subprocess
import sys
import tempfile
import threading
import time

import uvicorn
from playwright.sync_api import sync_playwright

from atlas import model
from atlas.api import db
from atlas.domain import Challenge, Decision, Plan, blank, install
from atlas.web import app

SHOTS = Path(__file__).resolve().parents[1] / "docs/mobile/issue17-details"
MAIL_SHOTS = Path(__file__).resolve().parents[1] / "docs/mobile/issue17-mail-details"
MODEL_CALLS = []


def no_model(*_args, **_kwargs):
    MODEL_CALLS.append(True)
    raise AssertionError("Reading node details must not call the model")


def scripted_review(_state, turn, *_args):
    assert turn.command == "talk" and turn.review_node == "n0"
    return Decision(action="assess", reply="合成复习题已准备。", exercise=Challenge(
        kind="explain", title="合成复习题", prompt="说明一个数据来源。",
        criteria=["说出来源"], items=[])), []


def seed():
    lesson = dict(objective="独立说明两组数据的来源和变化", steps=["先核对样本范围", "比较同一时间窗的数据"],
                  criteria=["说出比较所用的基准"], minutes=5)
    nodes = [
        dict(id="n0", title="核对数据来源", requires=[], lesson=lesson),
        dict(id="n1", title="比较两组数据的变化", requires=["n0"], lesson=lesson),
        dict(id="n2", title="核对比较口径", requires=["n0"], lesson=lesson),
        dict(id="n3", title="合并两项比较结论", requires=["n1", "n2"], lesson=lesson),
        dict(id="n4", title="独立检查时间窗", requires=["n0"], lesson=lesson),
        dict(id="n5", title="尚无详细练法", requires=["n0"]),
    ]
    state = blank()
    install(state, Plan(goal="数据分析", stage="比较数据", nodes=nodes))
    state.update(name="合成私教", done=["n0"], skipped=["n2"], current="n1")
    state["history"] = [dict(
        id="old0", command="submit", node="n0", scope=state["scopes"]["n0"],
        user="先检查来源再比较。", reply="来源已核对。", outcome="pass", at=time.time(),
        media=dict(name="合成笔记.txt", mime="text/plain", size=12),
        sources=[dict(title="合成数据说明", url="https://example.org/data", summary="用于核对来源")],
    ), dict(id="fixed0", command="submit", node="n0", user="固定题答案",
            reply="固定练习点评。", outcome="pass", at=time.time(),
            exercise=dict(title="合成固定题", prompt="说明来源", kind="explain",
                          criteria=["说出来源"], items=[], rehearsal=True)),
       dict(id="old4", command="talk", node="n4", scope="previous-scope",
            user="旧版时间窗问题", reply="旧版记录，保留回看。", at=time.time(),
            sources=[dict(title="旧版资料", url="https://example.org/old", summary="旧版来源")]),
       dict(id="gap4", command="submit", node="n4", scope=state["scopes"]["n4"],
            user="未说明基准的合成原稿", reply="需要补充基准。", outcome="retry", at=time.time(),
            exercise=dict(title="核对时间窗", prompt="说明基准", kind="explain",
                          criteria=["说出比较所用的基准"], items=[]),
            marks=[dict(title="说出比较所用的基准", result="missing", reason="未给出基准")])]
    with db() as con:
        con.execute("INSERT INTO coaches VALUES(?,?,?,?)", ("detail17", "详情测试", json.dumps(state, ensure_ascii=False), time.time()))
        con.execute("INSERT INTO assets VALUES(?,?,?)", ("detail17", "old0", "合成附件正文".encode()))
        active = deepcopy(state)
        active["name"] = "合成续练私教"
        active["exercise"] = dict(id="exercise17", node="n1", kind="explain",
                                  title="原来的活动题", prompt="比较同一时间窗的两组数据。",
                                  criteria=["说明基准"], items=[], review=False, assisted=False)
        con.execute("INSERT INTO coaches VALUES(?,?,?,?)", ("detail17active", "详情测试", json.dumps(active, ensure_ascii=False), time.time()))
    return state


def session(browser, base, draft=False):
    context = browser.new_context(viewport={"width": 390, "height": 820}, reduced_motion="reduce")
    auth = context.request.post(base + "/api/auth/register", data=dict(name="详情测试", password="only-test-17"))
    assert auth.ok, auth.text()
    token = auth.json()["token"]
    state = seed()
    page = context.new_page()
    page.set_default_timeout(10000)
    page.goto(base)
    page.evaluate("t => localStorage.setItem('atlasToken', t)", token)
    page.reload()
    page.locator(".inbox .row").filter(has_text="合成私教").first.click()
    if draft:
        page.locator("#text").fill("先保留这段合成草稿")
    page.locator(".stage").click()
    return context, page, state


def open_node(page, key):
    if page.locator(".nodeDetailSheet").is_visible():
        page.get_by_role("button", name="关闭").click()
    if not page.locator(".timeline").count():
        page.get_by_role("button", name="学习路线").click()
    page.locator(f'.timeline [data-node="{key}"]').click()
    page.locator(".mapMore").click()
    page.locator(".nodeDetailSheet").wait_for()


def capture_mail_screens(browser, base, phase):
    """Capture equivalent synthetic screens for the before/after comparison."""
    if phase == "before" and (MAIL_SHOTS / "before-390.png").exists():
        raise RuntimeError("The original before screenshots already exist and must be preserved")
    context, page, state = session(browser, base, draft=True)
    MAIL_SHOTS.mkdir(parents=True, exist_ok=True)
    panel = page.locator(".nodeDetailSheet .panel")
    try:
        for width in (320, 390):
            page.set_viewport_size({"width": width, "height": 820})
            open_node(page, "n1")
            page.screenshot(path=str(MAIL_SHOTS / f"{phase}-{width}.png"), animations="disabled")
            page.get_by_role("button", name="关闭").click()
        page.set_viewport_size({"width": 320, "height": 700})
        page.evaluate("""() => {
          s.plan.nodes.find(n => n.id === 'n1').title = '比较同一时间窗口内不同来源的数据并说明基准'.repeat(5).slice(0, 100);
          document.documentElement.style.fontSize = '125%';
        }""")
        open_node(page, "n1")
        page.screenshot(path=str(MAIL_SHOTS / f"{phase}-long-320-125.png"), animations="disabled")
        page.get_by_role("button", name="关闭").click()
        title = next(n["title"] for n in state["plan"]["nodes"] if n["id"] == "n1")
        page.evaluate("title => { s.plan.nodes.find(n => n.id === 'n1').title = title; document.documentElement.style.fontSize = ''; }", title)
        page.set_viewport_size({"width": 390, "height": 820})
        for key, section, filename in (
            ("n3", "先修与待巩固", "prerequisites.png"),
            ("n0", "资料与笔记", "materials.png"),
            ("n0", "练习与对话", "history.png"),
            ("n5", "", "no-lesson.png"),
            ("n4", "练习与对话", "old-history.png"),
        ):
            open_node(page, key)
            if section:
                panel.get_by_text(section).click()
            page.screenshot(path=str(MAIL_SHOTS / f"{phase}-{filename}"), animations="disabled")
            page.get_by_role("button", name="关闭").click()
        open_node(page, "n1")
        page.evaluate("s.scopes.n1 = 'stale-client-scope'")
        panel.locator(".primary").click()
        panel.get_by_text("重新查看节点").wait_for()
        page.screenshot(path=str(MAIL_SHOTS / f"{phase}-stale.png"), animations="disabled")
        page.get_by_role("button", name="关闭").click()
        if phase == "after":
            record_mail_motion(page)
        print(f"Captured {phase} synthetic detail screens in {MAIL_SHOTS}")
    finally:
        context.close()


def record_mail_motion(page):
    """Record the actual Chrome viewport while opening, folding and closing."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg is required for the detail screen recording")
    page.set_viewport_size({"width": 390, "height": 820})
    page.emulate_media(reduced_motion="no-preference")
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
        page.wait_for_timeout(350)
        open_node(page, "n3")
        page.wait_for_timeout(350)
        panel = page.locator(".nodeDetailSheet .panel")
        panel.get_by_text("先修与待巩固").click()
        page.wait_for_timeout(400)
        panel.get_by_text("先修与待巩固").click()
        page.wait_for_timeout(400)
        panel.get_by_text("先修与待巩固").click()
        page.wait_for_timeout(400)
        panel.locator(".primary").click()
        page.wait_for_timeout(350)
        page.get_by_role("button", name="关闭").click()
        page.wait_for_timeout(350)
        cdp.send("Page.stopScreencast")
        cdp.detach()
        if not frames:
            raise RuntimeError("Chrome did not produce screen recording frames")
        lines = []
        for i, (path, stamp) in enumerate(frames):
            duration = max(.04, frames[i + 1][1] - stamp) if i + 1 < len(frames) else .5
            lines.extend([f"file '{path.as_posix()}'", f"duration {duration:.3f}"])
        lines.append(f"file '{frames[-1][0].as_posix()}'")
        manifest = Path(work) / "frames.txt"
        manifest.write_text("\n".join(lines), encoding="utf-8")
        subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
                        "-i", str(manifest), "-vf", "fps=20,format=yuv420p", "-c:v", "libvpx-vp9",
                        "-crf", "34", "-b:v", "0", str(MAIL_SHOTS / "detail-motion.webm")], check=True)


def check_mail_motion(page):
    """Measure live Chrome animations, including interruption and both motion settings."""
    page.get_by_role("button", name="关闭").click()
    page.emulate_media(reduced_motion="no-preference")
    open_node(page, "n3")
    panel = page.locator(".nodeDetailSheet .panel")
    opening = panel.evaluate("""async el => {
      const a = el.getAnimations().find(a => a.animationName === 'nodeDetailOpen');
      if (!a) return { missing: true };
      const start = performance.now(), transform = getComputedStyle(el).transform;
      const duration = a.effect.getTiming().duration;
      await a.finished;
      return { duration, elapsed: performance.now() - start, transform, final: getComputedStyle(el).transform };
    }""")
    assert opening.get("duration") == 288 and opening["elapsed"] > 50, opening
    assert opening["transform"] != opening["final"], opening
    section = panel.locator(".ndSections > details").filter(has_text="先修与待巩固")
    section.locator("summary").click()
    expanding = section.evaluate("""async el => {
      const sizes = [];
      for (let i = 0; i < 24; i++) {
        await new Promise(requestAnimationFrame);
        sizes.push(parseFloat(getComputedStyle(el, '::details-content').blockSize));
      }
      return sizes;
    }""")
    assert len(set(round(x, 1) for x in expanding if x == x)) > 3, expanding
    assert section.evaluate("el => el.open")
    section.locator("summary").click()
    # Interrupt a collapse by opening again. Native details stays immediately usable.
    section.locator("summary").click(force=True)
    assert section.evaluate("el => el.open")
    page.evaluate("setSkyMotion(true)")
    assert panel.evaluate("el => getComputedStyle(el).animationName") == "none"
    assert section.evaluate("el => el.open && getComputedStyle(el, '::details-content').transitionDuration === '0s'")
    page.evaluate("setSkyMotion(false)")
    page.set_viewport_size({"width": 320, "height": 410})
    panel.evaluate("el => { el.scrollTop = 0; }")
    box = panel.bounding_box()
    page.mouse.move(box["x"] + 20, box["y"] + 80)
    page.mouse.wheel(0, 400)
    page.wait_for_function("document.querySelector('.nodeDetailSheet .panel').scrollTop > 0")
    panel.evaluate("el => { el.scrollTop = 0; }")
    page.set_viewport_size({"width": 390, "height": 820})
    old_overlay = page.locator(".nodeDetailSheet").element_handle()
    panel.locator(".primary").click()
    assert not old_overlay.evaluate("el => el.isConnected")
    assert "核对数据来源" not in panel.inner_text()
    page.get_by_role("button", name="关闭").click(force=True)
    assert not page.locator(".nodeDetailSheet").count()

    for setting in ("system", "manual"):
        page.emulate_media(reduced_motion="reduce" if setting == "system" else "no-preference")
        if setting == "manual":
            page.evaluate("setSkyMotion(true)")
        open_node(page, "n3")
        assert panel.evaluate("el => getComputedStyle(el).animationName") == "none", setting
        section = panel.locator(".ndSections > details").filter(has_text="先修与待巩固")
        section.locator("summary").click()
        immediate = section.evaluate("""el => ({ open: el.open,
          duration: getComputedStyle(el, '::details-content').transitionDuration,
          height: el.getBoundingClientRect().height,
          content: el.querySelector('[data-nd]').getBoundingClientRect().height })""")
        assert immediate["open"] and immediate["duration"] == "0s" and immediate["content"] >= 44, (setting, immediate)
        assert immediate["height"] >= immediate["content"], (setting, immediate)
        section.locator("summary").click()
        page.get_by_role("button", name="关闭").click()
        if setting == "manual":
            page.evaluate("setSkyMotion(false)")
    page.emulate_media(reduced_motion="reduce")
    open_node(page, "n1")
    print(f"PASS: live panel {opening['duration']}ms, observed {opening['elapsed']:.0f}ms after inspection; section {len(set(expanding))} sampled sizes; system/manual still and interruption")


def run(browser, base):
    context, page, state = session(browser, base, draft=True)
    writes, errors = [], []
    page.on("request", lambda req: writes.append(req.url) if req.method != "GET" else None)
    page.on("pageerror", lambda err: errors.append(str(err)))
    try:
        page.locator(".mapMore").first.click()
        panel = page.locator(".nodeDetailSheet .panel")
        panel.wait_for()
        assert "正在练" in panel.inner_text()
        assert "独立说明两组数据" in panel.inner_text()
        assert panel.locator(".primary").count() == 1
        assert panel.locator("details[open]").count() == 0
        page.set_viewport_size({"width": 390, "height": 820})
        SHOTS.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(SHOTS / "after-390.png"), animations="disabled")
        panel.get_by_text("步骤与达标条件").click()
        assert "说出比较所用的基准" in panel.inner_text()
        page.screenshot(path=str(SHOTS / "steps-390.png"), animations="disabled")
        panel.get_by_text("步骤与达标条件").click()
        check_mail_motion(page)
        for width in (320, 360, 390, 432):
            page.set_viewport_size({"width": width, "height": 820})
            page.evaluate("document.documentElement.style.fontSize='125%'")
            panel.get_by_text("先修与待巩固").click()
            dims = panel.evaluate("""el => ({
              width: el.clientWidth, scroll: el.scrollWidth,
              primary: el.querySelector('.primary').getBoundingClientRect().height,
              summary: el.querySelector('summary').getBoundingClientRect().height,
              body: document.documentElement.scrollWidth
            })""")
            assert dims["scroll"] <= dims["width"] + 1, (width, dims)
            assert dims["body"] <= width + 1, (width, dims)
            assert dims["primary"] >= 44 and dims["summary"] >= 44, (width, dims)
            panel.get_by_text("先修与待巩固").click()
            page.evaluate("document.documentElement.style.fontSize=''")
        page.set_viewport_size({"width": 390, "height": 820})
        panel.focus()
        page.keyboard.press("Tab")
        assert page.evaluate("document.activeElement.getAttribute('aria-label')") == "关闭"
        page.keyboard.press("Shift+Tab")
        assert page.evaluate("document.activeElement.textContent") == "其他操作"
        page.keyboard.press("Escape")
        page.locator(".nodeDetailSheet").wait_for(state="hidden")
        page.wait_for_function("document.activeElement.matches('.mapMore')")

        open_node(page, "n1")
        panel.get_by_text("其他操作").click()
        panel.get_by_text("暂跳此节点").click()
        page.get_by_text("暂跳不会记为通过", exact=False).wait_for()
        page.get_by_role("button", name="取消").click()

        # Five real server states, including multiple direct prerequisites.
        for key, label in (("n0", "已通过"), ("n2", "暂跳"), ("n3", "待解锁"), ("n4", "可开始")):
            open_node(page, key)
            assert label in panel.locator(".ndStatus").inner_text(), key
            if key == "n3":
                assert "查看前置任务" in panel.locator(".primary").inner_text()
                panel.get_by_text("先修与待巩固").click()
                assert "比较两组数据的变化" in panel.inner_text()
                assert "核对比较口径" in panel.inner_text()
                panel.locator(".primary").click()
                assert "比较两组数据的变化" in panel.locator("..").inner_text()
            page.get_by_role("button", name="关闭").click()

        open_node(page, "n0")
        panel.get_by_text("资料与笔记").click()
        assert "学习资料" in panel.inner_text()
        panel.get_by_text("练习与对话").click()
        assert "固定练习" in panel.inner_text() and "范围未确认" in panel.inner_text()
        context.set_offline(True)
        panel.get_by_text("先检查来源再比较。", exact=False).click()
        # Each turn renders learner and coach message groups with the same
        # history index; target the coach reply article for its original.
        page.locator('article.response[data-message-index="0"]').wait_for()
        context.set_offline(False)
        page.locator("button.original").first.click()
        page.locator(".filePreview").wait_for()
        assert "合成笔记.txt" in page.locator(".filePreview").inner_text()
        page.get_by_role("button", name="关闭").click()
        page.get_by_role("button", name="返回私教").click()
        page.locator(".atlasMap").wait_for()
        open_node(page, "n4")
        panel.get_by_text("练习与对话").click()
        assert "旧版" in panel.inner_text()
        panel.get_by_text("资料与笔记").click()
        assert "旧版资料" not in panel.inner_text()
        panel.locator(".primary").click()
        field = page.locator("#text")
        field.wait_for()
        assert "独立检查时间窗" in field.input_value()
        assert "先保留这段合成草稿" in field.input_value()
        assert field.get_attribute("data-topic") == "n4"
        page.get_by_role("button", name="返回私教").click()
        page.locator(".atlasMap").wait_for()
        assert not writes, writes

        # Current evidence is read from the service. After withdrawal it must
        # disappear from current gaps while the original remains visitable.
        open_node(page, "n4")
        panel.get_by_text("先修与待巩固").click()
        panel.get_by_text("待巩固 · 说出比较所用的基准").click()
        page.locator('article.response[data-message-id="gap4"]').wait_for()
        page.get_by_role("button", name="返回私教").click()
        page.locator(".atlasMap").wait_for()
        with db() as con:
            raw = con.execute("SELECT state FROM coaches WHERE id='detail17'").fetchone()[0]
            changed = json.loads(raw)
            changed.setdefault("_evidence_visibility", {})["gap4"] = {"all": {"action": "withdraw"}}
            changed["revision"] += 1
            con.execute("UPDATE coaches SET state=? WHERE id='detail17'", (json.dumps(changed, ensure_ascii=False),))
        open_node(page, "n4")
        panel.get_by_text("先修与待巩固").click()
        stale_overlay = page.locator(".nodeDetailSheet").element_handle()
        panel.get_by_text("待巩固 · 说出比较所用的基准").click()
        # The revision check replaces the stale sheet before another control is used.
        page.wait_for_function("el => !el.isConnected", arg=stale_overlay)
        panel.get_by_text("练习与对话").click()
        panel.get_by_text("已撤回", exact=False).wait_for()
        assert "已撤回" in panel.inner_text(), panel.inner_text()
        assert panel.get_by_text("待巩固 · 说出比较所用的基准").count() == 0
        page.get_by_role("button", name="关闭").click()
        assert not writes, writes

        # Simulate the reduced viewport while a note field has focus. The
        # confirmation remains reachable without saving anything.
        open_node(page, "n4")
        panel.get_by_text("资料与笔记").click()
        panel.get_by_text("写笔记").click()
        page.set_viewport_size({"width": 320, "height": 410})
        page.locator("#noteField").fill("合成笔记草稿")
        save = page.get_by_role("button", name="保存笔记")
        save.scroll_into_view_if_needed()
        box = save.bounding_box()
        assert box and box["y"] >= 0 and box["y"] + box["height"] <= 411, box
        page.get_by_role("button", name="取消").click()
        page.get_by_role("button", name="关闭").click()
        page.set_viewport_size({"width": 390, "height": 820})
        assert not writes, writes

        # Simulate a stale client scope and recover using a read, without submitting.
        open_node(page, "n1")
        page.evaluate("s.scopes.n1 = 'stale-client-scope'")
        panel.locator(".primary").click()
        panel.get_by_text("重新查看节点").click()
        panel.get_by_text("开始练习").wait_for()
        page.get_by_role("button", name="关闭").click()
        assert not writes, writes

        # Legacy data without a scope must reread before offering a write.
        page.evaluate("delete s.scopes.n1")
        open_node(page, "n1")
        assert "就此节点问私教" in panel.locator(".primary").inner_text()
        panel.get_by_text("其他操作").click()
        panel.get_by_text("重新读取节点").click()
        panel.get_by_text("开始练习").wait_for()
        page.get_by_role("button", name="关闭").click()

        # Missing legacy prerequisites are unknown, not an unlocked or locked state.
        page.evaluate("delete s.plan.nodes.find(n => n.id === 'n5').requires")
        open_node(page, "n5")
        assert "先修待确认" in panel.locator(".ndStatus").inner_text()
        assert "暂无练法" in panel.locator(".ndStatus").inner_text()
        assert "就此节点问私教" in panel.locator(".primary").inner_text()
        assert panel.get_by_text("先修与待巩固").count() == 0
        page.get_by_role("button", name="关闭").click()
        page.evaluate("s.plan.nodes.find(n => n.id === 'n5').requires = ['n0']")

        # Long content must remain readable inside the sheet at large text size.
        title = next(n["title"] for n in state["plan"]["nodes"] if n["id"] == "n1")
        page.evaluate("s.plan.nodes.find(n => n.id === 'n1').title = '比较同一时间窗口内不同来源的数据并说明基准'.repeat(5).slice(0,100)")
        page.set_viewport_size({"width": 320, "height": 700})
        page.evaluate("document.documentElement.style.fontSize='125%'")
        open_node(page, "n1")
        dims = panel.evaluate("el => [el.clientWidth, el.scrollWidth, el.clientHeight, el.scrollHeight]")
        assert dims[1] <= dims[0] + 1 and dims[3] > dims[2], dims
        page.locator("#notice").wait_for(state="hidden")
        page.screenshot(path=str(SHOTS / "long-320-125.png"), animations="disabled")
        panel.locator(".primary").scroll_into_view_if_needed()
        assert panel.locator(".primary").is_visible()
        assert panel.evaluate("el => el.scrollTop") > 0
        page.get_by_role("button", name="关闭").click()
        page.evaluate("(title) => { s.plan.nodes.find(n => n.id === 'n1').title = title; document.documentElement.style.fontSize = ''; }", title)
        page.set_viewport_size({"width": 390, "height": 820})

        # A failed explicit enrichment never retries the POST. The next opening
        # offers a read of the unknown result before another paid action.
        open_node(page, "n5")
        assert panel.locator("summary").filter(has_text="步骤").count() == 0
        panel.get_by_text("其他操作").click()
        context.set_offline(True)
        panel.get_by_text("请私教补全练法").click()
        panel.get_by_text("准备结果待确认").wait_for()
        assert panel.get_by_text("准备结果待确认").is_disabled()
        context.set_offline(False)
        page.get_by_role("button", name="关闭").click()
        open_node(page, "n5")
        panel.get_by_text("其他操作").click()
        old_overlay = page.locator(".nodeDetailSheet").element_handle()
        panel.get_by_text("检查上次准备结果").click()
        page.wait_for_function("el => !el.isConnected", arg=old_overlay)
        panel.get_by_text("其他操作").click()
        panel.get_by_text("请私教补全练法").wait_for()
        page.get_by_role("button", name="关闭").click()
        assert len(writes) == 1 and writes[0].endswith("/lesson"), writes
        writes.clear()

        # Simulate a second client removing an unstarted node. A manual reread
        # must replace the old map and must not execute the selected action.
        open_node(page, "n5")
        with db() as con:
            raw = con.execute("SELECT state FROM coaches WHERE id='detail17'").fetchone()[0]
            changed = json.loads(raw)
            changed["plan"]["nodes"] = [n for n in changed["plan"]["nodes"] if n["id"] != "n5"]
            changed["route"].remove("n5")
            del changed["scopes"]["n5"]
            changed["revision"] += 1
            con.execute("UPDATE coaches SET state=? WHERE id='detail17'", (json.dumps(changed, ensure_ascii=False),))
        panel.locator(".primary").click()
        page.locator(".nodeDetailSheet").wait_for(state="hidden")
        assert page.evaluate("!s.route.includes('n5')")
        assert not writes, writes

        # A second synthetic coach has an active exercise. Opening other nodes
        # must not replace it, and a saved answer survives the round trip.
        page.evaluate("enter('detail17active')")
        page.locator(".stage").click()
        open_node(page, "n4")
        assert "继续手上的练习" in panel.locator(".primary").inner_text()
        panel.locator(".primary").click()
        page.locator("#answer").fill("保留题 B 的合成草稿")
        with page.expect_file_chooser() as chooser:
            page.get_by_role("button", name="附上作品").click()
        chooser.value.set_files({"name": "合成草稿.txt", "mimeType": "text/plain", "buffer": b"synthetic answer"})
        page.get_by_text("合成草稿.txt").wait_for()
        page.get_by_role("button", name="返回").click()
        page.locator(".atlasMap").wait_for()
        open_node(page, "n1")
        context.set_offline(True)
        panel.locator(".primary").click()
        assert page.locator("#answer").input_value() == "保留题 B 的合成草稿"
        page.get_by_text("合成草稿.txt").wait_for()
        context.set_offline(False)
        assert page.evaluate("s.exercise.id") == "exercise17"
        assert not writes, writes
        assert not errors, errors
        assert not MODEL_CALLS, MODEL_CALLS

        # A real explicit review request keeps the selected review node.
        model.decide = scripted_review
        page.evaluate("enter('detail17')")
        page.locator(".stage").click()
        open_node(page, "n0")
        with page.expect_request(lambda req: req.method == "POST" and req.url.endswith("/turn")) as sent:
            panel.locator(".primary").click()
        payload = sent.value.post_data_json
        assert payload["review_node"] == "n0" and payload["request_id"] and isinstance(payload["revision"], int)
        page.wait_for_function("s.exercise?.node === 'n0' && s.exercise?.review === true")
        assert page.evaluate("s.done.includes('n0') && s.current === 'n1'")
        model.decide = no_model
        print("PASS: five states, prerequisites, history/back, draft and attachment, stale/removed/offline, 320/360/390/432 at 125%, read-only preview and scripted review")
    finally:
        context.close()


if __name__ == "__main__":
    model.decide = no_model
    model.describe = no_model
    with tempfile.TemporaryDirectory() as work, socket.socket() as sock:
        os.environ["ATLAS_DB"] = work + "/details.db"
        sock.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        while not server.started:
            assert thread.is_alive()
            time.sleep(0.05)
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(channel="chrome", args=["--mute-audio"])
                base = f"http://127.0.0.1:{sock.getsockname()[1]}"
                SHOTS = Path(work) / "detail-test-shots"
                if "--mail-before" in sys.argv or "--mail-after" in sys.argv:
                    capture_mail_screens(browser, base, "before" if "--mail-before" in sys.argv else "after")
                else:
                    run(browser, base)
                browser.close()
        finally:
            server.should_exit = True
            thread.join(timeout=5)
