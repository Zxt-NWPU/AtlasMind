"""Disposable MuMu selection checks. Run from any directory with the worktree on PYTHONPATH."""
from __future__ import annotations

import base64
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import tempfile
import threading
import traceback
import time
from typing import NamedTuple
import uuid
import xml.etree.ElementTree as ET
import zipfile

ROOT = Path(__file__).resolve().parents[2]
SDK = Path(os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT") or
           Path.home() / "AppData/Local/Android/Sdk")
ADB = Path(os.environ.get("DEVICE35_ADB") or SDK / "platform-tools/adb.exe")
MUMU_MANAGER = Path(os.environ.get("DEVICE35_MUMU_MANAGER") or shutil.which("MuMuManager.exe") or "MuMuManager.exe")


class Target(NamedTuple):
    instance: str
    serial: str


BOUND: Target | None = None


def manager_target(instance):
    """Resolve only the requested instance, never the first item in a device list."""
    try:
        result = subprocess.run([str(MUMU_MANAGER), "info", "-v", instance], check=True,
                                capture_output=True, text=True, encoding="utf-8-sig", timeout=8)
        info = json.loads(result.stdout)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        raise RuntimeError("Cannot verify the MuMu instance") from exc
    # Some manager versions wrap a single record in a map keyed by index.
    if isinstance(info, dict) and set(info) == {instance}:
        info = info[instance]
    if not isinstance(info, dict) or str(info.get("index")) != instance:
        raise RuntimeError("Missing or mismatched MuMu instance index")
    if info.get("is_process_started") is not True or info.get("is_android_started") is not True:
        raise RuntimeError("MuMu instance is not running Android")
    # MuMu 6.8.23 returns adb_host_ip. Older manager records may use adb_host.
    hosts = [info[key] for key in ("adb_host_ip", "adb_host") if key in info]
    if not hosts or any(host != "127.0.0.1" for host in hosts):
        raise RuntimeError("MuMu ADB host is not loopback")
    port = str(info.get("adb_port"))
    if not re.fullmatch(r"[1-9][0-9]{0,4}", port) or int(port) > 65535:
        raise RuntimeError("MuMu ADB port is invalid")
    return Target(instance, "127.0.0.1:" + port)


def select_device():
    global BOUND
    BOUND = None
    if not __debug__:
        raise SystemExit("Assertions must be enabled")
    if not MUMU_MANAGER.is_file():
        raise SystemExit("Set DEVICE35_MUMU_MANAGER to MuMuManager.exe")
    if not os.environ.get("JAVA_HOME") and not shutil.which("javac"):
        raise SystemExit("Set JAVA_HOME to the JDK directory")
    if not ADB.is_file():
        raise SystemExit("Set DEVICE35_ADB or ANDROID_HOME to the local Android SDK")
    instance = os.environ.get("DEVICE35_INSTANCE", "0")
    if not re.fullmatch(r"0|[1-9][0-9]*", instance):
        raise SystemExit("DEVICE35_INSTANCE must be one numeric instance index")
    try:
        target = manager_target(instance)
        if os.environ.get("DEVICE35_SERIAL", target.serial) != target.serial:
            raise SystemExit("DEVICE35_SERIAL does not match the requested MuMu instance")
        devices = subprocess.run([str(ADB), "devices"], check=True, capture_output=True, text=True,
                                 encoding="utf-8", errors="replace", timeout=10)
    except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
        raise SystemExit("Unable to verify local MuMu and ADB binding") from exc
    matches = [line.split() for line in devices.stdout.splitlines() if line.split()[:1] == [target.serial]]
    if matches != [[target.serial, "device"]]:
        raise SystemExit("Expected one online ADB entry for the requested MuMu instance")
    BOUND = target


def checked_target():
    # Do not follow a reassigned TCP port, including during best-effort cleanup.
    if BOUND is None or manager_target(BOUND.instance) != BOUND:
        raise RuntimeError("Unverified or changed MuMu device binding")
    return BOUND


EVIDENCE = ROOT / "docs/device35/runs" / uuid.uuid4().hex[:12]
SAMPLE = '「先看分母」\n第二行引用“节拍”，再解释依据。'


def command(args, **kwargs):
    timeout = kwargs.pop("timeout", 90)
    try:
        p = subprocess.run([str(x) for x in args], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=timeout, **kwargs)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"{Path(str(args[0])).name} timed out") from exc
    if p.returncode:
        details = (p.stderr + " " + p.stdout).strip()
        if BOUND:
            details = details.replace(BOUND.serial, "[local-mumu]")
        raise RuntimeError(f"{Path(str(args[0])).name} exit={p.returncode}: {details[-500:]}")
    return p.stdout.strip()


def adb_args(*args):
    return [str(ADB), "-s", checked_target().serial, *args]


def adb(*args):
    return command(adb_args(*args), timeout=12)


def manager_command(action, line):
    target = checked_target()
    return command([MUMU_MANAGER, action, "-v", target.instance, "--cmd", line], timeout=15)


def manager_shell(line):
    return manager_command("sh", line)


def manager_adb(line):
    return manager_command("adb", line)


def save_results(results):
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    phase = os.environ.get("DEVICE35_PHASE", "").strip().lower()
    stem = "results-" + re.sub(r"[^a-z0-9-]+", "-", phase) if phase else "results"
    (EVIDENCE / (stem + ".json")).write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = ["# Device 35 result matrix", "", "| Case | Status | Turn posts | Details |", "| --- | --- | ---: | --- |"]
    for row in results:
        info = row.get("reason") or ", ".join(f"{k}={v}" for k, v in row.items()
                                                  if k not in ("case", "status", "turns"))
        lines.append(f"| {row['case']} | {row['status']} | {row['turns']} | {info.replace('|', '/')} |")
    (EVIDENCE / (stem + ".md")).write_text("\n".join(lines) + "\n", encoding="utf-8")


def wait(fn, timeout=15):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        value = fn()
        if value:
            return value
        time.sleep(.3)
    raise RuntimeError("condition timed out")


def foreground(pkg):
    return top_package() == pkg


def top_package():
    info = adb("shell", "dumpsys", "activity", "activities")
    for line in info.splitlines():
        if "topResumedActivity" in line or "mResumedActivity" in line:
            match = re.search(r"([A-Za-z0-9_.]+)/[A-Za-z0-9_.$]+", line)
            if match:
                return match.group(1)
    return None


def process_pid(pkg):
    p = subprocess.run(adb_args("shell", "pidof", pkg), capture_output=True,
                       text=True, encoding="utf-8", errors="replace", timeout=8)
    return p.stdout.strip() if p.returncode == 0 else None


def broadcast(pkg, *args):
    result = adb("shell", "am", "broadcast", "-a", pkg + ".PROBE", "-p", pkg, *args)
    m = re.search(r'data="([^"]+)"', result)
    return m.group(1) if m else None


def js(pkg, expression):
    # Test-only receiver accepts synthetic setup and boolean/numeric observations only.
    if not foreground(pkg):
        raise RuntimeError("test shell is not the resumed activity")
    code = base64.b64encode(expression.encode()).decode()
    return broadcast(pkg, "--es", "js", code)


def ui():
    remote = "/sdcard/device35-" + uuid.uuid4().hex + ".xml"
    try:
        # MuMu 6.8.23 can emit the completed dump and then exit uiautomator with
        # 139. Trust the actual XML file, not the shell process exit code.
        p = subprocess.run(adb_args("shell", "uiautomator", "dump", remote),
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20)
        xml = adb("shell", "cat", remote)
        if "<hierarchy" not in xml:
            raise RuntimeError("Android accessibility dump did not produce XML: " + p.stdout[-200:])
        return ET.fromstring(xml)
    finally:
        adb("shell", "rm", "-f", remote)


def tap_label(label, package=None):
    root = ui()
    for n in root.iter("node"):
        if package and n.get("package") != package:
            continue
        if n.get("text") != label and n.get("content-desc") != label:
            continue
        b = re.fullmatch(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", n.get("bounds", ""))
        if b:
            x, y, r, bottom = map(int, b.groups())
            adb("shell", "input", "tap", (x+r)//2, (y+bottom)//2)
            return True
    return False


def tap_selector(pkg, selector):
    expression = ("(() => {const e=document.querySelector(" + json.dumps(selector) +
        "); if(!e)return null; const r=e.getBoundingClientRect(); " +
        "return [Math.round((r.x+r.width/2)*devicePixelRatio)," +
        "Math.round((r.y+r.height/2)*devicePixelRatio)];})()")
    raw = js(pkg, expression)
    if not raw:
        return False
    try:
        origin = json.loads(broadcast(pkg, "--ez", "location", "true") or "null")
        point = json.loads(raw)
    except (TypeError, json.JSONDecodeError):
        return False
    if not isinstance(origin, list) or not isinstance(point, list):
        return False
    adb("shell", "input", "tap", int(origin[0] + point[0]), int(origin[1] + point[1]))
    return True


def tap_dom_text(pkg, selector, text):
    expression = ("(() => {const target=" + json.dumps(text) + "; const clean=v=>(v||'').replace(/\\s+/g,' ').trim(); "
        "const nodes=[...document.querySelectorAll(" + json.dumps(selector) + ")]; "
        "const e=nodes.find(n=>clean(n.innerText||n.textContent)===target)||nodes.find(n=>clean(n.innerText||n.textContent).includes(target)); "
        "if(!e)return null; const r=e.getBoundingClientRect(); if(r.width<=0||r.height<=0)return null; "
        "return [Math.round((r.x+r.width/2)*devicePixelRatio),Math.round((r.y+r.height/2)*devicePixelRatio)];})()")
    raw = js(pkg, expression)
    if not raw:
        return False
    try:
        origin = json.loads(broadcast(pkg, "--ez", "location", "true") or "null")
        point = json.loads(raw)
    except (TypeError, json.JSONDecodeError):
        return False
    if not isinstance(origin, list) or not isinstance(point, list):
        return False
    adb("shell", "input", "tap", int(origin[0] + point[0]), int(origin[1] + point[1]))
    return True


def shot(pkg, name):
    if not foreground(pkg) or broadcast(pkg, "--ez", "focus", "true") != "true":
        raise RuntimeError("refusing screenshot without test app window focus")
    capture_foreground(name)


def capture_foreground(name):
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    remote = "/sdcard/device35-" + uuid.uuid4().hex + ".png"
    try:
        adb("shell", "screencap", "-p", remote)
        adb("pull", remote, EVIDENCE / (name + ".png"))
    finally:
        adb("shell", "rm", "-f", remote)


def build(work, pkg, port):
    sdk_tools = sorted((SDK / "build-tools").iterdir(), key=lambda x: tuple(map(int, re.findall(r"\d+", x.name))))[-1]
    android = SDK / "platforms/android-36/android.jar"
    java_home = Path(os.environ.get("JAVA_HOME") or Path(shutil.which("javac")).parent.parent)
    source = ROOT / "apps/reference-android/src/main"
    res, java, classes, dex = (work / x for x in ("res", "java", "classes", "dex"))
    shutil.copytree(source / "res", res)
    shutil.copytree(source / "java", java)
    classes.mkdir(); dex.mkdir()
    manifest = (source / "AndroidManifest.xml").read_text(encoding="utf-8")
    manifest = manifest.replace("<manifest ", f'<manifest package="{pkg}" ', 1)
    for name in ("MainActivity", "PracticeReminder"):
        manifest = manifest.replace(f'android:name=".{name}"', f'android:name="dev.atlasmind.reference.{name}"')
    manifest = manifest.replace('android:label="AtlasMind"', 'android:label="Atlas35 Test"')
    manifest = manifest.replace('android:label="带到私教"', 'android:label="Atlas35 带到私教"')
    (work / "AndroidManifest.xml").write_text(manifest, encoding="utf-8")
    shortcut = res / "xml/shortcuts.xml"
    shortcut.write_text(shortcut.read_text(encoding="utf-8").replace('android:targetPackage="dev.atlasmind.reference"',
                        f'android:targetPackage="{pkg}"'), encoding="utf-8")
    activity = next(java.rglob("MainActivity.java"))
    text = activity.read_text(encoding="utf-8").replace("127.0.0.1:18762", f"127.0.0.1:{port}")
    probe = '''
    private final android.content.BroadcastReceiver probe = new android.content.BroadcastReceiver() {
      @Override public void onReceive(android.content.Context c, Intent i) {
        PendingResult r = goAsync();
        if (!hasWindowFocus() || page == null) { r.setResultData("false"); r.finish(); return; }
        if (i.getBooleanExtra("focus", false)) { r.setResultData("true"); r.finish(); return; }
        if (i.getBooleanExtra("location", false)) { int[] p = new int[2]; page.getLocationOnScreen(p); r.setResultData("["+p[0]+","+p[1]+"]"); r.finish(); return; }
        String code = new String(android.util.Base64.decode(i.getStringExtra("js"), android.util.Base64.DEFAULT),
            java.nio.charset.StandardCharsets.UTF_8);
        page.post(() -> page.evaluateJavascript(code, value -> {
          if ("true".equals(value) || "false".equals(value) || value.matches("-?[0-9]+") || value.matches("\\\\[[0-9., -]*\\\\]"))
            r.setResultData(value);
          r.finish();
        }));
      }
    };
    '''
    text = text.replace("private WebView page;", "private WebView page;\n" + probe, 1)
    text = text.replace("super.onCreate(saved);", 'super.onCreate(saved);\n registerReceiver(probe, new android.content.IntentFilter("' + pkg + '.PROBE"), android.content.Context.RECEIVER_EXPORTED);', 1)
    text = text.replace("@Override protected void onDestroy() {", "@Override protected void onDestroy() {\n unregisterReceiver(probe);", 1)
    activity.write_text(text, encoding="utf-8")

    def compile_apk(directory, manifest_file, resources, sources):
        directory.mkdir(); out = directory / "classes"; out.mkdir(); dx = directory / "dex"; dx.mkdir()
        raw = directory / "raw.apk"; compiled = directory / "resources.zip"
        if resources:
            command([sdk_tools / "aapt2.exe", "compile", "--dir", resources, "-o", compiled])
        command([sdk_tools / "aapt2.exe", "link", "-o", raw, "--manifest", manifest_file, "-I", android,
                 "--min-sdk-version", "26", "--target-sdk-version", "34", "--version-code", "1", *([compiled] if resources else [])])
        command([java_home / "bin/javac.exe", "-encoding", "UTF-8", "-source", "8", "-target", "8", "-classpath", android, "-d", out, *sources])
        jar = directory / "classes.jar"
        command([java_home / "bin/jar.exe", "cf", jar, "-C", out, "."])
        command([sdk_tools / "d8.bat", "--lib", android, "--min-api", "26", "--output", dx, jar])
        with zipfile.ZipFile(raw, "a") as z:
            for item in dx.glob("*.dex"):
                z.write(item, item.name, compress_type=zipfile.ZIP_DEFLATED)
        aligned = directory / "aligned.apk"; signed = directory / "test.apk"
        command([sdk_tools / "zipalign.exe", "-f", "4", raw, aligned])
        command([sdk_tools / "apksigner.bat", "sign", "--ks", work / "test.jks", "--ks-pass", "pass:test-only", "--out", signed, aligned])
        return signed

    command([java_home / "bin/keytool.exe", "-genkeypair", "-keystore", work / "test.jks", "-storepass", "test-only",
             "-keypass", "test-only", "-alias", "test", "-keyalg", "RSA", "-dname", "CN=Device35 Synthetic", "-validity", "2"])
    shell = compile_apk(work / "shell", work / "AndroidManifest.xml", res, list(java.rglob("*.java")))
    reader_pkg = pkg + ".reader"
    reader_manifest = work / "reader.xml"
    reader_manifest.write_text(f'''<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="{reader_pkg}">
      <application android:label="35 合成阅读器" android:theme="@android:style/Theme.Material.Light.NoActionBar" android:allowBackup="false">
      <activity android:name="dev.atlasmind.reader35.Reader" android:exported="true" /></application></manifest>''', encoding="utf-8")
    reader = compile_apk(work / "reader", reader_manifest, None, [ROOT / "tests/device35/Reader.java"])
    return shell, reader, reader_pkg


def remove_test_download(pkg):
    """Some emulator shared folders retain a file after MediaStore delete."""
    if not re.fullmatch(r"dev\.atlasmind\.device35\.t[0-9a-f]{10}", pkg):
        raise ValueError("unexpected test package")
    directory = "/sdcard/Download/AtlasMindDevice35"
    filename = "Atlas35-" + pkg.rsplit(".", 1)[-1] + ".txt"
    path = directory + "/" + filename
    if filename not in adb("shell", "ls", "-1", directory).splitlines():
        return
    if adb("shell", "cat", path) != "Synthetic AtlasMind device35 attachment.":
        raise RuntimeError("unexpected document content")
    adb("shell", "rm", path)
    if filename in adb("shell", "ls", "-1", directory).splitlines():
        raise RuntimeError("test file still present")


def result_code(results):
    """0 complete, 1 failure, 2 no completed run or incomplete evidence."""
    states = {row.get("status") for row in results}
    if states - {"passed", "prepared", "partial", "not_run"} or any(row.get("turns") for row in results):
        return 1
    if not any(r.get("status") == "passed" and r.get("case") != "test-download-cleanup" for r in results):
        return 2
    if states & {"partial", "not_run"}:
        return 2
    return 0


def main():
    select_device()
    print("Device evidence:", EVIDENCE.relative_to(ROOT))
    # The server and database are always created after the isolated environment is set.
    expected = (ROOT / "services/coach").resolve()
    os.environ["PYTHONPATH"] = str(expected)
    import sys
    sys.path.insert(0, str(expected))
    from atlas import api, model
    from atlas.web import app
    assert Path(api.__file__).resolve().is_relative_to(expected), api.__file__
    import httpx
    import uvicorn
    from atlas.domain import Challenge, Decision

    def forbidden(*a, **kw):
        raise AssertionError("external model disabled")
    model.client = forbidden
    def decide(state, turn, *a, **kw):
        if turn.command == "interview":
            return Decision(action="assess", reply="合成题已建立。", exercise=Challenge(
                kind="dialogue", title="合成未完成题", prompt="请说明分母变化如何影响比例？",
                criteria=["指出比较前后的分母", "说明分母变化对比例的影响"])), []
        if not state.get("plan"):
            name = "草稿测试私教" if "draft" in turn.text else "未完成题私教"
            return Decision(action="create", name=name, reply="先核对原比例。见 [1]。",
                            learning_links=[1], plan=dict(goal="合成比例练习", stage="基础",
                            nodes=[dict(id="ratio", title="比例与分母")])), [
                dict(title="合成无效视频页", url="https://example.invalid/device35/video")]
        return Decision(action="teach", reply="合成回复。"), []
    model.decide = decide
    turns = []
    @app.middleware("http")
    async def count(request, call_next):
        if request.method == "POST" and request.url.path.endswith("/turn"):
            turns.append(1)
        return await call_next(request)

    pkg = "dev.atlasmind.device35.t" + uuid.uuid4().hex[:10]
    results = []
    installed = []
    reverse = False
    reader_pkg = None
    original_rotation = adb("shell", "settings", "get", "system", "accelerometer_rotation").strip()
    original_user_rotation = adb("shell", "settings", "get", "system", "user_rotation").strip()
    original_size = adb("shell", "wm", "size")
    original_airplane = adb("shell", "settings", "get", "global", "airplane_mode_on").strip()
    original_wifi = adb("shell", "settings", "get", "global", "wifi_on").strip()
    with tempfile.TemporaryDirectory(prefix="device35-") as tmp, socket.socket() as sock:
        work = Path(tmp)
        os.environ["ATLAS_DB"] = str(work / "synthetic.sqlite3")
        sock.bind(("127.0.0.1", 0)); port = sock.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True); thread.start()
        wait(lambda: server.started)
        try:
            shell, reader, rpkg = build(work, pkg, port)
            reader_pkg = rpkg
            for apk, name in ((shell, pkg), (reader, rpkg)):
                assert "Success" in adb("install", apk)
                installed.append(name)
            assert "tcp:" + str(port) not in adb("reverse", "--list")
            adb("reverse", "--no-rebind", "tcp:" + str(port), "tcp:" + str(port)); reverse = True
            with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=20, trust_env=False) as client:
                run_scenarios(pkg, rpkg, client, turns, results,
                              selection_only=os.environ.get("DEVICE35_SELECTION_ONLY") == "1")
        finally:
            try:
                restore = []
                if original_rotation in ("0", "1"):
                    restore.append("settings put system accelerometer_rotation " + original_rotation)
                if original_user_rotation in ("0", "1", "2", "3"):
                    restore.append("settings put system user_rotation " + original_user_rotation)
                if "Override size:" in original_size:
                    override = re.search(r"Override size: (\d+x\d+)", original_size)
                    if override: restore.append("wm size " + override.group(1))
                else:
                    restore.append("wm size reset")
                if original_airplane in ("0", "1"):
                    restore.append("cmd connectivity airplane-mode " + ("enable" if original_airplane == "1" else "disable"))
                if original_wifi in ("0", "1"):
                    restore.append("svc wifi " + ("enable" if original_wifi == "1" else "disable"))
                manager_shell("; ".join(restore))
            except Exception:
                results.append(dict(case="device-setting-restore", status="blocked_or_failed",
                                    reason="could not restore all captured emulator settings", turns=0))
            if reader_pkg and reader_pkg in installed:
                try:
                    adb("shell", "am", "start", "-W", "-n", reader_pkg + "/dev.atlasmind.reader35.Reader", "--ez", "cleanup", "true")
                    wait(lambda: not foreground(reader_pkg), 3)
                except Exception:
                    try: manager_shell("am start -n " + reader_pkg + "/dev.atlasmind.reader35.Reader --ez cleanup true")
                    except Exception:
                        results.append(dict(case="reader-cleanup", status="blocked_or_failed", turns=0))
            if any(row.get("attachment_source") for row in results):
                try:
                    remove_test_download(pkg)
                    results.append(dict(case="test-download-cleanup", status="passed", turns=0))
                except Exception:
                    results.append(dict(case="test-download-cleanup", status="blocked_or_failed", turns=0,
                                        reason="could not confirm removal of this run's synthetic document"))
            if reverse:
                try:
                    adb("reverse", "--remove", "tcp:" + str(port))
                except Exception:
                    try: manager_adb("reverse --remove tcp:" + str(port))
                    except Exception:
                        results.append(dict(case="reverse-cleanup", status="blocked_or_failed", turns=0))
            for name in reversed(installed):
                try:
                    adb("uninstall", name)
                except Exception:
                    try: manager_shell("pm uninstall " + name)
                    except Exception:
                        results.append(dict(case="uninstall-cleanup", status="blocked_or_failed", turns=0))
            server.should_exit = True; thread.join(timeout=5)
            save_results(results)
    return result_code(results)


def run_scenarios(pkg, reader, client, turns, results, selection_only=False):
    device_unavailable = False

    def record(name, fn):
        nonlocal device_unavailable
        before = len(turns)
        if device_unavailable:
            results.append(dict(case=name, status="not_run", reason="MuMu ADB became unavailable during an earlier lifecycle case", turns=0))
            save_results(results)
            return None
        try:
            detail = fn() or {}
            if len(turns) != before:
                raise RuntimeError("unexpected /turn during a non-submitting scenario")
            detail = dict(detail) if isinstance(detail, dict) else {"result": detail}
            status = detail.pop("_status", "passed")
            results.append(dict(case=name, status=status, turns=len(turns)-before, **detail))
            save_results(results)
            return detail
        except Exception as exc:
            message = str(exc)
            if message == "condition timed out":
                frames = traceback.extract_tb(exc.__traceback__)
                message += " at " + " > ".join(f"{f.name}:{f.lineno}" for f in frames[-4:])
            if re.search(r"device offline|error: closed|adb\.exe timed out|local MuMu ADB", message, re.I):
                device_unavailable = True
            results.append(dict(case=name, status="blocked_or_failed", reason=message[:300], turns=len(turns)-before))
            save_results(results)
            return None

    def start_shell():
        adb("shell", "am", "start", "-n", pkg + "/dev.atlasmind.reference.MainActivity")
        wait(lambda: foreground(pkg) and state("document.readyState==='complete'") == "true", 25)

    def state(expr):
        return js(pkg, expr)

    def foreground_role():
        top = top_package()
        return "test-shell" if top == pkg else "synthetic-reader" if top == reader else "system-or-other"

    def ready(expr, timeout=25):
        return wait(lambda: foreground(pkg) and state(expr) == "true", timeout)

    def login_form(name):
        ready("Boolean(document.querySelector('input[name=name]'))")
        assert tap_selector(pkg, 'input[name="name"]')
        adb("shell", "input", "text", name)
        assert tap_selector(pkg, 'input[name="password"]')
        adb("shell", "input", "text", "synthetic-device35")
        adb("shell", "input", "keyevent", "4")
        wait(lambda: foreground(pkg))
        if not tap_selector(pkg, ".login .primary"):
            raise RuntimeError("login button is not a visible physical tap target")
        ready("typeof account!=='undefined' && account?.name===" + json.dumps(name))

    def open_reader(mode="normal"):
        adb("shell", "am", "start", "-n", reader + "/dev.atlasmind.reader35.Reader", "--es", "mode", mode)
        wait(lambda: foreground(reader))

    def reader_selection():
        reply = adb("shell", "am", "broadcast", "-a", reader + ".PROBE", "-p", reader)
        m = re.search(r'data="(true|false),(-?\d+),(-?\d+),(\d+)"', reply)
        if m and m[1] == "true":
            return [int(m[2]), int(m[3]), int(m[4])]

    def select_text(whole=False):
        root = ui()
        candidates = [n for n in root.iter("node")
                      if n.get("package") == reader and n.get("class") == "android.widget.TextView"
                      and n.get("text") and re.fullmatch(r"\[\d+,\d+\]\[\d+,\d+\]", n.get("bounds", ""))]
        if not candidates:
            raise RuntimeError("synthetic Reader text is not present in the Android accessibility tree")
        b = re.fullmatch(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", candidates[0].get("bounds", ""))
        left, top, right, bottom = map(int, b.groups())
        x, y = (left + right) // 2, min(bottom - 20, top + max(36, (bottom-top)//8))
        # A real Android TextView long press opens the OS selection toolbar.
        adb("shell", "input", "tap", x, y)
        adb("shell", "input", "swipe", x, y, x + 1, y + 1, 1000)
        selected_range = wait(lambda: reader_selection() if reader_selection() and
                              reader_selection()[1] > reader_selection()[0] else None, 8)
        method = "Android TextView long-press selection"
        if whole:
            selected_all = any(tap_label(label) for label in ("全选", "Select all"))
            if not selected_all and any(tap_label(label) for label in ("更多", "More options", "More")):
                selected_all = any(tap_label(label) for label in ("全选", "Select all"))
            if selected_all:
                method = "Android selection toolbar Select all"
            else:
                # Some MuMu/Android builds omit Select all from the floating toolbar.
                # Ctrl+A still changes selection in the real native TextView; it does
                # not call the production bridge or fabricate an imported value.
                adb("shell", "input", "keycombination", "113", "29")
                method = "Android native TextView Ctrl+A fallback"
        selected = wait(lambda: reader_selection() if reader_selection() and
                         (not whole or reader_selection()[2] == reader_selection()[1] - reader_selection()[0]) else None, 8)
        if whole and selected[2] != selected[1] - selected[0]:
            raise RuntimeError("native selection did not cover the complete synthetic text")
        return {"range": selected, "method": method, "screen_bounds": [left, top, right, bottom]}

    def process_action():
        labels = ("Atlas35 带到私教",)
        if any(tap_label(label) for label in labels):
            return
        if any(tap_label(label) for label in ("更多", "More options", "More")) and any(tap_label(label) for label in labels):
            return
        raise RuntimeError("real PROCESS_TEXT action was not exposed by Android selection UI; receiver_registered=" +
                           str(process_text_registered()) + "; selection=" + str(reader_selection()))

    def process_text_registered():
        p = subprocess.run(adb_args("shell", "cmd", "package", "query-activities",
                                     "--brief", "-a", "android.intent.action.PROCESS_TEXT", "-t", "text/plain"),
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=12)
        return p.returncode == 0 and pkg in p.stdout

    def process(mode="normal", whole=True, expect_import=True):
        open_reader(mode)
        selected = select_text(whole)
        process_action()
        wait(lambda: foreground(pkg))
        ready("document.readyState==='complete'")
        if expect_import:
            wait(lambda: state("Boolean(document.querySelector('dialog.readingImport')) || Boolean(document.querySelector('input[name=name]'))") == "true", 25)
        else:
            time.sleep(.5)
        return {"selection": selected, "route": "Android TextView selection → PROCESS_TEXT", "resumed": top_package()}

    def cancel_import():
        ready("Boolean(document.querySelector('dialog.readingImport'))")
        if not tap_selector(pkg, 'dialog.readingImport button[aria-label="取消选文"]'):
            raise RuntimeError("cancel-selection button is not exposed in the real UI")
        ready("!document.querySelector('dialog.readingImport')")

    def share():
        open_reader()
        if not tap_label("分享合成文本", reader):
            raise RuntimeError("synthetic Reader share control is not exposed")
        # Android may dispatch straight to its only receiver. An actual
        # import dialog is mandatory with either system routing decision.
        def share_target():
            current = top_package()
            return current if current != reader else None

        first = wait(share_target, 12)
        route = "direct"
        if first != pkg:
            if tap_label("Atlas35 Test"):
                route = "chooser"
            elif not foreground(pkg):
                raise RuntimeError("Android SEND chooser did not expose the disposable shell")
        wait(lambda: foreground(pkg))
        ready("Boolean(document.querySelector('dialog.readingImport'))")
        return {"route": f"Android ACTION_SEND {route} → app import sheet",
                "receiver_resumed": "test-shell"}

    def cancel_share_chooser():
        open_reader()
        if not tap_label("分享合成文本", reader):
            raise RuntimeError("synthetic Reader share control is not exposed")
        chooser = wait(lambda: top_package() if top_package() not in (pkg, reader) else None, 12)
        adb("shell", "input", "keyevent", "4")
        wait(lambda: foreground(reader), 8)
        start_shell()
        to_home()
        open_coach(draft_name)
        unchanged = state("!document.querySelector('dialog.readingImport') && Boolean(document.querySelector('#text'))") == "true"
        if not unchanged: raise RuntimeError("cancelling Android SEND chooser changed app state")
        return {"chooser_resumed": chooser, "reader_resumed": "synthetic-reader", "dialog_not_opened": unchanged}

    def prepare_attachment():
        open_reader()
        if not tap_label("准备合成附件", reader):
            raise RuntimeError("synthetic attachment preparation control is not exposed")
        time.sleep(.7)
        start_shell()
        return {"_status": "prepared", "attachment_source": "Reader-created synthetic MediaStore Downloads document"}

    def choose_attachment():
        shot(pkg, "composer-before-attachment-picker")
        if not tap_selector(pkg, '[aria-label="更多工具"]'):
            exists = state("Boolean(document.querySelector('[aria-label=\\\"更多工具\\\"]'))")
            raise RuntimeError("More tools control is not a visible physical tap target; dom_present=" + str(exists))
        ready("Boolean(document.querySelector('.sheet .uploadTools'))")
        if not tap_dom_text(pkg, ".sheet .uploadTools button", "文件"):
            raise RuntimeError("file attachment option is not a visible physical tap target")
        try:
            wait(lambda: top_package() not in (pkg, reader), 12)
        except RuntimeError as exc:
            raise RuntimeError("file picker not visible; resumed_role=" + foreground_role()) from exc
        # Match this run only. Downloads may contain several older test files.
        filename = "Atlas35-" + pkg.rsplit(".", 1)[-1] + ".txt"
        if not tap_label(filename):
            if not tap_label("Downloads") and not tap_label("下载"):
                for label in ("Show roots", "显示根目录", "打开导航抽屉"):
                    if tap_label(label) and (tap_label("Downloads") or tap_label("下载")):
                        break
            tap_label("AtlasMindDevice35")
            wait(lambda: tap_label(filename), 10)
        if not foreground(pkg):
            for label in ("Open", "打开"):
                if tap_label(label):
                    break
        ready("basket().length===1 && basket()[0].name===" + json.dumps(filename))
        shot(pkg, "before-selection-with-draft-attachment")
        return {"picker_resumed": "Android document picker", "attachment_selected": True}

    def seed_draft():
        if not tap_selector(pkg, "#text"):
            raise RuntimeError("composer text field has no physical screen bounds")
        adb("shell", "input", "text", "existing%sunsent%sdraft")
        ready("document.querySelector('#text')?.value==='existing unsent draft'")
        return {"draft_setup": "typed through Android soft keyboard"}

    def open_coach(title, challenge=False):
        ready("typeof account!=='undefined' && !!account && Boolean(document.querySelector('nav'))")
        if not tap_dom_text(pkg, ".thread .row", title):
            raise RuntimeError("synthetic coach row is not exposed: " + title)
        ready("Boolean(document.querySelector('#text')) || Boolean(document.querySelector('.continueLive'))")
        if challenge:
            ready("Boolean(document.querySelector('.continueLive'))")
            if not tap_selector(pkg, ".continueLive"):
                raise RuntimeError("Continue practice control has no physical bounds")
            ready("Boolean(document.querySelector('#answer'))")

    def ensure_draft_chat():
        if not foreground(pkg):
            start_shell()
        ready("typeof account!=='undefined' && account?.name===" + json.dumps(name_a), 25)
        if state("Boolean(document.querySelector('#text'))") == "true":
            return
        to_home()
        open_coach(draft_name)

    def to_home():
        if state("Boolean(document.querySelector('#answer'))") == "true":
            if not tap_selector(pkg, 'header button[aria-label="返回"]'):
                raise RuntimeError("practice page has no visible back control")
            ready("Boolean(document.querySelector('#text'))")
        if state("Boolean(document.querySelector('#text'))") == "true":
            if not tap_selector(pkg, '[aria-label="返回私教"]'):
                raise RuntimeError("chat page has no visible coach-list return control")
            ready("Boolean(document.querySelector('nav'))")

    def logout():
        to_home()
        if not tap_selector(pkg, '[aria-label="我的"]'):
            raise RuntimeError("My tab is not exposed in the real navigation bar")
        ready("Boolean(document.querySelector('.studio'))")
        if not tap_dom_text(pkg, "button", "退出登录"):
            raise RuntimeError("logout control is not exposed in the profile UI")
        ready("Boolean(document.querySelector('input[name=name]'))")

    def login_again(name):
        login_form(name)
        ready("Boolean(document.querySelector('nav'))")

    def visible_metrics():
        dims = json.loads(state("[innerWidth,innerHeight]"))
        return {"css_px": dims, "resumed_role": foreground_role(),
                "draft_present": state("Boolean(document.querySelector('#text')?.value.includes('existing unsent draft'))") == "true",
                "attachment_count": state("typeof basket==='function' ? basket().length : -1"),
                "answer_present": state("Boolean(document.querySelector('#answer')?.value.includes('unfinished synthetic answer'))") == "true"}

    def keyboard_cycle(iteration):
        ensure_draft_chat()
        if not tap_selector(pkg, "#text"):
            raise RuntimeError("composer field not reachable")
        opened = wait(lambda: "mInputShown=true" in adb("shell", "dumpsys", "input_method") or
                      "isInputViewShown=true" in adb("shell", "dumpsys", "input_method"), 5)
        if not opened:
            raise RuntimeError("soft keyboard did not become visible")
        dims_open = json.loads(state("[innerWidth,innerHeight]") )
        if iteration == 1: shot(pkg, "keyboard-open")
        adb("shell", "input", "keyevent", "4")
        wait(lambda: "mInputShown=false" in adb("shell", "dumpsys", "input_method") or
             "isInputViewShown=false" in adb("shell", "dumpsys", "input_method"), 5)
        return {**visible_metrics(), "iteration": iteration, "keyboard_open_css_px": dims_open,
                "keyboard_closed": True}

    def return_to_source(iteration):
        detail = process()
        cancel_import()
        to_home()
        adb("shell", "input", "keyevent", "4")
        wait(lambda: foreground(reader), 8)
        selected = reader_selection()
        if not selected or selected[2] != selected[1] - selected[0]:
            raise RuntimeError("return to source did not preserve selected-text bounds")
        start_shell()
        open_coach(draft_name)
        return {"iteration": iteration, "process_selection": detail["selection"],
                "reader_resumed": top_package(), "selected_after_return": selected,
                "back_steps": 2, "turn_delta": 0}

    def recycle(iteration):
        ensure_draft_chat()
        expected_files = int(state("basket().length"))
        before = visible_metrics()
        pid_before = process_pid(pkg)
        if not pid_before: raise RuntimeError("test shell process PID was unavailable before recycle")
        adb("shell", "am", "force-stop", pkg)
        if process_pid(pkg): raise RuntimeError("force-stop left the disposable shell process alive")
        adb("shell", "am", "start", "-n", pkg + "/dev.atlasmind.reference.MainActivity")
        pid_after = wait(lambda: process_pid(pkg), 12)
        if not pid_after or pid_after == pid_before: raise RuntimeError("cold restart did not create a new shell process")
        ready("typeof account!=='undefined' && account?.name===" + json.dumps(name_a), 25)
        open_coach(draft_name)
        preserved = state("document.querySelector('#text')?.value.includes('existing unsent draft') && basket().length===" + str(expected_files)) == "true"
        if not preserved:
            if foreground(pkg): shot(pkg, "draft-after-process-recycle")
            raise RuntimeError("cold process restart did not restore the same chat draft and selected attachment state")
        return {"iteration": iteration, "cold_restart": True, "pid_before": pid_before, "pid_after": pid_after, "before": before,
                "draft_and_attachment_restored": preserved, "expected_attachment_count": expected_files, **visible_metrics()}

    def rotate(iteration, landscape):
        ensure_draft_chat()
        target = 1 if landscape else 0
        adb("shell", "settings", "put", "system", "accelerometer_rotation", "0")
        adb("shell", "settings", "put", "system", "user_rotation", str(target))
        def orientation():
            raw = state("[innerWidth,innerHeight]")
            try: d = json.loads(raw)
            except (TypeError, json.JSONDecodeError): return None
            if not isinstance(d, list) or len(d) != 2: return None
            return d if ((d[0] > d[1]) == landscape) else None
        dims = wait(orientation, 8)
        result = {**visible_metrics(), "iteration": iteration, "orientation": "landscape" if landscape else "portrait",
                  "screen_css_px": dims}
        if landscape:
            adb("shell", "settings", "put", "system", "user_rotation", "0")
        portrait_dims = wait(lambda: orientation() if not landscape else (
            (lambda raw: json.loads(raw) if raw and raw.startswith("[") and json.loads(raw)[0] < json.loads(raw)[1] else None)(state("[innerWidth,innerHeight]"))), 8)
        result["portrait_css_px"] = portrait_dims if landscape else dims
        return result

    def narrow(iteration):
        ensure_draft_chat()
        adb("shell", "wm", "size", "1280x2560")
        def narrow_dims():
            try: d = json.loads(state("[innerWidth,innerHeight]"))
            except (TypeError, json.JSONDecodeError): return None
            return d if isinstance(d, list) and 318 <= d[0] <= 322 else None
        dims = wait(narrow_dims, 8)
        result = {**visible_metrics(), "iteration": iteration, "display_override": "1280x2560 physical pixels; not split-screen",
                  "screen_css_px": dims}
        adb("shell", "wm", "size", "reset")
        wait(lambda: json.loads(state("[innerWidth,innerHeight]"))[0] >= 350, 8)
        return result

    def account(name):
        r = client.post("/api/auth/register", json={"name": name, "password": "synthetic-device35"})
        assert r.is_success
        return r.json()["token"]

    name_a, name_b = "device35_a", "device35_b"
    token_a, token_b = account(name_a), account(name_b)
    headers = {"Authorization": "Bearer " + token_a}
    # Two named synthetic coaches make account and draft isolation observable in real UI.
    active = client.post("/api/coaches", headers=headers, json={}).json()["id"]
    created = client.post(f"/api/coaches/{active}/turn", headers=headers,
                          json={"command": "talk", "text": "create active synthetic coach", "revision": 0,
                                "request_id": uuid.uuid4().hex})
    assert created.is_success, created.text[:200]
    active_state = client.get(f"/api/coaches/{active}", headers=headers).json()
    active_name = active_state["name"]
    challenge = client.post(f"/api/coaches/{active}/turn", headers=headers,
                            json={"command": "interview", "text": "", "revision": active_state["revision"],
                                  "request_id": uuid.uuid4().hex})
    assert challenge.is_success and challenge.json().get("exercise"), challenge.text[:200]
    active_exercise_id = challenge.json()["exercise"]["id"]
    draft_coach = client.post("/api/coaches", headers=headers, json={}).json()["id"]
    created = client.post(f"/api/coaches/{draft_coach}/turn", headers=headers,
                          json={"command": "talk", "text": "create draft synthetic coach", "revision": 0,
                                "request_id": uuid.uuid4().hex})
    assert created.is_success, created.text[:200]
    draft_name = client.get(f"/api/coaches/{draft_coach}", headers=headers).json()["name"]

    if os.environ.get("DEVICE35_PHASE") == "send":
        if record("cold-shell-startup", start_shell) is None: return
        if record("login-A-through-real-form", lambda: (login_form(name_a), {"actual_login_form": True})[1]) is None: return
        if record("open-composer-coach", lambda: (open_coach(draft_name), {"coach": "synthetic A2"})[1]) is None: return
        if record("create-synthetic-download", prepare_attachment) is None: return
        if record("type-existing-draft", seed_draft) is None: return

        if record("pick-existing-synthetic-attachment", choose_attachment) is None:
            return
        expected_text = "existing unsent draft" + "\n\n「" + SAMPLE + "」\n"

        def draft_signature():
            name = "Atlas35-" + pkg.rsplit(".", 1)[-1] + ".txt"
            if state("basket().length===1 && basket()[0].name===" + json.dumps(name)) != "true":
                raise RuntimeError("SEND did not preserve the selected synthetic document")
            raw = state("(() => {const t=document.querySelector('#text')?.value||'';return [t.length,[...t].reduce((a,c)=>a+c.charCodeAt(0),0),basket().length]})()")
            try: return json.loads(raw)
            except (TypeError, json.JSONDecodeError) as exc: raise RuntimeError("draft probe did not return a numeric signature") from exc

        def accept_send_once():
            before = draft_signature()
            path = share()
            imported = state("document.querySelector('dialog.readingImport blockquote')?.textContent === " + json.dumps(SAMPLE))
            if imported != "true":
                raise RuntimeError("ACTION_SEND did not present the exact multiline synthetic quote")
            if not tap_dom_text(pkg, ".importChoices button", draft_name):
                raise RuntimeError("current synthetic coach was not selectable in the actual SEND import sheet")
            ready("!document.querySelector('dialog.readingImport') && document.querySelector('#text')?.value.includes('existing unsent draft')")
            after = draft_signature()
            expected = [len(expected_text), sum(map(ord, expected_text)), before[2]]
            if state("document.querySelector('#text')?.value === " + json.dumps(expected_text)) != "true":
                raise RuntimeError("SEND import changed the exact draft text")
            if after != expected:
                raise RuntimeError("SEND import did not append exactly once while preserving draft/attachment state")
            shot(pkg, "send-accepted-to-unsent-draft")
            return {**path, "source_chars": len(SAMPLE),
                    "quote_and_newline_preserved": True, "append_count": 1, "draft_preserved": True,
                    "attachment_count_before_after": [before[2], after[2]], "no_turn_submitted": True}
        send_result = record("ACTION_SEND-accept-once", accept_send_once)
        if send_result is None: return

        def cancel_send_sheet():
            snapshot = draft_signature()
            path = share()
            cancel_import()
            if state("Boolean(document.querySelector('#text'))") != "true":
                to_home()
                open_coach(draft_name)
            after = draft_signature()
            if state("document.querySelector('#text')?.value === " + json.dumps(expected_text)) != "true":
                raise RuntimeError("cancelling SEND changed the exact draft text")
            if after != snapshot:
                raise RuntimeError(f"cancelling imported SEND changed draft signature from {snapshot} to {after}")
            return {**path, "action": "cancel", "draft_and_attachment_unchanged": True,
                    "no_turn_submitted": True}
        if record("ACTION_SEND-cancel-import-sheet", cancel_send_sheet) is None: return
        return

    if record("cold-shell-startup", start_shell) is None:
        return
    if selection_only:
        detail = record("native-process-text-selection-diagnostic", process)
        if foreground(reader) and reader_selection():
            capture_foreground("native-process-text-selection-diagnostic")
        if detail is None:
            try:
                tree = ui()
                labels = [n.get("text") or n.get("content-desc") for n in tree.iter("node")
                          if (n.get("text") or n.get("content-desc")) in
                          {"复制", "分享", "全选", "Copy", "Share", "Select all", "Atlas35 带到私教"}]
                results.append(dict(case="native-selection-toolbar-observation", status="observed",
                                    turns=0, foreground=foreground_role(), labels=labels[:40],
                                    text_receiver_registered=process_text_registered(),
                                    text_selection=reader_selection()))
                save_results(results)
            except Exception as exc:
                results.append(dict(case="native-selection-toolbar-observation", status="blocked_or_failed",
                                    turns=0, reason=str(exc)[:200]))
                save_results(results)
            try:
                start_shell()
                time.sleep(2)
                if foreground(pkg):
                    shot(pkg, "shell-cold-start-diagnostic")
                    metrics = json.loads(state("[document.readyState==='complete'?1:0,!!document.querySelector('input[name=name]')?1:0,!!document.querySelector('.startup')?1:0,!!document.querySelector('h1[role=alert]')?1:0,(document.body?.innerText||'').length]"))
                    results.append(dict(case="shell-cold-start-diagnostic", status="observed", turns=0,
                                        foreground=foreground_role(), metrics=metrics))
                    save_results(results)
            except Exception as exc:
                results.append(dict(case="shell-cold-start-diagnostic", status="blocked_or_failed",
                                    turns=0, reason=str(exc)[:200]))
                save_results(results)
        return

    first = record("cold-process-text-before-login", process)
    if first is None and not foreground(pkg):
        if record("return-to-shell-before-login", start_shell) is None:
            return
    if foreground(pkg) and state("Boolean(document.querySelector('input[name=name]'))") == "true":
        record("login-A-through-real-form", lambda: (login_form(name_a), {"actual_login_form": True,
               "pending_import_visible": state("Boolean(document.querySelector('dialog.readingImport'))") == "true"})[1])
    if foreground(pkg) and state("Boolean(document.querySelector('dialog.readingImport'))") == "true":
        record("cancel-unsigned-pending-selection", lambda: (cancel_import(), {"draft_unchanged": True})[1])

    def open_active_question():
        open_coach(active_name, True)
        active_now = state("Boolean(document.querySelector('#answer'))") == "true"
        if not active_now: raise RuntimeError("active synthetic exercise did not render its answer control")
        return {"coach": "synthetic A1", "exercise_active": active_now}
    record("open-active-synthetic-question", open_active_question)
    if foreground(pkg) and state("Boolean(document.querySelector('#answer'))") == "true":
        shot(pkg, "active-synthetic-question")
    def type_active_answer():
        if not tap_selector(pkg, "#answer"):
            raise RuntimeError("active answer field is not reachable")
        adb("shell", "input", "text", "unfinished%ssynthetic%sanswer")
        ready("document.querySelector('#answer')?.value==='unfinished synthetic answer'")
        shot(pkg, "active-synthetic-answer")
        return {"answer_setup": "typed through Android soft keyboard"}
    record("type-active-answer", type_active_answer)

    answer_import = record("PROCESS_TEXT-while-answer-open", lambda: (process(), {"answer_kept_open": True})[1])
    def reject_selection_during_answer():
        if not tap_dom_text(pkg, "button, [role=button]", active_name):
            raise RuntimeError("coach action is not exposed in the import dialog")
        ready("document.querySelector('dialog.readingImport output')?.textContent==='请先完成当前操作'")
        shot(pkg, "active-answer-selection-refused")
        cancel_import()
        kept = state("document.querySelector('#answer')?.value==='unfinished synthetic answer'") == "true"
        if not kept or state("s?.exercise?.id===" + json.dumps(active_exercise_id)) != "true":
            raise RuntimeError("refusing selection changed the active answer or exercise")
        return {"answer_retained": True, "import_refused": True}
    if answer_import is None:
        results.append(dict(case="active-answer-refusal-and-cancel", status="not_run", turns=0,
                            reason="PROCESS_TEXT action did not appear in Android selection UI; app refusal dialog was not reached"))
        save_results(results)
    else:
        record("active-answer-refusal-and-cancel", reject_selection_during_answer)

    def active_answer_recycle(iteration):
        if not foreground(pkg):
            start_shell()
        ready("typeof account!=='undefined' && account?.name===" + json.dumps(name_a), 25)
        to_home()
        open_coach(active_name, True)
        if state("document.querySelector('#answer')?.value==='unfinished synthetic answer'") != "true":
            if not tap_selector(pkg, "#answer"):
                raise RuntimeError("active question input was not restored to the screen")
            adb("shell", "input", "keycombination", "113", "29")
            adb("shell", "input", "text", "unfinished%ssynthetic%sanswer")
            ready("document.querySelector('#answer')?.value==='unfinished synthetic answer'")
        before = visible_metrics()
        pid_before = process_pid(pkg)
        if not pid_before: raise RuntimeError("test shell process PID was unavailable before recycle")
        adb("shell", "am", "force-stop", pkg)
        if process_pid(pkg): raise RuntimeError("force-stop left the disposable shell process alive")
        start_shell()
        pid_after = process_pid(pkg)
        if not pid_after or pid_after == pid_before: raise RuntimeError("cold restart did not create a new shell process")
        ready("typeof account!=='undefined' && account?.name===" + json.dumps(name_a), 25)
        open_coach(active_name, True)
        after = visible_metrics()
        id_restored = state("s?.exercise?.id === " + json.dumps(active_exercise_id)) == "true"
        answer_restored = state("document.querySelector('#answer')?.value==='unfinished synthetic answer'") == "true"
        if not (id_restored and answer_restored):
            if foreground(pkg): shot(pkg, "active-answer-after-process-recycle")
            raise RuntimeError("cold process restart did not restore the same active question and typed answer; " +
                               f"pid_before={pid_before}; pid_after={pid_after}; exercise_id_restored={id_restored}; answer_restored={answer_restored}")
        return {"iteration": iteration, "pid_before": pid_before, "pid_after": pid_after,
                "exercise_id_restored": id_restored,
                "answer_restored": answer_restored,
                "before": before, "after": after}

    for i in range(1, 4):
        result = record(f"active-answer-process-recycle-{i}", lambda i=i: active_answer_recycle(i))
        if result is None:
            for later in range(i + 1, 4):
                results.append(dict(case=f"active-answer-process-recycle-{later}", status="not_run", turns=0,
                                    reason="first cold-recycle attempt reproduced answer loss; remaining repeats stopped"))
                save_results(results)
            break

    def open_draft_coach():
        to_home()
        open_coach(draft_name)
        return {"coach": "synthetic A2", "composer_open": state("Boolean(document.querySelector('#text'))") == "true"}
    record("open-composer-coach", open_draft_coach)
    record("create-synthetic-download", prepare_attachment)
    record("ACTION_SEND-chooser-cancel", cancel_share_chooser)
    record("type-existing-draft", seed_draft)
    record("pick-existing-attachment-with-system-picker", choose_attachment)
    hot_process = record("hot-PROCESS_TEXT-whole-Chinese-quote", lambda: process())
    def accept_process_text():
        if not tap_dom_text(pkg, "button, [role=button]", draft_name):
            raise RuntimeError("target coach is not exposed in import dialog")
        ready("!document.querySelector('dialog.readingImport') && document.querySelector('#text')?.value.includes('existing unsent draft') && basket().length===1")
        expected = "existing unsent draft\n\n「" + SAMPLE + "」\n"
        contains = state("document.querySelector('#text')?.value===" + json.dumps(expected)) == "true"
        if not contains:
            raise RuntimeError("quoted multi-line selected text was not appended to the existing draft")
        shot(pkg, "accepted-selection-with-draft-attachment")
        return {"draft_preserved": True, "attachment_preserved": True,
                "quote_and_newline_imported": contains, "one_import": True}
    if hot_process is None:
        results.append(dict(case="accept-once-and-retain-draft-attachment", status="not_run", turns=0,
                            reason="PROCESS_TEXT action did not appear in Android selection UI"))
        save_results(results)

        def recover_draft_chat():
            if not foreground(pkg): start_shell()
            ready("typeof account!=='undefined' && account?.name===" + json.dumps(name_a), 25)
            if state("Boolean(document.querySelector('#text'))") != "true":
                to_home(); open_coach(draft_name)
            return {"account": "synthetic A", "composer_ready": state("Boolean(document.querySelector('#text'))") == "true"}
        record("restore-composer-after-selection-test", recover_draft_chat)
    else:
        record("accept-once-and-retain-draft-attachment", accept_process_text)

    def cancel_send():
        snapshot = "(() => {const t=document.querySelector('#text')?.value||'';return [t.length,[...t].reduce((a,c)=>a+c.charCodeAt(0),0),basket().length]})()"
        before = state(snapshot)
        detail = share()
        cancel_import()
        after = state(snapshot)
        if before != after:
            raise RuntimeError("SEND cancellation changed the existing composer draft or attachment")
        return {**detail, "cancelled_import": True, "draft_and_attachment_unchanged": True}
    record("ACTION_SEND-and-cancel-import", cancel_send)

    def account_switch():
        attachment_count = int(state("basket().length"))
        logout()
        login_again(name_b)
        no_cross = state("!document.querySelector('#text') && !document.querySelector('#answer') && !document.querySelector('dialog.readingImport') && basket().length===0") == "true"
        if not no_cross:
            raise RuntimeError("account B received account A composer state")
        logout()
        login_again(name_a)
        open_coach(draft_name)
        preserved = state("document.querySelector('#text')?.value.includes('existing unsent draft') && basket().length===" + str(attachment_count)) == "true"
        cleared = state("document.querySelector('#text')?.value==='' && basket().length===0") == "true"
        if not preserved and not cleared:
            raise RuntimeError("unexpected partial draft after returning to account A")
        return {"switch": "A → real logout/login B → real logout/login A", "B_isolated": no_cross,
                "_status": "passed" if preserved else "partial",
                "A_draft_and_attachment_restored": preserved, "attachment_count": attachment_count}

    def long_selection():
        detail = process("long", True, False)
        time.sleep(.5)
        unchanged = state("!document.querySelector('dialog.readingImport') && document.querySelector('#text')?.value.includes('existing unsent draft') && basket().length===1") == "true"
        if not unchanged:
            raise RuntimeError("7601-character PROCESS_TEXT altered composer or opened import dialog")
        return {**detail, "source_length": 7601, "oversize_rejected": True,
                "draft_and_attachment_unchanged": True}
    if hot_process is None:
        results.append(dict(case="PROCESS_TEXT-7601-character-boundary", status="not_run", turns=0,
                            reason="PROCESS_TEXT action did not appear in Android selection UI"))
        save_results(results)
    else:
        record("PROCESS_TEXT-7601-character-boundary", long_selection)

    for i in range(1, 4):
        record(f"keyboard-open-close-{i}", lambda i=i: keyboard_cycle(i))
    for i in range(1, 4):
        record(f"orientation-landscape-portrait-{i}", lambda i=i: rotate(i, True))
    for i in range(1, 4):
        record(f"logical-narrow-320-csspx-{i}", lambda i=i: narrow(i))
    if hot_process is None:
        for i in range(1, 4):
            results.append(dict(case=f"process-text-return-to-source-{i}", status="not_run", turns=0,
                                reason="PROCESS_TEXT action did not appear in Android selection UI"))
            save_results(results)
    else:
        for i in range(1, 4):
            record(f"process-text-return-to-source-{i}", lambda i=i: return_to_source(i))
    for i in range(1, 4):
        result = record(f"shell-process-recycle-{i}", lambda i=i: recycle(i))
        if result is None:
            for later in range(i + 1, 4):
                results.append(dict(case=f"shell-process-recycle-{later}", status="not_run", turns=0,
                                    reason="first cold-recycle attempt failed; remaining repeats stopped"))
                save_results(results)
            break

    # Logout intentionally clears drafts. Run this after all draft-dependent checks.
    record("real-account-switch-and-return", account_switch)

    def split_screen_attempt():
        ensure_draft_chat()
        adb("shell", "input", "keyevent", "187")
        time.sleep(.5)
        names = [n.get("text", "") for n in ui().iter("node")]
        action = next((label for label in ("Split screen", "分屏", "分屏显示") if label in names), None)
        if not action or not tap_label(action):
            adb("shell", "input", "keyevent", "4")
            raise RuntimeError("Android recents UI did not expose a real split-screen action")
        return {"_status": "partial", "split_screen_control": "action tapped, two windows not verified"}
    for i in range(1, 4):
        record(f"native-split-screen-control-{i}", split_screen_attempt)

    def video_return():
        if not foreground(pkg): start_shell()
        ready("typeof account!=='undefined' && account?.name===" + json.dumps(name_a), 25)
        to_home()
        open_coach(active_name, True)
        if state("document.querySelector('#answer')?.value==='unfinished synthetic answer'") != "true":
            if not tap_selector(pkg, "#answer"):
                raise RuntimeError("original active question input is not reachable")
            adb("shell", "input", "keycombination", "113", "29")
            adb("shell", "input", "text", "unfinished%ssynthetic%sanswer")
            ready("document.querySelector('#answer')?.value==='unfinished synthetic answer'")
        if not tap_selector(pkg, 'header button[aria-label="返回"]'):
            raise RuntimeError("cannot return from answer page to its original conversation")
        ready("Boolean(document.querySelector('.conversation'))")
        identity = ("cid===" + json.dumps(active) + " && s?.current===" + json.dumps(active_state["current"]) +
                    " && s?.exercise?.id===" + json.dumps(active_exercise_id))
        anchor = ("document.querySelector('.studyLink')?.closest('article')?.dataset.messageId===" +
                  json.dumps(active_state["history"][0]["id"]))
        ready(identity + " && " + anchor)
        scroll = "Math.round(document.querySelector('.conversation').scrollTop)"
        before = state(scroll)
        if before is None or not tap_selector(pkg, ".studyLink"):
            raise RuntimeError("synthetic video link is not a physical visible target")
        browser = wait(lambda: top_package() if top_package() and top_package() != pkg else None, 12)
        adb("shell", "input", "keyevent", "4")
        wait(lambda: foreground(pkg))
        returned = state(identity + " && " + anchor) == "true" and state(scroll) == before
        if not tap_selector(pkg, ".continueLive"):
            raise RuntimeError("original in-progress question is not reachable after video return")
        ready("Boolean(document.querySelector('#answer'))")
        answer = state(identity + " && document.querySelector('#answer')?.value==='unfinished synthetic answer'") == "true"
        if not returned or not answer:
            raise RuntimeError("external-link return did not restore the original conversation and active answer")
        shot(pkg, "video-return-to-original-question")
        return {"_status": "partial", "external_activity": bool(browser), "returned_to_same_conversation": returned,
                "link_kind": "synthetic read link only", "same_message_and_scroll": True,
                "active_exercise_present": state("Boolean(s?.exercise)") == "true",
                "original_question_and_answer_restored": answer}
    record("synthetic-link-return-to-active-question", video_return)

    def offline_video():
        was = adb("shell", "settings", "get", "global", "wifi_on").strip()
        if was not in ("0", "1"):
            raise RuntimeError("could not read initial Wi-Fi state")
        if was == "1":
            adb("shell", "svc", "wifi", "disable")
        try:
            mode = adb("shell", "settings", "get", "global", "wifi_on").strip()
            if mode != "0":
                raise RuntimeError("Android did not enter verified Wi-Fi-off mode")
            result = video_return()
            return {**result, "offline_verified": False, "network_change": "Wi-Fi disabled via Android svc; initial Wi-Fi state restored"}
        finally:
            if was == "1":
                try: adb("shell", "svc", "wifi", "enable")
                except Exception: manager_shell("svc wifi enable")
    record("wifi-off-synthetic-link-return", offline_video)

if __name__ == "__main__":
    raise SystemExit(main())
