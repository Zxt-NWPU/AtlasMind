# Device 35 选文与续学核验

## 最新复核 · c1ac62b

**P0 仍有未验项。** 在 c1ac62b 上复跑了公开参考壳的分享专项与桌面 Chrome 159.0.8154.113 回归。下方历史记录来自 94e9176。未用内测包替代公开壳，也没有修改生产代码。

### 系统分享与已有附件 · 2026-12-29

MuMu Android 15（SDK 35），720×1560，WebView 110.0.5481.154.1，搜狗锤子版输入法。使用独立实例、本机临时服务、合成账号和脚本模型。运行方式见下方设备复跑章节，指定专用实例并设 `DEVICE35_PHASE=send`。

1. 冷启动公开测试壳，登录并进入合成私教，输入未发送的草稿。通过系统文件选择器选取当轮生成的 41 字节文本文件。
2. 从合成阅读器分享含换行和引号的 23 字选文。Android 直接打开导入弹窗，选原私教后，逐字核对原稿和追加的引文。引文只出现一次，附件数量仍为 1，文件名一致。再次分享并取消，文字和附件仍一致。两次均未触发 `/turn`。设备只核对文件名与数量，全文另由桌面测试核对。
3. [逐步结果](verification-send.json) 共 8 项通过、1 项准备操作，含本次下载文件清理。[接受分享后的草稿截图](verification-send.png) 只展示合成内容。这条路径没有出现系统目标选择器，未验证取消系统选择器。

首次复跑超时，定位到脚本把出现系统选择器设为前提，且在下载根目录寻找固定文件名。现同时识别直接转交和选择器，按当轮随机文件名选择附件。对共享文件夹可能保留的文件，按随机测试包名和合成内容复核后只清理本轮文件。没有清理其他历史下载。脚本报告保留超时位置。返回码 0 表示所选流程通过，1 表示失败或阻塞，2 表示部分执行或缺少有效结果。分享专项通过不代表全套设备验收通过。

### 桌面浏览器

[Chrome 逐轮记录](chrome.json) 包含 21 条检查。使用新浏览器上下文、本工作树服务、临时 SQLite、两名合成学员与脚本模型。造数 3 次 `/turn`，验收阶段浏览器与服务端均为 0。脚本拦截全部非本机浏览器请求，视频链接只用服务单测同款合成编号，未访问视频站点。

| 场景 | 本次桌面 Chrome 实测 | 边界 |
| --- | --- | --- |
| 未登录与重复导入 | 登录前暂存选文，登录后取消无残留。待处理时第二段被拒绝 | 直接调用 AtlasReading.receive，未走 Android Intent |
| 已有草稿含 1 个附件 | 取消、接受、长度超限时均逐字核对原稿及文件名、文件全文。[23 字引号换行](chrome-attachment.png)只追加一次，光标落在第 34 位 | 浏览器文件选择事件，未调用 Android 文件选择器 |
| 超长中文 | 7601 个 UTF-16 单元含纯中文及代理对两种输入均拒绝。7600 加原稿及分隔符恰好 8000 时通过，8005 时[报错](chrome-overflow.png)并保留原稿和文件 | 仅页面上限 |
| 取消与缩放 | 选中草稿 [2,5)，打开选文，切换 640×336、320×380、360×616 各 3 次。每次取消与私教按钮可见，Esc 1 次后原文、附件、选区仍在，**9/9 焦点未回输入框** | CSS 视口和草稿选区，未测系统分屏、阅读器选区或软键盘 |
| 账号 A→B→A | 两次实际表单登录切换、注销 API 成功。B 的独立私教没有 A 的输入或附件，回到 A 也不见 B 的文字。**A 原稿与附件已清空** | 账号隔离通过，退出后未恢复 A 草稿 |
| 正在作答 | [拒绝提示](chrome-answer.png)出现，取消后同私教、节点、exercise ID 和未提交答案不变 | 未回收进程 |
| 对话视频 | 点击真实视频卡片，新页分别模拟 200、410、网络中断、415。关闭新页后同私教、节点、题目、消息 ID，scrollTop 均 800→800，链接纵坐标 281→281，继续对练后答案一致 | 仅外页请求断网。415 表示不支持的媒体类型，系统无播放器仍未测 |

**复现与定位**

- 输入框选中第 2 至 5 位之间的文字，打开选文后改变视口，按 Esc。此时选区仍在，继续输入需重新聚焦。建议在 `reading-bridge.js` 的 `clear()` 移除弹窗时核对焦点恢复。
- 带文字和文件退出 A，再登录 B 写草稿，退出后回 A。两边均显示空草稿。`app.js` 的 `clearSession()` 和 `conversation.js` 的 `conversationClear()` 主动清理会话草稿，需分开看账号隔离和退出后恢复。
- 初次合成视频页遗漏 UTF-8 导致乱码。另一次入场动画期间读到 285→281 的偏移。补齐响应编码并等待有限动画完成后，连续两轮严格比对通过。Android 壳对 `ACTION_VIEW` 抛出 ActivityNotFoundException 或 SecurityException 时有提示分支，仅做源码检查。仍需在无处理应用的隔离设备上实际点击，核对提示、消息、题号和续答。
- 旧 MuMu 外链指向 example.invalid，按服务规则归类为阅读链接，旧截图不能证明视频卡片或断网通过。设备脚本现用稳定 ID 与滚动位置断言，Wi-Fi 关闭和点击分屏入口最多记部分覆盖。修正了 Reader 清理组件名、带内嵌引号的正文断言和无需提交时的 /turn 断言。本次设备复跑仅覆盖分享专项。视频回跳仍以桌面模拟结果为准。

## 不接设备的复跑

从仓库根目录使用装好项目依赖、Playwright 和 Chrome 的环境。浏览器脚本成功时重写上述 Chrome 记录和三张合成截图。

```powershell
$env:PYTHONPATH = (Resolve-Path .\services\coach).Path
$env:PYTHONUTF8 = '1'
python -B -m pytest -q -p no:cacheprovider tests/device35/test_device_binding.py
python -B tests/device35/browser.py
python -B tests/browser_reading_bridge.py
python -B -m pytest -q -p no:cacheprovider tests/test_learning_links.py
```

本次复跑结果为 21 条 Chrome 检查通过、原桥接回归通过、链接测试 9 passed，另有一条 Starlette/httpx 弃用提示。设备绑定、退出码和清理另有 30 个替身用例通过，覆盖非零实例、端口不匹配、离线、重复记录、配置异常和清理前端口重分配。这些用例替换了子进程调用，未运行 MuMu 或 ADB。

## 历史 MuMu 结论

本组交付独立设备测试壳、合成阅读器、可复跑脚本、结果矩阵和应用内证据。生产壳、公共页面和服务端没有改动。

MuMu 上已实际通过：测试账号登录、打开合成未完成题、输入答案、Android `ACTION_SEND` 系统分享选择器进入选文页、将含换行的 23 字中文文本只追加一次到已有草稿，以及关闭第二次选文页后重新进入同一私教确认草稿未变。每项观察期间 `/turn` 增量为 0。没有真实外发或模型请求。

MuMu 上复现两项客户端集成问题：系统选中文字后，长按菜单只有复制和分享，虽然 Android 包管理器能查到测试壳的 `PROCESS_TEXT` 接收器；活动题进程回收后同一 exercise ID 恢复，已输入答案为空。文件选择器、账号切换、长文边界、分屏及视频断网等没有形成可靠验收。MuMu 不是 OPPO/ColorOS 真机。

## 环境

- MuMu Player 6.8.23.0，Android 15.0 / SDK 35。
- WebView：`com.android.webview` 110.0.5481.154.1。
- 分辨率 1440×2560，density 640，应用竖屏 CSS 视口约 360×616。
- 输入法为 Sogou ChuiZi。真实输入法、OPPO 小窗、ColorOS 行为未测。
- 仅使用随机 `dev.atlasmind.device35.t…` 测试包、独立临时 SQLite、两个合成账号、脚本模型和合成问题/附件。测试探针仅在临时包获得窗口焦点时读取布尔值、数字、尺寸与点击坐标；真实点击、Android 选择器、返回键和方向切换仍由 ADB 触屏/按键执行。

## 文件与证据

- `tests/device35/Reader.java`：独立合成阅读器，能长按选文、启动系统 `ACTION_SEND`、生成测试自有 Downloads 文档。
- `tests/device35/run.py`、`tests/device35/run.ps1`：临时服务、DB、随机包构建、真实 Android UI 操作、逐项断言和清理。
- `results.md`、`results.json`：合并后的最终结果。
- `results-send-success.md`、`results-send-success.json`：成功的 `ACTION_SEND` 单项结果。
- `results-send.md`、`results-send.json`：之后一次冷启动重跑；登录页阶段超时，列为未完成尝试。

应用内证据均为合成材料：

- [Android 选文工具栏](native-process-text-selection-diagnostic.png)：所选文本高亮，菜单只显示复制/分享。
- [活动题与输入前状态](active-synthetic-question.png)、[输入的答案](active-synthetic-answer.png)、[进程回收后答案丢失](active-answer-after-process-recycle.png)。
- [真实 ACTION_SEND 导入到原草稿](send-accepted-to-unsent-draft.png)。
- [壳冷启动登录页](shell-cold-start-diagnostic.png)。
- [离开外部页面后观察到的作答页](video-return-to-original-question.png)。该图只作为探索证据，关联题目 ID 的自动断言未通过，因此视频回跳不算验收通过。

## 结果概览

逐项状态见 [results.md](results.md)。成功的分享路径来自独立 MuMu 运行：Reader 的真实 Android 分享选择器打开测试壳，再点合成私教，在输入框中追加文本。第二次分享取消后回到私教并复核原草稿签名不变。两项流程 `/turn` 增量均为 0。

一次完整生命周期探索曾在 MuMu 上量到键盘开合三轮、横竖屏切换三轮及 320 CSS px 逻辑窄屏三轮；随后测试流程因进程回收丢作答和 ADB offline 中断。它们不作为本轮最终通过项。逻辑 320 px 是 `wm size` 分辨率覆盖，不是系统分屏。MuMu Recents 未提供可执行的真实分屏入口。

## 最短复现

### PROCESS_TEXT 没出现在系统选文菜单

1. 启动随机公开测试壳和同次构建的合成 Reader。
2. Reader 中长按整段合成中文文本，确认选区起止为 0 和 23。
3. 观察 Android 浮动选文菜单：只有复制、分享，没有“带到私教”。
4. 同一测试包的 Android package query 能查到 `PROCESS_TEXT` / `text/plain` 接收器。

影响是 MuMu 上无法从原生选文菜单启动客户端接收流程。建议主开发在目标 Android/WebView 版本核实 `PROCESS_TEXT` intent-filter 的系统发现和动作展示条件；不要用直接 Intent 测试替代真实菜单验收。OPPO/ColorOS 需真机重新验证。

### 进程回收丢活动题答案

1. 合成账号 A 登录，打开标题为“合成未完成题”的未完成练习。
2. 在作答区输入 `unfinished synthetic answer`，检查题目 ID 与文本。
3. 对随机测试包执行 `am force-stop`，确认旧 PID 消失，再冷启动并回同一私教。
4. 实测 PID 改变、exercise ID 相同，作答框为空；没有新增 `/turn`。

建议客户端将进行中的回答用账号、私教和 exercise ID 做稳定键保存，并在重新打开同 ID 题目时恢复。此任务不允许改生产壳，因此这里只记录复现。

### 文件选择器（旧版记录，最新复测见页首）

独立流程先在“更多工具”点“文件”，但自动 UI 探针没有稳定触发可见文件控件并进入系统 `ACTION_OPEN_DOCUMENT`。没有选中或上传文件，不能据此断言生产选取器行为。主开发需在实际 Android 设备确认“更多工具 → 文件”打开系统选择器，再以本脚本生成的 `Atlas35-attachment.txt` 复测。无附件导入结果。

## 设备复跑（需另行准备隔离实例）

只在无用户资料的专用 MuMu 实例上运行。默认选择实例 0，其他专用实例用 `DEVICE35_INSTANCE` 指定单个数字索引。需 Android SDK 36 平台及 Build Tools、JDK 21、MuMuManager.exe。用 ANDROID_HOME、JAVA_HOME、DEVICE35_MUMU_MANAGER 指定 SDK、JDK 目录和管理器可执行文件路径。Python 依次取 DEVICE35_PYTHON 指定的可执行文件、已激活的虚拟环境、仓库 .venv、PATH。

```powershell
$env:PYTHONPATH='services/coach'
$env:PYTHONUTF8='1'
.\tests\device35\run.ps1
```

完整脚本尝试冷/热选文、活动题、账号/草稿、附件、键盘、方向、窄视口、分屏、进程回收和视频回跳，并把每一步写入 `docs/device35/runs/<随机目录>/` 下的 JSON 和 Markdown。目录默认不入 Git，复跑不会覆盖旧设备证据。分享路径可单独跑：

```powershell
$env:DEVICE35_PHASE='send'
.\tests\device35\run.ps1
Remove-Item Env:DEVICE35_PHASE
```

脚本先读取 `MuMuManager info -v <索引>`，要求返回同一 index、已启动的进程和 Android、adb_host_ip 或 adb_host 为 127.0.0.1 及有效 adb_port。若设置了 `DEVICE35_SERIAL`，它必须与该实例的本地端点完全一致。还需在 ADB 列表中唯一匹配在线设备。每次定向 ADB 调用和管理器清理前均复核实例及端口，无法匹配时拒绝操作，清理失败需人工核查。收尾时对独立 MuMu 实例做了绑定实测。6.8.23 的字段为 adb_host_ip，现可识别并执行只读连通性检查。两个地址字段不一致时拒绝操作。此检查不计为设备全流程复跑。

不要把逻辑窄屏写成分屏；真实 split-screen 要在系统 Recents 中进入并核对分屏窗口。

## 历史设备编译记录

`tests/device35/Reader.java` 以 JDK 21、Android 36 SDK 编译通过；只有 `-source 8 -target 8` 选项过时警告。Android Studio/Gradle 安装包构建、OPPO 真机和 ColorOS 未测。

## 历史实例清理状态

每次正式运行的 `finally` 会恢复屏幕方向、显示覆盖、Wi‑Fi 与飞行模式，卸载精确随机包并删除本次 ADB reverse。最终人工核对状态为自动旋转 1、用户方向 0、1440×2560、飞行模式 0、Wi‑Fi 1；无 `dev.atlasmind.device35.*` 包和 reverse 映射。MuMu 实例最初未运行；本轮后续为检查重新启动过一次，结尾已通过 MuMu 正常 shutdown 恢复关闭状态。

## Android 尚未验证

- OPPO/ColorOS 真机、厂商小窗、真实系统输入法差异。
- PROCESS_TEXT 实际进入应用；活动作答时拒绝选文。
- 既有附件在切账号或冷启动后的隔离恢复。系统选择文件已在分享专项通过。
- 两个账号实际退出/登录切换；7601 字符超长选文。
- split-screen 三轮缩放、视频回题与断网无播放器行为的稳定 ID 断言。
- 活动题答案进程回收是已复现失败项，等待主开发修复后复测。

**边界：** 没有缺失的服务端字段可以解决上述 UI/壳行为。本组未改服务端和生产提示词。
