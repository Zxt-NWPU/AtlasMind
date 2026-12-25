# 小课恢复与设备核验

## 参考与范围

实际打开了以下公开帮助页面和截图。第三方登录后的交互未在本机复现。

| 来源 | 查看路径与状态 | 本次采用 |
| --- | --- | --- |
| [Duolingo 练习页](https://blog.duolingo.com/guide-to-duolingo-practice-hub/) | 首页底部练习入口，进入错题练习，查看文章中的手机截图 | 保留更多工具里的入口，回到当前原题 |
| [Apple 时钟帮助](https://support.apple.com/en-euro/guide/iphone/iph8241d6b2a/27/ios/27) | 计时器列表，暂停后显示继续 | 暂停与继续分开，读取时不恢复 |
| [Apple 语音备忘录帮助](https://support.apple.com/en-euro/guide/iphone/iph4d2a39a3b/ios) | 录音中暂停、继续同一录音，查看离开后返回的说明 | 返回时重新核对原活动，不创建新题 |

修改范围为小课面板和应用内活动读取。沿用已有节拍器、练习页、两级提示和返回能力。没有接入 OPPO 生产卡片、厂商通道或新权限。

## 字段与行为

| 接口 | 核对与处理 |
| --- | --- |
| `GET /api/coaches/{cid}/resume` | `revision`、`pending`、`exercise`、`lesson_session`。核对 `exercise.id/node` 和小课的 `exercise/node/task/scope/status/turns/actions`，只显示允许的操作 |
| `GET /api/coaches/{cid}/live-activity` | `version/revision/server_ms/state`，活动时另有 `activity/since_ms/expires_ms/round/action`。仅接受版本 1、同一账号和私教、同一版本及问次。使用本机单调时钟限制有效期，拒绝迟到和已结束的状态 |
| `POST /api/coaches/{cid}/turn` | 用户明确开始、暂停、继续或结束才提交 `lesson_action/revision/request_id`，开始另带 `lesson_criterion`。提交前重读原题和允许的操作 |
| `GET /api/coaches/{cid}/turns/{request_id}` | 断线先查原编号。已完成重读结果，尚未执行且版本和原题仍一致时才允许手动重试。冲突时重读并重新选择 |

活动标识及随机路由只保存在当前页面内存中。回到前台时只读刷新活动，点击返回会重新读取活动、续练状态和私教状态。暂停、到期、账号切换、私教删除或活动变化时不会自动恢复或提交。旧原题仍可通过明确的查看入口打开。节拍诊断可从小课面板打开节拍器，关闭后仍回到原题的当前问次和草稿。

## 截图

- [修改前小课面板](mobile/issue16-continuity/before.png)
- [修改后小课面板](mobile/issue16-continuity/after.png)
- [开始后的原题入口](mobile/issue16-continuity/active.png)

截图来自桌面 Chrome 的 390 × 820 视口、隔离账号和临时数据库。前后截图期间其他组也在修改共享界面，聊天背景变化不能全部归因于本组。小课面板调整了单选、焦点和次要操作的样式。

## 复现与结果

在仓库根目录执行

```powershell
$env:PYTHONPATH='services/coach'
$env:PYTHONUTF8='1'
.\.venv\Scripts\python.exe -m pytest -q tests/test_lesson_activity.py tests/test_cross_day.py tests/test_coach_continuity.py
.\.venv\Scripts\python.exe tests/browser_study.py
.\.venv\Scripts\python.exe tests/browser_issue16_continuity.py
.\.venv\Scripts\python.exe tests/browser_issue16_continuity.py --mumu
node --check apps/reference/study.js
git diff --check
```

- 服务端相关单测 31 项通过，有一条测试客户端弃用警告。
- 原小课 Chrome 回归通过。新脚本使用真实临时 FastAPI、SQLite、合成账号和脚本回复，覆盖开始前只读、重复点击、两级提示、暂停、跨日、到期、时钟回拨、版本冲突、编号冲突后刷新、不同账号和删除私教。断线分别模拟提交前和提交后中断，核对同编号回执。迟到活动和同版本过期活动的响应由测试拦截模拟。
- 桌面 Chrome 检查 320、390、432 像素、长中文、125% 字体和 460 像素高视口。键盘高度属于浏览器模拟。节拍诊断经过提示、第二问、草稿、节拍器返回，核对原题和问次。
- MuMu 6.8.23.0 的 Android 15 实例完成 WebView 返回、真实输入法显示、输入、键盘返回、页面返回和原草稿恢复。测试脚本用当前参考壳源码在临时目录构建独立随机包名，连接临时服务。结束后仅卸载该测试包并移除本次反向端口。原有 `dev.atlasmind.internal` 的 `0.13-internal` 未启动、覆盖或重装。仓库参考壳版本为 `0.1-dev`，原安装包不能代表本轮代码。

`--mumu` 需要已启动的 MuMu 实例 0、本机 MuMu 管理器、JDK、Android SDK 36 和构建工具。普通命令不操作设备。MuMu 实例由本轮启动并保持运行。桌面 Chrome 和 MuMu 结果均不代表 OPPO 真机或厂商卡片通过。OPPO 真机、锁屏、分屏、厂商权限与系统卡片仍未验证。录音输入源问题未复测，也未修改原生权限。

## 统一验收补充

本组交付时发现地图 `graphView` 的动画条件只排除了 `review`：缺少 `review`、带 `skill_result.scope=case_only` 的旧记录可能生成 `unlockSpark`。统一收尾已排除 `latest.skill_result`，并在 `tests/browser_map.py` 增加主线通过、复习、旧专项三种动画回归。主线通过仍保留解锁动效，后两者均不触发。最终合并基线及复测见[收尾记录](issue16-final.md)。

本轮未提交或推送。独立分支、提交和 PR 由主对话统一处理。
