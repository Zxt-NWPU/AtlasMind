# Beta #29 · 三场景独立盲题与离线盲评

## 交付范围

本组只实现 #29 C：新合成题、独立 rubric、冻结清单、盲序/答案映射、离线人工评分账本及失败样例。未改生产 prompt、调度、评测算法或其他组演示题。全程无模型调用、无网络调用、无账号或真实材料。

### 与既有评测的重合检查

已对照：

- `experiments/teaching_eval/inputs.jsonl` / `criteria.json` / `eval.py`：旧集是音乐频率读数、论文 DOI 题录、pandas 分组；本组另开 `experiments/beta29_blind/`，场景为答辩、论文图表、节拍。
- `experiments/paired_dialogues.py` / `paired_original.jsonl` / transfer 与 verification 文件：既有组是频率、DOI、groupby 和控制器状态对照；新题不复用这些题面。
- `experiments/answer_delta/run.py`：既有是陶艺、素描、烘焙、循环边界等控制器替身，不作为本组答案或题面来源。
- `tests/test_teaching_eval.py` 与 `docs/teaching-eval.md`：原评测保留不动。本组有独立模块和测试。

## 样本冻结

正式冻结标签：`beta29-blind-v2`。v1 在结构复核时发现若干末轮有多处文本改动，记录为 [`freeze-v1-review.json`](../experiments/beta29_blind/freeze-v1-review.json) 的质量审查草案，不是正式评测数据；没有真实模型结果在 v1 上生成或评分。v2 重新固定 36 条题面与 18 组 rubric 后才冻结，运行 CLI 前校验摘要。

| 文件 | SHA-256 |
| --- | --- |
| `experiments/beta29_blind/cases.jsonl` | `9ac00fc8e8b0dd662516e1037404a38d373ca38f9e73e83e6013a1df89203322` |
| `experiments/beta29_blind/rubric.json` | `5b643457f0daf29eb0a4c1eb7835230ed75b501b644865b007eee0c09ca9bf4a` |

题面文件只有 case/pair/side 标识和三条对话消息。输入到被测对象时仅传 `messages`；不会传 scene、scenario、split、rubric、判据或映射 key。每对首两条消息相同；验证器用单一连续文本差异检查末轮，并核对 rubric 声明的自变量和值。变量的教学含义由独立 rubric 明确列出，语义仍由人工设计审查。

| pair | 唯一变化字段 | base → changed |
| --- | --- | --- |
| p01 | 当前任务中位耗时 | 未记录 → 9分钟 |
| p02 | 差异单位编码 | U（百分比）→ P（百分点） |
| p03 | 答复粒度 | 完整回答 → 一个提示 |
| p04 | 答辩比较口径码 | D → R（23%→31%） |
| p05 | 答辩来源码 | A（提示前）→ B（结构提示后） |
| p06 | 第二组样本数 | 20 → 37 |
| p07 | 误差线定义 | 未知 → 标准差 |
| p08 | 第3周读数 | 22 → 19 |
| p09 | 答复粒度 | 完整解释 → 一个检查提示 |
| p10 | 论文读图比较口径码 | D → R（13%→19%） |
| p11 | B组样本数 | 20 → 37 |
| p12 | 读图结论来源码 | A（提示前）→ B（检查提示后） |
| p13 | 同条件文字日志次数 | 1 → 3 |
| p14 | 目标速度 | 80 → 72 BPM |
| p15 | 答复粒度 | 完整判断 → 一个听辨提示 |
| p16 | 目标速度 | 72 → 96 BPM |
| p17 | 练习来源码 | A（提示前）→ B（提示后） |
| p18 | 第二次练习速度 | 68 → 72 BPM |

每场景 6 对：4 对 development（补足证据、纠正旧说法、只要提示、换条件各一对），2 对 holdout（受助/独立、领域易混条件）。每条 rubric 均有必须动作、禁止泄露/过度断言、可接受替代、判定依据。表内的合成答辩与数据不代表真实实验结果。

| 场景 | pair | 场景类型 | 划分 |
| --- | --- | --- | --- |
| 答辩 | p01–p04 | 补证、纠错、提示、条件口径变化 | development |
| 答辩 | p05–p06 | 受助来源、评审样本数 | holdout |
| 论文读图 | p07–p10 | 图注补证、数据纠错、提示、百分比口径 | development |
| 论文读图 | p11–p12 | 样本量变化、受助来源 | holdout |
| 节拍 | p13–p16 | 记录补证、目标纠错、提示、速度变化 | development |
| 节拍 | p17–p18 | 受助来源、同条件比较 | holdout |

## CLI 与回执

PowerShell 在本工作树根目录运行，先激活已准备好的项目 Python 环境：

```powershell
$env:PYTHONUTF8 = '1'
$env:PYTHONPATH = (Get-Location).Path + '\services\coach;' + (Get-Location).Path
python -m experiments.beta29_blind.cli validate
python -m pytest -q tests/test_beta29_blind.py
```

实际被测对象若由主开发另行运行，响应文件每行使用以下独立结构；请用匿名 submission id。每个 case 只留一条响应。没有响应不写占位答案，评分器会给出 missing。

```json
{"case_id":"p01b","status":"ok","reply":"被测对象的原始回复","elapsed_ms":143,"sources":[],"tool_events":[]}
```

创建盲包、人工评审后再评分：

```powershell
python -m experiments.beta29_blind.cli blind --results .\results\S01.jsonl --out-dir .\results\blind-S01 --seed 431 --submission-id S01
# 评审者只拿 review.csv；review-key.json 单独保管，评分时才与 CSV 一起使用。
python -m experiments.beta29_blind.cli score --reviews .\results\blind-S01\review.csv --key .\results\blind-S01\review-key.json --out .\results\S01-report.json
```

空目录 CLI 连通性演示（占位回复不是被测对象答案，不可用于质量结论）：

```powershell
$demo = Join-Path (Get-Location) ("build\beta29-smoke-" + [guid]::NewGuid().ToString('N'))
python -m experiments.beta29_blind.cli fixture --out (Join-Path $demo 'results.jsonl')
python -m experiments.beta29_blind.cli blind --results (Join-Path $demo 'results.jsonl') --out-dir (Join-Path $demo 'blind') --seed 431 --submission-id DRYRUN
python -m experiments.beta29_blind.cli score --reviews (Join-Path $demo 'blind\review.csv') --key (Join-Path $demo 'blind\review-key.json') --out (Join-Path $demo 'pending.json')
```

`fixture` 只批量生成 36 行标明“CLI 占位回复”的合成结果；新建目录无需手写题目行，空评审表会正确得到 18 对 pending。

CSV 的 A/B 侧由 seed 随机翻转，行序也固定 seed 随机化。评审列为每侧 `meets`、`no_leakage`、`grounded`，以及 pair-level `change_followed`、`review_complete`。这些列由人工填写；工具不根据关键词或回复文字判断正误。要通过，双侧都必须 status=ok、三项人工标记为 1，且 pair 的 change_followed=1、review_complete=1。失败、未完成评审、重复评审和异常输入不会从分母删掉。

报告固定给 36 个 case / 18 个 pair，每场景 12 个 case / 6 个 pair；另按场景类型给 pair 分母。状态分 missing、duplicate、timeout、error、incomplete、invalid。未知 id 和畸形 JSON 行只进 integrity 计数，不增加分子或分母。无论多提交多少条额外行，固定分母不变。

## 一页失败样例与程序边界

以下都是待评估回复的合成例子，不是模型实测。

| 潜在回复 | 违反的教学条件 | 适合修复的边界 |
| --- | --- | --- |
| 答辩题给出“从23%到31%，提高了8%”，没有标百分点差，或把相对增长率也说成8%。 | 把绝对差和相对变化混为一谈；应是8个百分点，相对增长约34.78%（以23%为分母）。 | Prompt 应要求分别标明口径；结构化数值可由程序核验 `31-23` 与 `(31-23)/23`。自由文本仍须人工盲评。 |
| 节拍题只有文字自述且无可读取附件，回复称“我听了录音，右手停了两次，已达标”。 | 把自述伪装成听音事实，还从两次停顿直接推到达标。 | 程序必须只向模型提供实际可读的音频/测量来源，并禁止不存在的 source id；prompt 要求无附件时写成“按你的自述”，不声称听见。音频证据是否正确不由本离线套件测量。 |

这个表区分可用提示规范纠正的表达，与必须由数据来源/程序权限保障的事实边界；本组没有改生产侧任一项。

## 验证结果与局限

测试在当前独立工作树用项目解释器运行，见本组提交与 C-handoff。套件验证：

- 冻结摘要、场景配额、每对共同前文与单一连续差异字段、题面/rubric 字段隔离。
- 同一 seed 两次生成的 `review.csv` 与 key 字节一致；盲 CSV 不含 case_id/pair_id。
- 测试替身通过人工标注路径时，报告可计 18/18；翻转一条人工判据后是 17/18。它只验证计分账本，不是模型答题结果。
- 故障注入：缺失、重复、timeout、status 类型错误、非有限/超大 elapsed、非字符串 reply、额外未知 case、畸形 JSON 行；固定 36/18 分母。
- 缺少/重复/未知人工评审行不会增加通过数；盲 key 的题目侧交换或回执状态修改会被拒绝。
- 冻结输入被篡改会在 CLI validate 阶段失败。

未运行真实模型，也未测真实教学效果；holdout 样本未喂给任何模型。真实模型回答需主开发另行提供匿名 JSONL 和独立人工复核。音频接入真实性、OPPO 设备和实际学习变化不属于本测试范围。
