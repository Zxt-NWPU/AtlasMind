# Issue 17 · 地图入口与续学

## 开工参考与范围

2026-12-26 实际打开 [Gemini Notebook 思维导图帮助](https://support.google.com/gemininotebook/answer/16212283)、[Google Maps Go 操作](https://support.google.com/maps/answer/7566112)、[Duolingo 课程回看](https://blog.duolingo.com/how-to-review-lessons-on-duolingo/)和 [Android 深链接说明](https://developer.android.com/training/app-links)。

| 操作 | 查看状态和路径 | 取舍 |
| --- | --- | --- |
| 从对话查看节点 | Gemini Notebook 帮助的对话 → 导图 → 选节点提问。帮助注明移动应用暂不支持导图 | 选中只预览，明确提问才填草稿 |
| 移动地图定位 | Maps Go 帮助的搜索 → 点地图地点 → 底部详情，单指移动、双指缩放、位置按钮回定位 | 保留原地图视口与两级返回，定位不改变进度 |
| 回看与链接 | Duolingo 帮助的当前单元 → 已完成与后续；Android 文档说明链接可直达内容 | 用真实私教、节点和版本核对，过期提供重新定位 |

以上为公开帮助页面，未登录第三方或操作真机。仅借鉴交互，不复制素材。

补充核对 [ChatGPT 手机经典版帮助](https://help.openai.com/en/articles/8142208-using-the-chatgpt-mobile-app-classic-experience)的侧栏 → 最近会话 → 重新打开，以及切换前保存草稿的提醒。采用原会话上下文保留和账号校验。Google Maps Go 帮助的地图探索段明确说明单指移动、双指缩放及当前位置按钮。Duolingo 的练习页截图展示错题列表与进入练习的状态。以上依据为公开说明与截图。

最小改动范围为 `map.js` 的状态兼容、进入/返回、提问、练习与暂跳入口，`app.js` 返回与链接生命周期，`studio.js` 回看来源，`rhythm.js` 来信/复习返回，`progress.js` 任务入口，`study.js`、`lesson-notice.js` 的必要生命周期保护，以及 `index.html` 资源引用。保留 B 组的图布局与手势、A 组的详情和现有小课协议。页面来源优先保留原 DOM，保存表单、附件、引用、滚动和筛选。地图返回恢复原来源，详情关闭仍留在地图。

链接约定为本页 `#map` 加 `coach`、`node`、`scope` 查询参数。仅已登录账号可读取，服务端校验私教归属与节点范围。链接不含题目、答案或凭证。旧链接缺少范围时不猜测节点版本，提供查看该私教当前地图的明确操作。

开工前桌面 Chrome 390 × 820 的同一合成数据截图为[原会话](mobile/issue17-navigation/before-chat.png)和[原地图](mobile/issue17-navigation/before-map.png)。地图离开去练习或提问时，保留地图 DOM、来源 DOM 和各自滚动位置，返回先回地图再回来源。跨私教进入只读核对后切换，退出登录时清除返回上下文。无新增地图视口接口，复用现有 DOM 与 B 组绑定的视口。

## 本组实现

| 验收内容 | 实现与边界 |
| --- | --- |
| 聊天、成长、来信、复习、小课、练习进入 | `mapLink`、`mapCoachLink`、`practiceMapLink` 和 `mapReadEntry` 使用私教及节点 ID。带范围的记录核对服务端 `scopes`。成长路线可直接打开该私教当前地图 |
| 原处返回 | `mountMap` 保存原 DOM、滚动、焦点、会话状态、引用和附件。显式离开地图时 `mapCommit` 保存视口与选中项，`mapReturnToMap` 先回地图，`mapBack` 再回原页。支持页头、浏览器返回和 `backInAtlas` |
| 失效和竞态 | 进入前核对账号、页面代次及范围。旧节点提供查看当前地图的入口。操作前 `mapActionReady` 再读版本，变化时先展示新地图。读取失败保留原页面。切换私教、回首页和退出时清理上下文 |
| 提问与练习 | `askNode` 只写当前节点的可编辑草稿，保留原文字和附件。草稿附带真实节点 ID 和范围，用户点击发送后才调用对话。暂跳先确认，撤销沿用原 `act` 请求及回执流程 |
| 资源与通知 | `index.html` 加载 A 组的 `map-detail.css`。小课面板返回后仍能操作。系统续练通知在地图上下文中提示先返回，避免覆盖原题 |

实际修改为 `apps/reference/map.js`、`app.js`、`studio.js`、`rhythm.js`、`study.js`、`lesson-notice.js`、`index.html`，以及独立导航测试与本文。图布局、手势和图标由 B 组维护，底部详情由 A 组维护。视觉补充约束见[节点视觉说明](issue17-node-visuals.md)和[设计配置](design/issue17-skill-tree-dna.json)。

### 两级返回

| 局部图 | 全图 |
| --- | --- |
| 原会话或原记录 → 当前节点局部图 → 节点详情 | 原页面 → 全图 → 选中节点 → 节点详情 |
| 关闭详情回局部图，返回回原页 | 关闭详情回全图，定位当前后仍可返回原页 |
| 从地图提问或练习 → 返回地图 → 返回原页 | 地图保留缩放、选中和模式，原页保留筛选、滚动和草稿 |

### 复现步骤

1. 打开私教对话，填写草稿，引用一条消息，并通过更多工具选择合成附件。
2. 点击知识地图，搜索节点，点搜索结果，打开节点详情，关闭详情，返回原对话。共 6 步，含搜索输入。
3. 从原对话再次进入地图，定位当前，放大，点击就此节点提问。检查草稿包含原文字，附件及引用仍在。
4. 使用页头或 `backInAtlas()` 返回地图，再返回原对话。原题、草稿和地图选中项保留。小课面板、成长足迹、来信更多、复习日程可按相同路径返回。

### 证据

同一合成账号和路线，桌面 Chrome 390 × 820，低动效模式。以下图片和视频不含真实用户数据。

- 修改前[会话](mobile/issue17-navigation/before-chat.png)与[地图](mobile/issue17-navigation/before-map.png)
- 修改后[会话](mobile/issue17-navigation/after-chat.png)与[地图](mobile/issue17-navigation/after-map.png)
- [关键操作录屏](mobile/issue17-navigation/navigation.webm)包含进入地图、搜索、选中、详情、关闭和返回

### 接口与旧数据

现有接口提供 `coach`、`node`、`revision` 和 `scopes` 等字段。旧记录若没有 `scope`，无法证明它与当前节点属于同一版本，页面只提供“查看当前节点”，并在读取时核对当前版本。若连节点 ID 都缺失，保留原记录，不按标题猜测。旧数据可用的最小补充示例见下方，范围值需由服务端依据原记录确定，不能由客户端生成。

```json
{"coach":"c1","node":"n1","revision":7,"scope":"服务端保存的节点范围"}
```

当前服务端无需新增地图请求或模型调用。无法为旧历史可靠还原范围的记录继续按旧数据展示。

## 测试与环境

Windows 10.0.26300.10251、Python 3.13.14、Node 24.13.0、桌面 Chrome 159.0.8154.113。Playwright 启动独立 Chrome 上下文，服务使用临时端口、临时 SQLite 和合成账号。测试脚本仅在显式准备原题时调用脚本模型。浏览地图时检查无写请求及无模型调用。

在仓库根目录执行以下命令。

```powershell
$env:PYTHONPATH='services/coach'
.\.venv\Scripts\python.exe tests/browser_issue17_navigation.py --evidence
.\.venv\Scripts\python.exe tests/browser_map.py
.\.venv\Scripts\python.exe tests/browser_study.py
```

三项均通过。导航用例覆盖原会话及附件和引用、原消息定位、小课面板、来信、复习日程、成长足迹、练习原题与草稿。覆盖重复进入、浏览器返回、Android 返回桥接函数、旧节点失效、读取失败后重试、跨账号拒绝、慢响应乱序以及暂跳确认和撤销。暂跳和撤销核对实际请求及不同请求编号。地图浏览与返回检查无写请求。

导航用例在 320、360、390、432 CSS 像素及 125% 浏览器字号下检查横向溢出和控件尺寸。长中文草稿下检查发送按钮位于视口内。500 像素高视口用于模拟较小可视区。实际软键盘、系统字体、录音设备和 OPPO 真机未测。地图双指手势由地图专项用例模拟触摸事件验证，无法替代真机手感。

页面内往返保留选中的文件、引用与视口。硬刷新后的深链接会重新核对地图，原来源 DOM、临时选中文件和引用无法跨刷新恢复。聊天和练习文字草稿沿用现有会话暂存。需要跨刷新保留文件时应另行确定本地存储和清理规则。

`tests/browser_issue16_continuity.py` 通过。为保留仓库已有截图，运行时用临时目录接收该脚本的两张截图，再由 `runpy.run_path('tests/browser_issue16_continuity.py', run_name='__main__')` 执行原脚本。未运行 `--mumu`。

`node --check` 已检查本组修改的六个 JS 文件，均通过。`git diff --check` 通过。

初次回归发现快速返回后浏览器历史事件可能重新打开地图。现等待对应历史事件完成，补充返回和连续进入测试。旧的地图测试在刷新后只等待首页，地图深链接现在会恢复地图。地图组已补充对应断言。屏幕录制使用 Chrome CDP 和本机 ffmpeg。若无 ffmpeg，可省略 `--evidence`，导航断言仍会运行。

## 待提交内容与拟回复

待统一提交的本组文件为 `apps/reference/map.js` 的入口与返回段、`app.js`、`studio.js`、`rhythm.js`、`study.js`、`lesson-notice.js`、`index.html` 的样式引用、`tests/browser_issue17_navigation.py`、本文和 `docs/mobile/issue17-navigation/`。同一 `map.js` 中图布局和手势段由地图组维护。未创建分支、提交、推送或 PR。

Issue 中的 `feat/map-redesign` 到 `main` 分支与 PR 流程留待用户统一处理。本组仅交付当前工作树。

拟 Issue 回复

> 地图入口已按私教、节点和范围核对。聊天、成长、来信、复习、小课及练习可回到原页面。地图详情关闭回地图，地图返回回来源。过期节点提供当前地图入口，失败读取可重试。导航隔离测试及指定桌面 Chrome 回归通过。OPPO 真机、系统大字和真实软键盘待设备验证。

拟 PR 摘要

> 保留地图与来源页面的状态，补齐深链接、版本校验、跨账号隔离和返回恢复。附合成数据前后截图与操作录屏。测试使用临时数据库及脚本模型。旧记录缺少范围时只定位当前节点，无法证明历史版本。未提交本地数据库或真实用户资料。
