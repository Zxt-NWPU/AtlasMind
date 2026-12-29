# transfer35 撤提示后迁移试验

## 用途与边界

这是只读材料与离线分析工具。题目、答案、合成日志不会调用模型或网络。输出用于检查流程、盲审和统计口径。试跑数字是脚本生成的合成数据，不代表真人学习效果。要研究真人学习结果，需要另行批准、伦理审查和数据方案。本目录不联系参与者。

## 文件分层和冻结

- `tasks.jsonl` 只有匿名任务 ID 和题面，不带场景标签、答案或评审条件。
- `design.json` 保存匿名题 ID 对应的场景、知识点、平行卷、期次角色。
- `matching.json` 显示每个知识点 X/Y 平行题的映射、作答要求和难度匹配理由。
- `keys.json` 保存正确说明、独立作答依据、允许解释、关键错误、提示边界与重做 ID。
- `protocol.json` 固定条件、时间窗、顺序和计分规则。
- `freeze.json` 记录上述文件 SHA-256。任何题目、答案、设计或协议改动后，旧摘要检查失败。先完成内容审查，再更新冻结清单，禁止看结果后改题。

验证和样题命令：

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:PYTHONUTF8 = '1'
$env:PYTHONPATH = (Get-Location).Path + '\services\coach;' + (Get-Location).Path
python -m experiments.transfer35.cli validate
python -m pytest -q -p no:cacheprovider experiments/transfer35/test_study.py
```

`sample-event.jsonl` 是一行无隐私的合成格式示例。它不代表作答通过。空白人工评审表在 `review-template.csv`。题面中期望的作答证据和答案只存在于独立 key 文件。

## 设计

### 题组

共有9个知识点区块，答辩、论文读图、节拍各3个。每个区块各有X、Y两套平行材料。每套包含前测、练习、次日迁移和一条新题重做，共72条不同题面。主要首次测量是54条，即2套平行卷乘3个阶段乘9个知识点。每次测试阶段各9题，每个场景3题。

每位分到一个平行卷时完成27道主要任务。交叉设计让同一人隔期再做另一套，所以完整两期每人最多54道主要任务，按每题180秒上限计算最多162分钟，分散在不同日期。真实参与者负担较高，当前交付只验证合成数据流程。

平行卷按知识点匹配相同操作和目标：

| 场景 | 三个知识点 |
| --- | --- |
| 答辩 | 变化口径、比较条件、反例与主张 |
| 论文读图 | 坐标与单位、误差与结论、样本组成 |
| 节拍 | 逐拍定位、速度差、动作分离 |

同区块X/Y材料使用相同答题操作、需要写出的信息、条件数量与180秒限制，换了数值、情境和措辞。匹配依据是设计复核，尚未用真人数据校准难度。key 对每题写出正确答案、关键独立证据、受助边界、两个关键错误、重做题和接受的等价解释。重做题也属于同一知识点的新题，不复用原题。

### 条件和顺序

A 条件只在练习阶段首次答题前显示一条过程提示，提示不包含答案。B 条件只显示题面。两个条件答题时间相同，练习后都不显示标准答案。前测与次日迁移阶段两个条件均无提示。

12个合成匿名编号由 seed `350032` 分为 AB 6人、BA 6人。另将XY和YX题册次序在每个AB/BA组各分给3人。第一期使用期次1的平行卷，第二期使用另一个平行卷。默认第一期开始日为2026-01-05，示例可用 `--start-date YYYY-MM-DD` 设为其他本地日期。前测为第1日09:00–10:00，练习为10:00–11:00，迁移为第2日09:00–21:00。第二期从第5日开始，次日测试同样按本地时间。时间必须带UTC+08:00偏移，每题限180秒。

每个参与者会在不同期次接触同一知识点的另一平行卷，四日间隔与卷序平衡降低记题和顺序影响。学习不能洗去，第一期练习也可能影响第二期，AB/BA不能消除这种迁移污染。完整报告按条件、期次、场景和顺序列数，只作描述性对照，不据12人模拟数做因果或显著性结论。

## 记录和计分

每行事件格式如下：

```json
{"event_id":"E-P01-1-T010-1","participant":"P01","period":1,"task_id":"T010","attempt":1,"status":"submitted","assistance":"none","started_at":"2026-01-05T09:20:00+08:00","elapsed_s":95,"answer":"原始作答文字","explanation":"原始依据说明"}
```

原始事件只追加和留存。一个 `event_id` 的 JSON 内容规范化后相同，重发会幂等去重，内容不同会让对应记录作废。不同 ID 占用相同人、期次、题目和尝试号也会使该槽位作废。重做使用新题 ID 且标记尝试。尝试号大于1的记录会保留在事件输入中，不能进入首次分数。

各时间窗须预留完整180秒。例如次日迁移最早可于09:00:00开始，最晚可于20:57:00开始。计时达到180秒须报 `timeout`，未满180秒不可报超时。未参加须无受助、无答案或解释且用时为空。矛盾记录隔离为 `invalid`。

两名评审只拿各自的 `review-a.csv` 与 `review-b.csv`，两个文件的行序不同。每人对正确和关键依据独立填0或1，空白表示未评。若两人任一项不同，裁决员填写 `adjudications.csv` 的结论和理由。缺评保持 pending，冲突未裁决记 disputed，二者都不计独立正确。链接和答案指南单独存放，不应发给评审者。

盲评包从 v2 起每行保留 `sheet_id`。工具用它校验评审席位和数据批次，重复提交同一张表、交换两表或混用不同批次会报错。请用原始事件重新生成旧版盲评包，保留原档，勿手工填补标识。冻结材料仍为 v1。盲号随答卷内容改变，旧裁决无法直接套用到修改后的作答。可先用空裁决表评分，从报告的 `review_conflicts` 提取分歧，再填写裁决表并向新路径输出报告。若修改了评审意见，需重新复核裁决理由。工具只能核对文件，无法核实是否由两位不同的人独立完成。

对一个分配题，首次“独立答对”要求同时满足：

1. 首次有效记录状态为 `submitted`。
2. 该次 `assistance=none`。
3. 两名评审一致判正确且关键依据合格，或有写明理由的裁决。

受助后答对单列 `assisted_correct`，不能算独立答对。重做、重复提交和重复 ID 不增加分子或分母。每个人每期每阶段固定分母9，每个人每期每场景固定分母3。缺记录记 missing，明确未参加记 absent，180秒记 timeout，提交错误或答错记 failed，受助作答分别记 assisted_correct/assisted_incorrect，尚未评完记 pending，意见冲突未裁决记 disputed，非法记录记 invalid。以上均留在分母。受助率的分母也是分配题数。用时只汇总有合法计时的答题事件，超时和缺失不计入平均用时。

失访按人和期次记录。迁移阶段仅有 absent 或 missing 时，`no_transfer_contact=true`。任何有效的迁移作答、失败或超时均说明有接触。仅有迁移重试时也记有接触，首次分子仍不增加。没有有效接触且有可定位到该人期的隔离记录时，此字段为 `null`，汇总单列 `unknown_transfer_contact_periods`。部分缺失留在个人分母和场景报告中。

## 可复跑模拟

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:PYTHONUTF8 = '1'
$env:PYTHONPATH = (Get-Location).Path + '\services\coach;' + (Get-Location).Path
$out = Join-Path (Get-Location) ('experiments/transfer35/demo-' + [guid]::NewGuid().ToString('N'))
python -m experiments.transfer35.cli demo --out $out --allocation-seed 350032 --blind-seed 350033 --start-date 2026-01-05
python -m experiments.transfer35.cli score --events (Join-Path $out 'events.jsonl') --link (Join-Path $out 'blind/review-link.json') --review-a (Join-Path $out 'blind/review-a.csv') --review-b (Join-Path $out 'blind/review-b.csv') --adjudications (Join-Path $out 'blind/adjudications.csv') --out (Join-Path $out 'rescored.json') --allocation-seed 350032
```

模拟每次生成确定的12人、AB/BA分配、两轮记录、盲表和冲突示例。演示文件应保存在该目录下，不纳入 git。典型控制台摘要包含：

```json
{"participants":12,"sequence_counts":{"AB":6,"BA":6},"event_issues":{"duplicate_retransmissions":47,"malformed_json_lines":0},"no_transfer_contact_periods":1,"redo_summary":{"assigned":216,"assisted":21,"outcomes":{"missing":195,"submitted":21}},"retry_summary":{"unique_retry_rows":64,"assisted":64,"outcomes":{"submitted":64}},"review_conflicts":25,"excluded_redo_or_repeat_rows":85}
```

完整报告 `report.json` 包含72行个人/期次/阶段汇总、216行个人/期次/阶段/场景汇总、每期每场景条件分母、AB/BA的次日表现、受助率、用时、失访、独立重做状态、额外尝试和评审冲突。上面的具体数字由固定 seeds 完全通过脚本合成，属于管线试跑结果，不是模型或真人答卷。

按上述种子运行，合成事件共780行，含47次重发。每位评审各收553条，25处分歧全部使用脚本标签裁决。两期迁移独立正确数分别为 A 组29/54、29/54，B 组36/54、20/54。24个人期中有1个未接触，0个接触状态未知。用同一批文件独立重算，`rescored.json` 和 `report.json` 字节一致，都标记为 `synthetic_fixture_only`。从外部事件直接生成的盲评包标为 `offline_unverified`。

## 反例验证

`test_study.py` 覆盖随机顺序均衡、匿名字段隔离、题目冻结、同ID重复幂等、同ID内容冲突、同槽多ID冲突、时间窗和时区、超时、非法数字/文本、评审顺序差异、评审意见冲突与裁决、盲ID和内容篡改、缺失题目分母、受助答对不能算独立，以及重做不会抬高比例。缺评不会自动归为错误或正确，而保留 pending。

## 解释限制

这些计数展示数据管线规则。练习提示中的帮助、评审差异、题目难度与学习次序都可能影响结果。X/Y难度仅有内容设计匹配，尚未实证等值。跨期记忆无法完全消除。模拟的成功率、受助率、时间和失访是可复现的程序输出，不能解释为教育效果或实际用户结果。

冻结材料的 K07 两套迁移题 T016、T017 都在第3拍恢复，K08 两套迁移题 T009、T019 的速度差都为快3 BPM。两期可能复用结论，盲评时需逐题核对依据。若后续另立新版本，应在试跑前拉开对应题的拍位与速度差，并重新冻结。
