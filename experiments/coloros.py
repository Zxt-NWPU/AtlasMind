"""Offline OPPO TASK template rehearsal. No service calls or mobile SDK required."""

import argparse
import json
import subprocess
import time
import uuid

STAGES = {
    "start": (0, 11, "task_start_no_progress"),
    "update": (1, 21, "in_progress_no_progress"),
    "complete": (2, 31, "finished_no_icon"),
    "stop": (2, 41, "cancelled_no_icon"),
    "timeout": (2, 51, "timeout_no_icon"),
}
INTENT = "Example.Progress"
ICON = "https://example.invalid/lesson.png"
ERRORS = {
    10101001: "未授权",
    10101002: "授权过期",
    10102001: "参数错误",
    10103001: "记录过大",
    10103002: "限流",
    10103003: "用户已关闭",
    10103004: "实体数超限",
    10103005: "不支持此版本",
}


class Preview:
    """One instance per locally authorised session. Never serialise a learner ID."""

    def __init__(self):
        self.entity = None
        self.revision = -1
        self.round = None
        self.blocked = False

    def result(self, code):
        if type(code) is not int or code != 0:
            self.blocked = True
            return ERRORS.get(code, "回到应用内") if type(code) is int else "回到应用内"
        return "已受理"

    def render(self, live, now_ms, reason="stop"):
        if self.blocked:
            return
        rev = live.get("revision")
        if type(rev) is not int or rev < self.revision:
            return
        n = live.get("round")
        expiry = live.get("expires_ms")
        server = live.get("server_ms")
        active = (
            live.get("version") == 1
            and live.get("state") == "active"
            and live.get("action") == "resume"
            and type(n) is int
            and 1 <= n <= 999
            and type(expiry) is int
            and type(server) is int
            and 0 < expiry - server <= 900000
            and server <= now_ms < expiry
        )
        if active and rev == self.revision:
            return
        self.revision = rev
        if not active:
            if not self.entity:
                return
            if type(expiry) is int and expiry <= now_ms:
                reason = "timeout"
            if reason not in {"stop", "complete", "timeout"}:
                raise ValueError("Invalid end reason")
            stage = reason
            n = self.round
        elif not self.entity:
            stage = "start"
            self.entity = uuid.uuid4().hex
        elif n == self.round:
            return
        else:
            stage = "update"
        self.round = n
        action, code, text = STAGES[stage]
        entity = self.entity
        if not active:
            self.entity = None
        title = "练习中" if active else "练习已收起"
        return {
            "intentName": INTENT,
            "identifier": uuid.uuid4().hex,
            "timestamp": now_ms,
            "serviceId": {"fluidCloud": "999900001"},
            "intentAction": {"actionStatus": action},
            "intentEntity": {
                "entityName": "TASK",
                "entityId": entity,
                "milestone": {"code": code, "text": text},
                "capsule": {
                    "leftImg": ICON,
                    "rightText": title,
                    "legacyImg": ICON,
                    "legacyText": title,
                },
                "primary": {
                    "title": title,
                    "content": f"第 {n} 问",
                    "clickAction": "atlasmind-preview://resume/" + entity,
                },
            },
        }

    def discard(self):
        """Represent the deleteIntent extras for an interrupted publication."""
        if self.entity and not self.blocked:
            data = dict(intentName=INTENT, entityIds=[self.entity])
            self.entity = None
            return data


def demo():
    preview = Preview()
    now = time.time_ns() // 1000000
    events = []
    for rev, n in enumerate([1, 1, 2, None, 2, None]):
        stamp = now + rev * 15000
        data = dict(
            version=1,
            state="active" if n else "end",
            action="resume",
            revision=rev,
            server_ms=stamp,
            round=n,
            expires_ms=stamp + 900000,
        )
        event = preview.render(data, stamp, "complete" if rev == 5 else "stop")
        if event:
            events.append(event)
    return dict(mode="offline", calls=len(events), events=events)


def device(adb):
    # Only report model and OS. No serial numbers, accounts, installed-app list or logs.
    def get(key):
        return subprocess.run(
            [adb, "shell", "getprop", key],
            capture_output=True,
            check=True,
            text=True,
            timeout=8,
        ).stdout.strip()

    try:
        return dict(
            brand=get("ro.product.brand"),
            model=get("ro.product.model"),
            android=get("ro.build.version.release"),
            coloros=get("ro.build.version.opporom") or "请在关于本机核对",
        )
    except (OSError, subprocess.SubprocessError):
        return dict(status="请连接一台已授权设备并检查 adb 路径")


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--device", action="store_true")
    cli.add_argument("--adb", default="adb")
    args = cli.parse_args()
    print(
        json.dumps(
            device(args.adb) if args.device else demo(), indent=2, ensure_ascii=False
        )
    )
