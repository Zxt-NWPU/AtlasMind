"""Cold-browser regression for unsent special-practice answers.

This uses the visible AtlasMind practice flow and an isolated temporary SQLite
database.  Every cold restart closes every page and the persistent Chrome
context, then opens the same profile again.  No product implementation detail
is used to locate or restore a draft.
"""

import json
import os
from pathlib import Path
import re
import socket
import tempfile
import threading
import time
from urllib.parse import urlsplit

import uvicorn
from playwright.sync_api import sync_playwright

from atlas import model
import atlas.web as service_module

app = service_module.app


SENTINEL = "__attempt_draft_closed_tab_probe__"
PASSWORD = "testing-only"


class Checks:
    def __init__(self):
        self.failures = []
        self.passes = 0

    def expect(self, label, condition, detail=""):
        if condition:
            self.passes += 1
            print("PASS " + label)
        else:
            message = label + (": " + detail if detail else "")
            self.failures.append(message)
            print("FAIL " + message)

    def require(self, label, condition, detail=""):
        if not condition:
            raise AssertionError(label + (": " + detail if detail else ""))

    def finish(self):
        print(f"Checks passed: {self.passes}; failed: {len(self.failures)}")
        if self.failures:
            raise AssertionError("\n".join(self.failures))


def create_identity(api, base, name):
    response = api.post(
        base + "/api/auth/register",
        data={"name": name, "password": PASSWORD},
    )
    if response.status != 200:
        raise AssertionError(f"register {name}: HTTP {response.status} {response.text()}")
    token = response.json()["token"]
    headers = {"Authorization": "Bearer " + token}
    created = api.post(
        base + "/api/coaches", headers=headers, data={"guide": "paper"}
    )
    if created.status != 200:
        raise AssertionError(f"create paper coach: HTTP {created.status} {created.text()}")
    return token, created.json()["id"]


def state_for(api, base, token, cid):
    response = api.get(
        base + "/api/coaches/" + cid,
        headers={"Authorization": "Bearer " + token},
    )
    if response.status != 200:
        raise AssertionError(f"read coach {cid}: HTTP {response.status} {response.text()}")
    return response.json()


def watch_turn_posts(context, events):
    def record(request):
        if request.method == "POST" and urlsplit(request.url).path.endswith("/turn"):
            events.append(request.url)

    context.on("request", record)


def launch_profile(playwright, profile, viewport, events):
    context = playwright.chromium.launch_persistent_context(
        user_data_dir=str(profile),
        channel="chrome",
        headless=True,
        viewport=viewport,
        locale="zh-CN",
        args=["--no-first-run", "--disable-default-apps"],
    )
    watch_turn_posts(context, events)
    page = context.pages[0] if context.pages else context.new_page()
    return context, page


def cold_close(context):
    browser = context.browser
    for page in list(context.pages):
        try:
            page.close()
        except Exception:
            pass
    context.close()
    return browser is None or not browser.is_connected()


def enter_inbox(page, base, token):
    page.goto(base)
    persisted = page.evaluate("() => localStorage.getItem('atlasToken')")
    if persisted != token:
        # This is only used on the first launch.  On a cold restart the test
        # checks persistence and does not seed the token again.
        page.evaluate("t => localStorage.setItem('atlasToken', t)", token)
        page.reload()
    page.locator(".thread .row").first.wait_for()
    rows = page.locator(".thread .row")
    rows.first.click()
    page.wait_for_function("typeof chatHistory !== 'undefined' && chatHistory?.ready")


def start_points_case(page):
    page.get_by_label("更多工具").click()
    page.locator(".chatMenu summary").filter(has_text="更多练法").click()
    page.get_by_role("button", name="百分点", exact=True).click()
    page.locator("#answer").wait_for()


def resume_points_case(page):
    button = page.get_by_role("button", name=re.compile(r"继续对练 · 第 \d+ 问"))
    button.wait_for()
    button.click()
    page.locator("#answer").wait_for()


def cold_reopen_to_answer(playwright, profile, base, token, events, checks, label):
    context, page = launch_profile(
        playwright, profile, {"width": 390, "height": 820}, events
    )
    page.goto(base)
    token_after_restart = page.evaluate("() => localStorage.getItem('atlasToken')")
    session_sentinel = page.evaluate("k => sessionStorage.getItem(k)", SENTINEL)
    checks.expect(label + " · 同一 profile 保留登录", token_after_restart == token)
    checks.expect(label + " · 上一进程 sessionStorage 已消失", session_sentinel is None)
    page.locator(".thread .row").first.wait_for()
    rows = page.locator(".thread .row")
    rows.first.click()
    page.wait_for_function("typeof chatHistory !== 'undefined' && chatHistory?.ready")
    return context, page


def close_probe(page):
    page.evaluate(
        "([k,v]) => sessionStorage.setItem(k,v)",
        [SENTINEL, "written by the old browser process"],
    )


def restart_and_resume(playwright, api, context, page, profile, base, token, cid,
                       events, checks, label, expected_state, draft, helped=None):
    posts, history = len(events), len(expected_state["history"])
    expected_ex = expected_state.get("exercise") or {}
    close_probe(page)
    checks.expect(label + " · 浏览器进程可完整关闭", cold_close(context))
    context, page = cold_reopen_to_answer(
        playwright, profile, base, token, events, checks, label
    )
    reopened = state_for(api, base, token, cid)
    current = reopened.get("exercise") or {}
    checks.expect(
        label + " · 题目与服务端状态一致",
        current.get("id") == expected_ex.get("id")
        and current.get("prompt") == expected_ex.get("prompt"),
    )
    checks.expect(
        label + " · 恢复前没有自动提交",
        len(events) == posts and len(reopened["history"]) == history,
        f"turn POST {posts}->{len(events)}, history {history}->{len(reopened['history'])}",
    )
    resume_points_case(page)
    checks.expect(label + " · 未提交答案恢复", page.locator("#answer").input_value() == draft)
    if helped is not None:
        checks.expect(label + " · 提示标记恢复", page.locator("#helped").is_checked() is helped)
    checks.expect(label + " · 继续不发 turn", len(events) == posts)
    return context, page


def main_flow(playwright, api, base, token, cid, work, checks):
    profile = work / "profile-primary"
    profile.mkdir()
    events = []
    context, page = launch_profile(
        playwright, profile, {"width": 390, "height": 820}, events
    )
    enter_inbox(page, base, token)
    page.on("pageerror", lambda error: print("PAGEERROR " + str(error)))
    start_points_case(page)
    initial = state_for(api, base, token, cid)
    initial_ex = initial.get("exercise") or {}
    checks.require(
        "paper points case starts through the real UI",
        initial_ex.get("case_kind") == "points" and initial_ex.get("kind") == "dialogue",
        json.dumps(initial_ex, ensure_ascii=False),
    )
    checks.require("fixed UI start does not call a model", len(events) == 1, str(events))
    case_id = initial_ex["id"]
    case_prompt = initial_ex["prompt"]

    # Three genuine cold browser launches.  sessionStorage is deliberately
    # proven to be gone with a per-process sentinel before re-entering chat.
    for attempt_no in range(1, 4):
        draft = f"第{attempt_no}次冷启动保留的中文草稿：乙组高10个百分点。"
        page.locator("#answer").fill(draft)
        checks.expect(f"cold cycle {attempt_no} · 草稿输入可见", page.locator("#answer").input_value() == draft)
        before = state_for(api, base, token, cid)
        context, page = restart_and_resume(
            playwright, api, context, page, profile, base, token, cid,
            events, checks, f"cold cycle {attempt_no}", before, draft,
        )

    # Clearing is itself a saved user action: after a cold start it must remain
    # empty, and it must not create a history entry.
    page.locator("#answer").fill("")
    before_clear = state_for(api, base, token, cid)
    context, page = restart_and_resume(
        playwright, api, context, page, profile, base, token, cid,
        events, checks, "clear", before_clear, "",
    )

    # A hint is an explicit server action.  The answer and the learner's
    # helped marker typed after it must survive a separate process death.
    hint_posts = len(events)
    page.get_by_role("button", name="给我提示", exact=True).click()
    page.locator(".questionHints").wait_for()
    checks.expect("hint · 显式点按只发一次请求", len(events) == hint_posts + 1)
    hinted = state_for(api, base, token, cid)
    hint_ex = hinted.get("exercise") or {}
    checks.expect("hint · 服务端记录仍绑定原题", hint_ex.get("id") == case_id)
    page.locator("#answer").fill("我看过提示，乙组高10个百分点。")
    page.locator("#helped").check()
    helped_draft = page.locator("#answer").input_value()
    context, page = restart_and_resume(
        playwright, api, context, page, profile, base, token, cid,
        events, checks, "hint", hinted, helped_draft, helped=True,
    )

    # A deliberately wrong unit is submitted explicitly and produces the next
    # feedback turn.  A new unsent answer after that feedback still belongs to
    # the same challenge and must survive cold restart.
    page.locator("#answer").fill("10%")
    posts_before_wrong = len(events)
    page.get_by_role("button", name="回答", exact=True).click()
    page.locator(".coachAnswer").wait_for()
    failed_state = state_for(api, base, token, cid)
    failed_ex = failed_state.get("exercise") or {}
    checks.expect(
        "wrong unit · 反馈后转到同组数据的下一问",
        failed_ex.get("case_kind") == "points"
        and failed_ex.get("prompt") != case_prompt
        and failed_ex.get("comparison") == initial_ex.get("comparison")
        and len(failed_ex.get("path", [])) == len(hint_ex.get("path", [])) + 1
        and failed_ex["path"][-1].get("answer") == "10%",
        json.dumps(failed_ex, ensure_ascii=False),
    )
    checks.expect("wrong unit · 请求由用户提交触发", len(events) == posts_before_wrong + 1)
    retry_draft = "收到反馈后的未提交答案：10个百分点。"
    case_id = failed_ex.get("id")
    page.locator("#answer").fill(retry_draft)
    context, page = restart_and_resume(
        playwright, api, context, page, profile, base, token, cid,
        events, checks, "retry", failed_state, retry_draft, helped=True,
    )

    # Explicitly submit the correct follow-up, start another question, and end
    # that replacement with a separate confirmation.  Neither action may
    # submit the following unsent draft.
    page.locator("#answer").fill("10个百分点")
    page.get_by_role("button", name="回答", exact=True).click()
    page.get_by_role("button", name="换一题", exact=True).wait_for()
    completed = state_for(api, base, token, cid)
    checks.expect("submit · 明确提交后原题结束", completed.get("exercise") is None)
    history_after_submit = len(completed["history"])
    posts_after_submit = len(events)
    page.get_by_role("button", name="换一题", exact=True).click()
    page.locator("#answer").wait_for()
    replacement = state_for(api, base, token, cid).get("exercise") or {}
    replacement_id = replacement.get("id")
    checks.expect(
        "replace · 换题打开不同服务端题目",
        bool(replacement_id) and replacement_id != case_id and replacement.get("case_kind") == "points",
        json.dumps(replacement, ensure_ascii=False),
    )
    checks.expect("replace · 新题草稿为空", page.locator("#answer").input_value() == "")
    old_draft = "新题结束前不应写入的答案：99个百分点。"
    page.locator("#answer").fill(old_draft)
    page.get_by_role("button", name="结束练习", exact=True).click()
    page.get_by_role("button", name="确认结束", exact=True).click()
    page.wait_for_function("!document.querySelector('#answer')")
    ended = state_for(api, base, token, cid)
    checks.expect("end · 确认结束后无活动题", ended.get("exercise") is None)
    checks.expect(
        "end · 结束时未提交的新题答案没有进入历史",
        old_draft not in json.dumps(ended["history"], ensure_ascii=False),
    )
    checks.expect(
        "end · 只记录明确提交和结束动作",
        len(ended["history"]) >= history_after_submit
        and len(events) == posts_after_submit + 2,
        f"history {history_after_submit}->{len(ended['history'])}; turn POST {posts_after_submit}->{len(events)}",
    )
    final_posts = len(events)
    close_probe(page)
    checks.expect("end · 浏览器进程可完整关闭", cold_close(context))
    context, page = cold_reopen_to_answer(
        playwright, profile, base, token, events, checks, "after-end"
    )
    state_after_end = state_for(api, base, token, cid)
    checks.expect("end · 冷启动后没有旧活动题", state_after_end.get("exercise") is None)
    checks.expect("end · 冷启动没有自动发 turn", len(events) == final_posts)
    checks.expect("end · 私教聊天没有旧题继续入口", page.locator(".continueLive").count() == 0)
    checks.expect("end · 私教聊天没有带出旧答案", page.locator("#answer").count() == 0)
    clean_exit = cold_close(context)
    checks.expect("end · 测试 profile 关闭", clean_exit)
    return profile


def account_isolation(playwright, api, base, owner_token, owner_cid, profile, work, checks):
    other_name = "冷启动隔离学员乙"
    other_token, other_cid = create_identity(api, base, other_name)
    denied = api.get(
        base + "/api/coaches/" + owner_cid,
        headers={"Authorization": "Bearer " + other_token},
    )
    checks.expect("account · 另一账号不能读取原私教", denied.status == 404, str(denied.status))
    isolated = state_for(api, base, other_token, other_cid)
    checks.expect("account · 另一账号没有原题活动状态", isolated.get("exercise") is None)

    events = []
    context, page = launch_profile(
        playwright, profile, {"width": 390, "height": 820}, events
    )
    enter_inbox(page, base, owner_token)
    start_points_case(page)
    private_draft = "甲账号尚未提交的专属草稿：乙组高10个百分点。"
    page.locator("#answer").fill(private_draft)
    owner_posts = len(events)

    # Switch accounts in this exact Chrome profile.  A second profile would
    # only prove profile separation, not that one user's saved attempt is
    # hidden when another user signs in on the same device.
    page.get_by_label("返回", exact=True).click()
    page.get_by_label("返回私教", exact=True).click()
    page.get_by_role("button", name="我的", exact=True).click()
    page.get_by_text("退出登录", exact=True).click()
    page.get_by_role("heading", name="欢迎回来", exact=True).wait_for()
    page.get_by_label("昵称", exact=True).fill(other_name)
    page.get_by_label("密码", exact=True).fill(PASSWORD)
    page.get_by_role("button", name="登录", exact=True).click()
    page.locator(".thread .row").first.wait_for()
    page.locator(".thread .row").first.click()
    page.wait_for_function("typeof chatHistory !== 'undefined' && chatHistory?.ready")
    state = state_for(api, base, other_token, other_cid)
    checks.expect("account · 同 profile 切号后没有原账号活动题", state.get("exercise") is None)
    checks.expect("account · 同 profile 切号后没有续练卡", page.locator(".continueLive").count() == 0)
    checks.expect("account · 同 profile 切号后没有原账号草稿", private_draft not in page.locator("body").inner_text())
    checks.expect("account · 同 profile 切号后没有原账号作答框", page.locator("#answer").count() == 0)
    checks.expect("account · 切号打开另一私教没有自动 turn", len(events) == owner_posts)
    checks.expect(
        "account · 同 profile 切号后打开另一私教",
        page.locator("header.chatTop b").inner_text() == state.get("name"),
        page.locator("header.chatTop b").inner_text(),
    )
    checks.expect("account · 切号 profile 可关闭", cold_close(context))


def main():
    checks = Checks()
    service_root = Path(__file__).resolve().parents[1] / "services" / "coach"
    imported_service = Path(service_module.__file__).resolve()
    checks.require(
        "service imported from this working tree",
        service_root.resolve() in imported_service.parents,
        str(imported_service),
    )
    model_calls = []

    def unexpected_model(*args, **kwargs):
        model_calls.append((args, kwargs))
        raise AssertionError("fixed special-practice flow must not call a model")

    model.decide = unexpected_model
    with tempfile.TemporaryDirectory(prefix="atlas-attempt-draft-") as folder:
        work = Path(folder)
        os.environ["ATLAS_DB"] = str(work / "attempt-draft.db")
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
            thread = threading.Thread(
                target=server.run, kwargs={"sockets": [sock]}, daemon=True
            )
            thread.start()
            while not server.started:
                checks.require("temporary service started", thread.is_alive())
                time.sleep(0.05)
            base = "http://127.0.0.1:" + str(sock.getsockname()[1])
            try:
                with sync_playwright() as playwright:
                    api = playwright.request.new_context()
                    token, cid = create_identity(api, base, "冷启动读图学员甲")
                    profile = main_flow(playwright, api, base, token, cid, work, checks)
                    account_isolation(playwright, api, base, token, cid, profile, work, checks)
                    api.dispose()
            finally:
                server.should_exit = True
                thread.join(timeout=5)
                checks.require("temporary service stopped", not thread.is_alive())
    checks.expect("model · fixed practice called no model", not model_calls)
    checks.finish()
    print("Attempt draft cold-browser regression passed")


if __name__ == "__main__":
    main()
