"""Public-shell Android lifecycle and notification checks on a disposable MuMu app."""
from __future__ import annotations

import json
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
import uuid
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from datetime import datetime, timedelta, timezone

import httpx
import uvicorn
import atlas

sys.path.insert(0, str(Path(__file__).resolve().parent))
import browser_issue16_continuity as support
from atlas import api, model
from atlas.web import app


SDK = Path(os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT") or
           Path.home() / "AppData/Local/Android/Sdk")
ADB = Path(os.environ.get("BETA29_ADB") or SDK / "platform-tools/adb.exe")


def device_serial() -> str:
    selected = os.environ.get("BETA29_SERIAL") or os.environ.get("ANDROID_SERIAL")
    if selected:
        if not (selected.startswith("emulator-") or re.fullmatch(r"(?:127\.0\.0\.1|localhost):\d+", selected)):
            raise AssertionError("Refusing a non-emulator Android device serial: " + selected)
        return selected
    output = subprocess.check_output([str(ADB), "devices"], text=True, encoding="utf-8", errors="replace")
    emulators = [line.split()[0] for line in output.splitlines()
                 if len(line.split()) >= 2 and line.split()[1] == "device" and
                 (line.split()[0].startswith("emulator-") or line.split()[0].startswith("127.0.0.1:"))]
    if len(emulators) != 1:
        raise AssertionError("Set BETA29_SERIAL to the dedicated MuMu emulator; refusing ambiguous or physical devices: " +
                             repr(emulators))
    return emulators[0]


SERIAL = device_serial()
EVIDENCE = Path(__file__).resolve().parents[1] / "docs/mobile/beta29-android"
POSTS: Counter[tuple[str, str]] = Counter()
DEBUG_TOKENS: dict[str, str] = {}


@app.middleware("http")
async def count_turn_posts(request, call_next):
    if request.method == "POST" and request.url.path.endswith("/turn"):
        POSTS[(request.method, request.url.path)] += 1
    return await call_next(request)


def adb(*args: object) -> str:
    return support.command([ADB, "-s", SERIAL, *map(str, args)])


def pid(package: str) -> str:
    result = subprocess.run([str(ADB), "-s", SERIAL, "shell", "pidof", package], capture_output=True,
                            text=True, encoding="utf-8", errors="replace", timeout=10)
    return result.stdout.strip()


def probe(package: str, js: str | None = None, *, location: bool = False) -> str | None:
    extra = "--ez location true" if location else "--es js " + __import__("base64").b64encode(js.encode()).decode()
    result = adb("shell", "am", "broadcast", "-a", package + ".PROBE", "-p", package, *extra.split())
    found = re.search(r'data="([^"]+)"', result)
    return found.group(1) if found else None


def wait_probe(package: str, expression: str, timeout: float = 20) -> None:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if probe(package, expression) == "true":
            return
        time.sleep(0.25)
    diagnostic = {
        "stored_token": probe(package, "Boolean(localStorage.getItem('atlasToken'))"),
        "js_token": probe(package, "typeof token !== 'undefined' && Boolean(token)"),
        "account": probe(package, "typeof account !== 'undefined' && Boolean(account)"),
        "account_is_a": probe(package, "account?.name==='beta29_device_a'"),
        "account_is_b": probe(package, "account?.name==='beta29_device_b'"),
        "storage_token_is_a": probe(package, "localStorage.atlasToken===" + json.dumps(DEBUG_TOKENS.get("a", ""))),
        "storage_token_is_b": probe(package, "localStorage.atlasToken===" + json.dumps(DEBUG_TOKENS.get("b", ""))),
        "js_token_is_a": probe(package, "token===" + json.dumps(DEBUG_TOKENS.get("a", ""))),
        "js_token_is_b": probe(package, "token===" + json.dumps(DEBUG_TOKENS.get("b", ""))),
        "coach_count": probe(package, "account?.coaches?.length||0"),
        "nav": probe(package, "Boolean(document.querySelector('nav'))"),
        "login_form": probe(package, "Boolean(document.querySelector('input[name=name]'))"),
        "answer_page": probe(package, "Boolean(document.querySelector('#answer'))"),
        "page_location": probe(package, location=True),
        "pid": adb("shell", "pidof", package).strip(),
    }
    raise AssertionError("WebView condition timed out: " + expression + "; state=" + repr(diagnostic))


def dom_click(package: str, label: str) -> None:
    expression = "(() => { const b=[...document.querySelectorAll('button')].find(e=>e.textContent.trim()===" + \
        json.dumps(label, ensure_ascii=False) + "); if(!b||b.disabled)return false; b.click(); return true; })()"
    assert probe(package, expression) == "true", "missing or disabled control: " + label


def wait_foreground(package: str, expected: bool) -> None:
    # A live background WebView can still answer probes while Home is in front.
    deadline = time.monotonic() + 12
    while time.monotonic() < deadline:
        stack = adb("shell", "dumpsys", "activity", "activities")
        resumed = [row for row in stack.splitlines() if "topResumedActivity=ActivityRecord" in row]
        if resumed and any(package + "/" in row for row in resumed) == expected:
            return
        time.sleep(0.25)
    raise AssertionError(f"Foreground state did not become {expected}")


def capture(package: str, name: str) -> None:
    wait_foreground(package, True)
    time.sleep(0.55)
    png = subprocess.check_output([str(ADB), "-s", SERIAL, "exec-out", "screencap", "-p"], timeout=15)
    wait_foreground(package, True)
    assert png.startswith(bytes.fromhex("89504e470d0a1a0a"))
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    (EVIDENCE / (name + ".png")).write_bytes(png)


def ui_xml() -> str:
    remote = "/sdcard/atlas-beta29-window.xml"
    # Some Android 15 builds return a nonzero UIAutomator exit after a successful dump.
    subprocess.run([str(ADB), "-s", SERIAL, "shell", "uiautomator", "dump", remote],
                   capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10)
    try:
        return adb("shell", "cat", remote)
    finally:
        adb("shell", "rm", "-f", remote)


def tap_native_text(*needles: str, timeout: float = 10, owner_label: str | None = None,
                    exact: bool = False, button: bool = False) -> str:
    end = time.monotonic() + timeout
    observed: list[str] = []
    while time.monotonic() < end:
        xml = ui_xml()
        try:
            root = ET.fromstring(xml)
        except ET.ParseError:
            time.sleep(0.25)
            continue
        parents = {child: parent for parent in root.iter() for child in parent}
        for node in root.iter("node"):
            label = node.attrib.get("text", "") + " " + node.attrib.get("content-desc", "")
            if any(needle in label for needle in needles) and len(observed) < 8:
                observed.append(f"{label.strip()}|{node.attrib.get('class', '')}|{node.attrib.get('bounds', '')}")
            if button and "button" not in node.attrib.get("class", "").lower():
                continue
            context = []
            current = node
            while current is not None:
                context.append(current.attrib.get("text", ""))
                context.append(current.attrib.get("content-desc", ""))
                current = parents.get(current)
            combined = " ".join(context)
            matched = all(needle == label.strip() if exact else needle in label for needle in needles)
            target = node
            if matched and owner_label:
                target = None
                current = node
                while current is not None:
                    subtree = " ".join(
                        value for item in current.iter("node")
                        for value in (item.attrib.get("text", ""), item.attrib.get("content-desc", ""))
                    )
                    if owner_label in subtree and all(needle in subtree for needle in needles):
                        target = current
                        break
                    current = parents.get(current)
            if matched and target is not None and (owner_label is None or owner_label in combined or target is not node):
                bounds = re.fullmatch(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", target.attrib.get("bounds", ""))
                if bounds:
                    x1, y1, x2, y2 = map(int, bounds.groups())
                    adb("shell", "input", "tap", (x1 + x2) // 2, (y1 + y2) // 2)
                    return label.strip()
        time.sleep(0.25)
    raise AssertionError("native UI control not found: " + repr(needles) + "; matching controls=" + repr(observed))


def permission_granted(package: str) -> bool:
    dump = adb("shell", "dumpsys", "package", package).lower()
    match = re.search(r"android\.permission\.post_notifications: granted=(true|false)", dump)
    if not match:
        raise AssertionError("temporary app permission state was not reported by package manager")
    return match.group(1) == "true"


def notification_records(package: str) -> list[str]:
    # Read Android's global dump locally, retain only this disposable package's active records.
    lines = adb("shell", "dumpsys", "notification", "--noredact").splitlines()
    starts = [index for index, line in enumerate(lines)
              if "NotificationRecord" in line and re.search(
                  r"\bpkg=" + re.escape(package) + r"(?:\s|$)", line)]
    all_starts = [index for index, line in enumerate(lines) if "NotificationRecord" in line]
    records = []
    for start in starts:
        end = min((index for index in all_starts if index > start), default=min(len(lines), start + 35))
        records.append("\n".join(lines[start:end]))
    return records


def active_notification(package: str) -> bool:
    return bool(notification_records(package))


def tap_notification(package: str, title: str) -> None:
    assert any(title in record for record in notification_records(package)), \
        "requested notification is not active for the temporary package"
    adb("shell", "cmd", "statusbar", "expand-notifications")
    tap_native_text(title, timeout=12, owner_label="AtlasMind Beta29 Test")
    wait_probe(package, "document.readyState === 'complete' && typeof account !== 'undefined'", 30)
    adb("shell", "cmd", "statusbar", "collapse")


def auth(client: httpx.Client, mode: str, name: str, password: str = "synthetic-test-only") -> str:
    response = client.post("/api/auth/" + mode, json={"name": name, "password": password})
    assert response.is_success, response.text
    return response.json()["token"]


def build_test_shell(work: str, package: str, port: int) -> Path:
    root = Path(__file__).resolve().parents[1]
    source = root / "apps/reference-android/src/main"
    sdk = Path(os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT") or
               Path.home() / "AppData/Local/Android/Sdk")
    tools = sorted((sdk / "build-tools").iterdir(), key=lambda p: tuple(
        int(n) for n in re.findall(r"\d+", p.name)), reverse=True)[0]
    android = sdk / "platforms/android-36/android.jar"
    work_path = Path(work)
    res, java, classes, dex = (work_path / name for name in ("res", "java", "classes", "dex"))
    shutil.copytree(source / "res", res)
    shutil.copytree(source / "java", java)
    classes.mkdir()
    dex.mkdir()
    manifest = (source / "AndroidManifest.xml").read_text(encoding="utf-8")
    manifest = manifest.replace("<manifest ", f'<manifest package="{package}" ', 1)
    manifest = manifest.replace('android:name=".MainActivity"',
                                'android:name="dev.atlasmind.reference.MainActivity"')
    manifest = manifest.replace('android:name=".PracticeReminder"',
                                'android:name="dev.atlasmind.reference.PracticeReminder"')
    manifest = manifest.replace('android:label="AtlasMind"', 'android:label="AtlasMind Beta29 Test"')
    (work_path / "AndroidManifest.xml").write_text(manifest, encoding="utf-8")
    shortcut = res / "xml/shortcuts.xml"
    shortcut.write_text(shortcut.read_text(encoding="utf-8").replace(
        'android:targetPackage="dev.atlasmind.reference"', f'android:targetPackage="{package}"'),
        encoding="utf-8")
    activity = next(java.rglob("MainActivity.java"))
    text = activity.read_text(encoding="utf-8").replace("127.0.0.1:18762", f"127.0.0.1:{port}")
    probe_field = r'''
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
                if ("true".equals(result) || "false".equals(result) || result.matches("-?[0-9]+") ||
                    result.matches("\\[[0-9., -]*\\]"))
                    pending.setResultData(result);
                pending.finish();
            }));
        }
    };
    '''
    text = text.replace("private WebView page;", "private WebView page;\n" + probe_field, 1)
    text = text.replace("super.onCreate(saved);", "super.onCreate(saved);\n        registerReceiver(testProbe, new android.content.IntentFilter(\"" +
                        package + ".PROBE\"), android.content.Context.RECEIVER_EXPORTED);", 1)
    text = text.replace("@Override protected void onDestroy() {", "@Override protected void onDestroy() {\n        unregisterReceiver(testProbe);", 1)
    activity.write_text(text, encoding="utf-8")
    compiled, raw, aligned, signed = (work_path / n for n in ("compiled.zip", "raw.apk", "aligned.apk", "test.apk"))
    support.command([tools / "aapt2.exe", "compile", "--dir", res, "-o", compiled])
    support.command([tools / "aapt2.exe", "link", "-o", raw, "--manifest", work_path / "AndroidManifest.xml",
                     "-I", android, "--min-sdk-version", "26", "--target-sdk-version", "34",
                     "--version-code", "1", "--version-name", "0.0-beta29-test", compiled])
    javac = Path(shutil.which("javac"))
    java_home = Path(os.environ.get("JAVA_HOME", str(javac.parent.parent)))
    env = dict(os.environ, JAVA_HOME=str(java_home))
    support.command([javac, "-encoding", "UTF-8", "-source", "8", "-target", "8", "-classpath", android,
                     "-d", classes, *java.rglob("*.java")], env=env)
    jar = work_path / "classes.jar"
    support.command([java_home / "bin/jar.exe", "cf", jar, "-C", classes, "."], env=env)
    support.command([tools / "d8.bat", "--lib", android, "--min-api", "26", "--output", dex, jar], env=env)
    with zipfile.ZipFile(raw, "a") as archive:
        for item in dex.glob("*.dex"):
            archive.write(item, item.name, compress_type=zipfile.ZIP_DEFLATED)
    support.command([tools / "zipalign.exe", "-f", "4", raw, aligned])
    key = work_path / "temporary-test.jks"
    support.command([java_home / "bin/keytool.exe", "-genkeypair", "-keystore", key, "-storepass", "test-only",
                     "-keypass", "test-only", "-alias", "test", "-keyalg", "RSA", "-dname",
                     "CN=Beta29 Android Test", "-validity", "2"], env=env)
    support.command([tools / "apksigner.bat", "sign", "--ks", key, "--ks-pass", "pass:test-only",
                     "--key-pass", "pass:test-only", "--out", signed, aligned], env=env)
    return signed


def create_coach(client: httpx.Client, token: str, suffix: str) -> tuple[str, str]:
    headers = {"Authorization": "Bearer " + token}
    response = client.post("/api/coaches", headers=headers, json={"guide": "uke"})
    assert response.is_success, response.text
    cid = response.json()["id"]
    state = client.get("/api/coaches/" + cid, headers=headers)
    assert state.is_success, state.text
    response = client.post("/api/coaches/" + cid + "/turn", headers=headers,
                           json={"command": "interview", "revision": state.json()["revision"],
                                 "request_id": "beta29_" + suffix})
    assert response.is_success, response.text
    return cid, response.json()["exercise"]["id"]


def create_empty_coach(client: httpx.Client, token: str) -> str:
    response = client.post("/api/coaches", headers={"Authorization": "Bearer " + token},
                           json={})
    assert response.is_success, response.text
    return response.json()["id"]


def begin_notice(package: str, token: str, coach: str, *, allow: bool) -> tuple[str, int]:
    probe(package, "localStorage.setItem('atlasToken'," + json.dumps(token) + "); true")
    probe(package, "location.reload(); true")
    wait_probe(package, "typeof account !== 'undefined' && account && account.coaches.some(c=>c.id===" +
               json.dumps(coach) + ")", 30)
    assert probe(package, "enter(" + json.dumps(coach) + "); true") == "true"
    wait_probe(package, "typeof cid !== 'undefined' && cid===" + json.dumps(coach) + " && !!s?.exercise", 30)
    assert probe(package, "document.querySelector('[aria-label=\"更多工具\"]')?.click(); true") == "true"
    dom_click(package, "小课续练")
    wait_probe(package, "Boolean(document.querySelector('.studyPanel'))")
    if probe(package, "Boolean(document.querySelector('.studyPanel [data-action=start]'))") == "true":
        dom_click(package, "开始小课")
    wait_probe(package, "Boolean(document.querySelector('.studyPanel [data-notice]'))", 30)
    start = probe(package, "s.revision")
    assert start and start.isdigit()
    dom_click(package, "通知栏续练")
    tap_native_text("开启", button=True)
    if "android.permission.POST_NOTIFICATIONS" not in adb("shell", "dumpsys", "package", package):
        raise AssertionError("test package missing POST_NOTIFICATIONS permission")
    if allow:
        if not permission_granted(package):
            tap_native_text("允许", timeout=12, button=True)
            grant_end = time.monotonic() + 5
            while time.monotonic() < grant_end and not permission_granted(package):
                time.sleep(0.25)
        if not permission_granted(package):
            dump = adb("shell", "dumpsys", "package", package)
            permission_lines = [line.strip() for line in dump.splitlines()
                                if "post_notifications" in line.lower()]
            labels = []
            try:
                root = ET.fromstring(ui_xml())
                labels = [node.attrib.get("text", "") for node in root.iter("node")
                          if any(word in node.attrib.get("text", "") for word in ("允许", "不允许", "开启", "通知"))]
            except ET.ParseError:
                pass
            raise AssertionError("runtime notification permission stayed denied; state=" +
                                 repr(permission_lines + labels))
        end = time.monotonic() + 10
        while time.monotonic() < end and not active_notification(package):
            time.sleep(0.25)
        assert active_notification(package), "approved current lesson notification not published"
    else:
        tap_native_text("不允许", timeout=12, button=True)
        assert not permission_granted(package), "permission denial was not applied"
        assert not active_notification(package), "notice shown after runtime permission denial"
    return coach, int(start)


def run_device(port: int, client: httpx.Client, clock: list[float]) -> dict[str, object]:
    package = "dev.atlasmind.beta29.t" + uuid.uuid4().hex[:12]
    temporary = tempfile.TemporaryDirectory(prefix="atlas-beta29-android-")
    apk = build_test_shell(temporary.name, package, port)
    installed = reversed_port = False
    results: dict[str, object] = {"package": package, "permission": {}, "lifecycle": {}, "notifications": {}}
    old_rotation = adb("shell", "settings", "get", "system", "accelerometer_rotation")
    old_user_rotation = adb("shell", "settings", "get", "system", "user_rotation")
    try:
        result = adb("install", apk)
        assert "Success" in result, result
        installed = True
        adb("shell", "cmd", "statusbar", "collapse")
        adb("shell", "input", "keyevent", "3")
        result = adb("reverse", "--no-rebind", "tcp:" + str(port), "tcp:" + str(port))
        assert "tcp:" + str(port) in adb("reverse", "--list"), result
        reversed_port = True
        adb("shell", "am", "start", "-n", package + "/dev.atlasmind.reference.MainActivity")
        wait_probe(package, "Boolean(document.querySelector('input[name=name]'))", 30)
        token_a = auth(client, "register", "beta29_device_a")
        token_b = auth(client, "register", "beta29_device_b")
        DEBUG_TOKENS.update(a=token_a, b=token_b)
        assert token_a != token_b
        account_b = client.get("/api/coaches", headers={"Authorization": "Bearer " + token_b}).json()
        assert account_b.get("name") == "beta29_device_b", account_b
        token_expired = auth(client, "register", "beta29_device_expired")
        token_deleted = auth(client, "register", "beta29_device_deleted")
        coach_a, exercise_a = create_coach(client, token_a, "original")
        coach_expired, exercise_expired = create_coach(client, token_expired, "expired")
        coach_deleted, exercise_deleted = create_coach(client, token_deleted, "deleted")
        coach_b, exercise_b = create_coach(client, token_b, "other-account")
        for _ in range(11):
            create_empty_coach(client, token_b)
        account_b = client.get("/api/coaches", headers={"Authorization": "Bearer " + token_b}).json()
        assert len(account_b.get("coaches", [])) >= 12, len(account_b.get("coaches", []))
        probe(package, "localStorage.setItem('atlasToken'," + json.dumps(token_a) + "); true")
        probe(package, "location.reload(); true")
        wait_probe(package, "Boolean(typeof account !== 'undefined' && account && document.querySelector('nav'))", 30)

        # Fresh install: native consent plus Android permission denial must show no notification.
        begin_notice(package, token_a, coach_a, allow=False)
        results["permission"]["deny_current"] = {"denied": not permission_granted(package),
                                                    "notice_absent": not active_notification(package)}
        capture(package, "permission-denied")
        # Reset only this temporary app's runtime permission prompt state; then exercise explicit allow.
        adb("shell", "pm", "clear-permission-flags", package, "android.permission.POST_NOTIFICATIONS", "user-set")
        adb("shell", "pm", "clear-permission-flags", package, "android.permission.POST_NOTIFICATIONS", "user-fixed")
        begin_notice(package, token_a, coach_a, allow=True)
        results["permission"]["allow_current"] = {"granted": permission_granted(package),
                                                     "notice_present": active_notification(package)}
        capture(package, "permission-allowed")

        # A current notification opens the original active exercise without submitting an answer.
        tap_notification(package, "练习中")
        wait_probe(package, "Boolean(document.querySelector('#answer'))", 30)
        assert probe(package, "s.exercise?.id===" + json.dumps(exercise_a)) == "true"
        no_turns_after_first_tap = POSTS.copy()
        repeat_tap = "notice already removed"
        if active_notification(package):
            tap_notification(package, "练习中")
            wait_probe(package, "Boolean(document.querySelector('#answer'))", 20)
            assert probe(package, "s.exercise?.id===" + json.dumps(exercise_a)) == "true"
            assert POSTS == no_turns_after_first_tap, "repeat notification tap submitted a turn"
            repeat_tap = "second tap did not submit or change exercise"
        results["notifications"]["repeat_current"] = {"result": repeat_tap,
                                                         "exercise_id": exercise_a,
                                                         "turn_posts": 0}
        start_posts = POSTS.copy()
        start_state = client.get("/api/coaches/" + coach_a + "/resume",
                                 headers={"Authorization": "Bearer " + token_a}).json()
        assert start_state["exercise"]["id"] == exercise_a
        assert int(start_state["lesson_session"].get("turns", 0)) == 0

        # Enter an ASCII draft. Report lock and rotation only if the device actually changes state.
        assert probe(package, "document.querySelector('#answer').value=''; true") == "true"
        xy = json.loads(probe(package, "(() => {const e=document.querySelector('#answer'); e.scrollIntoView({block:'center'}); " +
                              "const r=e.getBoundingClientRect(); return [Math.round((r.x+r.width/2)*devicePixelRatio)," +
                              "Math.round((r.y+r.height/2)*devicePixelRatio)];})()"))
        origin = list(map(int, probe(package, location=True).split(",")))
        adb("shell", "input", "tap", xy[0] + origin[0], xy[1] + origin[1])
        wait_probe(package, "document.activeElement?.id==='answer'")
        adb("shell", "input", "text", "beta29_device_draft")
        wait_probe(package, "document.querySelector('#answer').value==='beta29_device_draft'")
        ime = adb("shell", "dumpsys", "input_method")
        keyboard_seen = bool(re.search(r"mInputShown=true|mIsInputViewShown=true", ime))
        if keyboard_seen:
            adb("shell", "input", "keyevent", "4")
            wait_probe(package, "document.querySelector('#answer')?.value==='beta29_device_draft'")
        adb("shell", "input", "keyevent", "4")
        wait_probe(package, "Boolean(document.querySelector('[aria-label=\"更多工具\"]'))")
        assert probe(package, "document.querySelector('[aria-label=\"更多工具\"]')?.click(); true") == "true"
        dom_click(package, "小课续练")
        wait_probe(package, "Boolean(document.querySelector('.studyPanel [data-original]'))")
        dom_click(package, "打开原练习")
        wait_probe(package, "document.querySelector('#answer')?.value==='beta29_device_draft'")

        adb("shell", "input", "keyevent", "3")
        wait_foreground(package, False)
        awake_before_lock = "mWakefulness=Awake" in adb("shell", "dumpsys", "power")
        adb("shell", "input", "keyevent", "26")
        lock_end = time.monotonic() + 8
        asleep_seen = False
        while time.monotonic() < lock_end:
            asleep_seen = "mWakefulness=Asleep" in adb("shell", "dumpsys", "power")
            if asleep_seen:
                break
            time.sleep(0.25)
        adb("shell", "input", "keyevent", "26")
        adb("shell", "wm", "dismiss-keyguard")
        unlock_end = time.monotonic() + 8
        awake_after_unlock = False
        while time.monotonic() < unlock_end:
            awake_after_unlock = "mWakefulness=Awake" in adb("shell", "dumpsys", "power")
            if awake_after_unlock:
                break
            time.sleep(0.25)
        wait_probe(package, "document.querySelector('#answer')?.value==='beta29_device_draft'", 30)

        adb("shell", "am", "start", "-W", "-n", package + "/dev.atlasmind.reference.MainActivity")
        wait_foreground(package, True)
        wait_probe(package, "document.querySelector('#answer')?.value==='beta29_device_draft'", 30)
        assert probe(package, "s?.exercise?.id===" + json.dumps(exercise_a)) == "true"
        portrait = json.loads(probe(package, "[innerWidth,innerHeight]") or "[]")
        adb("shell", "settings", "put", "system", "accelerometer_rotation", "0")
        adb("shell", "settings", "put", "system", "user_rotation", "1")
        rotate_end = time.monotonic() + 12
        rotated: list[int] = []
        while time.monotonic() < rotate_end:
            try:
                rotated = json.loads(probe(package, "[innerWidth,innerHeight]") or "[]")
            except (ValueError, AttributeError):
                pass
            if len(rotated) == 2 and rotated[0] > rotated[1]:
                break
            time.sleep(0.25)
        rotated_seen = len(rotated) == 2 and rotated[0] > rotated[1]
        adb("shell", "settings", "put", "system", "user_rotation", "0")
        adb("shell", "settings", "put", "system", "accelerometer_rotation", "1")
        rotation_observed = bool(len(portrait) == 2 and portrait[1] > portrait[0] and rotated_seen)
        wait_probe(package, "document.querySelector('#answer')?.value==='beta29_device_draft'", 30)
        capture(package, "lifecycle-app-return")

        adb("shell", "input", "keyevent", "3")
        time.sleep(0.5)
        old_pid = pid(package)
        assert old_pid, "test APK process not running before recycle"
        adb("shell", "am", "kill", package)
        kill_end = time.monotonic() + 8
        while time.monotonic() < kill_end and pid(package):
            time.sleep(0.25)
        assert not pid(package), "am kill did not recycle the background test process"
        adb("shell", "am", "start", "-n", package + "/dev.atlasmind.reference.MainActivity")
        new_pid = ""
        start_end = time.monotonic() + 15
        while time.monotonic() < start_end:
            new_pid = pid(package)
            if new_pid and new_pid != old_pid:
                break
            time.sleep(0.25)
        assert new_pid and new_pid != old_pid, f"process did not restart: {old_pid} -> {new_pid}"
        wait_probe(package, "Boolean(typeof account !== 'undefined' && account)", 30)
        auto_resume = probe(package, "Boolean(document.querySelector('#answer'))") == "true"
        if not auto_resume:
            opened = probe(package, "(() => {const i=account.coaches.findIndex(c=>c.id===" + json.dumps(coach_a) + "); " +
                            "const row=document.querySelector('[data-coach-index=\\\"'+i+'\\\"] .row'); " +
                            "if(i<0||!row)return false; row.click(); return true;})()")
            assert opened == "true", "manual coach re-entry unavailable after process recycle"
            wait_probe(package, "typeof cid !== 'undefined' && cid===" + json.dumps(coach_a), 30)
            assert probe(package, "document.querySelector('[aria-label=\\\"更多工具\\\"]')?.click(); true") == "true"
            dom_click(package, "小课续练")
            wait_probe(package, "Boolean(document.querySelector('.studyPanel [data-original]'))", 30)
            dom_click(package, "打开原练习")
            wait_probe(package, "Boolean(document.querySelector('#answer'))", 30)
        draft_after_recycle = probe(package, "document.querySelector('#answer').value==='beta29_device_draft'") == "true"
        assert POSTS == start_posts, "lifecycle navigation posted a turn: " + repr(POSTS - start_posts)
        after_state = client.get("/api/coaches/" + coach_a + "/resume",
                                 headers={"Authorization": "Bearer " + token_a}).json()
        assert after_state["exercise"]["id"] == exercise_a
        assert probe(package, "s.exercise?.id===" + json.dumps(exercise_a)) == "true"
        assert int(after_state["lesson_session"].get("turns", 0)) == 0
        results["lifecycle"] = {"system_back": True, "app_switch": True,
                                "lock_unlock": {"awake_before": awake_before_lock, "asleep_seen": asleep_seen,
                                                "awake_after": awake_after_unlock},
                                "rotation_css_px": {"portrait": portrait, "landscape": rotated},
                                "rotation_observed": rotation_observed, "process_kill_relaunch": True,
                                "process_auto_resumed": auto_resume,
                                "manual_reopened_same_exercise": True,
                                "draft_before_recycle": True, "draft_after_recycle": draft_after_recycle,
                                "exercise_id_preserved": exercise_a,
                                "answer_posts": 0, "ime_visible": keyboard_seen}

        # Revocation removes notification access; resuming the app must clear native active state.
        adb("shell", "pm", "revoke", package, "android.permission.POST_NOTIFICATIONS")
        assert not permission_granted(package)
        adb("shell", "input", "keyevent", "3")
        time.sleep(0.3)
        adb("shell", "am", "start", "-n", package + "/dev.atlasmind.reference.MainActivity")
        wait_probe(package, "Boolean(typeof account !== 'undefined' && account)", 30)
        time.sleep(0.5)
        assert not active_notification(package), "notification remains after permission revoke"
        results["permission"]["revoked_current"] = {"permission_revoked": True,
                                                       "notice_absent": not active_notification(package)}
        # Revocation may remove the Activity. Do not capture the launcher.

        # Restore this test package's permission only for stale-notification scenarios.
        adb("shell", "pm", "grant", package, "android.permission.POST_NOTIFICATIONS")
        # An expired server activity remains a visible OS notice until clicked, then clears without opening.
        assert probe(package, "window.lessonNotices.clear(); true") == "true"
        begin_notice(package, token_expired, coach_expired, allow=True)
        assert active_notification(package)
        clock[0] += 901
        live = client.get("/api/coaches/" + coach_expired + "/live-activity",
                          headers={"Authorization": "Bearer " + token_expired}).json()
        assert live.get("state") == "end", live
        assert active_notification(package), "native notice unexpectedly vanished before stale-tap check"
        assert probe(package, "Boolean(document.querySelector('#answer'))") == "false"
        tap_notification(package, "练习中")
        wait_probe(package, "!JSON.parse(AtlasDevice.lessonState()).activity", 20)
        assert probe(package, "Boolean(document.querySelector('#answer'))") == "false"
        results["notifications"]["expired"] = {"server_state": live["state"], "old_notice_cleared": not active_notification(package)}
        capture(package, "notification-expired")

        # Restore wall time before further API mutations.
        api.time = time
        # Deleted-coach notice: server 404 must not reopen the cached original exercise.
        assert probe(package, "window.lessonNotices.clear(); true") == "true"
        begin_notice(package, token_deleted, coach_deleted, allow=True)
        current = client.get("/api/coaches/" + coach_deleted,
                             headers={"Authorization": "Bearer " + token_deleted}).json()
        deleted = client.post("/api/coaches/" + coach_deleted + "/manage",
                              headers={"Authorization": "Bearer " + token_deleted},
                              json={"action": "trash", "revision": current["revision"]})
        assert deleted.is_success, deleted.text
        assert probe(package, "Boolean(document.querySelector('#answer'))") == "false"
        tap_notification(package, "练习中")
        wait_probe(package, "!JSON.parse(AtlasDevice.lessonState()).activity", 20)
        assert probe(package, "Boolean(document.querySelector('#answer'))") == "false"
        assert not active_notification(package)
        results["notifications"]["deleted_coach"] = {"trash_status": deleted.status_code,
                                                       "old_notice_cleared": True,
                                                       "old_exercise_opened": False}
        capture(package, "notification-deleted-coach")

        # Cross-account: change the synthetic account while the OS notification stays pending,
        # recycle only the disposable test app process, and open the stale notice.
        assert probe(package, "window.lessonNotices.clear(); true") == "true"
        begin_notice(package, token_a, coach_a, allow=True)
        assert active_notification(package)
        assert probe(package, "localStorage.setItem('atlasToken'," + json.dumps(token_b) + "); true") == "true"
        assert probe(package, "localStorage.atlasToken===" + json.dumps(token_b)) == "true", \
            "swapped synthetic account token did not persist in WebView storage"
        # WebView localStorage writes are synchronous to JS but may flush to disk asynchronously.
        time.sleep(10)
        adb("shell", "input", "keyevent", "3")
        time.sleep(0.5)
        account_a_pid = pid(package)
        assert account_a_pid, "temporary app process missing before cross-account recycle"
        adb("shell", "am", "kill", package)
        kill_end = time.monotonic() + 8
        while time.monotonic() < kill_end and pid(package):
            time.sleep(0.25)
        assert not pid(package), "cross-account process was not recycled before stale notice tap"
        tap_notification(package, "练习中")
        account_b_pid = ""
        start_end = time.monotonic() + 15
        while time.monotonic() < start_end:
            account_b_pid = pid(package)
            if account_b_pid and account_b_pid != account_a_pid:
                break
            time.sleep(0.25)
        assert account_b_pid and account_b_pid != account_a_pid, \
            f"stale notification did not cold-start the swapped synthetic account: {account_a_pid} -> {account_b_pid}"
        wait_probe(package, "account?.name==='beta29_device_b'", 30)
        time.sleep(0.5)
        wait_probe(package, "!JSON.parse(AtlasDevice.lessonState()).activity", 20)
        assert probe(package, "cid!==" + json.dumps(coach_a) + " && cid!==" + json.dumps(coach_deleted) + " && !s?.exercise") == "true"
        assert not active_notification(package)
        results["notifications"]["cross_account"] = {"opened_account_b": True,
                                                        "cold_process_restarted": True,
                                                        "account_a_exercise_visible": False,
                                                        "old_notice_cleared": True}
        capture(package, "notification-cross-account")

        # A long synthetic coach list measures the final row against the actual app navigation bar.
        assert probe(package, "(() => {const m=document.querySelector('.inbox'); if(!m)return false; " +
                      "m.scrollTop=m.scrollHeight; return true;})()") == "true", "inbox scroller unavailable"
        time.sleep(0.35)
        bottom = probe(package, "(() => {const rows=[...document.querySelectorAll('.thread .row')]; " +
                       "const nav=document.querySelector('.atlasNav'); if(!rows.length||!nav)return [-1,-1,-1,-1,-1,-1]; " +
                       "const m=document.querySelector('.inbox'); if(m)m.scrollTop=m.scrollHeight; " +
                       "const last=rows.at(-1); last.scrollIntoView({block:'end',behavior:'instant'}); " +
                       "const m2=document.querySelector('.inbox'); if(m2)void m2.offsetHeight; const r=last.getBoundingClientRect(); " +
                       "const n=nav.getBoundingClientRect(); return [rows.length,Math.round(r.bottom),Math.round(n.top)," +
                       "Math.round(r.left),Math.round(r.right),innerWidth];})()")
        bounds = json.loads(bottom or "[]")
        long_list_ok = len(bounds) == 6 and bounds[0] >= 12 and 0 < bounds[1] <= bounds[2] and \
            bounds[3] >= 0 and bounds[4] <= bounds[5]
        results["lifecycle"]["long_list_last_row"] = {"row_count": bounds[0], "bottom_px": bounds[1],
                                                         "nav_top_px": bounds[2], "left_px": bounds[3],
                                                         "right_px": bounds[4], "viewport_width_px": bounds[5],
                                                         "within_viewport": long_list_ok}
        capture(package, "bottom-list-above-navigation")

        # Exercise the ordinary logout/login UI as a separate check from token replacement on stale notice.
        assert probe(package, "document.querySelector('.atlasNav [data-tab=\\\"3\\\"]')?.click(); true") == "true"
        dom_click(package, "退出登录")
        wait_probe(package, "Boolean(document.querySelector('input[name=name]'))", 30)
        assert probe(package, "document.querySelector('[name=name]').value='beta29_device_a'; " +
                     "document.querySelector('[name=password]').value='synthetic-test-only'; " +
                     "document.querySelector('form').requestSubmit(); true") == "true"
        wait_probe(package, "account?.name==='beta29_device_a'", 30)
        assert probe(package, "cid!==" + json.dumps(coach_b) + " && !s?.exercise") == "true"
        results["notifications"]["normal_account_switch"] = {"logout_login_ui": True,
                                                               "account_a_loaded": True,
                                                               "account_b_exercise_visible": False}

        # Verify the public standard reminder channel can deliver without a lesson notice.
        api.time = time
        assert probe(package, "window.lessonNotices.clear(); true") == "true"
        no_lesson_before = not any("练习中" in record for record in notification_records(package))
        assert no_lesson_before, "lesson notification remained after clearing before ordinary fallback"
        now = time.time()
        beijing = timezone(timedelta(hours=8))
        due = datetime.fromtimestamp(now + 70, beijing)
        routine = {"days": [due.isoweekday()], "clock": due.strftime("%H:%M"), "minutes": 10}
        coach_now = client.get("/api/coaches/" + coach_a,
                               headers={"Authorization": "Bearer " + token_a}).json()
        saved = client.post("/api/coaches/" + coach_a + "/routine",
                            headers={"Authorization": "Bearer " + token_a},
                            json={"revision": coach_now["revision"], "routine": routine})
        assert saved.is_success, saved.text
        adb("shell", "am", "start", "-n", package + "/dev.atlasmind.reference.MainActivity",
            "-a", "dev.atlasmind.reference.SET_REMINDERS")
        tap_native_text("开启", button=True)
        wait_probe(package, "Boolean(account?.coaches?.some(c=>c.id===" + json.dumps(coach_a) + "))", 30)
        reminder_plan = client.get("/api/device-reminders", headers={"Authorization": "Bearer " + token_a}).json()
        assert reminder_plan["items"] and reminder_plan["items"][0]["coach"] == coach_a, reminder_plan
        end = time.monotonic() + 100
        ordinary = False
        while time.monotonic() < end:
            ordinary = any("练习提醒" in record for record in notification_records(package))
            if ordinary:
                break
            time.sleep(1)
        results["notifications"]["ordinary_fallback"] = {"scheduled": True, "delivered": ordinary,
                                                           "lesson_notice_cleared": not active_notification(package)}
        assert ordinary, "ordinary scheduled reminder did not arrive within 100 seconds"
        tap_notification(package, "练习提醒")
        wait_probe(package, "account?.name==='beta29_device_a'", 30)
        assert probe(package, "cid===" + json.dumps(coach_a)) == "true"
        lesson_notice_cleared = not any("练习中" in record for record in notification_records(package))
        assert lesson_notice_cleared, "ordinary reminder tap restored a stale lesson notification"
        results["notifications"]["ordinary_fallback"] = {"scheduled": True, "delivered": True,
                                                           "lesson_notice_cleared": lesson_notice_cleared}
        capture(package, "notification-standard")

        if not long_list_ok:
            print("Long-list navigation measurements:", json.dumps(results["lifecycle"]["long_list_last_row"]))
            raise AssertionError("last coach row is not fully scrollable above app navigation: " + repr(bounds))

        return results
    finally:
        # Restore only rotation settings changed by this test, and remove only this test's package/reverse.
        adb("shell", "settings", "put", "system", "accelerometer_rotation", "1" if old_rotation == "null" else old_rotation)
        adb("shell", "settings", "put", "system", "user_rotation", "0" if old_user_rotation == "null" else old_user_rotation)
        if reversed_port:
            adb("reverse", "--remove", "tcp:" + str(port))
        if installed:
            result = adb("uninstall", package)
            assert "Success" in result, result
        temporary.cleanup()


def main() -> None:
    assert ADB.exists(), ADB
    assert shutil.which("javac"), "JDK 21 javac missing from PATH"
    expected = (Path(__file__).resolve().parents[1] / "services/coach").resolve()
    atlas_paths = [Path(item).resolve() for item in atlas.__path__]
    assert atlas_paths and all(item.is_relative_to(expected) for item in atlas_paths), atlas_paths
    assert Path(api.__file__).resolve().is_relative_to(expected), api.__file__
    support.model_and_clock()
    from types import SimpleNamespace
    clock = [time.time()]
    api.time = SimpleNamespace(time=lambda: clock[0], monotonic=time.monotonic)
    with tempfile.TemporaryDirectory(prefix="atlas-beta29-db-") as database, socket.socket() as sock:
        os.environ["ATLAS_DB"] = str(Path(database) / "beta29-test.sqlite3")
        sock.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        while not server.started:
            assert thread.is_alive(), "temporary FastAPI server did not start"
            time.sleep(0.05)
        try:
            with httpx.Client(base_url="http://127.0.0.1:" + str(sock.getsockname()[1]), timeout=20) as client:
                result = run_device(sock.getsockname()[1], client, clock)
        finally:
            server.should_exit = True
            thread.join(timeout=5)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    print("Beta 29 Android checks passed on MuMu; this is not OPPO handset verification.")


if __name__ == "__main__":
    main()
