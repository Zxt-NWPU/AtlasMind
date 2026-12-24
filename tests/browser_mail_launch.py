"""Real local API, scripted model and isolated SQLite for mail/launch routing."""
import json
import os
import socket
import tempfile
import threading
import time

import uvicorn
from playwright.sync_api import sync_playwright

from atlas import appointments, model
from atlas.api import db
from atlas.domain import Decision, Plan, blank, install
from atlas.web import app


def decide(state, turn, profile, media):
    if turn.command == "interview":
        return Decision(action="assess", reply="试着解释第一步。",
                        exercise=dict(kind="dialogue", title="复习",
                                      prompt="怎样保持稳定？", criteria=["保持稳定"])), []
    assert turn.command == "talk"
    assert turn.reply_letter_id
    return Decision(action="teach", reply="收到这封来信的回复。"), []


def seed():
    now = time.time()
    with db() as con:
        for cid in ("warm", "question", "reply", "conflict", "review", "future", "held"):
            state = blank()
            install(state, Plan(goal="练习", stage="第一阶段", nodes=[
                dict(id="n0", title="第一步", lesson=dict(objective="练习第一步",
                    steps=["试做一次"], criteria=["保持稳定"],
                    minutes=5 if cid in ("review", "future") else 40)),
                dict(id="n1", title="第二步", requires=["n0"])]))
            state.update(name=cid, revision=7, routine=dict(days=[1], clock="20:00", minutes=5))
            if cid == "held":
                state["exercise"] = dict(id="original", node="n0", kind="dialogue",
                    title="保留的原题", prompt="原题内容", criteria=["保持稳定"], items=[])
            if cid in ("review", "future"):
                state["done"], state["current"] = ["n0"], "n1"
                state["history"] = [dict(id="pass", command="submit", node="n0",
                    scope=state["scopes"]["n0"], at=now-(172800 if cid == "review" else 0), outcome="pass",
                    user="完成", reply="通过")]
            con.execute("INSERT INTO coaches VALUES(?,?,?,?)",
                        (cid, "来信测试", json.dumps(state, ensure_ascii=False), now))
            if cid in ("review", "future"):
                continue
            item = appointments.compose(state, now, 5)
            assert item
            if cid == "question":
                item.pop("warmup", None)
                item.update(question="怎样保持节拍？", criteria=["保持稳定"])
            if cid == "warm":
                item["text"] = "今天先做一次短热身。" * 20
            for lid, date, opened, body in (
                (cid+"old", "2020-01-01", 3, {**item, "text": "旧来信"}),
                (cid+"new", "2026-12-23", 1, item),
            ):
                con.execute("INSERT INTO letters VALUES(?,?,?,?,?,?)",
                            (cid, date, lid, now, opened, json.dumps(body, ensure_ascii=False)))


def run(page):
    page.set_default_timeout(8000)
    page.goto("/")
    auth = page.request.post("/api/auth/register",
        data=dict(name="来信测试", password="isolated-test")).json()
    seed()
    page.evaluate("(t) => localStorage.setItem('atlasToken', t)", auth["token"])
    page.reload()
    page.locator(".inbox").wait_for()
    posts, errors = [], []
    page.on("request", lambda r: posts.append((r.url, r.post_data_json))
            if r.method == "POST" and ("/launch" in r.url or "/turn" in r.url) else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.evaluate("enter('warm')")
    page.locator('.letter[data-letter="warmnew"] .letterMain').wait_for()
    assert not page.locator('.letter[data-letter="warmold"] .letterMain').count()
    page.get_by_label("消息", exact=True).fill("保留草稿")
    page.evaluate("() => attach([new File(['内容'],'附件.txt',{type:'text/plain'})])")
    for width in (320, 360, 390, 432):
        page.set_viewport_size(dict(width=width, height=820))
        assert page.locator(".chat").evaluate("el => el.scrollWidth <= el.clientWidth")
    page.evaluate("document.documentElement.style.fontSize='24px'")
    page.set_viewport_size(dict(width=320, height=480))
    assert page.locator(".chat").evaluate("el => el.scrollWidth <= el.clientWidth")
    page.evaluate("document.documentElement.style.fontSize=''")
    page.set_viewport_size(dict(width=390, height=820))
    page.locator('.letter[data-letter="warmnew"] .letterMain').click()
    page.locator(".launchWarmup").wait_for()
    assert posts[-1][1]["launch"]["kind"] == "warmup"
    assert posts[-1][1]["launch"]["minutes"] == 5
    page.locator(".launchWarmup textarea").fill("试做结果")
    page.get_by_text("记录试做", exact=True).click()
    page.wait_for_function("cid === 'warm' && s.revision > 7 && !document.querySelector('.sheet')")
    page.get_by_label("消息", exact=True).wait_for()
    assert page.get_by_label("消息", exact=True).input_value() == "保留草稿"
    assert page.locator(".upload").count() == 1
    assert posts[-1][1]["response"] == "试做结果"
    page.evaluate("enter('question')")
    page.locator('.letter[data-letter="questionnew"] .letterMain').click()
    try:
        page.locator(".livePage").wait_for(timeout=8000)
    except Exception:
        print("Question state:", page.locator("#notice").inner_text(), posts[-2:], errors)
        raise
    assert posts[-1][1]["launch"]["kind"] == "letter"
    assert posts[-1][1]["launch"]["letter_id"] == "questionnew"
    page.evaluate("backInAtlas()")
    page.locator(".chat").wait_for()
    # The invitation was consumed and is no longer writable.
    page.locator('.letter[data-letter="questionnew"] .letterMain').wait_for(state="detached")
    page.evaluate("enter('reply')")
    page.locator('.letter[data-letter="replynew"] button[onclick^="replyLetter"]').wait_for(state="attached")
    page.locator('.letter[data-letter="replynew"] .letterMore summary').click()
    page.locator('.letter[data-letter="replynew"]').get_by_text("回复此来信").click()
    page.get_by_label("来信回复").fill("我想再说一句")
    page.get_by_text("发送回复").click()
    page.locator(".letterReply").wait_for(state="detached")
    page.wait_for_function("cid === 'reply' && s.revision > 7")
    assert posts[-1][1]["reply_letter_id"] == "replynew"
    assert "letter_id" not in posts[-1][1] and posts[-1][1]["command"] == "talk"
    page.evaluate("enter('conflict')")
    page.locator('.letter[data-letter="conflictnew"] .letterMain').wait_for()
    with db() as con:
        state = json.loads(con.execute("SELECT state FROM coaches WHERE id='conflict'").fetchone()[0])
        state["revision"] += 1
        con.execute("UPDATE coaches SET state=? WHERE id='conflict'", (json.dumps(state),))
    n = len(posts)
    page.locator('.letter[data-letter="conflictnew"] .letterMain').click()
    page.get_by_text("安排已变化，草稿已保留，请重新选择。", exact=False).wait_for()
    page.wait_for_function("cid === 'conflict' && s.revision === 8")
    assert len(posts) == n + 1
    page.evaluate("enter('held')")
    page.locator('.letter[data-letter="heldnew"] .letterMain').click()
    page.locator(".launchWarmup").wait_for()
    page.get_by_text("返回安排").click()
    page.locator(".continueLive").wait_for()
    assert page.evaluate("s.exercise.id") == "original"
    with db() as con:
        state = json.loads(con.execute("SELECT state FROM coaches WHERE id='held'").fetchone()[0])
        state["exercise"] = None
        con.execute("UPDATE coaches SET state=? WHERE id='held'", (json.dumps(state),))
    page.evaluate("enter('question')")
    page.evaluate("() => { s.mail = [{id:'x',at:1,text:'旧信',node:'n0',replyable:false,answerable:false}]; s.letter=null; chat(); }")
    page.locator('.letter[data-letter="x"] summary').click()
    page.locator('.letter[data-letter="x"] button[data-node]').click()
    page.locator(".orbit.selected").wait_for()
    assert page.locator(".orbit.selected").get_attribute("data-node") == "n0"
    page.evaluate("backInAtlas()")
    page.locator(".chat").wait_for()
    # Finish the scripted invitation before testing the independent review agenda.
    with db() as con:
        state = json.loads(con.execute("SELECT state FROM coaches WHERE id='question'").fetchone()[0])
        state["exercise"] = None
        con.execute("UPDATE coaches SET state=? WHERE id='question'", (json.dumps(state),))
    page.evaluate("weekPlan()")
    page.locator(".sheet").wait_for()
    assert page.locator('.mapReviewRow:has([data-map-coach="future"])').count() == 1
    assert not page.locator('.mapReviewRow:has([data-map-coach="future"]) [data-due]').count()
    due = page.locator('.mapReviewRow:has([data-map-coach="review"]) [data-due]')
    due.wait_for()
    due.click()
    page.locator(".livePage").wait_for()
    assert posts[-1][1]["launch"]["origin"] == "review"
    page.evaluate("backInAtlas()")
    page.get_by_text("复习日程", exact=True).wait_for()
    page.get_by_label("关闭", exact=True).click()
    # Independent capability flags and legacy rows.
    assert page.evaluate("""() => {
      const original = s.letter;
      const row = {id:'test',at:1,text:'长中文'.repeat(100),node:'n0',question:'原题'};
      s.letter = {...row};
      const result = [[false,false],[true,false],[false,true],[true,true]].map(([replyable,answerable]) => {
        const html = mailbox({...row,replyable,answerable});
        return [html.includes('回复此来信'),html.includes('回答这道题')];
      });
      s.letter = original;
      return JSON.stringify(result) === JSON.stringify([[false,false],[true,false],[false,true],[true,true]])
        && !mailbox({...row,id:'old',replyable:true,answerable:true}).includes('letterMain');
    }""")
    assert not errors, errors


if __name__ == "__main__":
    model.decide = decide
    with tempfile.TemporaryDirectory() as tmp, socket.socket() as sock:
        os.environ["ATLAS_DB"] = tmp + "/mail.db"
        sock.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        while not server.started:
            assert thread.is_alive()
            time.sleep(.05)
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(channel="chrome", args=["--mute-audio"])
                context = browser.new_context(base_url=f"http://127.0.0.1:{sock.getsockname()[1]}",
                    viewport=dict(width=390, height=820), reduced_motion="reduce")
                run(context.new_page())
                browser.close()
        finally:
            server.should_exit = True
            thread.join(timeout=5)
    print("Browser mail launch passed")
