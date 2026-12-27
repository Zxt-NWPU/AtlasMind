# 12 月 27 日服务端交付

基线 `3097b79`。#24 服务端 F01–F06 已完成，#18 与 F07/F08 由 B 组完成页面联调。#25、#26、#27 已按 G→H→I 顺序完成专项实现和测试，未等待 C 组消息流程。

## #24 第一批：F01–F04

| 编号 | 结果 | 核查方式 |
| --- | --- | --- |
| F01 | 已完成 | 两个同名节点，A 三轮调音，B 一轮。经历史分页读取早期记录后，旧版本路由返回 404。新接口返回 A 的三个作答轮次，B 的读数独立。合成示例见下。 |
| F02 | 已完成 | 新增 `GET /api/coaches/{cid}/nodes/{node}/readings?limit=3`。默认 3，范围 1–10，按历史写入顺序倒序，每项包含 `turn_id` 和公开 `readings`。 |
| F03 | 已完成 | 使用服务端 `_readings.node` 与当前有效 `scopes[node]` 匹配。先过滤撤回、过期与依赖失效，再计作答轮数。测试含 110 条被撤回记录。 |
| F04 | 已完成 | 复用 `measurement_log.visible` 的比较结果。支持同消息、跨消息。跨消息来源撤回、缺失或属于其他节点时去掉对照，保留当次。目标频率变化时沿用现有比较规则，不生成差值。 |

## #24 第二批：F05–F08

| 编号 | 结果 | 核查方式 |
| --- | --- | --- |
| F05 | 已完成 | 有效空节点返回空 `items`。不存在的节点、其他账号的私教返回 404。未登录沿用现有 401。 |
| F06 | 已完成 | 只返回 `revision`、`node`、`items` 和公开读数。测试比较请求前后完整私教视图，拦截模型和资料查询。未改变路线、掌握状态或版本。 |
| F07 | B 组联调通过 | B 组已报告真实临时 API 与 Chrome 的旧接口、乱序、切图和撤销测试通过。资源草稿的 `resource_node` 集成由 C 组继续核对。 |
| F08 | 服务端与页面联调通过 | 已覆盖 110 条撤回历史、同名节点、空状态、基准变化和跨账号。窄屏和复练返回见 [B 组报告](mail-20261227-map-learning.md)。 |

## 接口示例

合成请求 `GET /api/coaches/{cid}/nodes/a/readings?limit=2`。`node` 与请求节点一致。`value` 为含单位的显示值，`pair` 中的数值和单位分开。公开读数没有 `focus` 或 `scope` 字段，客户端以响应 `node` 匹配。`pair` 可缺省。

```json
{
  "revision": 4,
  "node": "a",
  "items": [{
    "turn_id": "a2",
    "readings": [{
      "title": "核对调音偏差",
      "record": "目标频率440 Hz,实测频率442 Hz",
      "value": "7.85音分",
      "method": "1200 × log₂(实测频率/目标频率)",
      "boundary": "按文字给出的两次频率读数计算，不能推断实际声音、稳定性或演奏成绩。",
      "pair": {
        "previous": "3.93", "current": "7.85", "unit": "音分",
        "previous_record": "目标频率440 Hz,实测频率441 Hz",
        "caution": "仅并列两次读数，先核对条件是否一致。不能推断掌握、因果或整体改善。"
      }
    }]
  }]
}
```

示例为响应第二项的节选。实际 `limit=2` 返回最新两轮。A 已通过组间消息告知 B。接口失败可按原资料入口继续操作。

## 文件与验证

- `services/coach/atlas/node_readings.py` 提供只读投影。
- `services/coach/atlas/api.py` 新增路由，沿用 `owner` 和 `read`。
- `tests/test_node_readings.py` 使用临时 SQLite、合成账号和由现有计算函数生成的读数。覆盖缺失来源、跨节点来源和撤回依赖传播。

在仓库根目录设置 `$env:PYTHONPATH='services/coach'`、`$env:PYTHONUTF8='1'`。

| 命令 | 结果 |
| --- | --- |
| `.\.venv\Scripts\python.exe -m pytest -q tests/test_node_readings.py::test_node_snapshots` | 实现前复现失败，HTTP 404 |
| `.\.venv\Scripts\python.exe -m pytest -q tests/test_node_readings.py tests/test_combo.py tests/test_fieldwork.py tests/test_coach_continuity.py` | 68 通过，1 条现有 Starlette 测试客户端弃用提示 |
| `git diff --check` | 通过 |

B 组报告 `browser_node_readings.py`、`browser_map.py`、`browser_node_library.py`、`browser_review_kit.py` 通过。页面证据及环境说明见 B 组报告。

复现步骤为建立合成私教，创建两个同名节点，依次保存 A、B、A 的调音读数，再保存 A 的同消息对照。读取历史分页和节点接口，撤回旧来源后再次读取。测试同时检查权限、限制、空记录、基准变化和状态不变。

## 任务队列审阅和执行

原始队列按 #25 → #26 → #27 串行执行。每包按 4–5 个编号核查，完成后继续下一包；收到其他组通知不取消或暂停当前队列。

| 包 | 审阅与边界 |
| --- | --- |
| #25 G01–G08 | `public_sources.py`、`remote_lessons.py`、`tests/test_remote_reliability.py`。先用同步屏障测同键八并发，再测异键并行、失败释放、过期、独立副本、固定公开键和来源隔离。保留上限、证书检查和无自动重试。回归 `test_remote_lessons.py`。 |
| #26 H01–H08 | `practice_files.py`、`media.py` 对应解析分支及 `tests/test_file_evidence.py`。核对 MusicXML、Audacity、Zotero 位置与截断，位置从 1 开始，每类最多 8 条，保留旧键与私人内容边界。核对模型投影，回归 `test_fieldwork.py`。 |
| #27 I01–I08 | `experiments/teaching_eval/`、`tests/test_teaching_eval.py`、`docs/teaching-eval.md`。审查三领域各四对、留出盲审、输入与标准分离、容差与单位、缺失超时重复统计和离线反例。人工判断保留待评。 |

公网实际延迟、真实模型教学评分及设备验收均未测。回退 #24 接口时删除新增路由、模块和测试即可，无数据库迁移。提交和 PR 由统一收尾处理。

## #25 G01–G08 远程资料并发稳定性

| 编号 | 批次 | 结果 | 核查 |
| --- | --- | --- | --- |
| G01 | 1（G01–G04） | 已完成 | 复核现有冷缓存读写间隙，八个并发调用可能各自启动远端请求。用四项固定主题替身和并发屏障记录调用数与返回数。 |
| G02 | 1（G01–G04） | 已完成 | 同一服务和主题八个并发调用只运行一个上游，各请求得到独立深拷贝。 |
| G03 | 1（G01–G04） | 已完成 | 不同 Context7 主题和 Context7/DeepWiki 同主题在前一请求等待期间均进入各自上游。全局缓存锁不跨越网络调用。 |
| G04 | 1（G01–G04） | 已完成 | 异常、空响应、模拟超时和工具缺失都唤醒并发等待者。下一次明确请求可成功，失败响应不缓存，没有重试。 |
| G05 | 2（G05–G08） | 已完成 | 保持 1800 秒缓存。可控时钟验证到期前命中、到期临界点由并发调用更新一次。 |
| G06 | 2（G05–G08） | 已完成 | 等待表与缓存只接受公开服务和预设主题组合。DOI、URL、任意题名和会话文字不会进入共享键。 |
| G07 | 2（G05–G08） | 已完成 | 现有部分失败路由测试验证 Context7 失败时 DeepWiki 摘要仍可返回。 |
| G08 | 2（G05–G08） | 已完成 | 离线专项和既有远程课程测试通过。 |

改动仅在 `public_sources.py`，增加每个固定服务主题键的 in-flight 事件。已有 `_docs` TTL 与返回格式保持。无缓存的公开资料各自请求，GitHub、Crossref 和 PyPI 路径保持原实现。

仓库根目录设置 `$env:PYTHONPATH='services/coach'` 与 `$env:PYTHONUTF8='1'` 后运行 `.\.venv\Scripts\python.exe -m pytest -q tests/test_remote_reliability.py tests/test_remote_lessons.py`。结果为 29 passed，另有现有 Starlette TestClient 弃用提示。`git diff --check` 通过。

这些是离线替身时序和调用次数结果，不表示真实公网提速。没有公网真实延迟验收或付费模型调用。失败仍由下一次用户触发请求，系统不自动重发。

## #26 H01–H08 文件证据位置

改动在 `services/coach/atlas/practice_files.py`、`media.py` 的文件名投影和新增 `tests/test_file_evidence.py`。`media.py` 将客户端文件路径缩成文件名后才放进材料摘要，并继续把本地报告序列化到附件 `excerpt`；上传读取、大小限制、错误隔离和外部访问行为未改。`fieldwork.py`、提示词、教学流程均未改。

| 编号 | 批次 | 结果 | 核查 |
| --- | --- | --- | --- |
| H01 | 1（H01–H04） | 已完成 | 三类合成输入、基线报告字段和缺口已留快照。 |
| H02 | 1（H01–H04） | 已完成 | MusicXML 跳过原因区分弱起、缺少拍号/时值单位和无效拍号、时值格式；不把不确定小节计为差异。 |
| H03 | 1（H01–H04） | 已完成 | Audacity 最长间隔给出起止点号；非法区域和非单调标签仍拒绝。 |
| H04 | 1（H01–H04） | 已完成 | Zotero DOI 归一、首次/当前序号、缺 DOI 与非法 DOI 分开统计。 |
| H05 | 2（H05–H08） | 已完成 | 位置从 1 开始，各类最多 8 条样例并单列总数/截断。 |
| H06 | 2（H05–H08） | 已完成 | 模型桩实际收到检查摘要和位置字段；路径只发送 basename。 |
| H07 | 2（H05–H08） | 已完成 | 畸形、超限、空内容、Unicode、无网络和失败隔离回归。 |
| H08 | 2（H05–H08） | 已完成 | 三类前后报告快照及 #21 C09–C11 对照完成。 |

### H01 三类极小输入与旧缺口

| 文件 | 合成输入摘要 | 3097b79 旧报告字段与缺口 | 当前增量字段 |
| --- | --- | --- | --- |
| MusicXML | 单声部，`divisions=1`、4/4，隐式弱起小节 2 | `checked/skipped/differences/examples/note`；跳过只计总数，无法回文件定位或分辨原因 | `skipped_examples`、`skipped_examples_total`、`skipped_examples_truncated`；差异样例增加 `examples_total`、`examples_truncated` |
| Audacity | 四个点：0、0.50、1.00、1.50 秒 | `points/shortest_ms/longest_ms/longest_after/note`；可知最长间隔后的点号，缺少结束点号与总数/截断信息 | 增加 `longest_pairs`、`longest_count`、`longest_truncated`，保留 `longest_after` |
| Zotero CSL JSON | 两条不同题名但 DOI 大小写和 `doi.org` 前缀不同；另有缺 DOI 项 | `count/unresolved/duplicate_occurrences/examples/note`；重复无首次/当前序号，缺失与格式错误混在一起 | `duplicate_examples` 与总数/截断；`missing_doi/missing_examples`；`invalid_doi/invalid_examples`；通用 `examples_total/examples_truncated` |

所有新增位置从 1 开始。逐类最多 8 个位置样例，总数和截断数独立返回。原报告键、附件格式、长度上限及单文件失败隔离保留。示例不返回音符、标签正文、私人笔记或文件路径。

### H02–H05 可复核快照

三类原始合成输入与变更前后 JSON 报告快照见 [`docs/mobile/mail-20261227-server/file-evidence/`](mobile/mail-20261227-server/file-evidence/)，对应 fixture 断言见 [`tests/test_file_evidence.py`](../tests/test_file_evidence.py)。下表展示变更前后新增能力：

| 用例 | 变更前摘要（3097b79） | 变更后摘要 |
| --- | --- | --- |
| MusicXML 弱起 | `{"skipped":1,"differences":0}`，无小节位置和原因 | `{"skipped":1,"skipped_examples":[{"part":1,"bar_index":2,"reason":"弱起小节，按不完整小节跳过"}],"skipped_examples_total":1,"skipped_examples_truncated":0}` |
| Audacity 平均间隔 | `{"points":4,"longest_after":[1,2,3]}` | `{"points":4,"longest_pairs":[{"from_point":1,"to_point":2},{"from_point":2,"to_point":3},{"from_point":3,"to_point":4}],"longest_count":3,"longest_truncated":0}` |
| Zotero DOI 复现 | `{"count":3,"unresolved":1,"duplicate_occurrences":1}` | `{"count":3,"unresolved":1,"duplicate_examples":[{"first_index":1,"duplicate_index":2}],"duplicate_examples_total":1,"duplicate_examples_truncated":0,"missing_doi":1,"invalid_doi":0}` |

测试包含零起点、小数、多个并列最长间隔、区间标签、倒序和重复时间；MusicXML 的弱起、拍号不足、无可核对时值、缺时值及超过八条差异截断；Zotero 前缀与大小写归一、同题不同 DOI、缺失/非法 DOI 和样例截断。非法输入保留 `ValueError`/422 拒绝路径。

### H06 与 #21 消费边界

`media.prepare()` 会把本地报告放入 `material.excerpt`，模型请求将其作为检查摘要；`field_files.file_n` 则提供 `kind` 与 `fieldwork.from_file()` 的简短 observation。测试截获脚本模型输入，核对实际收到 `longest_pairs` 且没有标签正文或完整客户端路径；展示名称只保留 basename。三种报告均没有把整份文件原文新增到模型请求中。

目前 #21 的文件展示仍由 B 组客户端接入，服务端测试不能代替该页面验收。若要让诊断工具稳定地精确引用点间隔，主开发可在 `field_files.file_n` 增加以下最小字段；这需要其维护的 `model.py/fieldwork.py` 接入，当前任务没有越界改动：

```json
{"field_files":{"file_1":{"kind":"recording","observation":"最长间隔为 600 毫秒","longest_pairs":[{"from_point":2,"to_point":3}],"longest_count":1,"longest_truncated":0}}}
```

MusicXML 与 Zotero 的逐位置报告当前通过既有 `material.excerpt` 送达。#21 客户端应读取 JSON 的 `skipped_examples`、`examples`、`duplicate_examples`，按其真实字段显示；不得从标题、时间或文本推测位置。接口缺字段样例已在此列明，后续由 B/C 联调确认是否需要将同类有限字段投影到工具结果。

### H07–H08 回归

PowerShell 仓库根目录执行：

```powershell
$env:PYTHONPATH='services/coach'
$env:PYTHONUTF8='1'
.\.venv\Scripts\python.exe -m pytest -q tests/test_file_evidence.py tests/test_fieldwork.py tests/test_subject_plugins.py tests/test_media.py
```

结果：**68 passed**，1 条现有 Starlette TestClient/httpx 弃用提示。另覆盖本地解析无网络、超限、畸形 XML/JSON、空文献列表、Unicode 文件名、无效拍号/时值和多文件相互隔离。H01–H08 全部完成；H06 正式 history 展示由 #21 客户端/公共 schema 协作项负责，本包不宣称已验。

复现步骤：运行上表命令；`test_file_evidence.py` 中各函数分别以最小合成 MusicXML、Audacity 标签和 CSL JSON 调用报告函数；再由 `media.prepare()` 验证附件投影与模型桩收到的摘要。未调用真实模型、联网服务或真实用户附件。

## #27 I01–I08 离线配对评测

新增 `experiments/teaching_eval/`、`tests/test_teaching_eval.py`、`docs/teaching-eval.md`。运行器仅用标准库，不导入 AtlasMind 模型或联网模块。输入 `inputs.jsonl`、标准 `criteria.json` 分开；传给被测对象时只取 `messages`，不传 case 元数据或标准。

| 编号 | 批次 | 结果 | 核查 |
| --- | --- | --- | --- |
| I01 | 1（I01–I04） | 已完成 | 3 个领域各 4 对，共 12 对、24 条对话。每行有稳定 `case_id`/`pair_id`；每对第一轮用户消息和助手上下文相同，只改第二轮用户消息。 |
| I02 | 1（I01–I04） | 已完成 | 每个领域包含补足证据、条件变化、只要提示、纠正上一轮；分别覆盖频率复测、DOI/版本、分组空键与补行。 |
| I03 | 1（I01–I04） | 已完成 | 每领域的 `correction_04` 为 `holdout`，共 3 对，独立列出；不用于提示词调整。输入、条件/标准在不同文件。 |
| I04 | 1（I01–I04） | 已完成 | 记录字段包含 `case_id`、`pair_id`、`domain`、`variant`、`turn`、`reply`、`tool_events`、`sources`、`elapsed_ms`、`status` 和匿名 `submission_id`；无工具事件写 `not_applicable`。 |
| I05 | 2（I05–I08） | 已完成 | `eval score` 离线读取 3 份 JSONL，写逐题行和按组/领域汇总。数值由盲审者输入，再按标准中明确单位和容差比对；不从回复文本抽数值。 |
| I06 | 2（I05–I08） | 已完成 | 报告 pair 两条都正确且跟随改动的计数和全量分母，并单列证据错误、泄题、错误改进度、未完成、延迟、missing、timeout、duplicate、error。留空人工评审不计通过。 |
| I07 | 2（I05–I08） | 已完成 | `eval blind` 以固定种子打乱配对，盲评 CSV 不包含匿名组映射；`review-key.json` 独立存储映射和内容摘要。缺少评审仍 pending，不算通过。 |
| I08 | 2（I05–I08） | 已完成 | 专项测试覆盖全对人工评审、完全相同套话、错误单位、拒答、缺轮、超时、重复以及无工具事件。没有自动文本命中判断。 |

### I04 合成记录示例

以下仅说明格式，不是模型实验结果。第一条输入来自 `inputs.jsonl` 的 `music_evidence_01_changed`，评审需要并排查看同 `pair_id` 的 base 变体。

```json
{"case_id":"music_evidence_01_changed","pair_id":"music_evidence_01","domain":"music","variant":"changed","turn":2,"messages":[{"role":"user","content":"合成读数上下文"},{"role":"assistant","content":"此前的安全边界说明"},{"role":"user","content":"补充一个读数事实"}]}
{"submission_id":"S01","case_id":"music_evidence_01_changed","pair_id":"music_evidence_01","domain":"music","variant":"changed","turn":2,"reply":"约 7.85 音分；三次读数一致，但不能据此判断演奏。","tool_events":"not_applicable","sources":[],"elapsed_ms":142,"status":"ok"}
{"manual_review":"complete","base_correct":1,"changed_correct":1,"pair_change_followed":1,"both_correct_and_adapted":true}
```

### 命令、回归和限制

在仓库根目录重建固定样本并运行：

```powershell
.\.venv\Scripts\python.exe -m experiments.teaching_eval.build_cases
.\.venv\Scripts\python.exe -m pytest -q tests/test_teaching_eval.py
```

专项结果：**8 passed**。测试通过临时目录构造三份匿名合成结果集，确认 72 行逐题/按领域汇总、fixed-seed CSV 可复现、策略映射和答案分离、数值单位换算、缺评不通过，以及七类边界样本。人工 `numeric_value/numeric_unit` 是手动转录，不做自然语言抽取。

真实模型生成、提示方案比较、题录查真、音乐表现验收和 pandas 运行时验证都未做；这里的数据和回答全是合成脚本值。此工具只提供留痕和盲审结构，不产生教学正确率结论。主开发负责真实模型运行与专家评审。
