# Beta #29 A · 地图恢复与版本变化

## 范围与参考

分支 `codex/beta29-a-map`，基线 `0bdafe0c654486b0d93129966bf0b59f72c1ee44`。只改地图模块和本组测试/证据。未改应用入口、全局样式、接口或服务端状态机。

开工前实际查看了 [Google Maps Android 无障碍与地图手势帮助](https://support.google.com/maps/answer/6396990?co=GENIE.Platform%3DAndroid&hl=en)：打开地图、拖动、单手双击后上下拖动缩放、从系统无障碍设置放大地图文字。这里仅借鉴视口手势与定位动作分开、触屏字号由环境调节的操作边界，没有复用其素材或视觉。

## 修前可复现缺口

1. 旧 `mapActionReady()` 只核对私教、版本和节点范围，没有绑定用户选中序号。延迟读取期间从 n1 切到 n2 再切回 n1，旧读取仍会通过检查，并继续发 `POST /turn`。
2. 版本变化重绘地图时 `mapView()` 从初始缩放开始，恢复同一节点但丢失原缩放与画布位置。
3. 失效深链接的“查看当前地图”操作在成功后没有关闭恢复面板，地图虽然已挂载，面板仍盖在其上。
4. 失效节点恢复面板多列了一个“关闭提示”操作，不能把恢复路径保持为单一主要入口。

独立复现用 390×820 Chrome、合成地图私教和拦截模型：启动 n1 动作读取，切换 n2→n1，执行一次新的 `mapActionReady('n1')` 后释放旧响应。在独立检出中对 0bdafe0 和本次修订分别执行相同步骤。旧版触发 1 次提交和 1 次离线模型探针，新版两项均为 0。基线画面显示“检查请求结果”面板，新版本停留在地图。文件为 [aba-baseline-390x820.png](mobile/beta29-map/aba-baseline-390x820.png) 与 [aba-fixed-390x820.png](mobile/beta29-map/aba-fixed-390x820.png)，两张均由合成账号生成，原图 SHA-256 分别为 `4CB679463AFB23FA728BF355591E893EEAC58062375BD77352F671174ADD15F1`、`574D7EF67288847623D252B3224A06833371F102953920D41994B1D696E70242`。

`before-stale-action.png` 是释放旧响应前。`after-stale-action.png` 是释放后。两个截图都是地图态，因为它们记录同一次新版本交互的前后帧，不表示旧版对照。旧版/修复版差异以两张 `aba-*` 对照图为准。

## 实现

- `mapActionReady()` 捕获选中序号和请求对象。`mapSelect()`/`mapView()` 在焦点节点变化时递增序号。读取返回时同时核对 token、view、coach、selection serial 和请求对象。切到 n2 再回 n1 也会使旧请求失效。不同选中序号可启动新核验。旧请求的 `finally` 仅在自己仍是当前请求时清除标记。
- `mapCommit()` 保存数值缩放和选中节点在画布内的坐标。版本刷新后节点 ID 仍有效时，`mapView()` 将快照交给 `bindViewport()`，按新布局的节点坐标恢复缩放与锚点。线性路线保留原滚动偏移。改名或先修更新不会写真实 `current`。
- 选中节点已从最新 `plan.nodes` 或 `route` 移除时，改为定位最新 `current`（否则最新路线尾项），同步深链接并显示“原选节点已移除，已定位到当前学习节点。”没有按同名匹配。
- 失效深链接面板只留“查看这位私教的当前地图”一个主恢复动作。动作成功先关闭面板再挂载地图。

## 自动验收

本地 Chrome 测试使用临时 SQLite、测试账号与会在意外调用时抛错的模型替身。`layout-results.json` 是本次真实页面采集：1/12/40 节点分别渲染 1/12/40 个节点，选中节点存在，390px 下页面无横向溢出。

激活测试环境后，从项目根目录运行以下 PowerShell 命令。

```powershell
$env:PYTHONPATH = (Resolve-Path 'services\coach').Path
$env:PYTHONUTF8 = '1'
python tests\browser_beta29_map.py
python tests\browser_beta29_sources.py
python tests\browser_map.py
python tests\browser_issue17_navigation.py
python tests\browser_issue17_details.py
python tests\browser_mail_next_map.py
python -m py_compile tests\browser_beta29_map.py
node --check apps/reference/map.js
git diff --check
```

结果：主回归及来源专项均通过。节点详情脚本报告 288ms live 面板、24 个采样尺寸、五态/先修/返回/草稿附件/失效与断网恢复。`node --check`、Python 编译和 `git diff --check` 通过。新增脚本另外断言 320/390/432px 与 125% 字体、横屏旋转、面板折叠往返、标题/先修/节点删除、n1→n2→n1 乱序返回、最新核验未被旧 `finally` 清除、当前节点未变、POST/模型调用为 0、同名节点使用不同私教/节点 ID。

`browser_mail_next_map.py` 通过。它默认重写旧路径 `docs/mobile/mail-20261227-next/`。脚本结束后本组只恢复了该路径这次写入的文件至本分支原 HEAD，现已无差异。之后没有重跑会写旧证据的该脚本。

既有 `browser_issue17_navigation.py` 覆盖私教聊天、来信、成长记录、复习日程的地图往返、草稿/引用/附件、深链接及延迟跨私教读取。新增本组脚本补充 1/12/40 和两个同名异 ID 私教。更大的 80 节点、复杂汇合/跨层边、拖动、触屏缩放、长标题无重叠沿用 `browser_map.py` 与 `browser_mail_next_map.py` 的通过断言。

## 路线和计划不同步时的复核

- 在全图放大到 1.8225 倍，选中 n2，先在合成服务改名，再点「就此节点提问」。初次修订会切回局部地图和 1 倍缩放。修复后，触发版本检查的动作到此结束，地图保持全图、原缩放和选中位置。坐标允许误差为 2 个 CSS 像素。未打开旧提问或提交作答。
- 从路线移除节点，同时保留计划定义和节点范围。原实现会保留无效焦点，页面没有选中节点。修复后，目标必须同时存在于计划和当前路线。从先修追踪返回时，旧目标失效会回到有效学习节点，并同步页面、选中和地址。

## 跨页返回

[八条路径的实测和复现步骤](beta29-map-sources.md)覆盖同一账号下两位同名私教的对话、总览和节点复测，以及单节点和 40 节点地图。从复测查看原消息后连续返回，逐项比对锚点、草稿、滚动、选中、视口、底卡和在学节点。原版和新版都通过这组测试。

## 证据

默认运行新增脚本不覆盖已入库图片。需要重新采集地图截图时运行以下命令。两个参数分别记录请求释放前后和地图版本变化前后。同一次修订中，延迟请求取消前后的画面相同是预期结果。旧版与新版的直接对照见下方两张 `aba-*` 图片。

```powershell
python tests/browser_beta29_map.py --capture-stale --capture-version
```

- 修前竞态：`mobile/beta29-map/aba-baseline-390x820.png`（旧基线）。
- 修后竞态：`mobile/beta29-map/aba-fixed-390x820.png`（独立检出复跑）及 `mobile/beta29-map/after-stale-action.png`（本组脚本）。
- 版本更新前后：`mobile/beta29-map/before-version-return.png`、`mobile/beta29-map/after-version-return.png`。
- 节点数量：`mobile/beta29-map/layout-results.json`。

## 未测与限制

测试在 Windows 桌面 Chrome 的手机视口运行，使用合成数据。没有 OPPO 真机、MuMu、真实 Android WebView 返回栈、系统输入法或真实用户账号验证。浏览器 125% CSS 字体不是系统级大字测试。未改后端，未引入接口字段，也未进行真实模型调用。

## 补验两个核验请求的返回顺序

运行 `python tests/browser_beta29_map.py`。原用例在 n1 → n2 → n1 后，让新请求先返回，再释放旧请求，确认旧动作不会提交。补充用例同时挂起两次读取，先释放旧请求，检查新请求仍持有核验标记。此时再点一次应被拒绝。最后释放新请求，确认只有这次核验成功，标记清除，在学节点和选中节点都仍为 n1，写入和模型调用均为 0。

用临时检出目录验证了这个断言能识别回归。将 `finally` 改成无条件清除标记后，出现了 `retained=false`、`duplicate=true` 和 `current=false`。恢复请求对象校验后通过。没有修改生产逻辑。
