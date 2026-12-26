"""Inspect one public change. No credentials, patches or repository execution."""

from collections import Counter
import json
import re
import httpx

from .domain import check

LINK = re.compile(
    r"https://github\.com/([a-zA-Z0-9][a-zA-Z0-9-]{0,38})/([a-zA-Z0-9_.-]{1,100})/"
    r"(commit/[0-9a-fA-F]{40}|pull/[1-9][0-9]{0,8})"
)


def offered(text):
    links = re.findall(
        r"https://github\.com/[^\s，。！？、；（）\u4e00-\u9fff<>\"'\x60)]+", text
    )
    if (
        len(links) == 1
        and LINK.fullmatch(links[0])
        and not re.search(
            r"(?:不(?:要|许|能|用)?|别|禁止)(?:访问|打开|看|读|分析|检查|获取|请求|连接)",
            text,
        )
    ):
        return links[0]


def fetch(client, path):
    with client.stream("GET", path) as response:
        response.raise_for_status()
        body = bytearray()
        for part in response.iter_bytes(65536):
            check(len(body) + len(part) <= 2_000_000, "改动过大")
            body.extend(part)
    return json.loads(body)


def sha(value):
    check(re.fullmatch("[0-9a-f]{40}", value) is not None, "版本无效")
    return value


def checks(client, head):
    try:
        data = fetch(client, f"commits/{head}/check-runs?per_page=100")
        runs = data["check_runs"]
        total = data["total_count"]
        if not runs:
            return "未见检查记录"
        counts = Counter(
            r["conclusion"] if r["status"] == "completed" else "未完成"
            for r in runs
            if r.get("head_sha") == head
        )
        allowed = {
            "action_required",
            "cancelled",
            "failure",
            "neutral",
            "skipped",
            "stale",
            "success",
            "timed_out",
            "未完成",
            "startup_failure",
        }
        check(
            sum(counts.values()) == len(runs) and set(counts) <= allowed, "检查状态未知"
        )
        return f"检查 {len(runs)}/{total} " + "，".join(
            f"{k}×{v}" for k, v in counts.items()
        )
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        return "检查状态未核实"


def lookup(url):
    match = LINK.fullmatch(url)
    check(match is not None, "请提供公开 PR 或完整提交链接")
    owner, repo, ref = match.groups()
    check(".." not in repo and repo != ".", "仓库名无效")
    kind, number = ref.split("/")
    with httpx.Client(
        base_url=f"https://api.github.com/repos/{owner}/{repo}/",
        headers={"Accept": "application/vnd.github+json", "User-Agent": "AtlasMind"},
        follow_redirects=False,
        trust_env=False,
        timeout=10,
    ) as client:
        if kind == "pull":
            path = "pulls/" + number
            before = fetch(client, path)
            head = sha(before["head"]["sha"])
            files = fetch(client, path + "/files?per_page=100")
            count = before["changed_files"]
            after = fetch(client, path)
            check(
                all(before[k]["sha"] == after[k]["sha"] for k in ("base", "head")),
                "PR 正在更新",
            )
        else:
            head = sha(number.lower())
            commit = fetch(client, "commits/" + head + "?per_page=100")
            check(commit["sha"] == head, "提交不一致")
            files = commit["files"]
            count = len(files) if len(files) < 100 else "至少100"
        status = checks(client, head)
    check(isinstance(files, list) and files, "未找到文件")
    plus = sum(int(f["additions"]) for f in files)
    minus = sum(int(f["deletions"]) for f in files)
    tests = sum(
        bool(
            re.search(
                r"(?:^|[./_-])(?:tests?|spec|__tests__)(?:[./_-]|$)",
                f["filename"],
                re.I,
            )
        )
        for f in files
    )
    kinds = Counter(
        ext
        if ext
        in {
            "py",
            "js",
            "ts",
            "tsx",
            "java",
            "kt",
            "css",
            "html",
            "md",
            "go",
            "cpp",
            "rs",
            "json",
            "yaml",
            "sql",
            "vue",
            "swift",
            "dart",
        }
        else "其他"
        for f in files
        for ext in [f["filename"].lower().split(".")[-1]]
    )
    formats = "、".join(f"{k}×{v}" for k, v in kinds.most_common(5))
    return [
        dict(
            title=f"{owner}/{repo} · {ref[:16]}",
            url=url,
            summary=f"版本 {head[:12]}。抽取 {len(files)}/{count} 文件（{formats}），+{plus} −{minus} 行，疑似测试文件 {tests} 个。{status}。只见变更统计，未审阅代码，不能判断测试覆盖率。",
        )
    ]
