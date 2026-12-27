# Issue 17 · 地图恢复与返回

## 开工参考

已打开以下公开页面，核对的是帮助步骤和组件示例，未登录第三方账号，未在真机操作。

| 来源 | 查看路径与状态 | 采用的交互 |
| --- | --- | --- |
| [Carbon 空状态](https://www.carbondesignsystem.com/building-blocks/core/patterns/empty-states) | 空状态 → 错误管理，查看无数据、权限问题和系统问题示例及主操作 | 直接说明当前原因，提供可执行的恢复动作 |
| [GOV.UK 折叠详情](https://design-system.service.gov.uk/components/details/) | 打开 Details 示例和展开内容，核对不应隐藏多数人需要的信息的说明 | 仅把可选帮助折叠，错误与返回始终可见 |
| [Chrome 连接错误](https://support.google.com/chrome/answer/6098869?hl=en) | 连接与加载错误 → 重新加载 → 检查网络 | 重试读取前保留当前页面和输入，不自动发送 |
| [Android 底部面板](https://developer.android.com/develop/ui/compose/components/bottom-sheets) | 查看模态面板示例、展开和关闭状态及关闭回调 | 关闭详情先回地图，再返回来源 |
| [Google 地图地点信息](https://support.google.com/maps/answer/7566112?hl=en) | 搜索或点地点 → 底部地点名 → 查看信息 | 浏览和执行操作分开，返回不改变学习状态 |

## 修改范围

`map.js` 只改入口、来源恢复、读取失败和操作前校验的辅助逻辑。保留地图布局、手势、符号及详情实现。确需共享钩子时仅调整地图返回生命周期。优先复用现有控件；专用恢复样式仅作用于恢复面板。测试独立使用临时数据库、合成账号和脚本模型。原页面与原题在浏览时保留。

开工前基线 `6fa9b95`，工作树包含此前未提交的 Issue 17 成果。地图、详情和导航的其他组改动均保留。修改前截图将在下节记录。

## 修改前的真实截图

使用临时 SQLite 的合成私教80、节点30和桌面 Chrome。先从私教对话打开地图，搜索节点30，再返回并拦截地图读取。

- 长标题地图 [320px](mobile/issue17-mail-navigation/before-320-map.png) · [390px](mobile/issue17-mail-navigation/before-390-map.png)
- 读取失败 [320px](mobile/issue17-mail-navigation/before-320-failure.png) · [390px](mobile/issue17-mail-navigation/before-390-failure.png)

开工核对发现，旧链接无地图时也可能显示版本变化。来源入口读取失败后仅弹出短暂提示，用户需要再次寻找入口。地图返回失败时提示未说明可继续查看已保留的来源。拟将原因与恢复动作直接显示，少用的范围说明放进可展开帮助。只读取，不自动启动练习。

## 实现与信息取舍

| 状态 | 当前处理 |
| --- | --- |
| 读取中 | 超过 300ms 显示“正在读取地图”或“正在返回地图”，完成后移除。重复进入和旧响应继续受账号、页面代次与请求序号保护。 |
| 无路线 | 直接显示暂无可查看的学习路线，提供返回原页面。省去重复解释，不生成路线。 |
| 节点或范围失效 | 原记录仍可查看，提供查看这位私教的当前地图。点击后重新读取，不按标题猜节点。范围说明默认收起。 |
| 网络失败 | 显示原因与重新读取，保留原页面。查看说明展开后使用正文大小。核对重试完成后须再次选择操作。 |
| 私教不可用 | 显示不可用或无权查看，提供返回原页面或私教列表。列表读取失败后保留当前页，提供重新读取列表。 |
| 返回地图失败 | 保留地图与来源，提供重试或返回原来源。重试期间提示保持可见，避免连续点击触发丢失操作。 |
| 链接无效 | 显示缺少有效私教或节点，返回列表或关闭提示。关闭后清除无效地图地址。 |
| 原题占用、暂跳 | 保留既有详情中的原题入口与占用状态。暂跳仍先确认，可取消并返回详情，撤销沿用原操作。 |

`apps/reference/map.js` 新增 `mapRecoveryHelp`、`mapRecoveryContent`、`mapShowRecovery`、`mapActionNotice`、`mapOpenHome`，局部调整 `mapOpenLocation`、`mapReadEntry`、`mapActionReady`、`mapRefreshSource`、`mapReturnToMap`。`map-recovery.css` 只作用于恢复状态，`index.html` 加载该样式。`tests/browser_issue17_navigation.py` 扩展真实入口、故障与视口检查，并提供本轮截图和录屏命令。

页面默认只显示当前原因、动作及状态。范围说明和只读重试说明折叠，空路线不添加解释。恢复按钮、说明与正文为正常字号，按钮和展开行至少 44 CSS px，支持键盘操作与焦点返回。缩窄视口时操作换行。未改图布局、手势和详情逻辑。

## 动效时长

| 操作 | 原时长 | 本轮 |
| --- | --- | --- |
| 地图与路线切换 | 195ms | 234ms |
| 选中摘要 | 175ms | 210ms |
| 离散定位 | 245ms | 294ms |
| 节点详情与地图恢复面板 | 通用面板 240ms，节点详情原先关闭动画 | 288ms |
| 手势拖动、双指缩放、按钮按下 | 即时响应 | 保持跟手；按钮缩放仍为 245ms 的定位过渡，点击立即开始 |

地图画布时长见[地图组记录](issue17-mail-map.md)，详情时长见[详情组记录](issue17-mail-details.md)。系统减少动态或手动暂停时立即显示，保留操作。恢复面板只延长已有打开动画，收起说明使用原生展开行为。

## 证据与复现

桌面 Google Chrome 使用隔离临时 SQLite、合成账号和脚本模型。长标题来自同一合成节点。其他组同步调整了地图呈现，因此地图截图也包含该组变化。

| 状态 | 修改前 | 修改后 |
| --- | --- | --- |
| 长中文地图 | [320px](mobile/issue17-mail-navigation/before-320-map.png) · [390px](mobile/issue17-mail-navigation/before-390-map.png) | [320px](mobile/issue17-mail-navigation/after-320-map.png) · [390px](mobile/issue17-mail-navigation/after-390-map.png) |
| 读取失败 | [320px](mobile/issue17-mail-navigation/before-320-failure.png) · [390px](mobile/issue17-mail-navigation/before-390-failure.png) | [320px](mobile/issue17-mail-navigation/after-320-failure.png) · [390px](mobile/issue17-mail-navigation/after-390-failure.png) |
| 展开说明 | 原界面无此入口 | [320px](mobile/issue17-mail-navigation/after-320-help.png) |

[恢复与返回录屏](mobile/issue17-mail-navigation/recovery-return.webm)由 Chrome 截屏流编码，包含断网提示、展开说明、重读、搜索、详情、关闭和返回。录屏约 8 次点击及一次搜索输入。

复现步骤如下。

1. 打开合成私教80的知识地图，搜索节点30，核对长标题。进入详情并关闭，返回原对话。
2. 拦截该私教的地图读取，再次打开知识地图。点查看说明后收起，恢复网络并点重新读取。地图仍为只读。
3. 在地图就此节点提问。保留草稿时断开读取，点返回，选择重试返回地图或返回原来源。
4. 从成长页点查看当前地图，延迟读取并观察加载状态。恢复后查看当前地图。旧链接失效时重新选节点，无路线时返回原页。
5. 切换 320、360、390、432px 和 125% 浏览器字号，检查换行与按钮。开启系统减少动态及手动暂停，连续定位并立即返回。

## 验证结果

PowerShell 在仓库根目录执行。

```powershell
$env:PYTHONPATH='services/coach'
$env:PYTHONUTF8='1'
.\.venv\Scripts\python.exe tests/browser_issue17_navigation.py --mail-evidence
.\.venv\Scripts\python.exe tests/browser_map.py
.\.venv\Scripts\python.exe tests/browser_study.py
.\.venv\Scripts\python.exe tests/browser_review_kit.py
.\.venv\Scripts\python.exe tests/browser_issue17_details.py
node --check apps/reference/map.js
git diff --check
```

以上均通过。导航回归还覆盖旧范围、跨账号拒绝、慢响应乱序、重复点击、原消息、引用、附件、原题、跳过与撤销。检查浏览、展开、重试没有写请求或模型调用。失败重试最初发现提示提前关闭的竞态，现保留提示直到读取完成，并用延迟响应验证。新增字号断言曾选错对话框元素，修正定位后通过。

地图回归首次在长标题滚动断言失败，随后复跑通过；未确定首次失败原因。最终导航回归在最后的加载和列表恢复修改后通过。小课、复习工具、详情回归在该导航细节调整前通过。`browser_review_kit.py` 验证了本地导出和模拟 Android 桥接。

连续性回归输出 `Issue 16 continuity checks passed`。为保护旧截图，使用下列方式把实际截图写入临时目录。

```powershell
@'
import os, sys, runpy, tempfile
from pathlib import Path
from playwright.sync_api import Page
sys.path.insert(0, os.path.abspath('tests'))
original = Page.screenshot
with tempfile.TemporaryDirectory() as work:
    def screenshot(self, *args, **kwargs):
        if 'issue16-continuity' in str(kwargs.get('path', '')):
            kwargs['path'] = str(Path(work) / Path(kwargs['path']).name)
        return original(self, *args, **kwargs)
    Page.screenshot = screenshot
    runpy.run_path('tests/browser_issue16_continuity.py', run_name='__main__')
'@ | .\.venv\Scripts\python.exe -
```

## 本封邮件验收

- [x] 地图切换、定位与恢复面板采用约 1.2 倍时长。详情由详情组验证，手势由地图组验证。
- [x] 地图入口和恢复页移除重复说明，保留原因、动作、风险与状态。必要帮助可展开。
- [x] 地图空态、读取、失败、旧链接及返回状态使用现有页面，未改全站或模型生成页。
- [x] 提供 320/390px 合成前后截图和恢复返回录屏，检查四种宽度、125% 字号及减少动态。
- [ ] OPPO 真机、真实输入法、系统字体与读屏体验尚需设备验证。短视口、字号和返回桥接均为浏览器模拟。硬刷新后的临时附件与引用仍需重新选择。

未发现本组恢复流程需要新增接口字段。旧记录缺范围时只能查看当前节点，不能证明原版本。地图、详情的剩余风险见各组报告。

## 待发 Issue 与 PR

Issue 回复草稿

> 地图入口、空态、失败重试和返回已补齐。重试读取完成后才允许再次操作，原页与草稿保留。隔离 Chrome 导航回归及指定浏览器回归结果见 docs/issue17-mail-navigation.md。OPPO 真机和真实输入法待验。

PR 草稿

- 标题建议为“完善地图恢复提示与跨页返回”。
- 变更包括地图入口的加载、无路线、版本变化、无权限、失败重试和原来源返回。查看和重试只读取状态。
- 界面参考、前后截图、录屏和复现步骤见本报告。提交范围为本组恢复代码、样式引用、独立导航测试和合成证据。
- [x] 提供窄屏、长标题、字号与减少动态的浏览器验证。
- [ ] 完成 OPPO 真机、系统输入法和读屏验证。

分支、提交、推送和 PR 由主对话按用户授权统一处理，本组未执行发布操作。
