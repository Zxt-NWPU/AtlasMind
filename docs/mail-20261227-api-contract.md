# 邮件收尾：公开附件事实、来源类型与完成动作

本轮统一收尾补齐此前三组报告中的真实公共接口缺口，以及 #19 A10 完成动作硬刷新后丢失的问题。仅增加现有解析事实的公开投影、附件错误定位和完成回执，不改变教学评分、主线进度、模型提示词或复测算法。没有调用真实模型或外部资料服务。

## 三类附件的公开事实

`/turn` 成功结果、私教读取与历史分页中的 `media` / `materials[]` 保留现有文件元数据，新增 `practice_result`。数据来自本地已有解析器，公开 `kind` 为 `recording`、`meter`、`bibliography`。

| kind | 公开事实 |
| --- | --- |
| recording | `points`、`shortest_ms`、`longest_ms`、`longest_after`、`longest_pairs[{from_point,to_point}]`、`longest_count`、`longest_truncated` |
| meter | `checked`、`skipped`、`differences`、`examples[{part,bar_index,expected,observed}]`、`examples_total/truncated`、`skipped_examples[{part,bar_index,reason}]`、`skipped_examples_total/truncated` |
| bibliography | `count`、`unresolved`、`duplicate_occurrences`、`missing_doi`、`invalid_doi`、`duplicate_examples[{first_index,duplicate_index}]`、`missing_examples[{index}]`、`invalid_examples[{index}]`，以及各组 `*_total` / `*_truncated` |

所有位置从一开始，各类数组最多八项。`note` 使用固定的事实边界说明。公开投影只接收已知计数、有限数值字符串和位置字段，不公开原始 `excerpt`、标签正文、音符或乐谱、题录题名与 DOI、笔记或本地文件路径。文件显示名称统一缩为 basename。

旧消息没有保存解析报告时，保持旧元数据，不从文件名或消息猜测报告。历史读取也重新执行公开白名单投影，避免旧字段或额外内容渗入新报告。

合成响应节选：

```json
{"name":"节拍.txt","practice_tool":"recording","practice_result":{"kind":"recording","points":3,"shortest_ms":"500.0","longest_ms":"600.0","longest_pairs":[{"from_point":2,"to_point":3}],"longest_count":1,"longest_truncated":0,"note":"仅统计标签时间戳，不推断声音或演奏表现。点号从一开始。"}}
```

## 附件逐项失败定位

`media.prepare()` 在任何模型或音视频上游调用前完成整批本地检查。普通附件格式错误、MusicXML、CSL JSON 和 Audacity 点标签语义错误会收集各自的一基准索引。任一文件失败仍拒绝整个发送，不保存半条会话、不消耗模型、不改 revision；用户仍可在客户端查看/修改原附件。

```json
{"detail":{"message":"部分文件无法读取","file_errors":[{"index":2,"name":"坏时值.musicxml","code":"invalid_musicxml","message":"请使用未压缩的分谱 MusicXML 文件"},{"index":3,"name":"倒序标签.txt","code":"invalid_label","message":"需要严格递增的点标签，不能包含区间"}]}}
```

`code` 为 `invalid_musicxml`、`invalid_bibliography`、`invalid_label` 或 `unreadable_file`。索引按完整本次上传顺序，不因前面的有效文件而重编号。非 422 的 HTTP 失败继续使用原状态和细节，不被包装为附件解析错误。大小总量及单段音视频等整批限制沿用原有语义。

## 可信来源类型

只有适配器明确知道来源范围时才提供类型：

| 适配器事实 | kind | read_status |
| --- | --- | --- |
| DeepWiki 项目目录 | directory_entry | listing_only |
| Context7、Cloudflare 与有内容的 Microsoft Learn 摘录 | document_excerpt | excerpt_only |
| Crossref 出版信息、PyPI 发行信息 | metadata_record | metadata_only |

普通搜索结果和旧来源没有可靠事实时不补类型，也不宣称已读正文。来源编号、链接和原有摘要保持，类型穿过真实 `/turn`、私教读取和历史分页返回。

## 持久化已完成动作

成功完成一次 `/turn` 时，`event.steps` 只保存白名单内的已执行动作：固定的回看/核对动作、受限纯计数结果、真实附件读取数量，以及真实来源标题。原始 `model.activity` 标签中的查询词、内部工具名、参数、内部 ID、模型推理和“正在”阶段不复制到持久历史。

例如 `已读取 1 份附件` 使用真实本地 batch 数量；`已查阅「公开出处」` 来自实际返回的来源，不采信一条同名进度标签。来源不代表全文阅读，具体范围仍由前述 `kind/read_status` 表达。

完成动作在成功响应、刷新读取、历史分页和 `GET /api/coaches/{cid}/turns/{rid}` 的完成回执中一致。无完成动作的旧回执保持原有 `{status,revision}` 形状；有动作时增量提供 `steps`。重复提交原 request_id 读取已完成记录，测试确认不再调用模型。

历史与回执读取重新投影：已隐藏、撤回或依赖失效的消息不显示其完成动作；某来源从记录移除或替换时，不保留旧的“已查阅”标题。当前对话的 `replyContext` 继续消费已有 `r.steps`，无需另一套 UI。

## 变更与验证

改动文件：`services/coach/atlas/api.py`、`media.py`、`remote_lessons.py`、`public_sources.py`；新增 `tests/test_public_material_contract.py`。`tests/test_file_evidence.py` 中两条明确断言“没有公开报告/只有字符串错误”的旧缺口测试，已局部更新为本轮正式合同，原有隐私、零调用和范围断言继续保留。

在仓库根设置 `PYTHONPATH=services/coach`、`PYTHONUTF8=1`：

- 新公共合同专项 `pytest -q tests/test_public_material_contract.py`：**10 passed**。
- 合同、请求回执及工作台专项 `pytest -q tests/test_public_material_contract.py tests/test_ability_delivery.py tests/test_studio.py`：**23 passed**。
- 此前受影响服务端组合回归：**152 passed**，包含附件、媒体、远程来源、节点读数、复测连续性与 API；之后新增的三条来源传播/元数据适配断言和两条完成动作断言由以上合同专项覆盖。
- `py_compile` 与 `git diff --check` 通过。现有 TestClient/httpx 弃用提示未改变。

所有测试使用临时 SQLite、合成文件与脚本模型。浏览器真实接口消费由前端整合专项验证，最终全量结果由根对话统一报告；这里不将局部 API 测试当作 OPPO 设备或真实教学质量验收。
