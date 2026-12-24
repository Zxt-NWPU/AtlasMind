"""Reference UI and real project-pending API with temporary SQLite and scripted grading."""
import json
import os
import re
import socket
import tempfile
import threading
import time

import uvicorn
from playwright.sync_api import expect, sync_playwright

from atlas import api, model, projects
from atlas.domain import Plan, blank, install
from atlas.web import app


calls = []


def grade(project, request, expected, materials=()):
    calls.append((request.action, request.request_id, request.parent,
                  [m["ref"] for m in materials]))
    return projects.Feedback(
        marks=[dict(criterion=i, result="partial" if request.text.startswith("初稿") else "met",
                    quote=request.text[:4], note="核对这项标准") for i in expected],
        next_step="检查原稿中的证据",
    )


def question(project, original):
    calls.append(("prepare_transfer", original["id"]))
    return projects.TransferPrompt(question="换成夜间开放的自习室，你会怎样验证读者遇到的困难？", criterion=0)


def seed():
    state = blank()
    install(state, Plan(goal="练习项目答辩", stage="第一阶段", nodes=[
        dict(id="n0", title="识别读者困难"),
        dict(id="n1", title="说明服务对象", requires=["n0"]),
        dict(id="n2", title="比较验证结果", requires=["n0"]),
    ]))
    state.update(name="言澈", revision=7)
    state["exercise"] = dict(id="original", node="n0", kind="explain", title="保留的普通原题",
                             prompt="请解释读者遇到的困难", criteria=["说明困难"], items=[])
    offer = projects.make_offer(state, projects.Proposal(
        title="社区图书馆服务实战与读者困难验证对照练习" * 2, scenario="为社区图书馆说明读者遇到的具体困难。",
        deliverable="写答辩稿并比较验证结果", minutes=8, nodes=["n1", "n2"],
        criteria=[dict(node="n1", text="明确读者对象"), dict(node="n2", text="写出验证范围")],
    ))
    older = [dict(id="old_" + str(i), command="submit", node="n0", scope=state["scopes"]["n0"],
                  at=time.time()-200+i, outcome="retry", user="历史答卷",
                  reply="历史点评", marks=[dict(title="说明困难", result="partial", reason="补充对象")])
             for i in range(21)]
    older[-1]["exercise"] = dict(id="task0", kind="explain", title="识别读者困难",
                                  prompt="描述读者困难", criteria=["说明困难", "说明范围"], items=[], rehearsal=True)
    state["history"] = older + [
        dict(id="ev1", command="submit", node="n0", scope=state["scopes"]["n0"],
             at=time.time()-20, outcome="retry", user="旧原文包含两项判断",
             reply="需要补充", marks=[dict(title="说明困难", result="partial", reason="补充对象"),
                                   dict(title="说明范围", result="met", reason="范围清楚")],
             media=dict(name="证据.txt", mime="text/plain", transcript="读者访谈记录"),
             exercise=dict(id="task0", kind="explain", title="识别读者困难",
                           prompt="描述读者困难", criteria=["说明困难", "说明范围"], items=[])),
        dict(id="offer", command="talk", user="我想试一次实战",
             reply="可以试试这项实战。", at=time.time()-10, project_offer=offer),
    ]
    with api.db() as con:
        con.execute("INSERT INTO coaches VALUES(?,?,?,?)",
                    ("pc", "项目测试", api.packed(state), time.time()))


def unblock():
    with api.db() as con:
        state = json.loads(con.execute("SELECT state FROM coaches WHERE id='pc'").fetchone()[0])
        state.update(done=["n0"], current="n1", revision=state["revision"] + 1)
        con.execute("UPDATE coaches SET state=? WHERE id='pc'", (api.packed(state),))

def bump_revision():
    with api.db() as con:
        state = json.loads(con.execute("SELECT state FROM coaches WHERE id='pc'").fetchone()[0])
        state["revision"] += 1
        con.execute("UPDATE coaches SET state=? WHERE id='pc'", (api.packed(state),))

def change_scope():
    with api.db() as con:
        state = json.loads(con.execute("SELECT state FROM coaches WHERE id='pc'").fetchone()[0])
        state["scopes"]["n1"] = "changed_scope"
        state["revision"] += 1
        con.execute("UPDATE coaches SET state=? WHERE id='pc'", (api.packed(state),))


def run(page):
    page.set_default_timeout(10000)
    page.goto("/")
    auth = page.request.post("/api/auth/register", data=dict(name="项目测试", password="isolated-test")).json()
    seed()
    headers = {"Authorization": "Bearer " + auth["token"]}
    path = "/api/coaches/pc"

    def get(url):
        return page.request.get(url, headers=headers)

    def post(url, data):
        return page.request.post(url, headers=headers, data=data)

    page.evaluate("(t) => localStorage.setItem('atlasToken', t)", auth["token"])
    page.reload()
    page.locator(".inbox").wait_for()
    page.evaluate("enter('pc')")  # Navigate to the seeded coach.
    expect(page.get_by_label("消息", exact=True)).to_be_visible()
    # Fixed comparisons remain available while current, and refuse stale snapshots.
    page.get_by_role("button", name="练习记录").click()
    page.locator(".practiceRecordRow").first.click()
    page.get_by_role("button", name="前后对照").click()
    expect(page.locator("#twoAttempts")).to_be_visible()
    page.get_by_role("button", name="返回", exact=True).click()
    bump_revision()
    page.get_by_role("button", name="前后对照").click()
    expect(page.get_by_text("部分依据已更正、撤回或过期，不能作为改善证明。")).to_be_visible()
    page.get_by_role("button", name="返回", exact=True).click()
    page.get_by_role("button", name="关闭", exact=True).click()
    page.evaluate("enter('pc')")
    expect(page.get_by_label("消息", exact=True)).to_be_visible()
    page.get_by_label("消息", exact=True).fill("普通对话草稿")
    page.evaluate("attach([new File(['附件内容'],'草稿.txt',{type:'text/plain'})])")
    writes, receipt_reads = [], []
    page.on("request", lambda r: writes.append((r.url, r.post_data_json))
            if r.method == "POST" and "/projects" in r.url else None)
    page.on("request", lambda r: receipt_reads.append(r.url) if "/requests/" in r.url else None)
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))

    def offer():
        page.get_by_role("button", name="查看此消息的实战提议").click()
        expect(page.get_by_role("dialog", name="实战提议")).to_be_visible()

    offer()
    assert not writes
    for width in (320, 360, 390, 432):
        page.set_viewport_size(dict(width=width, height=740))
        assert page.locator(".portfolioPane").evaluate("e => e.scrollWidth <= e.clientWidth")
    page.evaluate("document.documentElement.style.fontSize='24px'")
    page.set_viewport_size(dict(width=320, height=480))
    assert page.locator(".portfolioPane").evaluate("e => e.scrollWidth <= e.clientWidth")
    page.evaluate("document.documentElement.style.fontSize=''")
    page.set_viewport_size(dict(width=390, height=820))
    assert post(path + "/projects", dict(revision=get(path).json()["revision"], offer="offer", request_id="blocked")).status == 409
    page.get_by_role("button", name="在地图中查看").click()
    expect(page.locator(".orbit.selected")).to_have_attribute("data-node", "n0")
    unblock()  # Simulate another session completing the prerequisite.
    page.get_by_role("button", name="返回", exact=True).click()
    expect(page.get_by_role("dialog", name="实战提议")).to_be_visible()
    page.get_by_role("button", name="重新读取提议").click()
    # Losing the local create response keeps this offer as the recovery target.
    def lose_start(route):
        if route.request.method == "POST":
            route.fetch()
            route.abort()
        else:
            route.continue_()
    page.route("**/api/coaches/pc/projects", lose_start)
    page.get_by_role("button", name="开始实战").click()
    page.get_by_role("button", name="重新读取", exact=True).wait_for()
    page.unroute("**/api/coaches/pc/projects", lose_start)
    page.get_by_role("button", name="重新读取", exact=True).click()
    expect(page.get_by_role("dialog", name="实战提议")).to_be_visible()
    page.get_by_role("button", name="查看已开始的实战").click()
    expect(page.get_by_label("作品原稿")).to_be_visible()
    assert len(get(path + "/projects").json()["projects"]) == 1
    project = get(path + "/projects").json()["projects"][0]["id"]
    url = path + "/projects/" + project
    assert get(path).json()["exercise"]["id"] == "original"
    assert page.get_by_label("消息", exact=True).input_value() == "普通对话草稿"
    assert page.locator(".upload").count() == 1
    page.get_by_label("作品原稿").fill("初稿说明读者困难")
    page.get_by_text("引用已有材料", exact=True).click()
    page.get_by_role("button", name="读取材料记录").click()
    page.get_by_role("button", name="证据.txt · 引用").click()
    with page.expect_response(lambda r: r.request.method == "POST" and r.url.endswith("/projects/" + project)) as saving:
        page.get_by_role("button", name="保存草稿").click()
    assert saving.value.ok, saving.value.text()
    expect(page.get_by_label("作品原稿")).to_have_value("初稿说明读者困难")
    saved = get(url).json()["project"]["draft"]
    assert saved["materials"] == [dict(turn="ev1", index=0)]
    page.reload()
    page.locator(".inbox").wait_for()
    page.evaluate("enter('pc')")
    offer()
    page.get_by_role("button", name="查看已开始的实战").click()
    expect(page.get_by_label("作品原稿")).to_have_value("初稿说明读者困难")
    bump_revision()
    page.get_by_role("button", name="提交作品").click()
    page.get_by_role("button", name="重新读取实战").click()
    expect(page.get_by_label("作品原稿")).to_have_value("初稿说明读者困难")
    page.get_by_role("button", name="提交作品").click()
    expect(page.get_by_text("待完善", exact=True)).to_be_visible()
    page.get_by_label("作品原稿").fill("第二稿明确读者并写出验证范围")
    # The actual server completes the request, but the browser loses its response.
    def lose_response(route):
        if route.request.method != "POST":
            return route.continue_()
        route.fetch()
        route.abort()
    page.route("**/projects/" + project, lose_response)
    page.get_by_role("button", name="提交作品").click()
    expect(page.get_by_role("button", name="为已达标原稿准备复验题")).to_be_visible()
    page.unroute("**/projects/" + project, lose_response)
    data = get(url).json()
    original = data["project"]["submissions"][-1]["id"]
    assert data["project"]["submissions"][-1]["independent"]
    assert len([c for c in calls if c[0] == "submit"]) == 2
    assert [c for c in calls if c[0] == "submit"][0][3] == [dict(turn="ev1", index=0)]
    assert len(receipt_reads) >= 2
    page.get_by_role("button", name="对照两稿").click()
    expect(page.get_by_role("dialog", name="同标准两稿对照")).to_be_visible()
    page.get_by_role("button", name="返回实战").click()

    # The same accepted draft is advertised by both real read-only endpoints.
    pending = next(p for p in get("/api/week?minutes=30").json()["project_pending"]
                   if p["project"] == project)
    assert pending == dict(coach="pc", project=project, parent=original,
                           revision=data["revision"], version=data["project"]["version"],
                           title=data["project"]["spec"]["title"],
                           status="needs_question", action="prepare_transfer")
    assert get(path + "/resume").json()["project_pending"] == [pending]
    assert not any(k in pending for k in ("question", "criteria", "date"))
    page.get_by_role("dialog", name="实战详情").get_by_role("button", name="返回来源").click()
    page.get_by_role("dialog", name="实战提议").get_by_role("button", name="返回来源").click()
    expect(page.get_by_label("消息", exact=True)).to_have_value("普通对话草稿")
    page.reload()
    page.locator(".inbox").wait_for()
    page.evaluate("enter('pc')")
    page.locator(".historyProjectPending").get_by_role("button", name="查看实战待办").click()
    expect(page.get_by_role("dialog", name="实战待办")).to_be_visible()
    assert not any(body.get("action") == "prepare_transfer" for _, body in writes)
    page.get_by_role("dialog", name="实战待办").get_by_role("button", name="返回", exact=True).click()
    page.get_by_role("button", name="返回私教").click()
    page.get_by_role("button", name="成长", exact=True).click()
    page.get_by_role("button", name=re.compile("日程")).click()
    page.get_by_role("button", name="查看实战待办").click()
    expect(page.get_by_role("dialog", name="实战待办")).to_be_visible()
    assert not any(body.get("action") == "prepare_transfer" for _, body in writes)
    # The first request never reaches the server. An unknown receipt forbids retry.
    def offline(route):
        if route.request.method == "POST":
            route.abort()
        else:
            route.continue_()
    receipt_status = ["unknown"]
    def unknown(route):
        route.fulfill(json=dict(status=receipt_status[0], revision=data["revision"], version=data["project"]["version"]))
    page.route("**/projects/" + project, offline)
    page.route("**/projects/" + project + "/requests/*", unknown)
    page.get_by_role("button", name="准备复验题", exact=True).click()
    expect(page.get_by_text("结果不明确", exact=False)).to_be_visible()
    assert not page.get_by_role("button", name="核对后重试原请求").count()
    first_request = writes[-1][1]["request_id"]
    receipt_status[0] = "running"
    page.get_by_role("button", name="再次检查").click()
    expect(page.get_by_text("正在处理", exact=False)).to_be_visible()
    assert not page.get_by_role("button", name="核对后重试原请求").count()
    page.unroute("**/projects/" + project, offline)
    page.unroute("**/projects/" + project + "/requests/*", unknown)
    page.get_by_role("button", name="再次检查").click()
    page.get_by_role("button", name="核对后重试原请求").click()
    expect(page.get_by_label("复验作答")).to_be_visible()
    assert writes[-1][1]["request_id"] == first_request
    prepared = get(url).json()
    assert prepared["project"]["transfer"]["parent"] == original
    assert prepared["project"]["submissions"][-1]["independent"]
    assert len([c for c in calls if c[0] == "prepare_transfer"]) == 1
    assert get(path + "/resume").json()["project_pending"] == []
    assert not any(p["project"] == project for p in get("/api/week?minutes=30").json()["project_pending"])
    prepare_payload = [body for _, body in writes if body.get("action") == "prepare_transfer"][-1]
    replay = post(url, prepare_payload)
    assert replay.ok and replay.json()["project"]["transfer"] == prepared["project"]["transfer"]
    assert len([c for c in calls if c[0] == "prepare_transfer"]) == 1
    count = len(writes)
    page.reload()
    page.locator(".inbox").wait_for()
    page.evaluate("enter('pc')")
    offer()
    page.get_by_role("button", name="查看已开始的实战").click()
    expect(page.get_by_text(prepared["project"]["transfer"]["question"], exact=True)).to_be_visible()
    assert len(writes) == count
    page.get_by_label("这次使用了帮助").check()
    expect(page.get_by_role("button", name="提交独立复验")).to_be_disabled()
    page.get_by_label("这次使用了帮助").uncheck()
    page.get_by_label("复验作答").fill("换情境说明夜间读者的困难和验证范围")
    page.get_by_role("button", name="提交独立复验").click()
    expect(page.get_by_text("已完成", exact=False)).to_be_visible()
    result = get(url).json()["project"]
    assert result["submissions"][-1]["kind"] == "transfer"
    assert result["submissions"][-1]["parent"] == original
    assert get(path).json()["exercise"]["id"] == "original"
    assert get(path).json()["done"] == ["n0"]
    # Correcting a project assessment preserves the old review and removes qualification.
    page.locator('[data-submission="' + original + '"]').click()
    page.get_by_role("button", name="更正此项点评").first.click()
    page.get_by_label("更正说明").fill("需要核对引用范围")
    page.get_by_role("button", name="确认更正点评").click()
    expect(page.get_by_text("已更正 · 需要核对引用范围")).to_be_visible()
    page.get_by_role("button", name="返回实战").click()
    assert get(url).json()["project"]["transfer_state"] == "needs_revision"
    assert post(url, dict(revision=data["revision"], version=data["project"]["version"],
                          action="draft", request_id="stale", text="旧版本")).status == 409
    # A later route change makes the frozen project read-only; archival keeps its submissions.
    change_scope()
    page.get_by_role("dialog", name="实战详情").get_by_role("button", name="返回来源").click()
    page.get_by_role("button", name="查看已开始的实战").click()
    expect(page.get_by_text("历史作品仍可查看。此实战不能继续提交。")).to_be_visible()
    assert not page.get_by_role("button", name="提交作品").count()
    page.get_by_role("button", name="归档实战").click()
    page.get_by_role("button", name="确认归档").click()
    expect(page.get_by_text("已归档", exact=False)).to_be_visible()
    archived = get(url).json()["project"]
    assert archived["status"] == "archived" and len(archived["submissions"]) == 3

    # Open the original assessment from its message menu and change one criterion.
    page.evaluate("enter('pc')")
    page.get_by_role("button", name="更多工具").click()
    page.get_by_role("button", name="实战作品").click()
    page.get_by_role("button", name="查看作答依据").click()
    expect(page.locator("[data-source]")).to_have_count(20)
    page.get_by_role("button", name="更多记录").click()
    expect(page.locator("[data-source]")).to_have_count(22)
    page.get_by_role("button", name="关闭", exact=True).click()
    other = page.request.post("/api/auth/register", data=dict(name="另一账号", password="isolated-test")).json()
    assert page.request.get(path + "/evidence/ev1", headers={"Authorization": "Bearer " + other["token"]}).status in (403, 404)
    page.locator('[data-message-id="ev1"] .reply').click(button="right")
    # Simulate a 403 response for the UI; cross-account authorization above uses the real API.
    def forbidden(route):
        route.fulfill(status=403, json={"detail": "无权查看此依据"})
    page.route("**/api/coaches/pc/evidence/ev1", forbidden)
    page.get_by_role("button", name="查看作答依据").click()
    expect(page.get_by_text("无权查看此依据")).to_be_visible()
    page.unroute("**/api/coaches/pc/evidence/ev1", forbidden)
    page.get_by_role("button", name="重新读取").click()
    expect(page.get_by_text("当前授权依据")).to_be_visible()
    section = page.locator("[data-criteria] .portfolioMark").first
    section.get_by_role("button", name="更正或撤回此项").click()
    page.get_by_label("更正说明").fill("第一项引用需要更正")
    page.get_by_role("button", name="确认更正", exact=True).click()
    expect(page.get_by_text("分项已更正", exact=True).first).to_be_visible()
    evidence = get(path + "/evidence/ev1").json()
    revision = get(path + "/evidence?limit=1").json()["revision"]
    scope = evidence["scope"]
    ref = path + "/evidence/ev1/reference?node=n0&scope=" + scope + "&revision=" + str(revision)
    assert get(ref).status == 404
    assert get(ref + "&criterion_index=0").status == 404
    remaining = get(ref + "&criterion_index=1").json()
    assert remaining["mark"]["title"] == "说明范围" and "excerpt" not in remaining
    page.locator("[data-criteria] .portfolioMark").nth(1).get_by_role("button", name="核对分项权限").click()
    expect(page.get_by_text("保留的判断：说明范围 · met")).to_be_visible()
    page.get_by_role("button", name="更正或撤回整份依据").click()
    page.get_by_role("button", name="撤回整份依据", exact=True).click()
    page.get_by_role("button", name="确认撤回").click()
    expect(page.get_by_text("已撤回", exact=True).first).to_be_visible()
    page.get_by_role("button", name="查看历史原作").click()
    expect(page.get_by_role("dialog", name="作答依据详情").get_by_text("旧原文包含两项判断")).to_be_visible()
    evidence = get(path + "/evidence/ev1").json()
    assert evidence["response"] == "旧原文包含两项判断" and not evidence["reference"]["quotable"]
    revision = get(path + "/evidence?limit=1").json()["revision"]
    assert get(path + "/evidence/ev1/reference?node=n0&scope=" + scope + "&revision=" + str(revision)).status == 404
    page.get_by_role("dialog", name="作答依据详情").get_by_role("button", name="关闭").click()
    page.get_by_role("button", name="返回私教").click()
    page.get_by_role("button", name="成长", exact=True).click()
    page.locator(".compareLine").first.click()
    expect(page.get_by_text("部分依据已更正、撤回或过期，不能作为改善证明。")).to_be_visible()
    assert not page.locator("#twoAttempts").count()
    assert not errors, errors


if __name__ == "__main__":
    model.grade_project, model.project_question = grade, question
    def no_model(*_):
        raise AssertionError("Unexpected model call")
    model.decide = no_model
    with tempfile.TemporaryDirectory() as work, socket.socket() as sock:
        os.environ["ATLAS_DB"] = work + "/projects.db"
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
    print("Projects browser flow passed (real week/resume pending API, scripted model)")
