"""Verify device selection and cleanup with synthetic subprocess replies only."""
import importlib.util
import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def fake(monkeypatch):
    # Install the subprocess replacement before loading the runner.
    stub = SimpleNamespace(
        info=dict(index="3", is_process_started=True, is_android_started=True,
                  adb_host="127.0.0.1", adb_port=17000),
        devices="127.0.0.1:16999\tdevice\n127.0.0.1:17000\tdevice\n",
        calls=[],
    )

    def simulate(args, **kwargs):
        stub.calls.append(args[1:])
        if args[1] == "info":
            reply = stub.info
            if isinstance(reply, Exception):
                raise reply
            reply = reply if isinstance(reply, str) else json.dumps(reply)
        elif args[1:] == ["devices"]:
            reply = stub.devices
        else:
            reply = "simulated"
        return subprocess.CompletedProcess(args, 0, reply, "")

    monkeypatch.setattr(subprocess, "run", simulate)
    for key in ("DEVICE35_INSTANCE", "DEVICE35_SERIAL"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("JAVA_HOME", "simulated")
    monkeypatch.setenv("DEVICE35_INSTANCE", "3")
    # Existing source files stand in for both executables. Never invoke a real binary.
    path = Path(__file__).with_name("run.py")
    monkeypatch.setenv("DEVICE35_ADB", str(path))
    monkeypatch.setenv("DEVICE35_MUMU_MANAGER", str(path))
    spec = importlib.util.spec_from_file_location("device35_runner", path)
    stub.runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(stub.runner)
    assert not stub.calls
    return stub


def test_nonzero_instance_and_cleanup_follow_same_binding(fake, monkeypatch):
    fake.info = {"3": fake.info}
    r = fake.runner
    r.select_device()
    assert r.BOUND == ("3", "127.0.0.1:17000")
    monkeypatch.setenv("DEVICE35_INSTANCE", "0")
    r.adb("get-state")
    r.manager_shell("restore")
    r.manager_adb("reverse --remove tcp:1234")
    info = ["info", "-v", "3"]
    assert fake.calls == [
        info, ["devices"], info, ["-s", "127.0.0.1:17000", "get-state"],
        info, ["sh", "-v", "3", "--cmd", "restore"],
        info, ["adb", "-v", "3", "--cmd", "reverse --remove tcp:1234"],
    ]


def test_default_instance_with_explicit_matching_endpoint(fake, monkeypatch):
    monkeypatch.delenv("DEVICE35_INSTANCE")
    monkeypatch.setenv("DEVICE35_SERIAL", "127.0.0.1:17000")
    fake.info.update(index=0, adb_port="17000")
    fake.runner.select_device()
    assert fake.runner.BOUND == ("0", "127.0.0.1:17000")
    assert fake.calls == [["info", "-v", "0"], ["devices"]]


@pytest.mark.parametrize("serial", ["127.0.0.1:16999", "10.0.0.1:17000", ""])
def test_refuse_other_serial_even_when_online(fake, monkeypatch, serial):
    monkeypatch.setenv("DEVICE35_SERIAL", serial)
    with pytest.raises(SystemExit):
        fake.runner.select_device()
    assert fake.calls == [["info", "-v", "3"]]
    assert fake.runner.BOUND is None


@pytest.mark.parametrize("invalid", [
    {"index": 0}, {"adb_port": 0}, {"adb_port": 65536}, {"adb_port": None},
    {"adb_host": "192.0.2.1"}, {"is_process_started": False}, {"is_android_started": False},
    "not json", subprocess.TimeoutExpired("info", 8),
])
def test_refuse_unverified_target(fake, invalid):
    fake.info = {**fake.info, **invalid} if isinstance(invalid, dict) else invalid
    with pytest.raises(SystemExit):
        fake.runner.select_device()
    assert fake.calls == [["info", "-v", "3"]]
    assert fake.runner.BOUND is None


@pytest.mark.parametrize("listing", ["", "127.0.0.1:17000\toffline", "127.0.0.1:17000 device\n" * 2])
def test_refuse_missing_offline_or_ambiguous_adb(fake, listing):
    fake.devices = listing
    with pytest.raises(SystemExit):
        fake.runner.select_device()
    assert fake.calls == [["info", "-v", "3"], ["devices"]]
    assert fake.runner.BOUND is None


def test_reassigned_port_blocks_both_cleanup_routes(fake):
    r = fake.runner
    r.select_device()
    fake.calls.clear()
    fake.info.update(adb_port=17001)
    for action in (r.adb, r.manager_adb, r.manager_shell):
        with pytest.raises(RuntimeError):
            action("cleanup")
    assert fake.calls == [["info", "-v", "3"]] * 3


def test_mumu_6823_host_ip(fake):
    fake.info["adb_host_ip"] = fake.info.pop("adb_host")
    fake.runner.select_device()
    assert fake.runner.BOUND == ("3", "127.0.0.1:17000")


def test_refuse_conflicting_host_keys(fake):
    fake.info["adb_host_ip"] = "192.0.2.42"
    with pytest.raises(SystemExit):
        fake.runner.select_device()
    assert fake.calls == [["info", "-v", "3"]]


@pytest.mark.parametrize("states, exit_code", [
    (["passed", "prepared", "passed"], 0),
    (["passed", "blocked_or_failed"], 1),
    (["passed", "not_run"], 2),
    (["passed", "partial"], 2),
    (["prepared"], 2),
    ([], 2),
    (["unrecognized"], 1),
])
def test_result_code(fake, states, exit_code):
    assert fake.runner.result_code([dict(status=s, turns=0) for s in states]) == exit_code


def test_turn_prevents_success(fake):
    assert fake.runner.result_code([dict(status="passed", turns=1)]) == 1


def test_cleanup_only_current_document(fake, monkeypatch):
    files = {"Atlas35-t0123456789.txt", "Atlas35-other.txt"}
    def command(*args):
        if args[1] == "ls":
            return "\n".join(files)
        assert args[2] == "/sdcard/Download/AtlasMindDevice35/Atlas35-t0123456789.txt"
        if args[1] == "cat":
            return "Synthetic AtlasMind device35 attachment."
        assert args[1] == "rm"
        files.remove("Atlas35-t0123456789.txt")
    monkeypatch.setattr(fake.runner, "adb", command)
    fake.runner.remove_test_download("dev.atlasmind.device35.t0123456789")
    assert files == {"Atlas35-other.txt"}


def test_cleanup_rejects_unrelated_content(fake, monkeypatch):
    def command(*args):
        assert args[1] in ("ls", "cat")
        return "Atlas35-t0123456789.txt" if args[1] == "ls" else "unrelated content"
    monkeypatch.setattr(fake.runner, "adb", command)
    with pytest.raises(RuntimeError):
        fake.runner.remove_test_download("dev.atlasmind.device35.t0123456789")
    with pytest.raises(ValueError):
        fake.runner.remove_test_download("../unsafe")
