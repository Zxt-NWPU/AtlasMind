# Issue 16 · 对话与白灰界面

本文记录 C 组交付。主对话合入最新远端后的兼容修复、正式选项接口及统一测试结果见[收尾记录](issue16-final.md)，下方修改后截图已由最终合并版本重新生成。

## 开发前参考

2026-12-24 实际打开[豆包手机教程](https://mbzhu.net/frontend/web/index.php?id=218&r=site/datashow)，查看其[对话截图](https://www.mbzhu.net/attachment/20250324/1742808201202545.png)和[返回后的列表截图](https://www.mbzhu.net/attachment/20250324/1742808519458828.png)。路径为手机打开豆包 → 登录 → 对话 → 左上返回。截图展示对话和列表两种状态。没有登录豆包或在真机操作。

另核对[手机文字、语音与附件操作说明](https://post.smzdm.com/p/a5ren9wl/)和[长按消息操作录屏说明](https://www.douyin.com/shipin/7642533656728913935)。说明中的路径为输入框加号 → 相册、拍照或文件，长按消息 → 更多 → 选择操作。录屏页面可读取文字说明，未验证视频播放。借鉴集中附件入口和按需展开消息操作，保留 AtlasMind 的练习、引用、风险确认和恢复入口。

## 修改前

隔离账号、合成对话，桌面 Chrome 390 × 820。

![对话修改前](mobile/issue16/before-chat.png)
![工具修改前](mobile/issue16/before-tools.png)

## 本组计划与需求

- `app.js` 的消息呈现和工具菜单保留原有入口，减少重复身份与并列操作；专项结果只显示本次结果。
- `mobile-ui.css` 调整最终生效的聊天、输入框、菜单和公共控件颜色。保留 `rhythm.css` 已有打磨，局部处理冲突。
- 核验更多工具 → 更多练法、附件与语音入口，保留临场对练和原题回看。专项题由接口提供，用户主动提交。
- 在 320、390、432 像素检查长中文、浏览器字体放大、返回、草稿附件和断线恢复。真实输入法与设备另列。

## 实现与核对

- `app.js` 的 `chatMessage()` 将头像和名称放在正文上方。连续同一方消息隐藏重复身份，私教消息操作集中在身份行的菜单中。长按、右键和读屏按钮仍可打开菜单。`toolsMenu()` 保留临场对练、练习记录、更多练法和设置，附件提供照片、文件、音频、视频、拍摄与录音，具体类型由接口能力决定。拍摄通过系统文件选择器请求相机，实际行为取决于 WebView。
- `app.js` 的 `attemptVerdict()` 和 `lesson()` 在原消息显示本题独立、借助提示或待练。节拍只标自述记录，不代表演奏达标。`progress.js` 的 `pairs()`、`compareAttempts()` 和 `milestones()` 排除专项结果，避免计入主线改善。`studio.js` 的 `openEntry()` 仅为允许引用的非专项记录显示作答依据，专项仍可回看原记录。
- `ui.js` 为图标补充不可聚焦属性，按钮名称转义。`mobile-ui.css` 在最后加载，控制消息、输入和工具菜单。`rhythm.css` 局部调整聊天和地图的底色、阴影、节点与连线，保留当前节点、通过状态和选中描边。原有插画仍用于头像。
- 补查 [Duolingo 路径设计](https://blog.duolingo.com/new-duolingo-home-screen-design/)与[课程节点操作](https://blog.duolingo.com/ways-to-practice-in-duolingo/)，打开了[新课节点](https://storage.ghost.io/c/7a/33/7a33d0f4-927d-4fe8-a6bf-96131b5e76d4/content/images/2025/12/1-screenshot_complete-new-lesson.PNG)和[已完成节点](https://storage.ghost.io/c/7a/33/7a33d0f4-927d-4fe8-a6bf-96131b5e76d4/content/images/2025/12/2-screenshot_complete-review-lesson.PNG)截图。节点点击后显示与状态相符的动作。地图继续使用已有定位与状态属性。

390 × 820 桌面 Chrome，隔离账号与脚本回复。

| 对话 | 更多工具 |
| --- | --- |
| ![修改前对话](mobile/issue16/before-chat.png) | ![修改前工具](mobile/issue16/before-tools.png) |
| ![修改后对话](mobile/issue16/after-chat.png) | ![修改后工具](mobile/issue16/after-tools.png) |

![修改后地图](mobile/issue16/after-map.png)

## 复现与验证

在仓库根目录运行以下命令。

```powershell
$env:PYTHONPATH = 'services/coach'
.\.venv\Scripts\python.exe tests/browser_issue16_ui.py
.\.venv\Scripts\python.exe tests/browser_flow.py
node --check apps/reference/app.js
node --check apps/reference/ui.js
node --check apps/reference/progress.js
node --check apps/reference/studio.js
node --check apps/reference/map.js
git diff --check
```

专项脚本使用临时 SQLite、合成账号、独立端口和脚本回复。进入私教 → 更多工具 → 更多练法可查看专项入口。读图先输入错误单位，再输入正确单位，原消息显示借助提示；重新进入独立答题显示独立结果。节拍诊断记录自述，成长对照不出现专项记录。脚本还检查 320、390、432 宽度和浏览器 100%／150% 字体、缩小视口时发送键可见、附件和草稿经地图返回后保留。拦截一次请求模拟断网，核对同编号回执并手动恢复草稿。`browser_flow.py` 另覆盖消息操作、附件、返回及错误处理。

自动化测试使用桌面 Chrome，缩小视口仅模拟键盘占位。尚未验证真实输入法、读屏软件、相机和麦克风权限、Android 返回键及 OPPO 真机。生产模型未调用。按[评审模板](../.github/pull_request_template.md)保留截图与验证范围，分支、提交和 PR 由主对话统一处理。

交付清单

- [x] 合成数据的修改前后截图与操作路径。
- [x] 窄屏、字体模拟、草稿附件、返回与断线恢复回归。
- [ ] OPPO 真机、系统输入法和权限验证。
- [ ] 独立分支、提交及 PR 由主对话另行处理。
