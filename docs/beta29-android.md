# Beta #29 B · Android 练习恢复与通知

## 本次修改

普通练习提醒发出后，账号或约定仍可能变化。旧流程依赖本地列表，存在改期后点击旧通知仍能进入私教的风险。现在每条通知绑定账号、私教、计划版本和精确到期时间。点击时先消费一次性回执，再核对系统权限、通知渠道和服务端当天的 `late` 记录。撤销、改期、账号变化或旧请求返回时不会借用旧缓存跳转。

生产改动限于公开壳的 `MainActivity.java` 和 `PracticeReminder.java`。小课仍由原来的流程判断能否续练。共享登录、前端草稿保存、教法与调度都没有改动。

## 实测结果

以 `0bdafe0` 开发，按 `94e9176` 的启动流程完成兼容。下表来自兼容后的公开壳，临时检出还包含地图分支的 `74fbd8f`。使用合成账号、本地 SQLite 和脚本模型。详见[脱敏实测记录](mobile/beta29-android/result.json)。

| 操作 | 观察结果 |
| --- | --- |
| 在临场对练输入合成草稿，收键盘，系统返回，再从小课续练打开原题 | 键盘已显示。返回时题目 ID 和草稿保留。整个恢复过程没有新增作答。 |
| 按 Home 后重新调起同一个 Activity | 用系统前台记录确认应用离开后再次回到前台，并核对原题 ID 和草稿。[切回后的画面](mobile/beta29-android/lifecycle-app-return.png) |
| 在前台切横屏再转回 | WebView 从 360×616 变为 640×336 CSS 像素。回到竖屏后草稿仍在。 |
| 尝试息屏和唤醒 | MuMu 在电源键操作前后均为 Awake。未观察到休眠，锁屏恢复待实机验证。 |
| 退后台后用 `am kill` 回收测试进程，确认进程消失再重开 | 进程号已改变。没有自动打开练习。手动打开可回同一题，未发送的草稿丢失，未重复作答。 |
| 12 行私教列表滚至最后一条 | 末行底部 520、应用底栏顶部 536，相隔 16 CSS 像素。左右边界 13–347，视口宽 360。[末行与底栏](mobile/beta29-android/bottom-list-above-navigation.png) |
| 通知权限拒绝、允许、撤销 | [拒绝](mobile/beta29-android/permission-denied.png)时无小课通知，[允许](mobile/beta29-android/permission-allowed.png)后出现。撤销后系统权限关闭，已无该通知。 |
| 打开当前小课通知，重复点击 | 仍在原题，新增 `POST /turn` 为 0 次。 |
| 使小课过期或删除私教后点击 | [过期](mobile/beta29-android/notification-expired.png)后结束且清理旧通知。[已删私教](mobile/beta29-android/notification-deleted-coach.png)的通知不再打开原题。 |
| A 发出通知，换 B 的本地登录态，回收进程后点 A 的旧通知 | [冷启动只显示 B](mobile/beta29-android/notification-cross-account.png)，未打开 A 的练习。再通过正常退出和登录界面由 B 切换到 A，未显示 B 的练习。 |
| 无厂商专属能力时等普通提醒到期并点击 | 系统实际投递了通知，[点击后进入对应私教](mobile/beta29-android/notification-standard.png)，没有恢复已失效的小课通知。 |

权限和系统通知由 Android 本身处理。过期场景使用可控的服务端时间。普通提醒在投递后才改期、取消、断网、北京时间跨日等分支由临时 API、生产 Java 解析代码及 Node 执行器验证，尚未逐项在系统通知栏实测。

初验时后台 WebView 仍能响应探针。为避免误判，最终脚本核对系统的 `topResumedActivity`，以同题和草稿断言验证切回，并在截图前后检查实际前台包。调试截图和模拟器桌面均未纳入证据。

## 复现环境和命令

MuMu 6.8.23.0，Android 15 / SDK 35，WebView 110.0.5481.154.1，搜狗输入法。显示尺寸 1440×2560，density 640。测试使用 Android 返回键和 Home 键，输入 ASCII 草稿。没有连接 OPPO 真机。

1. 准备 Windows、JDK 21、Node、Android SDK 36 和项目 Python 测试环境。将 `JAVA_HOME` 和 `ANDROID_HOME` 指向本机安装位置。启动专用 MuMu，并通过 ADB 连接。
2. 脚本可自动选取唯一的本地模拟器。多设备时用 `BETA29_SERIAL` 指定本机模拟器，可用 `BETA29_ADB` 指定 ADB 路径。测试会尝试调整该实例的屏幕方向、息屏和唤醒。请使用合成数据，避免存放个人资料。
3. 在仓库根目录运行以下命令。设备脚本会更新证据目录中的截图，建议使用临时检出目录。终端 JSON 中的随机包名和练习标识已从随附记录中移除。

```powershell
$env:PYTHONPATH = (Resolve-Path 'services/coach').Path
$env:PYTHONUTF8 = '1'
$env:PATH = "$env:JAVA_HOME\bin;$env:ANDROID_HOME\platform-tools;$env:PATH"
python -m pytest -q tests/test_beta29_reminder.py tests/test_ability_delivery.py -k 'reminder or private_schedule'
python tests/browser_beta29_android.py
```

专项测试 6 项通过，2 项未选中。设备回归通过。公开壳仅在临时副本中加入测试探针，使用随机测试包和临时端口。结束后已核对随机包卸载、端口转发清除和屏幕旋转设置恢复。没有覆盖内测应用或使用外部模型。

## 交给主开发的复现

进入临场对练，在第 1 问输入一段未提交的文字，按 Home，在后台回收应用进程，重新进入同一账号、私教和练习。原题可手动恢复，输入框为空。建议由前端按账号、私教和练习 ID 存取草稿，仅在题目仍有效且身份完全匹配时恢复。提交、换题和退出账号时应清理，不自动发出作答。

OPPO 真机仍需检查 ColorOS 锁屏与解锁、横竖屏切换、双岛遮挡、真实中文候选栏、侧滑返回、厂商通知能力及进程回收。模拟器测得的底栏间距仅适用于应用内导航。

## 与主线 `94e9176` 的兼容复核

主线在开发期间增加了选文和分享入口。针对启动回调的冲突，在 B 分支复用主线的 `pageReady`，并让新的选文请求使等待中的提醒失效。普通提醒不能抢占已打开的选文确认框。小课通知类 `LessonNotice` 仍是同一个包级类，移动到 `MainActivity` 之前以兼容旧测试的探针装配。

- 离线 Gradle 8.14.3 的 `assembleDebug` 通过。使用 JDK 21、Android SDK 36 和缓存的同版本 AGP。SDK XML 版本、Java 8 和弃用警告仍在。
- 公开壳测试装配通过，包括 `browser_issue16_continuity.py` 和 `browser_beta29_android.py` 的临时测试包。后者随后在专用 MuMu 上进行了上表所示的完整复验。
- 兼容版与地图 `74fbd8f` 在临时目录共同验收，`python -m pytest -q -rs` 通过 584 项，保留一条已有的 Starlette/httpx 弃用提示。14 套桌面 Chrome 脚本通过，含 `browser_reading_bridge.py`、`browser_issue16_continuity.py` 和 `browser_beta29_sources.py`。
- 合并后的选文与通知抢占顺序使用临时 JVM 和 Node 替身验证。两者同时到达的设备行为仍需实测。以上复核没有改动共享登录、会话或前端代码。

若离线构建环境已有 AGP 实体、缺少插件标记，可用下列临时 Gradle 初始化脚本将插件映射至同版本本地模块。将脚本保存到项目外，用 `gradle -p apps/reference-android -I <脚本路径> --offline --no-daemon assembleDebug` 复验。

```groovy
settingsEvaluated { s ->
    s.pluginManagement.resolutionStrategy.eachPlugin {
        if (requested.id.id == "com.android.application") useModule("com.android.tools.build:gradle:" + requested.version)
    }
}
```
