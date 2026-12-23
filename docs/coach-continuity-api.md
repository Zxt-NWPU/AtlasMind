# 私教练习与来信 API

## 练习依据

`GET /api/today?minutes=10` 和 `GET /api/reviews` 保留数组和现有字段。单项增加可选的 `basis`。

```json
{
  "coach": "demo-pitch",
  "node": "pitch_1",
  "basis": {
    "reason": "repeat_gap",
    "source": "r2",
    "criterion": "描述可观察的困难",
    "count": 2
  }
}
```

| reason | 何时使用 |
| --- | --- |
| `resume` | 有进行中的原题 |
| `repeat_gap` | 同一标准至少两次未满足 |
| `assisted` | 最近借助提示或协助 |
| `due` | 有当日或未来的复习安排 |
| `next` | 当前可开始的下一步，包括必要补练 |

缺少有效作答时省略 `source`。没有分项时省略 `criterion` 和 `count`。用返回项的 `coach` 打开同一私教，按 `source` 在 `GET /api/coaches/{cid}` 的 `history` 中定位作答。没有 `source` 时省略回看入口。列表只给标准短句及次数。

同一私教、节点和 scope 内，优先按教案声明的标准 ID 或原题标准对应关系累计。新题用 `exercise.criterion_ids` 与验收标准逐项对应，未知项用 `null`。无明确映射的改写分别保留。部分通过仅在本项有独立达标证据时关闭本项。若其他明确标准仍有验收缺口，这次作答记为复练，节点保持原进度。一天内多次通过不增加间隔阶段。

## 临时调整

对话可以返回 `history[].adjustment_offer`。显示服务端提供的生效日期、时间和节点，等用户确认后再保存。

```json
{"kind":"minutes","minutes":5,"starts_on":"2026-12-21","ends_on":"2026-12-21"}
```

`focus` 有 `node` 和 `title`，生效到本周日。先保留手上的题，再按依赖选择目前可练的一步。今日安排附带 `practice_node` 时，点开始发送 `command:"interview"` 及原 `practice_node`，沿用该项的版本。它表示一条满足依赖的并行路线。`reminder` 有 `clock`，将下一次提醒推到明天的约定时刻。日期均为北京时间。每周约定仍通过原 `routine` 路径确认。

向 `POST /api/coaches/{cid}/adjustment` 提交 `{"revision":1,"offer":"r0"}` 确认该轮提议，或提交 `{"revision":2,"undo":"r0"}` 撤销某项调整。客户端从私教状态的 `adjustments` 读取当前生效项。过期、失效或被新安排替代的项不会进入计划。撤销后重新计算计划。

`minutes` 在生效日给账号的今日安排设置上限，只选一个动作。当天多个教练均有上限时取最小值。临时安排的对话入口会直接识别常见的一句话请求。节点不明确时请用户从路线指明练习。单次推迟沿用该私教已约定的时刻。

## 私教来信

- 旧端继续使用 `GET /api/letters` 获取有效未读来信。
- `GET /api/coaches/{cid}/letters` 可回看最近的信，只有 `answerable:true` 的信显示答题入口。
- 直接回复指定来信时，向原 `turn` 路径提交 `command:"talk"` 和 `reply_letter_id`。旧端普通会话继续传入最近有效来信上下文。
- “回答这道题”沿用 `command:"interview"` 和 `letter_id`，加载发信时冻结的问题及标准。提交仍使用新的 `exercise_id`。过期或已打开作答的来信无法再次开启。重新获取私教可恢复进行中的题。
- `turn` 沿用原 `request_id` 和 `revision`。断线时优先重读私教状态。重复传相同的已成功请求会返回状态，过期版本或冲突编号返回 409。

已完成当天独立练习时暂停本教练的提醒。仍启用的约定可以在往后的到期日复习已通过节点。重订或关闭约定、删除私教会关闭原来信题的作答入口。恢复私教可回看来信。调度按北京时间和私教去重，停机期间的旧日期不补发。

升级前已发出、缺少冻结标准的题目按历史信回看。
