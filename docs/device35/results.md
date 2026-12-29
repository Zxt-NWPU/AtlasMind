# Device 35 设备运行结果矩阵

环境：MuMu Player 6.8.23.0，Android 15 / SDK 35，WebView 110.0.5481.154.1，1440×2560、density 640，CSS 视口约 360×616，输入法 Sogou ChuiZi。不是 OPPO/ColorOS 实机。

状态含义：pass=隔离壳实际执行且断言通过；fail=实际行为与预期不符；blocked=设备或入口未能完成；partial=观察到部分行为但关键 ID/状态断言不足；not-run=没有可靠实测。turns 是临时 API 对话 turn 增量。

| 场景/试次 | 状态 | turns | 实际结果 |
| --- | --- | ---: | --- |
| 随机公开测试壳冷启动，第 1 次 | pass | 0 | 新进程、登录页、前台包名核验通过 |
| 合成账号 A 真实表单登录，第 1 次（成功 SEND 运行） | pass | 0 | 通过应用内登录表单进入私教 |
| 合成账号 A 冷启动重试 | blocked | 0 | 等待表单可用超时；此独立重试没有继续发请求 |
| ACTION_SEND 系统选择器接受导入，第 1 次 | pass | 0 | Reader→真实 Android 分享 chooser→应用导入页；23 个字符、引号和换行保持，追加一次，原草稿仍在；附件数 0→0 |
| ACTION_SEND 导入页取消，第 1 次 | pass | 0 | 回到同一私教；草稿与附件计数不变，无 turn |
| ACTION_SEND 系统 chooser 取消，第 1 次 | pass | 0 | 返回 Reader/原应用，没有导入页或 turn |
| PROCESS_TEXT 注册核对和原生选区菜单，第 1 次 | blocked | 0 | package query 可见 text/plain 接收器；真实长按选区 [0,23] 的系统菜单只有复制/分享，没有“带到私教”动作 |
| PROCESS_TEXT 在未登录/登录私教时实际导入 | blocked | 0 | 系统菜单不提供应用动作，不能用显式 Intent 冒充真实菜单验收 |
| PROCESS_TEXT 在作答页尝试 | blocked | 0 | 未出现可启动的系统应用动作；拒绝导入路径的完整 UI 断言没有建立 |
| 合成下载文件创建 | prepared | 0 | Reader 创建自有 MediaStore Downloads 文档 Atlas35-attachment.txt |
| “更多工具→文件”系统文件选择器 | blocked | 0 | 未能稳定点到可见文件入口，未选中文件、未上传；不宣称附件导入通过 |
| 既有附件随 ACTION_SEND 导入保留 | not-run | 0 | 成功 SEND 运行时原附件数为 0，不能证明非空附件保留 |
| 输入软键盘打开/关闭 | partial | 0 | 一次探索运行记录 3 轮开合；不是同一题/草稿端到端稳定断言 |
| 横屏→竖屏 | partial | 0 | 一次探索运行记录 3 轮；横屏约 640×336 CSS px、竖屏约 360×616 CSS px。回题状态未形成每轮完整证据 |
| 320 CSS px 逻辑窄屏 | partial | 0 | 一次探索运行记录 3 轮 wm size 逻辑覆盖；这不是 Android 分屏，之后流程因冷回收异常中断 |
| Android Recents 真分屏 | blocked | 0 | Recents 未显示可执行的分屏控件；未证明实际双窗/缩放 |
| 进程回收前活动题输入 | pass | 0 | 合成活动题中通过系统键盘输入 unfinished synthetic answer |
| 进程回收后原题/答案，第 1 次 | fail | 0 | force-stop 前后 PID 不同，exercise ID 相同；作答框为空，未新增 turn。截图复现：同题仍在、回答丢失 |
| 进程回收后原题/答案，第 2–3 次 | not-run | 0 | 第 1 次已复现失败，避免重复回收对设备造成额外干扰 |
| A→B→A 真实登出/登录与草稿附件隔离 | not-run | 0 | runner 有该路径，但此轮没有可靠完成记录 |
| 7601 字符超长中文选文/长引号换行 | not-run | 0 | 未形成可复核的系统选区和导入结果 |
| 从视频页返回原题 | partial | 0 | 外部浏览器打开 example.invalid 后视觉回到聊天；截图留存，但自动题目 ID 断言不匹配，不能算通过 |
| 视频断网/过期/无播放器回题 | not-run | 0 | 没有可靠的同一 exercise ID 与消息锚点断言 |
| Android 真实设备 3 次旋转/分屏/回收全套 | blocked | 0 | MuMu 部分探索不满足原工单要求的每次状态、选区、返回、草稿逐项记录 |
| OPPO / ColorOS 与真实系统输入法 | not-run | 0 | 没有 OPPO 设备，不以 MuMu 或 Chrome 代替 |

## 证据

- 原生长按选择菜单：native-process-text-selection-diagnostic.png
- 进程回收前题目：active-synthetic-question.png；回收前已输入答案：active-synthetic-answer.png；新 PID 后答案为空：active-answer-after-process-recycle.png
- ACTION_SEND 导入后的草稿：send-accepted-to-unsent-draft.png
- 冷启动登录界面：shell-cold-start-diagnostic.png
- 视频回跳仅部分视觉观察：video-return-to-original-question.png
- 分享成功记录：results-send-success.md；之后一次重试登录超时记录：results-send.md

图片均为临时公开测试壳中的合成内容，没有设备序列号、系统桌面或他人应用。

## 问题最短复现

1. 系统选文菜单没有客户端动作：在 MuMu 上运行合成 Reader，长按 23 字段落，看到只有复制/分享；同次临时包 package query 能找到 PROCESS_TEXT 接收器。影响：用户无法按系统菜单把选区交给私教。需主开发核对 Android 版本上的接收器声明/发现条件，再以真实菜单验证；不要用显式 Intent 替代。
2. 活动题答案进程回收丢失：合成账号打开“合成未完成题”，输入 unfinished synthetic answer，记下 exercise ID；对随机包 am force-stop，确认旧 PID 消失后冷启动回同一私教。新 PID、新页面仍指向同一题，但答案为空，/turn 增量为 0。影响：强制回收后需重输。建议用账号+coach+exercise ID 恢复未提交答案；本组未改生产代码。
3. 附件选择器未验证：生成合成 Downloads 文档后，从“更多工具”入口无法可靠打开系统 ACTION_OPEN_DOCUMENT。影响：没有系统文件选择器实际选取和附件导入证据。主开发应在设备上点真实可见入口复测，并确认附件只挂在当前账号/私教。
4. 视频回跳 ID 断言不匹配：探索页使用合成无效域名，手动回到聊天可见原活动题，但测试 predicate 使用标题而非稳定 ID，无法证明同一题。影响：外部播放器、断网、过期链接恢复仍待验。需用 exercise ID/消息锚点建立断言后重测。
5. 分屏设备能力缺失：MuMu Recents 无分屏入口。wm size 覆盖只测 CSS 窄视口，不代表 Android 分屏。需在支持分屏的 Android/OPPO 设备实际拖入分屏，逐次记录尺寸、草稿、附件、返回和提交数。

## 重跑

前置：启动 MuMu 实例 0，确认只有一个本机 TCP 设备 127.0.0.1:<port> 在线；不要选用远程 ADB。PowerShell 从此工作树根目录：

    $env:PYTHONPATH='services/coach'
    $env:PYTHONUTF8='1'
    .\tests\device35\run.ps1

仅跑 SEND 路径：

    $env:DEVICE35_PHASE='send'
    .\tests\device35\run.ps1
    Remove-Item Env:DEVICE35_PHASE

脚本会创建随机包名、独立 SQLite 与脚本模型；finally 清理测试包、ADB reverse、合成 Reader 文档并恢复屏幕/网络设置。每次运行结果写入 results.json 或 results-send.json。成功 SEND 结果来自成功运行；results-send.md 是后续登录超时重试，二者分开保留。复跑前不要把当前 offline ADB 设备视为可用；先正常启动 MuMu 并确认 device 状态。

## 非 Android 回归

- python -m py_compile tests/device35/run.py：通过。
- python -m pytest -q tests/test_learning_links.py：9 passed，1 个 Starlette/httpx 弃用警告。
- python tests/browser_reading_bridge.py：通过；覆盖 Chrome mobile viewport 的冷选文、resize、同教练、取消和未提交草稿，不代表 Android 原生菜单。
- Reader.java 用 JDK 21 + Android 36 android.jar 编译通过；Java 8 source/target 有过时参数警告。
- 当前 Python atlas.api 实际从本工作树 services/coach/atlas/api.py 导入，测试未借用 base worktree 的服务代码。

## 恢复及边界

测试前记录的设置为自动旋转 1、user rotation 0、物理尺寸 1440×2560、飞行模式 0、Wi-Fi 1。测试后设置一致；随机 dev.atlasmind.device35.* 包与 ADB reverse 列表为空。MuMu 初始关闭，最终通过 mumu-cli control -v 0 shutdown 正常关闭，MuMuManager info -v 0 返回 is_process_started=false 和 is_android_started=false。ADB 因模拟器关闭显示 offline，这是预期断开，不是留下运行实例。

没有 OPPO/ColorOS 真机、系统分屏、用户账号或真实模型验证。本组未改生产壳、公共前端、后端或提示词；没有可以由服务端字段修复的接口缺口。
