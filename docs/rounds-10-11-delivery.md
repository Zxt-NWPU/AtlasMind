# 第十、十一轮私教功能收尾与验收

日期：2026-12-24。依据 [Issue #9](https://github.com/Zxt-NWPU/AtlasMind/issues/9)、[01:13 邮件对应评论](https://github.com/Zxt-NWPU/AtlasMind/issues/9#issuecomment-8001681618)、[13:33 邮件对应评论](https://github.com/Zxt-NWPU/AtlasMind/issues/9#issuecomment-8022105269) 和 [Issue #14](https://github.com/Zxt-NWPU/AtlasMind/issues/14)。

本轮保留松绿暖白、小头像、集中消息菜单、知识地图、固定内容重练和两级提示。新增功能复用正式首页，测试用的隔离联调页仅用于核对协议。

## 完成的功能

| 要求 | 实际入口与行为 | 代码 |
| --- | --- | --- |
| 逐项确认与撤销 | 原消息的「查看调整」打开该消息的候选详情；限时、重点、来信分别确认，后续操作使用最新版本。可返回同一原消息撤销 | `adaptive.js`、`history.js` |
| 预算与实际用时分开 | 成长页保留 5、10、20、30 分钟菜单；已确认一分钟时，显示并读写服务器原样返回的 `launch`，保留正在做的原题 | `progress.js`、`launch.js` |
| 六类启动响应 | 按 `response_type` 区分会话与动作；热身用 `prompt`，教案直接用返回的 `lesson`，续题核对原题身份 | `launch.js` |
| 小课暂停与续练 | 私教会话「＋ → 小课续练」选择一项标准，开始、暂停、继续、结束；结束题 A 后可暂停题 B，刷新后仍继续 B 的原题、步骤和提示 | `study.js`、服务端 `study_session.py` |
| 实战作品与复验 | 原消息的实战提议进入详情；缺先修时查看地图并返回同一提议；保存原稿、修订两稿、比较、准备复验题、独立作答 | `projects.js`、`practice.js`、`map.js` |
| 缺复验题待办 | 复习日程和会话续练读取真实 `/week`、`/resume` 的 `project_pending`。打开只读，点「准备复验题」才写入；成功后同稿进入复验并退出缺题待办 | `projects.js`、`history.js`、服务端 `projects.py` |
| 证据权限与原作 | 消息菜单查看作答依据，支持分项更正和撤回；旧原作仍能主动回看，但失效证据不再用于当前引用或改善证明 | `projects.js`、`progress.js`、`studio.js` |
| 历史分页 | 会话默认展示最近 20 条，读取更早记录保留滚动锚点；按稳定消息 ID 定位引用、重练和原消息入口 | `history.js`、`rhythm.js` |
| 失败请求恢复 | 对话、调整、启动、作品操作保存同一请求编号；断网后先查回执。执行中或结果不明时不自动重发，草稿与附件保留 | `history.js`、`launch.js`、`study.js`、`projects.js` |
| 来信分流 | 「回复」和「回答这道题」按 `replyable`、`answerable` 独立判断；过期来信只读，节点定位兼容旧字段 | `rhythm.js` |

## 本次发现并修复的缺口

- 合入远端 `codex/lesson-recovery` 的服务提交 `02d33f7`，补上真实复验待办及题 A、B 的续练绑定；最终回归直接验证新接口，不再向正式接口响应注入 `project_pending`。
- 小课操作成功或通过回执恢复成功后同步当前会话版本，避免关闭详情后用旧版本继续作答。
- 创建实战已成功但响应丢失时，重新读取仍回到同一个提议和作品，避免重复创建。
- 为无响应的接口请求设置有限等待，超时后进入原有同编号回执检查；退出账号中止请求并清理对应草稿缓存。
- 修正来信回归中的旧提示文案断言，保留 409 后重读版本及单次提交检查。
- 地图往返用例先等待对应私教的来信权限响应，再按稳定来信 ID 操作，修复异步刷新替换旧节点导致的偶发测试失败；草稿、附件、滚动及返回断言保留。

## 验证

所有功能测试使用临时 SQLite、合成账号和脚本模型；没有访问真实用户数据或调用付费模型。浏览器使用桌面 Chrome。

| 检查 | 最终结果 |
| --- | --- |
| `python -m pytest -q` | 197 通过；1 条 Starlette/httpx 依赖弃用提示 |
| 十套浏览器脚本 | 全部通过；包含正式页面控件、真实临时 API 及同编号回执核对 |
| 前端 JavaScript 语法、补丁空白检查 | `node --check` 全部通过；`git diff --check` 通过 |
| 旧数据库升级、回退、重启 | `legacy_roundtrip.py` 对 `b07c08a` 基线的 seed、upgrade、rollback、restart 四阶段均通过 |

浏览器脚本分别为 `browser_flow.py`、`browser_map.py`、`browser_today.py`、`browser_today_launch.py`、`browser_mail_launch.py`、`browser_adjustment_offers.py`、`browser_integration.py`、`browser_study.py`、`browser_projects_evidence.py`、`browser_history_recovery.py`。新功能专项测试涵盖 320、360、390、432 像素宽度及大字号；请求失败测试涵盖失败前后提交、回执、冲突与草稿恢复。

PowerShell 在仓库根目录复现：

```powershell
$env:PYTHONPATH = 'services/coach'
$env:PYTHONUTF8 = '1'
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe tests/browser_study.py
.\.venv\Scripts\python.exe tests/browser_projects_evidence.py
.\.venv\Scripts\python.exe tests/browser_history_recovery.py
```

## 验证边界

- 历史只对聊天可见区分页。为兼容原地图、对照、消息引用等模块，当前仍读取包含全量历史的 `/coaches/{cid}`；没有宣称减少该接口的传输量。
- 未做 OPPO/ColorOS 真机、系统键盘、原生相机与麦克风权限验收；已有 Android 提醒修正保留，本轮未构建或安装 APK。
- 脚本模型验证的是功能和数据一致性，真实模型生成质量与真实网络下的长时间运行仍需后续实测。
