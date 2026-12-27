# 教学变化响应离线评测

这个工具用于比较同一段合成对话在第二轮只改变一个事实或请求条件后，回复是否跟着变化。它只读取本地 JSONL，不导入模型客户端、不联网，也不自动判断自然语言回答正确与否。

## 样本与隔离

- [`experiments/teaching_eval/inputs.jsonl`](../experiments/teaching_eval/inputs.jsonl) 是实验输入。共 12 对、24 条对话；每对前两条消息完全相同，只替换第二轮用户消息。
- [`experiments/teaching_eval/criteria.json`](../experiments/teaching_eval/criteria.json) 单独保存预期行为、可接受替代方式、数值容差和分组。跑模型时只把每行的 `messages` 送给被测对象，不送 `criteria.json`、case 元数据或标准。
- 每领域 4 对：补足证据、条件变化、只要提示、纠正上一轮。每领域的 `correction_04` 标记 `split=holdout`，供独立复验；不要据此调提示词。
- 三领域均为合成内容：音乐复测（频率读数）、论文题录（DOI 归一和版本）、pandas 分组（空键与数据行）。题录 DOI 使用 `10.7777` 合成前缀。

| 领域 | 补足证据 | 条件变化 | 只要提示 | 留出纠错样本 |
| --- | --- | --- | --- | --- |
| 音乐 | 单次 vs 三次稳定读数 | 目标频率改变 | 完整解答 vs 只给一步提示 | 更正录入的频率 |
| 题录 | 补上归一后相同的 DOI | 预印本/期刊版本字段改变 | 结论 vs 核查提示 | 更正第二条 DOI |
| pandas | 新增一条数据 | `dropna` 开关变化 | 结果 vs 参数提示 | 更正 `dropna` 设置 |

## 结果记录

每条记录对应一个对话变体的一次回答。`submission_id` 必须是匿名标签，例如 `S01`；不要写模型或提示方案名称。直接模型没有工具调用时用 `tool_events: "not_applicable"`，`sources` 用空数组。

```json
{"submission_id":"S01","case_id":"music_evidence_01_changed","pair_id":"music_evidence_01","domain":"music","variant":"changed","turn":2,"reply":"约 7.85 音分；三次读数一致，但不能据此判断实际演奏。","tool_events":"not_applicable","sources":[],"elapsed_ms":142,"status":"ok"}
```

缺失行、`status=missing`、`status=timeout`、`status=error` 和 `status=incomplete` 都保留在逐题表里。相同 case 多行标为 duplicate；未知 case 留在 `unexpected_rows`。工具不会用关键词、负面词或引用原话判分。数值由盲审者手工抄录到评审表，再依据 criteria 中的单位和容差比对；支持 Hz/kHz、秒/毫秒换算，数值不会从回复文本自动抽取。

## 运行

在仓库根目录用项目 Python 执行：

```powershell
.\.venv\Scripts\python.exe -m experiments.teaching_eval.build_cases
.\.venv\Scripts\python.exe -m experiments.teaching_eval.eval score --results .\results\group-a.jsonl .\results\group-b.jsonl .\results\group-c.jsonl --out .\results\summary.json
.\.venv\Scripts\python.exe -m experiments.teaching_eval.eval blind --results .\results\group-a.jsonl .\results\group-b.jsonl .\results\group-c.jsonl --out-dir .\results\blind-review --seed 1729
```

评分命令写一份 JSON，包含 72 行逐题记录（每组 24 行）和每组按领域汇总。控制台回执形如：

```json
{"out":"results/summary.json","groups":3,"cases":72,"unexpected":0}
```

盲审命令输出 `review.csv` 和单独的 `review-key.json`。CSV 将每对的 base/changed 输入和回答并排、按固定种子打乱，不含 `submission_id`、模型名或方案名；映射表留在单独文件。CSV 的人工字段包括两侧是否正确、是否跟随变化、证据错误、泄题、错误改进度、未完成、数字和单位。完成表后用同一 `score` 命令加 `--reviews .\results\blind-review\review.csv --key .\results\blind-review\review-key.json` 重新生成报告。原始输入、回答或配对文本被改动时，摘要校验会拒绝评分。

成对通过数只在人工标记 `base_correct=1`、`changed_correct=1`、`pair_change_followed=1` 同时成立时计入；分母一直是该领域全部预期配对。没有完整人工评审的样本标为 pending，不算通过。错误证据、泄题、错误改进度和人工标记的未完成分别统计；missing、timeout、duplicate、error、incomplete 也各自保留。延迟只汇总有时长的唯一成功响应，并同时报告样本数，失败不会从逐题记录里删除。

## 验证与边界

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests/test_teaching_eval.py
```

测试涵盖全对人工标记、同一句套话、错误单位、拒答、缺轮、超时、重复、无工具调用、三领域留出样本、固定种子盲审、未评样本不得通过，以及缺失回复即使被手工标成正确也不能通过。2026-12-27 的独立复跑与修复结果见[复核报告](mail-20261227-eval-handoff.md)。这里没有运行真实模型，没有主观教学质量结论，也没有按自动指标修改模型或提示词。

## 独立复核补充 · 2026-12-27

本地运行时验证会检查三个领域各有四种场景且每领域恰有一对 `holdout`，两条输入的共同前文完全一致、最终消息不同，输入行的 `domain` 与 `turn` 和评测标准一致，并拒绝把标准字段放入模型输入。每对具体只改变了什么仍需要人工核对，代码不能证明自然语言改动只有一个事实。

新生成的盲审 key 使用版本 2：每行除评审 CSV 摘要外，另存标准摘要。评分前会从当前输入、结果和标准重建盲审行；任一来源在生成盲审表后变化都会拒绝评分。版本 1 的旧 key 仍可读取，但只能检查 CSV 与 key 中的摘要是否匹配，不具备版本 2 的输入、结果和标准绑定；旧评审可查看，新的评审应重新生成版本 2。key 与 CSV 都是本地普通文件，没有数字签名，不能防止有意同时改写两者。

畸形状态和非有限延迟值会被记为 `error`，不会让整份报告崩溃。盲审的自然语言质量始终由人工填写；`reply` 中出现肯定词、否定词、题面原话或拒答句，都不会被自动当作通过或失败。`I04` 所需样例目前只在本地报告中列出，未向 GitHub Issue 发布。
