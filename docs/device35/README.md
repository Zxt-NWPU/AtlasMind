# Device 35 选文与续学核验

## 结论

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

### 文件选择器

独立流程先在“更多工具”点“文件”，但自动 UI 探针没有稳定触发可见文件控件并进入系统 `ACTION_OPEN_DOCUMENT`。没有选中或上传文件，不能据此断言生产选取器行为。主开发需在实际 Android 设备确认“更多工具 → 文件”打开系统选择器，再以本脚本生成的 `Atlas35-attachment.txt` 复测。无附件导入结果。

## 复跑

从本工作树仓库根目录：

```powershell
$env:PYTHONPATH='services/coach'
$env:PYTHONUTF8='1'
.\tests\device35\run.ps1
```

完整脚本尝试冷/热选文、活动题、账号/草稿、附件、键盘、方向、窄视口、分屏、进程回收和视频回跳，并把每一步写入 `results.json` / `results.md`。分享路径可单独跑：

```powershell
$env:DEVICE35_PHASE='send'
.\tests\device35\run.ps1
Remove-Item Env:DEVICE35_PHASE
```

脚本在操作前检查指定本地 MuMu ADB 为 `device`，不接远程设备。不要把逻辑窄屏写成分屏；真实 split-screen 要在系统 Recents 中进入并核对分屏窗口。

## 验证命令

从工作树根目录执行，`PYTHONPATH` 指向本工作树服务代码：

```powershell
$env:PYTHONPATH='services/coach'
$env:PYTHONUTF8='1'
& 'D:\Code\软创\AtlasMind\.venv\Scripts\python.exe' -m py_compile tests\device35\run.py
& 'D:\Code\软创\AtlasMind\.venv\Scripts\python.exe' -m pytest -q tests\test_learning_links.py
& 'D:\Code\软创\AtlasMind\.venv\Scripts\python.exe' tests\browser_reading_bridge.py
```

结果：脚本编译通过；链接服务测试 9 passed、1 个 Starlette/httpx 弃用警告；浏览器选文回归显示 `Cold selection, resize, same coach, cancellation and unsent drafts passed.` 浏览器测试不等于 Android 系统菜单测试。

`tests/device35/Reader.java` 以 JDK 21、Android 36 SDK 编译通过；只有 `-source 8 -target 8` 选项过时警告。Android Studio/Gradle 安装包构建、OPPO 真机和 ColorOS 未测。

## 清理状态

每次正式运行的 `finally` 会恢复屏幕方向、显示覆盖、Wi‑Fi 与飞行模式，卸载精确随机包并删除本次 ADB reverse。最终人工核对状态为自动旋转 1、用户方向 0、1440×2560、飞行模式 0、Wi‑Fi 1；无 `dev.atlasmind.device35.*` 包和 reverse 映射。MuMu 实例最初未运行；本轮后续为检查重新启动过一次，结尾已通过 MuMu 正常 shutdown 恢复关闭状态。

## 尚未验证

- OPPO/ColorOS 真机、厂商小窗、真实系统输入法差异。
- PROCESS_TEXT 实际进入应用；活动作答时拒绝选文。
- Android 文件选择器导入附件，既有附件在切账号/冷启动后的隔离恢复。
- 两个账号实际退出/登录切换；7601 字符超长选文。
- split-screen 三轮缩放、视频回题与断网无播放器行为的稳定 ID 断言。
- 活动题答案进程回收是已复现失败项，等待主开发修复后复测。

**边界：** 没有缺失的服务端字段可以解决上述 UI/壳行为。本组未改服务端和生产提示词。
