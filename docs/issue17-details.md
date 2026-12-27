# 节点详情与学习动作

## 开工前参考与范围

2026-12-25 实际打开公开帮助及截图。未登录第三方账号，未复制外部素材。

| 来源 | 查看路径与状态 | 采用的交互 |
| --- | --- | --- |
| [Gemini Notebook 思维导图帮助](https://support.google.com/gemininotebook/answer/16212283?hl=en) | 查看展开、收起、选择节点提问与滚动缩放的说明。帮助页注明手机应用暂不支持该功能，未在登录账号内实测 | 节点预览与主动提问分开，提问先进入可编辑草稿 |
| [Duolingo 路径说明](https://blog.duolingo.com/new-duolingo-home-screen-design/) | 打开旧树与新路径、单元指南入口两张公开截图，查看学习步骤及资料入口 | 目标和一个下一步优先，资料按需展开，保留完整依赖 |
| [Google 地图导航帮助](https://support.google.com/maps/answer/3273406?co=GENIE.Platform%3DAndroid&hl=en) | 查看 Android 选择地点、底部开始、信息卡上滑展开与下滑收起的步骤 | 底部详情独立滚动，关闭回到地图，开始操作明确确认 |
| [Material 底部面板](https://m3.material.io/components/bottom-sheets/overview) | 搜索结果展示标准与模态面板，直接打开网页需要 JavaScript，未看到完整交互 | 沿用现有模态面板和关闭入口，减少叠卡 |

计划只改 `practice.js` 的 `lessonSteps`、`nodeLesson`、`nodeGapEvidence`、`enrichNode`、`visitTurn`、`workNode` 及相邻辅助函数，新增 `map-detail.css`。共享文件不改其他练习流程。由 C 组在 `index.html` 加载专用样式。

手机详情草图如下。

```text
关闭                 节点详情
状态 · 时长
节点名称
学习目标
主操作
步骤与标准        展开
先修与资料        展开
真实练习记录      展开
```

## 设计与实现

补充视觉要求见 [节点视觉规范](issue17-node-visuals.md)与 [Design DNA](design/issue17-skill-tree-dna.json)。详情沿用白底、深灰文字、浅灰分隔，不增加地图图标和装饰。圆形内容符号及状态角标由地图绘制。

| 验收项 | 当前实现 |
| --- | --- |
| 五态和主操作 | `nodeDetailState`、`nodeDetailMain` 从路线、当前节点、已通过、暂跳及真实先修计算状态。正在练优先继续原题，其他题占用时只引导回原题。待解锁可逐项查看先修。已通过复习保留 `review_node`。 |
| 详情与展开 | `nodeLesson` 先显示状态、时长、目标和一个主操作。步骤、标准、先修、资料、笔记、真实历史和其他操作按需展开。空步骤及无依据资料不显示。 |
| 真实记录 | 按私教当前状态和节点 ID 找记录，资料仅取同一范围。旧范围明确标记，固定练习标出用途及范围未知，不作为主线依据。点击记录按 ID 经 `historyReveal` 打开原消息。 |
| 草稿和返回 | `askNode` 打开可编辑草稿，查看不会发送。显式操作复用 `mapCommit`、`chat`、`exercise`。保留原题、答案和当前会话附件。暂跳仍经 `confirmMapSkip` 确认。 |
| 陈旧与断网 | `nodeDetailValid` 核对账号、私教、版本、范围和面板。操作前由 `nodeDetailReady` 重读，版本变化时要求重新选择。节点移除时返回更新后的地图。离线可查看已加载的历史和原题。补全练法须主动点击，失败后先读取，不自动重发。 |
| 无障碍 | `map-detail.css` 仅作用于节点详情；按钮和展开行至少 44px，支持长中文折行、独立滚动、键盘焦点、Escape 和关闭后恢复焦点。 |

修改范围为 [practice.js](../apps/reference/practice.js) 的节点详情段、[map-detail.css](../apps/reference/map-detail.css)、[独立浏览器测试](../tests/browser_issue17_details.py)和本报告。入口加载由 C 组处理。

## 合成截图

同一合成私教、同一正在练节点、390×820，Chrome 桌面移动视口。修改前截图在开工前由原页面实际捕获，修改后使用正式页面。截图中的背景地图随 B 组实现变化。

- [修改前](mobile/issue17-details/before-390.png)
- [修改后](mobile/issue17-details/after-390.png)
- [展开步骤与标准](mobile/issue17-details/steps-390.png)
- [长标题与 125% 字号](mobile/issue17-details/long-320-125.png)

## 操作步骤

以下分别说明起点。选择节点后，详情按钮位于地图底部。

1. 从私教会话点击当前路线预览，再点详情，共 2 次。展开步骤再点 1 次。
2. 从地图点学习路线、选择节点、点详情、展开先修、点前置节点，共 5 次。
3. 打开已通过节点详情，展开练习与对话，点原记录，共 5 次。进入原消息后点返回恢复地图及详情。
4. 打开可开始节点详情，点就此节点问私教，共 4 次。检查原草稿仍在、输入框可编辑，未发送。返回地图。
5. 从局部地图点学习路线、选当前节点、点详情、展开其他操作、点暂跳，再取消，共 6 次。确认页说明暂跳不算通过。
6. 已有练习时查看其他节点，点继续手上的练习；返回地图再打开原题，核对答案与附件仍在。

## 验证

在仓库根目录执行 PowerShell 命令。

```powershell
$env:PYTHONPATH='services/coach'
.\.venv\Scripts\python.exe tests/browser_issue17_details.py
.\.venv\Scripts\python.exe tests/browser_map.py
.\.venv\Scripts\python.exe tests/browser_study.py
.\.venv\Scripts\python.exe tests/browser_issue16_continuity.py
node --check apps/reference/practice.js
git diff --check -- apps/reference/practice.js
```

独立脚本使用临时 SQLite、合成账号和节点，独立随机端口及 Chrome 新上下文。真实本地 HTTP 负责读取、权限和版本校验，模型调用被替换为立即报错的桩。故障注入包括缺范围、断网、外部移除节点。测试检查 320、360、390、432 宽度及浏览器 125% 字号，检查无横向溢出和主按钮尺寸。断网补全仅允许一次显式 POST，恢复时先 GET。

2026-12-26 的本地结果如下。浏览器为桌面 Google Chrome，使用 Playwright 移动视口。所有服务均为临时本地服务。

| 命令 | 结果 |
| --- | --- |
| `python tests/browser_issue17_details.py` | 通过。五态、多先修、历史与附件、授权依据撤回、可编辑草稿、版本变化、断网、原题及附件保留、显式复习请求均已核对。预览无写入和模型调用，复习使用脚本回复。 |
| `python tests/browser_map.py` | 最后一轮通过。联调期间曾遇到地图按钮名称、动画帧及取消暂跳返回路径断言失败，地图组修复后重跑通过。 |
| `python tests/browser_study.py` | 通过，使用脚本回复。 |
| `python tests/browser_issue16_continuity.py` | 通过，使用隔离服务与脚本回复。 |
| `node --check apps/reference/practice.js` | 通过。 |
| `git diff --check` | 通过。 |

独立测试还检查了详情的 Tab、反向 Tab、Escape 和焦点返回。笔记输入时将视口缩至 320×410，确认保存按钮可滚动到可见区域，未模拟系统键盘。附件保留验证限于同一页面会话中的地图往返。现有练习暂存只保存文字、选项等字段，不保存附件内容，整页重载后需重新选择附件。

`browser_issue16_continuity.py` 会写入旧版截图目录的 `active.png` 和 `after.png`。本次运行前这两份文件干净，测试后已恢复测试生成的截图，避免把旧证据混入本次变更。已有本地修改时请先保护原文件。

## 接口和未验证项

现有 `POST /api/coaches/{cid}/lesson` 接收 `node`、`revision`，没有请求编号或独立回执。响应丢失时只能先重读教练状态，无法证明仍在执行的请求最终是否成功。页面保留待检查标记，联网后由用户先检查。页面不会自动重发。建议后续接口提供可选请求编号和只读回执。最小示意如下，当前服务尚不支持，客户端未发送。

```json
{"node":"n5","revision":7,"request_id":"synthetic-request-17"}
```

所有课程的地图圆心使用同一套本地抽象线稿，按私教与节点身份固定选择；节点标题表达具体内容。无需语义图标字段、按领域选图或调用生图服务。

桌面 Chrome 的移动视口和字体模拟无法证明 OPPO 真机、系统字体、原生返回及触屏手感。未调用真实模型，无法验证模型生成质量。未测试外部资料链接联网可用性。

## 待统一提交与 PR

待主对话统一处理版本控制。此组不创建分支、提交、推送或发布评论。

- PR 标题建议为“整理地图节点详情和学习动作”。
- 变更说明使用本报告的设计、截图、测试与风险记录，附接口待补事项。
- 提交范围仅包含本报告列出的文件及合成截图。保留其他组的共享修改。
- 待发 Issue 回复建议为“节点详情已接入真实范围、历史回看与原题续练，浏览器验证见 docs/issue17-details.md。OPPO 真机和带回执的练法补全接口仍待验证。”

### PR 文本草案

#### 本次改动

节点详情优先显示目标和一个主操作。可展开先修、步骤、资料、历史和其他操作。原题及草稿在地图往返时保留，版本变化后要求重新选择。离线可查看已加载历史与原题。

#### 界面变更

来源、操作路径和取舍见本报告开头的参考表。前后截图和复现步骤见本报告的截图及操作章节。

- [x] 使用合成账号提供 390px 前后截图和 320px 大字截图。
- [x] 核对详情按钮名称、确认、键盘焦点、长中文、返回和断网。
- [ ] OPPO 真机、系统字号及软键盘实机未测。
- [ ] 待评审者核对参考来源与界面结果。
