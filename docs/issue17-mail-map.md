# Issue #17 地图动效与信息层级

## 开工核对

基线为 `6fa9b95`。工作树包含上轮成果与其他组的修改，本轮只调整地图画布、控件及其测试。保留现有十种本地图标、真实依赖边、选中节点的地址同步和返回入口。

## 参考操作

| 来源 | 实际查看的状态和路径 | 采用理由 |
| --- | --- | --- |
| [Google Maps 手势帮助](https://support.google.com/maps/answer/7566112?hl=en) | 打开帮助页，核对搜索或点选地点后底部名称与详情、路径操作，以及双指缩放的说明。没有登录或实测 Maps 应用。 | 画布定位与底部详情分工，手指操作直接响应。 |
| [WAI-ARIA 展开模式](https://www.w3.org/WAI/ARIA/apg/patterns/disclosure/) | 打开示例说明，核对按钮展开、收起以及键盘 Enter、Space 操作和 `aria-expanded` 状态。 | 次要说明按需打开，关键状态和操作仍直接可见。 |
| [Android 可缩放内容](https://developer.android.com/develop/ui/compose/accessibility/scalable-content) | 查看字体缩放与内容重排的说明。没有把原生示例当作本应用设备实测。 | 标题按可用宽度折行，节点高度随字号与文本调整。 |
| [减少动态效果](https://developer.mozilla.org/en-US/docs/Web/CSS/@media/prefers-reduced-motion) | 查看系统媒体查询的 `reduce` 与 `no-preference` 状态。 | 系统减弱动态时直接定位，保留手动关闭入口。 |

## 本轮页面与动作

先保存同一合成地图的手机宽度截图，再调整地图视图切换、离散定位、选中摘要和说明。拖动、双指缩放、按钮按压仍直接响应。原时长、调整后时长、测试和证据在完成后补充。节点详情面板由 A 组负责，跨页返回与失败页由 C 组负责。

修改前的长标题样例见 [320px](mobile/issue17-mail-map/before-320.png) 和 [390px](mobile/issue17-mail-map/before-390.png)。同一 80 节点合成地图选择第 30 项。长标题挤占摘要宽度，操作需要滚动才能找到。将摘要标题和时长分开排布，长内容在摘要内滚动，主操作保持可见。说明放进可展开的地图操作说明，状态、目标和操作继续显示。

## 实现与时长

| 动作 | 修改前 | 修改后 |
| --- | --- | --- |
| 地图与路线切换 | 195ms | 234ms |
| 选中摘要内容过渡 | 175ms | 210ms |
| 离散定位、适应全图、缩略导航定位 | 245ms 或直接到位 | 294ms |
| 按钮放大与缩小 | 245ms | 245ms，点击立即开始 |
| 拖动、双指、滚轮、按压 | 随输入响应 | 随输入响应，无额外等待 |

`map.js` 的 `mapSelect`、`mapView` 和 `bindViewport` 共用时长。新的定位取消旧动画，从当前绘制位置接续。手指按下立即接管画布，系统减少动态或手动暂停时直接到位。缩略导航避开节点内容，手势与定位动画期间暂时收起。原有选中地址同步、节点图标和依赖边保持不变。

`mapDock` 分离状态、时长、可滚动的标题与目标、固定可达的主操作。说明默认收起，展开使用正常字号。图上状态和追踪标签使用正文大小，布局计算同步计入状态高度。修改集中在 `map.css`、`flight.css` 的地图选择器，覆盖后加载的聊天样式。节点详情动画由[详情组](issue17-mail-details.md)处理。

## 证据与复现

修改后同一合成地图见 [320px](mobile/issue17-mail-map/after-320.png)、[390px](mobile/issue17-mail-map/after-390.png)，[定位与切换录屏](mobile/issue17-mail-map/map-motion.webm)。截图为桌面 Chrome 手机视口，长标题来自测试库。录屏依次执行定位当前、看全图、适应全图、定位当前、学习路线、返回，共 6 次操作。打开地图后搜索“节点30”并点选，共 3 次操作，搜索输入计一次。缩放和拖动另由测试覆盖。

在仓库根目录设置 `$env:PYTHONPATH='services/coach'`、`$env:PYTHONUTF8='1'`，执行 `.\.venv\Scripts\python.exe tests/browser_map.py`。测试创建临时 SQLite、合成账号和独立 Chrome，禁止模型调用。设置 `$env:ATLAS_MAP_MAIL_EVIDENCE='before'` 或 `'after'`，再设置 `$env:ATLAS_MAP_MAIL_EVIDENCE_ONLY='1'` 可重新生成对应截图。后者同时用 Chrome 画面和 ffmpeg 编码录屏。修改前证据保留开工时的画面，重新运行当前代码只会得到当前版本。

## 验收范围与限制

桌面 Chrome 159、Python 3.13.14、Node 24.13.0。地图回归覆盖 1、3、12、40、80 节点，分叉、汇合、跨层边、搜索、五态、选中地址刷新、跳过与撤销、来源草稿和附件。以 Chrome 触摸事件模拟双指，检查缩放中点与拖动不误选。验证 320、360、390、432 CSS 像素及根字号 125%，并检查系统和手动减少动态。

| 命令 | 结果 |
| --- | --- |
| `.\.venv\Scripts\python.exe tests/browser_map.py` | 通过，包含 234/210/294ms 时长、245ms 按钮缩放、重复定位、打断、折叠和无写入断言。 |
| `.\.venv\Scripts\python.exe tests/browser_issue17_details.py` | 通过，详情面板 288ms、五态、长文本和低动效。 |
| `.\.venv\Scripts\python.exe tests/browser_issue17_navigation.py` | 通过。一次回归在快速往返后等待“返回”按钮超时，诊断复跑与原命令复跑均通过，未稳定复现。 |
| `.\.venv\Scripts\python.exe tests/browser_study.py` | 通过。 |
| `node --check apps/reference/map.js` 与 `git diff --check` | 通过。 |

实际操作可从私教页打开地图，搜索并点选节点，展开右上角“说明”，收起后定位当前，再切全图与学习路线。选择节点只读取本地状态。练习、暂跳与撤销仍通过原有确认和服务端校验。

设备范围为桌面 Chrome 的手机视口与模拟触摸。OPPO 真机、Android 系统键盘及真实双指硬件未验证。未发现本轮地图需要新增接口字段。

## 待发 Issue 与 PR 文字

Issue 回复草稿：地图切换、选中摘要和离散定位已调整为原时长的 1.2 倍。拖动与双指立即接管，连续定位取消旧动画。长标题在摘要内滚动，操作保持可见。说明可展开，图上状态与追踪标签使用正常字号。证据与复现见本报告。

PR 描述草稿：更新地图画布和摘要的动效与文字层级，保留十种图标、真实依赖关系和选中地址同步。附 320、390px 长标题前后截图与切换录屏。验证范围和设备限制见本报告。提交前由统一交付流程填写分支、关联 Issue 和其余组的验收结果。
