# Issue 17 邮件补充 · 节点详情

基线 `6fa9b95`，保留已有工作树的地图与导航改动。本组负责节点详情及其专用样式和测试。仅局部修改 `practice.js` 的详情段，不改地图画布、导航、全站样式或服务端。

## 开工前参考与范围

2026-12-26 实际打开以下公开帮助。未登录第三方账号，也未测其设备上的动画时长。

| 来源 | 路径与实际所见 | 取舍 |
| --- | --- | --- |
| [Google 地图 Android 导航帮助](https://support.google.com/maps/answer/3273406?co=GENIE.Platform%3DAndroid&hl=en) | 地点 → 选择地点 → 底部开始。帮助中可见上滑展开信息卡、下滑隐藏的说明。 | 保留底部独立滚动与关闭，目标和操作先出现，资料按需展开。 |
| [Apple 面板规范](https://developer.apple.com/design/human-interface-guidelines/sheets.md) | 打开面板规范的文本版，查看关闭、取消、可展开面板和滚动章节。网页图形交互未实机核验。 | 单一面板承载当前任务，关闭可随时执行，焦点返回入口。 |
| [Android 动画指南](https://developer.android.com/develop/ui/compose/animation/quick-guide) | 查看内容尺寸变化示例及透明度对可访问性的说明。未发现指定本项目时长的依据。 | 以内容变化呈现展开，确保减少动态时内容立即可达。 |

现有详情面板明确关闭了动画。通用面板的项目基线为 240ms，本组节点面板试用 288ms。手动 `stillMap` 与系统减少动态均应立即到位。先保存合成数据的原页面截图，再修改详情。截图与实测结果在下文补充。

计划删除重复的记录摘要和状态说明，保留节点目标、时长、关键状态、缺失先修数量、主操作、风险确认。步骤和标准、先修、资料笔记、真实历史、其他动作保持可展开。只查看不发送请求，询问进入可编辑草稿，原题与附件保持。涉及 `lessonSteps`、`nodeLesson` 和相邻详情辅助函数，新增或调整内容仅限本组选择器。

修改前已用独立临时数据库和合成私教实际截图，Chrome 桌面移动视口 320×820、390×820。长标题使用 320×700 和 125% 浏览器字号模拟。参考截图位于 [邮件证据目录](mobile/issue17-mail-details/)。

| 页面 | 修改前证据 |
| --- | --- |
| 正常详情 | [320](mobile/issue17-mail-details/before-320.png)、[390](mobile/issue17-mail-details/before-390.png) |
| 长标题 | [320 与 125% 字号](mobile/issue17-mail-details/before-long-320-125.png) |
| 先修、资料与历史 | [先修](mobile/issue17-mail-details/before-prerequisites.png)、[资料](mobile/issue17-mail-details/before-materials.png)、[历史](mobile/issue17-mail-details/before-history.png) |
| 缺练法、旧版、过期 | [暂无练法](mobile/issue17-mail-details/before-no-lesson.png)、[旧记录](mobile/issue17-mail-details/before-old-history.png)、[状态变化](mobile/issue17-mail-details/before-stale.png) |

## 已完成的调整

`practice.js` 的 `lessonSteps` 为节点详情使用普通列表呈现达标标准，避免把标准画成已完成的勾选。其他入口保持原有呈现。`nodeLesson` 将缺失先修数量合并到状态行，显示暂无练法、范围未确认和原题未结束等必要状态。历史行删除重复的点评摘录，保留原记录入口、旧版与撤回标记，完整内容可打开查看。缺少旧节点先修字段时显示“先修待确认”，不会推断为已解锁。

目标和唯一主操作保持可见。步骤、标准、先修、资料、笔记、历史及其他操作默认折叠。暂跳确认、问私教草稿、原题及附件的现有流程保持可用。节点详情沿用白底、深灰正文和浅灰分隔，按钮至少 44px，长文字允许换行。

| 变化 | 原时长 | 当前时长与处理 |
| --- | --- | --- |
| 节点面板展开 | 专用样式关闭动画，通用面板为 240ms | 以通用面板为基线，240 × 1.2 = 288ms。只移动 16px，文字始终可见。 |
| 详情分区展开和收起 | 浏览器原生即时切换 | 支持内容尺寸插值的 Chrome 使用 288ms。其他浏览器保留原生即时切换。 |
| 关闭、切换节点 | 即时移除 | 仍即时处理。新面板独立创建，无延迟回调。 |
| 系统减少动态或手动暂停 | 即时 | 保持即时，切换时移除过渡，内容和按钮直接可用。 |

相关文件为 [详情逻辑](../apps/reference/practice.js)、[专用样式](../apps/reference/map-detail.css)和[隔离测试](../tests/browser_issue17_details.py)。

## 修改后证据

同一合成私教、同一节点与视口。地图背景可能随共享工作树中的地图调整变化。

| 页面 | 修改后证据 |
| --- | --- |
| 正常详情 | [320](mobile/issue17-mail-details/after-320.png)、[390](mobile/issue17-mail-details/after-390.png) |
| 长标题 | [320 与 125% 字号](mobile/issue17-mail-details/after-long-320-125.png) |
| 先修、资料与历史 | [先修](mobile/issue17-mail-details/after-prerequisites.png)、[资料](mobile/issue17-mail-details/after-materials.png)、[历史](mobile/issue17-mail-details/after-history.png) |
| 缺练法、旧版、过期 | [暂无练法](mobile/issue17-mail-details/after-no-lesson.png)、[旧记录](mobile/issue17-mail-details/after-old-history.png)、[状态变化](mobile/issue17-mail-details/after-stale.png) |
| 录屏 | [面板展开、先修开合、切换节点与关闭](mobile/issue17-mail-details/detail-motion.webm)，Chrome 视口录制，390×820，20 帧每秒，约 12.5 秒。 |

## 复现与验收

1. 在仓库根目录设置 `$env:PYTHONPATH='services/coach'` 和 `$env:PYTHONUTF8='1'`。
2. 执行 `.\.venv\Scripts\python.exe tests/browser_issue17_details.py`。脚本启动临时 SQLite、合成私教和独立 Chrome，模型替身阻止预览调用。
3. 执行 `.\.venv\Scripts\python.exe tests/browser_issue17_details.py --mail-after` 保存修改后截图及录屏。录屏需要本机 `ffmpeg`。
4. 执行 `.\.venv\Scripts\python.exe tests/browser_map.py` 与 `.\.venv\Scripts\python.exe tests/browser_issue17_navigation.py` 回归地图和导航。执行 `node --check apps/reference/practice.js` 和 `git diff --check` 核查语法与补丁。

手动复现从地图开始，选择节点并点详情。展开先修后收起，重新展开并点前置节点，再关闭，共 7 次点击。选择已通过节点、点详情、展开练习与对话并点原记录，共 4 次点击。回到地图打开无练法节点，在其他操作中可主动请求补全。查看、展开和关闭不会提交练习。

本轮详情回归通过。Chrome 实测面板动画配置 288ms，检查时距结束约 245–275ms，分区展开采样得到 24 个不同尺寸。测试覆盖系统减少动态、手动暂停、开合中断、滚动、切换节点、五态、多先修、旧字段、撤回历史、原题与附件、离线与版本变化，以及 320/360/390/432px 和 125% 浏览器字号。键盘焦点、Escape 和关闭后焦点恢复通过。

地图回归首次在旧的断网提示文字断言处失败。共享测试随后更新为现有恢复提示并核对重读按钮，重新运行通过。详情测试曾因点击后立即操作正在刷新中的旧面板失败，现等待旧面板移除后核对新面板，重新运行通过。导航回归通过。

## 接口与未测项

当前合成用例未发现新版服务端新增字段缺口。旧记录可能缺少 `requires`、`lesson` 或 `scopes`，页面显示待确认或暂无练法并保留读取入口。已知无先修时最小节点示例为 `{"id":"n5","title":"核对基准","requires":[]}`。具备练法时附 `{"lesson":{"objective":"说明基准","steps":["核对样本"],"criteria":["指出基准"],"minutes":5}}`，并由路线响应提供真实 `revision` 与 `scopes`。

使用桌面 Chrome 移动视口和浏览器字号模拟，未测 OPPO 真机、系统输入法、触屏设备性能或真实模型。长标题在窄屏需滚动到主操作，测试已核对可达性。其他浏览器缺少尺寸插值时展开即时完成。

## 待发 Issue / PR 草稿

节点详情已按邮件要求整理。面板使用 288ms 展开，减少动态和手动暂停时立即显示。历史列表移除重复点评，保留原文入口和版本状态，旧节点缺少先修时显示待确认。附件中包含 320/390px 前后截图、长中文截图和面板录屏。隔离 Chrome 详情、地图和导航回归结果见本报告。待补真实 OPPO 设备、输入法和触屏性能验收。请由主对话统一处理提交与 PR。
