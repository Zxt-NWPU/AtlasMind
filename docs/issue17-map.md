# Issue 17 地图画布

## 开工参考

已打开 [NotebookLM 思维导图帮助](https://support.google.com/notebooklm/answer/16212283)，核对展开、收起、选节点提问和缩放说明。移动端不支持该功能，未登录体验。采用节点预览和明确提问入口。

已打开 [Duolingo 练习路径截图与说明](https://blog.duolingo.com/guide-to-duolingo-practice-hub/)，核对首页更多菜单、练习入口和错题列表截图。保留可执行路线入口及当前步骤。另查看 [Google Maps Go 帮助](https://support.google.com/maps/answer/7566112?hl=en) 的双指缩放、单指拖动、定位和底部详情步骤。采用画布手势与独立定位按钮。

## 手机方案

用户提供的 SKILL TREE 截图及其[设计配置](design/issue17-skill-tree-dna.json)、[节点方案](issue17-node-visuals.md)已核对。采用细线圆徽章、外部标题和少量当前路径点缀。当前扩为 10 种同风格抽象图形，按私教与节点身份固定选择，不依据标题猜语义，也不生成图片或接入外部素材。静态截图无法证明原产品动效。

| 方案 | 局部 | 全图 |
| --- | --- | --- |
| A | 顶部搜索与切换，画布显示直接先修、当前和后续，底部选中摘要 | 保持相同画布与摘要，适配全图后可缩放定位 |
| B | 顶部当前节点，纵向先修和后续列表，底部动作 | 独立全图页，返回列表保留选中 |

采用 A。节点间汇合和跨层关系可在同一画布查看，切换全图无需换页。线性路线作为可访问的并行入口。

```text
方案 A · 局部                     方案 A · 全图
┌──────────────┐                  ┌──────────────┐
│ 返回  搜索 全图 │                │ 返回  搜索 局部 │
│    ○ 先修     │                  │ ○──○──○       │
│    ├──┐       │                  │  ╲ │ ╱        │
│   ◉当前 ○分支 │                  │   ◉──○        │
│    └──┤       │                  │      ○        │
│      ○汇合    │                  │ 定位  适配 追踪 │
│ 目标 · 继续   │                  │ 选中标题 · 详情 │
└──────────────┘                  └──────────────┘

方案 B · 局部                     方案 B · 全图
┌──────────────┐                  ┌──────────────┐
│ 返回  当前节点 │                  │ 返回  全图    │
│ 先修列表      │                  │ ○──○──○       │
│ 当前与后续列表 │                  │  ╲ │ ╱        │
│ 目标 · 继续   │                  │   ◉──○        │
│ 查看全图      │                  │ 返回原列表    │
└──────────────┘                  └──────────────┘
```

## 集成边界

保留 `mapView`、`mapSelect` 的参数与选中状态，节点详情继续调用 `nodeLesson(id)`。入口、返回和详情分别由 C、A 组维护。地图只读浏览不提交请求。

联调曾发现版本恢复会先关闭来源详情。当前共享入口段已保留来源弹层，`browser_map.py` 已验证恢复后返回原详情。确认暂跳取消会回到详情，关闭详情后再返回地图来源。

## 实际实现

| 范围 | 文件与函数 | 行为 |
| --- | --- | --- |
| 图标 | `map.js` 的 `mapGlyphPaths`、`glyph` | 10 种同风格本地线稿按节点身份固定选择，原路线预览仍可通过 `icon(glyph(id))` 渲染。通过、暂跳、锁定、正在练和可开始分别显示状态角标与文字。 |
| 布局 | `layout`、`lineage`、`tracedRoute`、`graphView` | 当前局部包含直接先修、后续及汇合所需的其他先修。全图保留实际 DAG 边，跨层边使用外侧走线，长标题换行。 |
| 操作 | `mapView`、`mapSelect`、`mapLocate`、`mapSearch`、`bindViewport` | 图、全图、路线共用选中项。点击只更新预览和相邻连线，拖动超过 6px 后不触发点击。支持双指中心缩放、适配、定位和追踪。低倍率显示简化标记，按最近徽章响应 22px 半径内的点击，点选后恢复可读字号并立即显示完整标题。 |
| 样式 | `map.css`、`flight.css`、`map-landscape.css` | 浅蓝远山画布、圆形细线徽章、清晰选中轮廓、正在练的轻微冷灰光晕。顶部、控件和详情保留白色；远山插画仅作本地静态背景。地图专用选择器覆盖聊天样式的后置规则。控件最小 44 CSS px，支持系统减少动态效果及手动关闭动效。 |
| 验证 | `tests/browser_map.py` | 扩展合成图、真实浏览器手势、返回、跳过与撤销验证，并提供可选截图和录屏。 |

## 前后证据与复现

合成账号与同一张 12 节点图，桌面 Chrome 390 × 820 CSS px。以下图像均为浏览器实际截图。

| 状态 | 证据 |
| --- | --- |
| 修改前 | [局部](mobile/issue17-map/before-local.png) · [全图](mobile/issue17-map/before-all.png) |
| 修改后 | [局部](mobile/issue17-map/after-local.png) · [全图默认视口](mobile/issue17-map/after-all.png) · [适配全图](mobile/issue17-map/after-fit.png) |
| 操作录屏 | [搜索、全图、适配、定位、路线、返回](mobile/issue17-map/map-navigation.webm) |

录屏从打开局部图后开始。复现流程共 8 次界面操作，输入搜索词计一次

1. 在合成私教聊天点击知识地图入口。
2. 输入节点名称。
3. 点击搜索结果。
4. 点击看全图。
5. 点击适应全图。
6. 点击定位当前。
7. 点击学习路线。
8. 点击返回。

录屏由 Chrome CDP 截屏流经本机 ffmpeg 编码为 WebM，没有系统录屏或个人账号内容。也可在节点详情展开其他操作，点暂跳、取消，关闭详情后返回来源。确认暂跳后刷新，在更多工具的对话设置中撤销。

## 测试

环境为 Windows、仓库虚拟环境、桌面 Google Chrome 手机视口、临时 SQLite 和合成账号。地图回归禁用模型调用，先断言浏览、搜索、返回无 POST，最后单独通过真实临时 API 验证跳过和撤销。触屏使用 Chrome CDP 注入双指事件，拖动使用浏览器鼠标事件。

```powershell
$env:PYTHONPATH='services/coach'
$env:PYTHONUTF8='1'
$env:ATLAS_MAP_EVIDENCE='1'
.\.venv\Scripts\python.exe tests/browser_map.py
Remove-Item Env:ATLAS_MAP_EVIDENCE
.\.venv\Scripts\python.exe tests/browser_study.py
node --check apps/reference/map.js
git diff --check
```

地图回归输出 `Browser map passed`。覆盖 1、3、12、40、80 节点、分叉、菱形、跨层连接、长链、长中文、五态、统一符号、搜索、选中、追踪、线性路线、全图、视口、缩放中心、拖动不误点、跳过确认、刷新、撤销、版本失效恢复和草稿附件返回。覆盖 320、360、390、432 CSS px，125% 为根字号 20px 的浏览器模拟，短视口为 480px 高的键盘空间模拟。减少动态效果由浏览器媒体设置验证。

小课回归输出 `Study browser checks passed`。连续性回归输出 `Issue 16 continuity checks passed`。为保留其他组已有的 `docs/mobile/issue16-continuity` 截图，连续性测试通过 `runpy` 执行原脚本并将 `Page.screenshot` 替换为空操作，未启用 `--mumu`。复现命令如下

```powershell
@'
import runpy, sys
from playwright.sync_api import Page
Page.screenshot = lambda self, **kwargs: b""
sys.path.insert(0, "tests")
runpy.run_path("tests/browser_issue16_continuity.py", run_name="__main__")
'@ | .\.venv\Scripts\python.exe -
```

## 风险与接口

- 未验证 OPPO 真机、MuMu、系统软键盘或屏幕阅读器。桌面 Chrome 的触屏和字号模拟不能替代设备测试。
- 大图适配时只能显示简化标记。点选、搜索或线性路线可查看完整名称，点选后恢复可读尺度。极宽分支需要拖动查看。
- 已有 `id`、`title`、`requires` 足以绘图，没有发现阻塞本轮的必需接口字段。旧节点缺 `lesson` 时隐藏目标与时长等空内容。最小旧节点示例为 `{"id":"n1","title":"比较数据","requires":["n0"]}`。该示例仅说明字段形状，没有写入正式数据。
- 不需要新增语义图标字段、模型调用或外部图片。未修改服务端、评分、MCP 或正式数据。

## 待发 Issue / PR 文本

Issue #17 建议回复

> 地图已采用浅蓝远山画布、圆形线稿徽章和同风格通用符号。局部、全图与路线共享选中项，保留多先修、追踪、定位、缩放和原位返回。已用隔离服务验证 1 至 80 节点、四种手机宽度、125% 字号、拖动与双指事件、跳过刷新撤销。前后截图和录屏见 `docs/mobile/issue17-map/`，新增图形变化见 `docs/mobile/issue17-icons/`，最终远山效果见 `docs/mobile/issue17-landscape/`。OPPO 真机、MuMu 和真实软键盘仍未验证。

PR 模板填写建议

标题建议为“重构知识地图画布与节点预览”。本次改动让学生从局部图查看直接先修和后续，切换全图或路线后继续查看同一节点。查看节点不会提交练习或改变路线。证据和测试命令见本报告前两节。

- 本次改动为地图布局、手势、节点符号与回归测试。节点详情和跨页返回由各自分组维护。
- 界面参考见本文件开工参考与[节点方案](issue17-node-visuals.md)。前后截图与录屏见上表。
- [x] 提供合成数据的前后截图与操作录屏。
- [x] 保留风险确认、状态文字、图标读屏名和替代导航。
- [x] 检查窄屏、长中文、字号模拟、返回及网络失败路径。
- [ ] OPPO 真机、系统键盘和屏幕阅读器现场核验。
- [ ] 由用户指定的交付流程处理分支、提交和 PR。本组未创建分支、提交、推送或发布评论。
