# 12 月 27 日服务端最终核验（#24–#26）

> 本文保留原分组交付时的结果。统一收尾又补齐资料公共协议、公开完成动作、质量验收与 Android 编译，最终状态以 [统一收尾报告](mail-20261227-final.md) 为准。

基线：`3097b79`。本轮按晚间收尾分工只复核 F/G/H，不改 #27 评测文件，不等待 C，也不改提示词、教学调度、`fieldwork.py` 或新的公开响应 schema。原始实现与记录保留在 [`mail-20261227-server.md`](mail-20261227-server.md)。共享工作树中其他组的改动保留。

## 修正与复核摘要

最终专项组合为 **135 passed**；现有 Starlette TestClient/httpx 弃用提示 1 条。Chrome 的 `tests/browser_practice_files.py` 显示“三类练习附件通过”。`py_compile` 通过；`git diff --check` 没有 diff 错误，Git 对其他组 `docs/mobile-ui.md` 显示 CRLF→LF 提示。

本轮找到并修正的本组问题：

1. **MusicXML 无效拍号/时值中止整份报告。** 拍号缺失、复合/不支持拍号、错误 divisions 和非法 duration 现在仅将对应小节计为跳过，并记录一基准位置和原因；不会把该小节标成错误或计算差异。每类样例仍最多 8 项，并报告总数与截断数。
2. **冷缓存到期测试没有用一个计数器同时核对首次请求和刷新。** 测试现以同一计数器确认 100 秒首次加载、1899.999 命中缓存、1900 秒刷新仅发一次上游，并核对八份结果独立。失败用例等到七个 waiter 确认进入共享等待后才释放上游，没有依靠固定睡眠。
3. **节点读数的旧 scope 负例未覆盖。** 新增了来源仍在历史、节点相同但 scope 已失效的反例，证明它只移除 pair，当前读数仍保留。
4. **附件文件名可能含完整本地路径。** `media.inspect()` 现在仅将 basename 放入模型输入/公开附件 metadata；本地原始内容仍按既有 asset 流程保存，文件格式和读取行为未变。

## #24：F01–F08 节点读数

| 批次 | 条目 | 核对结果 |
| --- | --- | --- |
| F01–F04 | 同名节点、范围、撤回过滤、比较来源 | `test_node_readings.py` 用两个同名节点、同节点多轮、同消息 pair 与跨消息 pair；110 条撤回历史证明先过滤再按轮数 limit。missing、其他节点、withdrawn 与 stale scope 来源都仅去 pair，独立当前读数仍在。基准值变化不制造差值。 |
| F05–F06 | 空、权限、只读/隐私边界 | 空有效节点回 `items: []`；未知节点、其他账号私教按 404 隐藏。响应只含 `revision/node/items`，无 `_readings/scope` 或完整会话；前后 coach state 不变，测试拦截模型和资料查询。 |
| F07–F08 | 正式页面与窄屏 | 本轮没有重复启动 B 的地图浏览器套件；沿用 B 的实测记录：`browser_node_readings.py`、`browser_map.py`、`browser_node_library.py`、`browser_review_kit.py` 均通过，320/390px 与 125% 字号见 [B 组报告](mail-20261227-map-learning.md)。此结论是 B 的 Chrome 临时 API/页面验证，不是本轮 A 独立复测，也不代表 OPPO 真机。 |

路由只新增 `GET /api/coaches/{cid}/nodes/{node}/readings?limit=3`（范围 1–10）。节点 ID 来自请求路径，历史 `_readings.node` 与私教当前 `scopes[node]` 需同时匹配；先应用 `evidence.unavailable_sources` 与 `measurement_log.visible`，再按作答 turn 截断。旧、撤回、缺失、跨节点、跨 scope 的比较来源只使 `pair` 不可见。未改现有 measurement 计算、学习状态或 revision。

## #25：G01–G08 远程资料并发

| 批次 | 条目 | 核对结果 |
| --- | --- | --- |
| G01–G04 | 冷缓存、同键、异键、失败释放 | 固定四种服务主题的替身 + Barrier/Event：同键 8 并发只调用一次，各自取得独立副本；不同主题/服务同时进入上游；exception、empty、timeout、tool missing 通知全部 waiter，之后明确请求可恢复。没有自动重试。 |
| G05–G08 | TTL、允许键、部分失败 | 30 分钟 TTL 精确边界到期后刷新一次。只有预设 service/topic 可进 cache/in-flight，用户文字、DOI、URL 不成为共享键。现有 partial failure 仍可保留其他来源的摘要。 |

实际实现位于 `public_sources.py` 的 `_Flight`、`_inflight` 和 `lookup()`。缓存锁只保护查找/登记和发布结果，不环绕网络请求；每个 key 的上游由一个 leader 运行，waiter 获取独立 deepcopy。Context7/DeepWiki/Cloudflare 主题经 `remote_lessons.parameters()` 验证，Learn 只接预置 `TOPICS`。未调用公网或付费模型，未宣称真实公网延迟改善。

## #26：H01–H08 文件证据位置

| 批次 | 条目 | 核对结果 |
| --- | --- | --- |
| H01–H04 | 基线缺口与解析事实 | 三类基线输入/报告在 [file-evidence 快照](../docs/mobile/mail-20261227-server/file-evidence/)。MusicXML 跳过分谱/小节/原因；Audacity 给并列最长间隔点对；Zotero 归一 DOI 后给首次/当前序号，并区分缺 DOI 和格式错误。 |
| H05–H08 | 上限、隔离、投影和回归 | 所有新位置从 1 开始，样例上限 8，total/truncated 分开。标签内容、音符/乐谱、路径、私人笔记不进入报告。真实临时 API + Chrome 附件流程和模型桩验证上传；详细投影缺口见下节。 |

解析器只在 `practice_files.py`。新增/保留字段：

- MusicXML：`skipped_examples[{part,bar_index,reason}]`、`skipped_examples_total/truncated`、`examples_total/truncated`。
- Audacity：保留 `longest_after`，增加 `longest_pairs[{from_point,to_point}]`、`longest_count/truncated`。
- Zotero：保留 `count/unresolved/duplicate_occurrences/examples/note`；增加 `duplicate_examples[{first_index,duplicate_index}]`、各组位置例子、missing/invalid 分计数，以及 total/truncated。
- `media.inspect()` basename 只保留最后文件名部分。对坏拍号和非法 duration 的小节不判错；格式实体或整份文件结构畸形仍按原有 422 失败策略。

## B 组指出的三个实际 API 缺口

我通过代码路径及临时 FastAPI `/turn` 测试复核，三项都属实。测试确认：模型桩收到 Audacity 的 `material.excerpt.longest_pairs`；提交后的 `/turn`/coach history 只有公开 media metadata，不含派生报告；source 仍是标题、URL、summary；解析失败是普通字符串 `detail`，没有附件索引。不能把“模型收到报告”误写成“页面已能读报告”。

这三项涉及新的公共 schema，未在本轮擅改。给主开发的最小提议如下，字段都来自既有服务端解析结果：

```json
{
  "media": {
    "name": "节拍.txt",
    "practice_tool": "recording",
    "practice_result": {
      "kind": "recording",
      "points": 3,
      "longest_ms": "500.00",
      "longest_pairs": [{"from_point": 1, "to_point": 2}],
      "longest_count": 2,
      "longest_truncated": 0
    }
  },
  "sources": [{
    "kind": "directory_entry",
    "read_status": "listing_only",
    "title": "目录条目",
    "url": "https://example.org/catalog/item",
    "summary": "公开摘要"
  }]
}
```

对应错误响应：

```json
{
  "detail": {
    "message": "部分文件无法读取",
    "file_errors": [{
      "index": 1,
      "name": "节拍.txt",
      "code": "invalid_label",
      "message": "点标签必须按时间递增"
    }]
  }
}
```

MusicXML 的 `practice_result` 可沿用 `checked/skipped/differences/examples/skipped_examples/skipped_examples_total/skipped_examples_truncated`；Zotero 可沿用 `count/unresolved/duplicate_occurrences/duplicate_examples/missing_doi/invalid_doi`。只做有限字段投影，不公开原始 `excerpt`。`sources.kind/read_status` 只在服务端能可靠区分目录、摘录与原文时填值，不能由标题/URL 猜测。`file_errors.index` 一基准并与本次附件顺序对应。以上需主开发定正式 schema；本轮不改 `api.py` 的历史视图、`model.py`、`fieldwork.py`、提示词或整批 422 协议。

## 复现命令与结果

仓库根目录 PowerShell：

```powershell
$env:PYTHONPATH='services/coach'
$env:PYTHONUTF8='1'
.\.venv\Scripts\python.exe -m pytest -q tests/test_node_readings.py tests/test_combo.py tests/test_coach_continuity.py tests/test_remote_reliability.py tests/test_remote_lessons.py tests/test_file_evidence.py tests/test_fieldwork.py tests/test_subject_plugins.py tests/test_media.py
.\.venv\Scripts\python.exe tests/browser_practice_files.py
.\.venv\Scripts\python.exe -m py_compile services/coach/atlas/node_readings.py services/coach/atlas/public_sources.py services/coach/atlas/practice_files.py services/coach/atlas/media.py tests/test_node_readings.py tests/test_remote_reliability.py tests/test_file_evidence.py
git diff --check
```

结果依次为 **135 passed, 1 warning**、`3 practice attachments passed in Chrome`、`py_compile` exit 0、`git diff --check` exit 0（仅对共享的其他组 `docs/mobile-ui.md` 有换行符提示）。测试使用脚本模型、合成附件及临时 SQLite。没有使用真实账号、生产数据库、公网模型、私人文件或 OPPO 真机。

剩余协作项：主开发需决定并接入上述三个 API 字段；B/C 在新版 `apps/reference` 到达后迁移和验证展示。B 的旧版地图页面/移动宽度结果保留在其报告；本轮未声称新前端已验收。没有创建分支、提交、push、PR、Issue 评论或邮件。
