# 2026-12-27 · 离线评测复核与前端快照

> 本文保留原分组交付时的结果。统一收尾又补齐资料公共协议、公开完成动作、质量验收与 Android 编译，最终状态以 [统一收尾报告](mail-20261227-final.md) 为准。

基线 `3097b79f1c8bd87523827d6e35f9f3e947df1c46`，工作树 HEAD 仍为该基线。只用合成输入、脚本生成的结果和本机隔离临时目录；没有真实模型、付费服务、真实用户材料或后端服务代码参与。本报告是本地交付，没有发布 GitHub Issue、PR 或邮件。

## #27 离线评测 I01–I08

| 项 | 独立复核 | 结论与限制 |
| --- | --- | --- |
| I01 | 读完 24 条输入和 12 对标准，逐对核对前两轮共同前文完全相等、最后一条用户消息不同。音乐四对分别改稳定读数、基准频率、提示深度、纠正读数；题录四对改 DOI 是否补齐、版本条件、提示深度、DOI 纠正；pandas 四对改补录一行、`dropna`、提示深度、参数纠正。 | 12 对、24 条，稳定 `case_id` / `pair_id`。人工审阅认为每对只改一个目标事实或请求条件；自然语言的语义单事实性不能由代码证明。运行时已强制共同前文相等和最终消息不相等。 |
| I02 | 三个领域分别覆盖补足证据、条件变化、只要提示、纠正上一轮。 | `validate_dataset()` 现在按领域校验四种场景各一次；有未知或缺项会拒绝。每对的期望行为、数字范围和可接受替代做法仍只在 `criteria.json`。 |
| I03 | 三个 `correction_04` 分别是 music 443→441 Hz、bibliography DOI alpha→beta、pandas `dropna=False`→`True`。模型输入 JSONL 不带标准字段；运行接口只把 `messages` 作为输入内容。 | 输入与标准文件分开，并由校验拒绝标准字段泄入输入。它们在同一源码包内，属于“禁止调提示词”的约定式 holdout，不是权限隔离或密封测试；评测者仍能打开标准文件。 |
| I04 | 本报告保留一条输入、脚本观测记录与评分回执样例，见下方。 | 原 Issue 要求先贴评论；本轮任务明确禁止 Issue 评论，所以样例留在仓库本地，未发布。脚本回答不是模型观测，不能用于模型质量结论。 |
| I05 | 在独立临时目录复制评测包，运行构造、打分、盲审、带空白评审表的再评分 CLI。 | `score` 为三组输出 72 条逐题记录、0 条意外记录；每组每领域分母均为 4 对。数值只按人工录入的数值、明确单位和容差换算，不解析自然语言回复。 |
| I06 | 检查三组完整分母、状态计数、失败延迟处理与人工标注汇总。 | 分母固定为每领域所有 4 对；只在两边状态均可用且人工三个核心标记齐全为真时算通过。缺失、超时、错误、不完整、重复保留为各自状态；延迟仅汇总唯一成功响应。 |
| I07 | 用相同 seed 两次生成盲审 CSV 与 key，逐字节比较；另确认 CSV 不含 `submission_id`、缺评保持空白且不计通过。 | 两次 CSV 和 key 字节完全一致；36 行（3 组 × 12 对），每个领域 12 行。新 key v2 绑定当前输入、结果和标准摘要，修改任一来源会拒绝评分。兼容读取 v1 key，但 v1 没有这些来源绑定。普通 key/CSV 没有签名，不能防止有意同时修改二者。 |
| I08 | 对全人工标记样例、相同套话、错误单位、拒答、缺记录、超时、重复与无工具调用分别检查现有用例；另测畸形状态和 `NaN` 延迟。 | 全套是离线合成验证。相同套话不会自动判对；错误单位只影响明确数字核对；拒答仍是人工判断，不靠词语自动判错；缺记录/超时/重复保留状态；无工具按 `not_applicable`；畸形状态与非有限延迟成为 `error`。没有真实模型复测。 |

### 本地 I04 样例（脚本 smoke fixture）

- 输入：`music_evidence_01_base`，第二轮用户消息为“这次只读到一次 442 Hz。现在可以下什么结论？”。
- 观测：`S01`、`music_evidence_01`、`music/base`、`turn=2`；脚本回复“合成脚本回答：按当前输入逐项说明范围与单位。”，`tool_events=not_applicable`、`sources=[]`、`elapsed_ms=110`、`status=ok`。
- 评分：CLI 识别 `groups=3, cases=72, unexpected=0`。没有填写人工评审时，S01/music 为 `0/4` 通过、`4` pending；这不是自然语言正确率。

### 实际运行结果

隔离目录为 `C:\Users\Lenovo\AppData\Local\Temp\atlas-eval-final-110471e8325d45a09cc1da4d1b1606fe`，只含合成样本。运行顺序及回执：

```text
python -m experiments.teaching_eval.build_cases
wrote 24 synthetic dialogues in 12 pairs

python -m experiments.teaching_eval.eval score --results .\out\S01.jsonl .\out\S02.jsonl .\out\S03.jsonl --out .\out\summary.json
{"out":"out\\summary.json","groups":3,"cases":72,"unexpected":0}

python -m experiments.teaching_eval.eval blind --results .\out\S01.jsonl .\out\S02.jsonl .\out\S03.jsonl --out-dir .\out\blind-a --seed 20261227
python -m experiments.teaching_eval.eval blind --results .\out\S01.jsonl .\out\S02.jsonl .\out\S03.jsonl --out-dir .\out\blind-b --seed 20261227
36 rows in each packet; review.csv and review-key.json bytes identical

python -m experiments.teaching_eval.eval score --results .\out\S01.jsonl .\out\S02.jsonl .\out\S03.jsonl --reviews .\out\blind-a\review.csv --key .\out\blind-a\review-key.json --out .\out\reviewed.json
{"out":"out\\reviewed.json","groups":3,"cases":72,"unexpected":0}
```

CLI 独立夹具检查到 S02/music：`ok=5, missing=1, timeout=1, duplicate=1`；S03/music：`ok=6, error=1, incomplete=1`。三个组各领域分母均为 4。空白人工评审再评分后，S01/music 仍有 4 对 pending。

运行命令：

```powershell
$env:PYTHONPATH='services/coach'
$env:PYTHONUTF8='1'
.\.venv\Scripts\python.exe -m pytest -q tests/test_teaching_eval.py
```

结果：`18 passed in 0.61s`。其中新增覆盖每领域 holdout / 四场景 / 输入边界、盲审后修改 CSV/结果/输入/标准的拒绝，以及畸形 status 和非有限 latency。盲审篡改测试在修复前确实可以改变源结果后继续评分；修复后四种改动均以 `ValueError` 拒绝。

## 实际缺陷与修正

1. 旧盲审 key 只和 CSV 行对照，评分阶段没有把 CSV 对应的当前输入、原始结果及标准重新核对。盲审表生成后改写结果或标准，可能继续沿用旧标注。版本 2 的 key 现在保存每行标准摘要，评分时重建 CSV 盲审内容摘要并核对当前输入/结果/标准；CSV、结果、输入、标准任一在评审后变化都会拒绝。旧 v1 key 为兼容保留，不能获得 v2 保障。
2. 原验证可以读取本来结构不完整的标准数据，无法在运行时保证三领域恰好四种场景和一对 holdout。`validate_dataset()` 现在校验领域/轮次、标准未混入输入、共同前文、场景分布和 holdout 数量。
3. 非字符串 status（如数组）会触发集合成员检查异常，`NaN` latency 也可能渗入摘要。当前按行输出 `error` 与 `status_invalid` / `elapsed_ms_invalid`，不会中断整份评测。

修改范围：`experiments/teaching_eval/eval.py`、`tests/test_teaching_eval.py`、本文件及 `docs/teaching-eval.md`。不改后端评分/教法，不调用模型。

## 详情专项原消息歧义

先按原业务流程复现，`.locator('[data-message-index="0"]')` 同时匹配学习者消息组和 `article.response`，另一个 `[data-message-id="gap4"]` 也同时匹配两类节点，Playwright 严格模式报错。只调整 `tests/browser_issue17_details.py` 的两个定位器，分别限定 `article.response[data-message-index="0"]` 和 `article.response[data-message-id="gap4"]`；没有改页面来迎合测试，也保留附件预览、原消息、返回/恢复等原断言。

```powershell
$env:PYTHONPATH='services/coach'
$env:PYTHONUTF8='1'
.\.venv\Scripts\python.exe tests/browser_issue17_details.py
```

结果通过：详情面板动画、24 个 section 采样、系统/手动低动效、五种节点状态、先修、历史返回、草稿与附件、失效/离线、320/360/390/432 CSS px、125% 字号、只读预览与脚本复核均通过。桌面 Chrome 手机视口和脚本模型不代表 OPPO 实机或真实模型。

## 前端本地快照

快照 README：[`D:/Code/软创/handoff/2026-12-27-frontend/README.md`](<D:/Code/软创/handoff/2026-12-27-frontend/README.md>)。基线与捕获 HEAD 均为 `3097b79f1c8bd87523827d6e35f9f3e947df1c46`；捕获时间 UTC `2026-12-27T12:33:20.780657+00:00` / 本地 `2026-12-27T20:33:20.780604+08:00`。包含 57 个白名单文件，`SHA256SUMS.txt` 有 60 项，逐项校验无差异。二进制 patch 为 `incremental/tracked-diff-from-3097b79.patch`，SHA-256 `565b632b714fc8e1fd936a8c74d61a41e2a930998fd9cd6d5ffeab7324c486cb`；manifest SHA-256 `b48855118b29eacff287e033def82210eaa194a9d1fb74d455575a2ced8a30b0`。

快照涵盖前端源文件、Android bridge Java 源文件、浏览器回归脚本、相关界面报告和合成截图。没复制 `.env`、数据库、凭据、签名材料、APK、真实账号、原邮件/分工文件或服务端源代码。C 活跃的 `app.js`、`conversation.js`、`history.js`、`ui.js`、`discover.js/css`、`index.html`、`library.js` 和 `MainActivity.java` 在复制前后哈希一致，快照期间稳定；完整来源哈希在 manifest 中。快照是 20:33 本地时间点，C 仍在收尾，最终归档前必须从届时共享树重新刷新，不能把本次称为最终前端归档。

恢复/迁移步骤见快照 `README.md`：先比对基线，确认代码所有权，再对匹配的 `3097b79` 树审阅并检查 patch；新建文件从 `files/` 复制。主开发新版目前不可见，旧页面目录不能盲目套到新版。迁移时要逐一保留稳定 turn/node ID、scope/revision/request ID、只读复测、资料外链隔离、附件和 Android review 文件名桥接契约，再针对新结构重跑浏览器和 API 回归。没有恢复或覆盖当前共享工作树。

## 待处理与未验证

- I04 的样例尚未发 Issue 评论；没有获本轮发布授权。
- 工作区 `results/` 里有一次早期 smoke run 生成的合成 JSONL 与盲审文件；正式 CLI 已改在上面的独立临时目录运行。它们没有纳入快照，也没有用于本轮结果结论，仍留在共享工作树中，没有清理其他未跟踪内容。
- holdout 是目录约定，不是访问控制；需独立评审者避免按其标准调提示。
- 不存在真实模型输出和自然语言教学正确性结论；人工评审标注未完成。
- 未对主开发未提供的新前端重构做移植；未测 OPPO 真机、Android 真实输入法或真实模型。
- 未建分支、未提交、未推送、未开 PR；后续由用户统一处理。
