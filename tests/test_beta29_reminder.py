"""Execute the public shell's actual reminder click code with local API fixtures.

No emulator or external endpoints. The JS bridge and web navigation are test doubles.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest

from test_api import core as core
from test_adaptive import turn
from test_coach_continuity import change, clock
from test_discovery import add, other_client
from test_rhythm import due as appointment_due, monday, routine, schedule, tick


SOURCE = (Path(__file__).resolve().parents[1] /
          "apps/reference-android/src/main/java/dev/atlasmind/reference")
RUNNER = """
package dev.atlasmind.reference;
public class TapRunner {
    public static void main(String[] args) {
        ReminderTap tap = ReminderTap.parse(args[0], Long.parseLong(args[1]));
        if (tap != null) System.out.print(tap.script(7));
    }
}
"""


@pytest.fixture(scope="module")
def compile_tap(tmp_path_factory):
    work = tmp_path_factory.mktemp("reminder-jvm")
    if not all(shutil.which(cmd) for cmd in ("javac", "java", "node")):
        pytest.skip("requires JDK and Node.js")
    sdk = os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT")
    sdk = Path(sdk) if sdk else Path.home() / "AppData/Local/Android/Sdk"
    jar = sdk / "platforms/android-36/android.jar"
    (work / "TapRunner.java").write_text(RUNNER, encoding="utf-8")
    if jar.is_file():
        args = ["-cp", str(jar), *map(str, SOURCE.glob("*.java"))]
    else:
        # ReminderTap is intentionally independent of Android classes.
        java = (SOURCE / "PracticeReminder.java").read_text(encoding="utf-8")
        start = java.index("final class ReminderTap {")
        (work / "ReminderTap.java").write_text(
            "package dev.atlasmind.reference;\nimport java.time.*;\n" + java[start:],
            encoding="utf-8")
        args = ["ReminderTap.java"]
    subprocess.run(["javac", "-encoding", "UTF-8", "-d", ".", *args, "TapRunner.java"],
                   cwd=work, check=True, timeout=45)

    def script(uri, now):
        return subprocess.check_output(
            ["java", "-cp", ".", "dev.atlasmind.reference.TapRunner", uri, str(now)],
            cwd=work, text=True, timeout=10)
    return script


def clicks(script, entry, plans):
    # Use exactly the JS emitted by the production JVM class. A stale callback
    # must not enter even if a cached web list still contains the old coach.
    runner = r"""
const vm = require('node:vm');
const {script,entry,plans} = JSON.parse(require('node:fs').readFileSync(0,'utf8'));
(async()=>{
  let results={};
  for(const [name,plan] of Object.entries(plans)){
    let calls=[], requests=[];
    const user={coaches:[{id:entry.coach}]};
    const ctx={
      token:'A', localStorage:{atlasToken:'A'}, account:user, view:1,
      setTimeout:f=>{ctx.account=user; f();},
      enter:id=>calls.push(id),
      AtlasDevice:{practiceAllowed:(g,due)=>g===7 && due===entry.due && name!=='revoked'},
      api:async path=>{
        requests.push(path);
        if(name==='offline') throw Error('offline');
        if(name==='switched') ctx.token=ctx.localStorage.atlasToken='B';
        if(name==='storage') ctx.localStorage.atlasToken='B';
        if(name==='navigated') ctx.view++;
        if(name==='deleted') ctx.account.coaches=[];
        return plan;
      }
    };
    if(name==='cold') ctx.account=undefined;
    if(name==='logout') ctx.token=null;
    await vm.runInNewContext(script,ctx);
    if(JSON.stringify(requests)!==JSON.stringify(name==='logout'?[]:['device-reminders']))
      throw Error(name+' unexpected request '+JSON.stringify(requests));
    results[name]=calls;
  }
  console.log(JSON.stringify(results));
})().catch(e=>{console.error(e);process.exitCode=1;});
"""
    return json.loads(subprocess.check_output(
        ["node", "-e", runner], text=True, timeout=15,
        input=json.dumps(dict(script=script, entry=entry, plans=plans))))


def build_uri(owner, entry):
    return f"atlasmind://practice/{owner}/{entry['coach']}/{entry['version']}/{entry['due']}"


def test_fresh_authorization_and_reschedule(core, monkeypatch, compile_tap):
    client, _ = core
    path = add(client, "uke")
    reading = clock(monkeypatch, monday - 60)
    schedule(client, path)
    plan = client.get("/api/device-reminders").json()
    entry = plan["items"][0]
    uri = build_uri(plan["account"], entry)
    reading.now = monday + 1
    before_rollover = client.get("/api/device-reminders").json()
    tick(reading.now)
    current = client.get("/api/device-reminders").json()
    assert current["late"] == before_rollover["late"] == [entry]
    assert current["items"][0]["due"] > entry["due"]
    other = other_client().get("/api/device-reminders").json()
    schedule(client, path, 1, dict(routine, clock="21:00"))
    moved = client.get("/api/device-reminders").json()
    schedule(client, path, 2, None)
    cancelled = client.get("/api/device-reminders").json()
    plans = {
        "before": before_rollover, "after": current, "cold": current,
        "future_only": plan, "moved": moved, "cancelled": cancelled,
        "other": dict(current, account=other["account"]),
        "changed_version": dict(current, late=[dict(entry, version="42-routine")]),
        "changed_due": dict(current, late=[dict(entry, due=entry["due"] - 1000)]),
        "wrong_coach": dict(current, late=[dict(entry, coach="f" * 32)]),
        "missing_late": {"account": plan["account"]},
        "invalid": None,
    }
    for name in ("switched", "storage", "navigated", "deleted", "logout", "offline", "revoked"):
        plans[name] = current
    result = clicks(compile_tap(uri, int(reading.now * 1000)), entry, plans)
    assert result == {name: [entry["coach"]] if name in ("before", "after", "cold") else []
                      for name in plans}


def test_one_time_reminder_after_server_delivery(core, monkeypatch, compile_tap):
    client, _ = core
    path = add(client, "uke")
    reading = clock(monkeypatch, monday - 60)
    response = turn(client, path, 0, "talk", text="明晚八点再提醒我")
    offer = response["history"][-1]["adjustment_offers"][0]
    change(client, path, 1, offer=offer["id"])
    plan = client.get("/api/device-reminders").json()
    entry = plan["items"][0]
    reading.now = appointment_due() + 120
    tick(reading.now)
    active = client.get("/api/device-reminders").json()
    assert active["items"] == [] and active["late"] == [entry]
    script = compile_tap(build_uri(plan["account"], entry), int(reading.now * 1000))
    assert clicks(script, entry, {"once": active}) == {"once": [entry["coach"]]}


def test_beijing_midnight_and_legacy_intents(compile_tap):
    # 20:00 Beijing, four hours before the date changes.
    due = int(monday * 1000)
    uri = build_uri("a" * 64, dict(coach="b" * 32, version="3-once_id", due=due))
    assert compile_tap(uri, due)
    assert compile_tap(uri, due + 4 * 3600000 - 1)
    assert not compile_tap(uri, due + 4 * 3600000)
    assert not compile_tap(uri, due - 1)
    assert not compile_tap(uri.rsplit("/", 1)[0], due)
    assert not compile_tap(uri.replace("once_id", "invalid'"), due)
    assert not compile_tap(uri + "000000000000", due)
