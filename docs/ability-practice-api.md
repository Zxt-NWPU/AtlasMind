# 能力练习 API

今日安排、到期复习和有效来信保留旧字段。可执行项附带 `launch`，客户端按该对象启动。显示服务器计算的分钟数，例如菜单仍选 30 分钟，而已确认的限时是 1 分钟。

```json
{
  "coach": "c1",
  "node": "uke_1",
  "revision": 7,
  "minutes": 1,
  "warmup": true,
  "basis": {"reason": "next"},
  "launch": {"kind": "warmup", "node": "uke_1", "minutes": 1, "budget": 30, "day": "2026-12-21", "origin": "today"}
}
```

向 `POST /api/coaches/{cid}/launch` 原样提交 `launch`、`revision`、`request_id`。活动题优先，随后是必要先修、周内重点和到期复习。预算不足时返回可单独做的动作。服务端按账号、版本、在途题、北京时间和先修重算，变动后返回 409。未来日程只展示依据。

| kind | 行为 |
| --- | --- |
| `resume` | 读取原题 |
| `warmup` | 读取单步指令，同路径加 `response` 记录一次试做。保留原题，地图进度保持 |
| `practice` | 打开当前或已排定的并行练习 |
| `review` | 给已通过节点开始独立复练 |
| `lesson` | 返回可查看的节点 |
| `letter` | 使用当前来信的 `letter_id` 打开冻结问题 |

热身读取、原题读取、日程和站内投递均走本地逻辑。冻结来信仍支持原 `turn` 接口。客户端可通过来信历史的 `replyable`、`answerable` 决定操作，存在 `node` 时可在地图定位。

## 临时提议

`history[].adjustment_offers` 是可分别确认的候选。旧 `adjustment_offer` 保留首项预览。

```json
{"id":"turn7","kind":"minutes","minutes":1,"status":"confirmable","applies_to":"account_today","starts_on":"2026-12-21","ends_on":"2026-12-21"}
```

只对 `confirmable` 显示确认，只对生效的 `confirmed` 显示撤销。范围、时窗变化或同类候选被替代时显示 `expired`，已撤销显示 `revoked`。确认和撤销使用既有 `/adjustment` 及最新私教版本，其中 `offer` 或 `undo` 取候选 ID。

日期均为北京时间。限时作用于账号的今日安排，多位私教均有限时时取最短。周内重点及单次来信只作用于提出它的私教。同一私教同类调整替换旧项。一次来信可使用明确的明日时刻，原每周约定继续保留。

## 作答来源与更正

- `GET /api/coaches/{cid}/evidence?limit=20&before=...` 返回短列表和继续读取用的 `before`。每项包含原 turn 的 `source`、节点、scope、时间、判定和分项。用 `GET /api/coaches/{cid}/evidence/{source}` 打开原题、原答和反馈。
- `POST /api/coaches/{cid}/evidence/{source}` 接收 `{"revision":7,"action":"correct","criterion":0,"note":"我说的是另一件事"}` 或 `{"revision":7,"action":"withdraw"}`。不传分项时作用于整次作答。
- 更正文字作为用户说明随原件保留。受影响判断退出教学上下文和任务依据，对应来信失效。原答仍可回看；再次验证由新作答提供。

## 实战与两稿对照

对话可给出 `history[].project_offer`。小禾、答辩和读图的完整练习均可提议 2–4 个同私教节点。开始时传 `POST /api/coaches/{cid}/projects` 和 `{"revision":7,"offer":"r6","request_id":"start_project"}`。有前置缺口时返回 `detail.prerequisites`，可定位原节点。保留进行中的普通题。

在 `POST /api/coaches/{cid}/projects/{project}` 提交私教 `revision`、实战 `version`、`request_id`、`action`、`text`、可选 `helped` 和当前原稿 `parent`。操作包括保存 `draft`、`submit`、`transfer` 和 `archive`。

```json
{"revision":10,"version":2,"request_id":"draft2","action":"submit","parent":"draft1","text":"借书新生找不到入口。六人各做一次，未比较熟练程度。","materials":[{"turn":"r5","index":0}]}
```

材料引用复用同私教已有的上传记录，支持正文摘录、转写和已有音视频观察。列表只返稿号、父版本、帮助和状态。详情可读原文与原反馈。评语引用必须逐字落在本稿或指定材料中。自述与转写只能支撑内容判断。

向 `GET /api/coaches/{cid}/projects/{project}/compare?left=draft1&right=draft2` 读取共同标准的证据与判断。原情境独立满足后，服务端保留模型提出的一项不同情境问题。用户通过 `transfer` 提交独立作答。改图后旧稿仍可读，`valid:false` 的成果需重新提议。实战不写普通节点的通过记录。

## 周计划与断线恢复

- `GET /api/week?minutes=10` 给出到北京时间本周日为止的 `today`、已知复习 `known`、被延后的到期项 `deferred` 和待复验的作品 `project_reviews`。未来练习完成后的复习日期等实际作答再排。
- 对话断线时读 `GET /api/coaches/{cid}/turns/{request_id}`。实战提交读 `GET /api/coaches/{cid}/projects/{project}/requests/{request_id}`。状态有 `completed`、`running`、`unknown`、`absent`。已完成时重读原始结果，执行中等待，结果不明时保留草稿并由用户决定后续。服务器不自动重发。
- `GET /api/device-reminders` 给登录账号返回设备同步标识及下一次约定的 coach、版本和毫秒时间戳。站内信与设备本地提醒独立。关闭约定后，下次同步会取消该设备尚未触发的本地提醒。
