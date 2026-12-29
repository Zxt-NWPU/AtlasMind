"""Issue 16 small-lesson continuity checks with a disposable API and Chrome."""
import json
import base64
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import uuid
import zipfile

import uvicorn
from playwright.sync_api import sync_playwright

from atlas import api, model
from atlas.domain import Decision
from atlas.web import app


def no_model(*args, **kwargs):
    raise AssertionError("Unexpected model call in continuity checks")


def scripted(state, turn, *_args):
    if turn.command == "hint":
        return Decision(action="teach", reply=f"合成提示第 {turn.hint_level} 级。"), []
    assert turn.command == "talk" and turn.text == "合成教学消息"
    return Decision(action="teach", reply="这是隔离测试的脚本回复。"), []


def setup(page, base, name="小课连续性测试", interview=True):
    request = page.context.request
    auth = request.post(base + "/api/auth/register", data={
        "name": name, "password": "only-for-test"
    }).json()
    headers = {"Authorization": "Bearer " + auth["token"]}
    coach = request.post(base + "/api/coaches", headers=headers, data={"guide": "uke"}).json()["id"]
    path = base + "/api/coaches/" + coach
    if interview:
        response = request.post(path + "/turn", headers=headers, data={
            "command": "interview", "revision": 0, "request_id": "continuity_original"
        })
        assert response.ok, response.text()
        original = response.json()
    else:
        original = request.get(path, headers=headers).json()
    page.goto(base)
    page.evaluate("t => localStorage.setItem('atlasToken', t)", auth["token"])
    page.reload()
    page.locator(".row").filter(has_text=original["name"]).first.click()
    return request, headers, path, original


def open_panel(page):
    page.get_by_label("更多工具").click()
    page.get_by_text("小课续练", exact=True).click()
    page.locator(".studyPanel").wait_for()


def screenshot(page, name):
    target = Path(__file__).resolve().parents[1] / "docs/mobile/issue16-continuity"
    target.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(target / name), animations="disabled")


def close_panel(page):
    page.get_by_label("关闭", exact=True).click()


def resume(request, headers, path):
    response = request.get(path + "/resume", headers=headers)
    assert response.ok, response.text()
    return response.json()


def live(request, headers, path):
    response = request.get(path + "/live-activity", headers=headers)
    assert response.ok and "no-store" in response.headers["cache-control"]
    return response.json()


def run(page, base, now):
    request, headers, path, original = setup(page, base)
    page.set_default_timeout(10000)
    errors, posts = [], []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("request", lambda r: posts.append(json.loads(r.post_data))
            if r.method == "POST" and r.url == path + "/turn" else None)
    first = resume(request, headers, path)
    assert live(request, headers, path)["state"] == "end"
    open_panel(page)
    page.get_by_role("button", name="开始小课", exact=True).wait_for()
    screenshot(page, "after.png")
    assert not posts and resume(request, headers, path) == first

    # Browser font and keyboard-sized viewport simulation, not an Android keyboard.
    label = page.locator(".studyPanel label span").first
    old = label.text_content()
    label.evaluate("el => el.textContent = '很长的中文练习标准需要完整折行，'.repeat(22)")
    for width in (320, 390, 432):
        page.set_viewport_size({"width": width, "height": 460})
        page.evaluate("document.documentElement.style.fontSize = '125%'")
        assert page.locator(".studyPanel").evaluate("e => e.scrollWidth <= e.clientWidth")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        start = page.get_by_role("button", name="开始小课", exact=True)
        start.scroll_into_view_if_needed()
        box = start.bounding_box()
        assert box and 0 <= box["x"] and box["x"] + box["width"] <= width + 1
        assert box["y"] < 460 and box["y"] + box["height"] > 0
    label.evaluate("(el, text) => el.textContent = text", old)
    page.evaluate("document.documentElement.style.fontSize = ''")
    page.set_viewport_size({"width": 390, "height": 820})

    # A double click must issue only one explicit start.
    page.get_by_role("button", name="开始小课", exact=True).evaluate("el => { el.click(); el.click(); }")
    page.locator(".studyPanel [data-original].primary").wait_for()
    screenshot(page, "active.png")
    active = resume(request, headers, path)
    snapshot = live(request, headers, path)
    assert len(posts) == 1 and posts[0]["lesson_action"] == "start"
    assert active["exercise"]["id"] == first["exercise"]["id"]
    assert snapshot["state"] == "active" and snapshot["round"] == 1
    assert live(request, headers, path)["expires_ms"] == snapshot["expires_ms"]
    # An active lesson may cross midnight without becoming a new task.
    now[0] += 60
    crossed = live(request, headers, path)
    assert crossed["activity"] == snapshot["activity"] and crossed["expires_ms"] == snapshot["expires_ms"]
    assert resume(request, headers, path)["exercise"]["id"] == first["exercise"]["id"]
    route = page.evaluate("studyActivity.route")
    page.get_by_role("button", name="打开原练习", exact=True).click()
    page.get_by_label("对练回答").wait_for()
    page.get_by_text("给我提示", exact=False).click()
    page.get_by_text("再提示一点", exact=False).click()
    page.get_by_label("对练回答").fill("保留这段未提交的练习草稿")
    with page.expect_file_chooser() as selected:
        page.get_by_role("button", name="附件", exact=True).click()
    selected.value.set_files({"name": "合成材料.txt", "mimeType": "text/plain", "buffer": b"synthetic material"})
    page.locator("#attached").get_by_text("合成材料.txt", exact=False).wait_for()
    page.get_by_label("返回", exact=True).first.click()

    # Hold an actual older live response while a pause commits and its reply is lost.
    held = []
    def hold_live(route):
        held.append((route, route.fetch()))
    page.route("**/live-activity", hold_live)
    open_panel(page)
    for _ in range(100):
        if held:
            break
        page.wait_for_timeout(30)
    assert held
    lost = []
    def commit_then_drop(route):
        lost.append(json.loads(route.request.post_data)["request_id"])
        assert route.fetch().ok
        route.abort()
    page.route("**/turn", commit_then_drop, times=1)
    page.get_by_role("button", name="暂停小课", exact=True).click()
    page.get_by_role("button", name="继续小课", exact=True).wait_for()
    assert request.get(path + "/turns/" + lost[0], headers=headers).json()["status"] == "completed"
    assert len([p for p in posts if p.get("request_id") == lost[0]]) == 1
    held[0][0].fulfill(response=held[0][1])
    page.unroute("**/live-activity", hold_live)
    page.wait_for_timeout(100)
    assert not page.evaluate("Boolean(studyActivity)")
    paused = resume(request, headers, path)
    assert live(request, headers, path)["state"] == "end"
    assert paused["exercise"]["id"] == first["exercise"]["id"]
    assert paused["lesson_session"]["hint_level"] == 2

    # Crossing a day never resumes or replaces the paused original.
    now[0] += 86400
    before_posts = len(posts)
    close_panel(page)
    open_panel(page)
    page.get_by_role("button", name="继续小课", exact=True).wait_for()
    assert live(request, headers, path)["state"] == "end" and len(posts) == before_posts
    page.get_by_role("button", name="打开原练习", exact=True).click()
    assert page.get_by_label("对练回答").input_value() == "保留这段未提交的练习草稿"
    assert page.locator(".questionHints").count() == 1
    page.locator("#attached").get_by_text("合成材料.txt", exact=False).wait_for()
    page.get_by_label("返回", exact=True).first.click()
    open_panel(page)

    # A request lost before execution is retried only after checking the same receipt.
    absent = []
    def drop_before_commit(route):
        absent.append(json.loads(route.request.post_data)["request_id"])
        route.abort()
    page.route("**/turn", drop_before_commit, times=1)
    page.get_by_role("button", name="继续小课", exact=True).click()
    page.get_by_role("button", name="重试这次操作", exact=True).click()
    page.get_by_role("button", name="暂停小课", exact=True).wait_for()
    assert [p["request_id"] for p in posts].count(absent[0]) == 2
    resumed = resume(request, headers, path)
    live_again = live(request, headers, path)
    assert live_again["state"] == "active" and live_again["since_ms"] > snapshot["since_ms"]
    assert resumed["exercise"] == paused["exercise"]
    page.locator(".studyPanel [data-original].primary").wait_for()

    # A failed read never opens or writes; retry fetches the same original.
    page.route("**/live-activity", lambda route: route.abort(), times=1)
    page.get_by_role("button", name="打开原练习", exact=True).click()
    page.get_by_text("暂时无法读取原题。已有练习和作答仍可保留。", exact=True).wait_for()
    page.get_by_role("button", name="重新读取", exact=True).click()
    page.locator(".studyPanel [data-original].primary").wait_for()

    # Expiry is enforced on click; a read cannot extend the deadline.
    now[0] += 900
    assert live(request, headers, path)["state"] == "end"
    before_posts = len(posts)
    page.get_by_role("button", name="打开原练习", exact=True).click()
    page.get_by_text("活动已变化或结束，请重新读取小课。", exact=True).wait_for()
    page.get_by_role("button", name="重新读取", exact=True).click()
    page.get_by_role("button", name="打开原练习", exact=True).wait_for()
    page.get_by_text("活动动态已结束，仍可打开原练习。", exact=True).wait_for()
    assert len(posts) == before_posts
    # A delayed active snapshot at the same revision cannot undo a seen end.
    page.route("**/live-activity", lambda route: route.fulfill(json=live_again), times=1)
    close_panel(page)
    open_panel(page)
    page.get_by_role("button", name="打开原练习", exact=True).wait_for()
    page.wait_for_timeout(150)
    assert not page.locator(".studyPanel [data-original].primary").count()
    # A backwards server clock must also leave the activity ended.
    now[0] -= 86400 + 901
    assert live(request, headers, path)["state"] == "end"
    now[0] += 86400 + 901
    close_panel(page)
    page.reload()
    page.locator(".row").filter(has_text=original["name"]).first.click()
    open_panel(page)
    page.get_by_role("button", name="打开原练习", exact=True).click()
    assert page.get_by_label("对练回答").input_value() == "保留这段未提交的练习草稿"
    assert not errors, errors


def rhythm_run(page, base):
    request, headers, path, original = setup(page, base, "节拍连续性测试", interview=False)
    page.set_default_timeout(10000)
    posts = []
    page.on("request", lambda r: posts.append(json.loads(r.post_data))
            if r.method == "POST" and r.url == path + "/turn" else None)
    page.get_by_label("更多工具").click()
    page.locator(".chatMenu summary").filter(has_text="更多练法").click()
    page.get_by_role("button", name="节拍诊断", exact=True).click()
    page.get_by_label("对练回答").wait_for()
    page.get_by_text("给我提示", exact=False).click()
    page.get_by_text("再提示一点", exact=False).click()
    page.get_by_label("对练回答").fill("连上了")
    page.get_by_role("button", name="回答", exact=True).click()
    page.get_by_text("第 2 问", exact=True).wait_for()
    page.get_by_label("对练回答").fill("第二问尚未提交的观察")
    before = resume(request, headers, path)
    assert before["exercise"]["case_kind"] == "rhythm"
    assert len(before["exercise"]["path"]) == 1
    page.get_by_label("返回", exact=True).first.click()
    open_panel(page)
    page.get_by_role("button", name="开始小课", exact=True).click()
    page.get_by_role("button", name="用节拍器练习", exact=True).click()
    page.get_by_role("button", name="开始跟拍", exact=True).wait_for()
    close_panel(page)
    page.get_by_text("第 2 问", exact=True).wait_for()
    assert page.get_by_label("对练回答").input_value() == "第二问尚未提交的观察"
    after = resume(request, headers, path)
    assert after["exercise"] == before["exercise"]
    assert [p.get("lesson_action") for p in posts].count("start") == 1
    assert [p["command"] for p in posts].count("submit") == 1
    # Opening the original via the beat tool never sends a second answer.
    assert after["lesson_session"]["turns"] == 1


def account_run(page, base):
    request, headers, path, original = setup(page, base, "隔离账号甲")
    page.set_default_timeout(10000)
    open_panel(page)
    page.get_by_role("button", name="开始小课", exact=True).click()
    page.locator(".studyPanel [data-original].primary").wait_for()
    route = page.evaluate("studyActivity.route")
    other = request.post(base + "/api/auth/register", data={
        "name": "隔离账号乙", "password": "only-for-test"}).json()
    other_headers = {"Authorization": "Bearer " + other["token"]}
    other_id = request.post(base + "/api/coaches", headers=other_headers, data={"guide": "uke"}).json()["id"]
    other_path = base + "/api/coaches/" + other_id
    response = request.post(other_path + "/turn", headers=other_headers, data={
        "command": "interview", "revision": 0, "request_id": "other_original"})
    assert response.ok, response.text()
    assert request.get(path + "/live-activity", headers=other_headers).status == 404
    close_panel(page)
    page.get_by_label("返回私教", exact=True).click()
    page.get_by_role("button", name="我的", exact=True).click()
    page.get_by_text("退出登录", exact=True).click()
    page.get_by_label("昵称", exact=True).fill("隔离账号乙")
    page.get_by_label("密码", exact=True).fill("only-for-test")
    page.get_by_role("button", name="登录", exact=True).click()
    page.locator(".row").first.click()
    page.get_by_label("更多工具").wait_for()
    requests = []
    page.on("request", lambda r: requests.append(r.url) if r.url.startswith(path) else None)
    assert page.evaluate("Boolean(studyActivity)")
    page.evaluate("route => openStudyActivity(route)", route)
    assert not requests

    open_panel(page)
    page.get_by_role("button", name="开始小课", exact=True).click()
    page.locator(".studyPanel [data-original].primary").wait_for()
    state = resume(request, other_headers, other_path)
    deleted = request.post(other_path + "/manage", headers=other_headers, data={
        "action": "trash", "revision": state["revision"]})
    assert deleted.ok, deleted.text()
    page.get_by_role("button", name="打开原练习", exact=True).click()
    page.get_by_text("这位私教已无法访问，请返回私教列表。", exact=True).wait_for()
    page.get_by_role("button", name="返回私教列表", exact=True).click()
    page.locator(".inbox").wait_for()


def conflict_run(page, base, now):
    request, headers, path, original = setup(page, base, "并发小课测试")
    page.set_default_timeout(10000)
    open_panel(page)
    page.get_by_role("button", name="开始小课", exact=True).wait_for()
    failed = []

    def concurrent_start(route):
        payload = json.loads(route.request.post_data)
        failed.append(payload["request_id"])
        response = request.post(path + "/turn", headers=headers, data={
            **payload, "request_id": "other_tab_start"})
        assert response.ok, response.text()
        route.continue_()

    page.route("**/turn", concurrent_start, times=1)
    with page.expect_response(lambda r: r.url == path + "/turn" and r.status == 409):
        page.get_by_role("button", name="开始小课", exact=True).click()
    page.get_by_role("button", name="重新选择", exact=True).wait_for()
    assert request.get(path + "/turns/" + failed[0], headers=headers).json()["status"] == "absent"
    assert not page.get_by_role("button", name="重试这次操作", exact=True).count()
    page.get_by_role("button", name="重新选择", exact=True).click()
    page.locator(".studyPanel [data-original].primary").wait_for()
    with page.expect_response(lambda r: r.url == path + "/live-activity" and r.ok):
        page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    page.locator(".studyPanel [data-original].primary").wait_for()
    state = resume(request, headers, path)
    for action in ("stop", "start"):
        now[0] += 1
        response = request.post(path + "/turn", headers=headers, data={
            "command": "talk", "lesson_action": action, "revision": state["revision"],
            "request_id": "replacement_" + action})
        assert response.ok, response.text()
        state = resume(request, headers, path)
    page.get_by_role("button", name="打开原练习", exact=True).click()
    page.get_by_text("活动已变化或结束，请重新读取小课。", exact=True).wait_for()
    assert not page.locator("#answer").count()
    page.get_by_role("button", name="重新读取", exact=True).click()
    page.locator(".studyPanel [data-original].primary").wait_for()

    # A reused ID belonging to a different operation must not count as this pause.
    collision = []
    def conflicting_id(route):
        payload = json.loads(route.request.post_data)
        collision.append(payload["request_id"])
        response = request.post(path + "/turn", headers=headers, data={**payload, "lesson_action": "stop"})
        assert response.ok, response.text()
        route.continue_()

    page.route("**/turn", conflicting_id, times=1)
    with page.expect_response(lambda r: r.url == path + "/turn" and r.status == 409):
        page.get_by_role("button", name="暂停小课", exact=True).click()
    page.get_by_text("请求编号冲突，请重新选择。", exact=True).wait_for()
    assert request.get(path + "/turns/" + collision[0], headers=headers).json()["status"] == "completed"
    page.reload()
    page.locator(".row").filter(has_text=original["name"]).first.click()
    open_panel(page)
    page.get_by_text("请求编号冲突，请重新选择。", exact=True).wait_for()
    page.get_by_role("button", name="重新选择", exact=True).click()
    page.get_by_text("小课 · 已结束", exact=True).wait_for()


def model_and_clock():
    # Thirty seconds before the next Beijing midnight, using a synthetic clock.
    now = [((int(time.time()) + 8 * 3600) // 86400 + 1) * 86400 - 8 * 3600 - 30]
    api.time = SimpleNamespace(time=lambda: now[0], monotonic=time.monotonic)
    model.decide = scripted
    model.client = no_model
    return now


def command(args, **kwargs):
    result = subprocess.run([str(x) for x in args], capture_output=True, text=True,
                            encoding="utf-8", errors="replace", **kwargs)
    if result.returncode:
        raise RuntimeError(f"{Path(args[0]).name} failed: {result.stderr or result.stdout}")
    return result.stdout.strip()


def build_device_shell(work, package, port):
    """Build a distinct, disposable test package from the current WebView shell."""
    root = Path(__file__).resolve().parents[1]
    source = root / "apps/reference-android/src/main"
    sdk = Path(os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT") or
               Path.home() / "AppData/Local/Android/Sdk")
    tools = sorted((sdk / "build-tools").iterdir(), key=lambda p: tuple(
        int(n) for n in re.findall(r"\d+", p.name)), reverse=True)[0]
    android = sdk / "platforms/android-36/android.jar"
    work = Path(work)
    res, java, classes, dex = (work / name for name in ("res", "java", "classes", "dex"))
    shutil.copytree(source / "res", res)
    shutil.copytree(source / "java", java)
    classes.mkdir()
    dex.mkdir()
    manifest = (source / "AndroidManifest.xml").read_text(encoding="utf-8")
    manifest = manifest.replace("<manifest ", f'<manifest package="{package}" ', 1)
    manifest = manifest.replace('android:name=".MainActivity"', 'android:name="dev.atlasmind.reference.MainActivity"')
    manifest = manifest.replace('android:name=".PracticeReminder"', 'android:name="dev.atlasmind.reference.PracticeReminder"')
    manifest = manifest.replace('android:label="AtlasMind"', 'android:label="AtlasMind Continuity Test"')
    (work / "AndroidManifest.xml").write_text(manifest, encoding="utf-8")
    shortcut = res / "xml/shortcuts.xml"
    shortcut.write_text(shortcut.read_text(encoding="utf-8").replace(
        'android:targetPackage="dev.atlasmind.reference"', f'android:targetPackage="{package}"'), encoding="utf-8")
    activity = next(java.rglob("MainActivity.java"))
    text = activity.read_text(encoding="utf-8").replace("127.0.0.1:18762", f"127.0.0.1:{port}")
    # The probe is present only in this temporary test APK. It returns booleans
    # through an ordered broadcast, never answers, lesson text or credentials.
    probe = '''
    private final android.content.BroadcastReceiver testProbe = new android.content.BroadcastReceiver() {
        @Override public void onReceive(android.content.Context context, android.content.Intent intent) {
            PendingResult pending = goAsync();
            if (page == null) { pending.finish(); return; }
            if (intent.getBooleanExtra("location", false)) {
                int[] xy = new int[2]; page.getLocationOnScreen(xy);
                pending.setResultData(xy[0] + "," + xy[1]); pending.finish(); return;
            }
            String code = new String(android.util.Base64.decode(intent.getStringExtra("js"), android.util.Base64.DEFAULT),
                java.nio.charset.StandardCharsets.UTF_8);
            page.post(() -> page.evaluateJavascript(code, result -> {
                if ("true".equals(result) || "false".equals(result) || result.matches("[0-9.,\\\\[\\\\] -]+"))
                    pending.setResultData(result);
                pending.finish();
            }));
        }
    };
    '''
    text = text.replace("super.onCreate(saved);", "super.onCreate(saved);\n        registerReceiver(testProbe, new android.content.IntentFilter(\"" +
                        package + ".PROBE\"), android.content.Context.RECEIVER_EXPORTED);")
    text = text.replace("@Override protected void onDestroy() {", "@Override protected void onDestroy() {\n        unregisterReceiver(testProbe);")
    # MainActivity.java also contains LessonNotice. Bind the probe to the
    # activity's WebView instead of appending it to the last class in the file.
    field = "private WebView page;"
    assert text.count(field) == 1, "WebView field not found in MainActivity"
    text = text.replace(field, field + "\n" + probe, 1)
    activity.write_text(text, encoding="utf-8")
    javac = Path(shutil.which("javac"))
    java_home = javac.parent.parent
    env = dict(os.environ, JAVA_HOME=str(java_home))
    compiled, raw, aligned, signed = (work / n for n in ("compiled.zip", "raw.apk", "aligned.apk", "test.apk"))
    command([tools / "aapt2.exe", "compile", "--dir", res, "-o", compiled])
    command([tools / "aapt2.exe", "link", "-o", raw, "--manifest", work / "AndroidManifest.xml", "-I", android,
             "--min-sdk-version", "26", "--target-sdk-version", "34", "--version-code", "1",
             "--version-name", "0.0-continuity-test", compiled])
    command([javac, "-encoding", "UTF-8", "-source", "8", "-target", "8", "-classpath", android,
             "-d", classes, *java.rglob("*.java")], env=env)
    jar = work / "classes.jar"
    command([java_home / "bin/jar.exe", "cf", jar, "-C", classes, "."], env=env)
    command([tools / "d8.bat", "--lib", android, "--min-api", "26", "--output", dex, jar], env=env)
    with zipfile.ZipFile(raw, "a") as apk:
        for item in dex.glob("*.dex"):
            apk.write(item, item.name, compress_type=zipfile.ZIP_DEFLATED)
    command([tools / "zipalign.exe", "-f", "4", raw, aligned])
    key = work / "temporary-test.jks"
    command([java_home / "bin/keytool.exe", "-genkeypair", "-keystore", key, "-storepass", "test-only",
             "-keypass", "test-only", "-alias", "test", "-keyalg", "RSA", "-dname", "CN=Continuity Test", "-validity", "2"], env=env)
    command([tools / "apksigner.bat", "sign", "--ks", key, "--ks-pass", "pass:test-only", "--key-pass", "pass:test-only",
             "--out", signed, aligned], env=env)
    return signed


def mumu_run(port):
    manager = Path(r"D:\MuMuPlayer\nx_main\MuMuManager.exe")
    assert manager.exists(), "MuMuManager unavailable"
    package = "dev.atlasmind.continuitytest.t" + uuid.uuid4().hex

    def adb(cmd):
        return command([manager, "adb", "--vmindex", "0", "--cmd", cmd])

    def probe(js=None, location=False):
        extra = "--ez location true" if location else "--es js " + base64.b64encode(js.encode()).decode()
        result = adb(f"shell am broadcast -a {package}.PROBE -p {package} {extra}")
        found = re.search(r'data="([^"]+)"', result)
        return found.group(1) if found else None

    def wait(js, seconds=20):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if probe(js) == "true":
                return
            time.sleep(0.3)
        raise AssertionError("MuMu condition did not become true: " + js)

    def click(label):
        js = "(() => { const b = [...document.querySelectorAll('button')].find(e => " + \
             "e.textContent.trim() === " + json.dumps(label, ensure_ascii=False) + "); if (!b || b.disabled) return false; b.click(); return true; })()"
        assert probe(js) == "true", "Missing test control: " + label

    with tempfile.TemporaryDirectory() as tmp:
        apk = build_device_shell(tmp, package, port)
        assert package not in adb("shell pm list packages " + package)
        installed = reversed_port = False
        try:
            result = adb("install " + str(apk))
            assert "Success" in result, result
            installed = True
            result = adb(f"reverse --no-rebind tcp:{port} tcp:{port}")
            assert f"tcp:{port}" in adb("reverse --list"), result
            reversed_port = True
            adb(f"shell am start -n {package}/dev.atlasmind.reference.MainActivity")
            wait("Boolean(document.querySelector('input[name=name]'))")
            click("第一次来，创建账号")
            assert probe("(() => { document.querySelector('[name=name]').value='device_continuity'; "
                         "document.querySelector('[name=password]').value='test-only-password'; "
                         "document.querySelector('form').requestSubmit(); return true; })()") == "true"
            wait("Boolean(typeof account !== 'undefined' && account && document.querySelector('nav'))")
            assert probe("(() => { window.__testReady=false; (async () => { "
                         "const c=await api('coaches',{guide:'uke'}); "
                         "await api('coaches/'+c.id+'/turn',{command:'interview',revision:0,request_id:'device_original'}); "
                         "await enter(c.id); window.__testReady=true; })().catch(() => {window.__testReady=false}); return true; })()") == "true"
            wait("window.__testReady === true")
            assert probe("(() => { document.querySelector('[aria-label=\"更多工具\"]').click(); return true; })()") == "true"
            click("小课续练")
            wait("Boolean(document.querySelector('.studyPanel [data-action=start]'))")
            adb("shell input keyevent 4")
            wait("!document.querySelector('.studyPanel')")
            assert probe("(() => { document.querySelector('[aria-label=\"更多工具\"]').click(); return true; })()") == "true"
            click("小课续练")
            wait("Boolean(document.querySelector('.studyPanel [data-action=start]'))")
            click("开始小课")
            wait("Boolean(document.querySelector('.studyPanel [data-original].primary'))")
            click("打开原练习")
            wait("Boolean(document.querySelector('#answer'))")
            xy = json.loads(probe("(() => { const e=document.querySelector('#answer'); e.scrollIntoView({block:'center'}); "
                                  "const r=e.getBoundingClientRect(); return [Math.round((r.x+r.width/2)*devicePixelRatio),"
                                  "Math.round((r.y+r.height/2)*devicePixelRatio)]; })()"))
            origin = [int(n) for n in probe(location=True).split(",")]
            adb(f"shell input tap {xy[0]+origin[0]} {xy[1]+origin[1]}")
            wait("document.activeElement && document.activeElement.id === 'answer'")
            ime = ""
            for _ in range(15):
                ime = adb("shell dumpsys input_method")
                if re.search(r"mInputShown=true|mIsInputViewShown=true", ime):
                    break
                time.sleep(0.3)
            keyboard = bool(re.search(r"mInputShown=true|mIsInputViewShown=true", ime))
            adb("shell input text device_draft")
            wait("document.querySelector('#answer').value === 'device_draft'")
            if keyboard:
                assert probe("(() => { const b=[...document.querySelectorAll('button')].find(e => e.textContent.trim()==='回答'); "
                             "if (!b) return false; b.scrollIntoView({block:'center'}); const r=b.getBoundingClientRect(); "
                             "return r.top >= 0 && r.bottom <= window.innerHeight; })()") == "true"
                adb("shell input keyevent 4")
                wait("Boolean(document.querySelector('#answer'))")
            adb("shell input keyevent 4")
            wait("Boolean(document.querySelector('[aria-label=\"更多工具\"]'))")
            assert probe("(() => { document.querySelector('[aria-label=\"更多工具\"]').click(); return true; })()") == "true"
            click("小课续练")
            wait("Boolean(document.querySelector('.studyPanel [data-original].primary'))")
            click("打开原练习")
            wait("Boolean(document.querySelector('#answer') && document.querySelector('#answer').value === 'device_draft')")
            print("MuMu WebView back and draft passed; IME shown:", keyboard)
        finally:
            if reversed_port:
                adb(f"reverse --remove tcp:{port}")
            if installed:
                result = adb("uninstall " + package)
                assert "Success" in result, result


if __name__ == "__main__":
    now = model_and_clock()
    with tempfile.TemporaryDirectory() as work, socket.socket() as sock:
        os.environ["ATLAS_DB"] = work + "/continuity.db"
        sock.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        while not server.started:
            assert thread.is_alive()
            time.sleep(0.05)
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(channel="chrome")
                try:
                    page = browser.new_page(viewport={"width": 390, "height": 820})
                    base = "http://127.0.0.1:" + str(sock.getsockname()[1])
                    run(page, base, now)
                    rhythm_page = browser.new_page(viewport={"width": 390, "height": 820})
                    try:
                        rhythm_run(rhythm_page, base)
                    finally:
                        rhythm_page.close()
                    account_page = browser.new_page(viewport={"width": 390, "height": 820})
                    try:
                        account_run(account_page, base)
                    finally:
                        account_page.close()
                    conflict_page = browser.new_page(viewport={"width": 390, "height": 820})
                    try:
                        conflict_run(conflict_page, base, now)
                    finally:
                        conflict_page.close()
                    if "--mumu" in sys.argv:
                        mumu_run(sock.getsockname()[1])
                finally:
                    browser.close()
        finally:
            server.should_exit = True
            thread.join(timeout=5)
    print("Issue 16 continuity checks passed")
