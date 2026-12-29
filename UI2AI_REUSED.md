# AtlasMind · UI2AI 组件复用清单

2026-12-27 · 知识库 `D:/Projects/UI2AI` · 索引 `kb/index/index.jsonl` · [打开 UI2AI Gallery](file:///D:/Projects/UI2AI/kb/gallery.html)

## 移动端 29

底栏已从 ui-0314 换为 ui-0322，ui-0315 的试验凹槽已撤下。选中位置按五等分计算。切页过渡 660 毫秒，拖动时不排队。登录和广场沿用原来的两个参考。以下位置均相对于 `apps/reference/`。文件中保留源组件使用的动画和结构，把演示循环、假数据和声音换成实际事件。

| 编号 | 组件 | 用途 | 项目位置 | 复用方式 | 许可与商用 | 预览 | 两个候选与差别 |
|---|---|---|---|---|---|---|---|
| ui-0322 | 双岛开合 | 底栏，选中圆横拖，两侧底座按空隙开合 | island.js · nav / mount | 改写 | MIT，允许商用，保留版权与许可 | [预览](file:///D:/Projects/UI2AI/kb/items/ui-0322/preview/index.html?mode=live) | ui-0317 磨砂透镜放大图标、ui-0323 墨滴相连强调流动 |
| ui-0198 | 极简苹果开关 | 对话设置，按压拉长和弹簧滑块 | island.js · bindSheet | 改写 | MIT，允许商用，保留版权与许可 | [预览](file:///D:/Projects/UI2AI/kb/items/ui-0198/preview/manual.html) | ui-0199 果冻弹跳开关更夸张、ui-0201 液态玻璃开关更透明 |
| ui-0364 | 橡皮搜索框 | 广场和地图搜索框聚焦拉伸 | island.css · rubber | 改写 | PolyForm NC 1.0.0，仅非商业，保留声明和原文 | [预览](file:///D:/Projects/UI2AI/kb/items/ui-0364/preview/index.html) | ui-0453 对焦搜索强调焦点、ui-0600 展开搜索更省空间 |
| ui-0367 | 潮汐进度 | 成长页每条路线按通过率填充液面 | island.js · tide | 改写 | PolyForm NC 1.0.0，仅非商业，保留声明和原文 | [预览](file:///D:/Projects/UI2AI/kb/items/ui-0367/preview/index.html) | ui-0403 分段圆环呈现分段、ui-0376 下载进度环以勾号收尾 |
| ui-0379 | 书签收藏 | 收藏回答时书签弹起填色 | island.css · bmFill | 改写 | PolyForm NC 1.0.0，仅非商业，保留声明和原文 | [预览](file:///D:/Projects/UI2AI/kb/items/ui-0379/preview/index.html) | ui-0417 星标闪耀突出确认、ui-0614 吸入收藏强调去向 |
| ui-0393 | 铃铛通知 | 我的，收到未读私教来信时摇铃 | island.css · mailRing | 改写 | PolyForm NC 1.0.0，仅非商业，保留声明和原文 | [预览](file:///D:/Projects/UI2AI/kb/items/ui-0393/preview/index.html) | ui-0406 通知堆叠呈现多条、ui-0510 角标适合单一状态 |
| ui-0398 | 纸飞机 | 聊天输入区发送纸飞机 | island.css · ppPlane / island.js · fly | 改写 | PolyForm NC 1.0.0，仅非商业，保留声明和原文 | [预览](file:///D:/Projects/UI2AI/kb/items/ui-0398/preview/index.html) | ui-0422 云端上传适合附件、ui-0424 复制完成以勾号反馈 |
| ui-0400 | 爱心迸发 | 广场喜欢教练时心形粒子 | island.js · heart | 改写 | PolyForm NC 1.0.0，仅非商业，保留声明和原文 | [预览](file:///D:/Projects/UI2AI/kb/items/ui-0400/preview/index.html) | ui-0379 书签收藏更克制、ui-0417 星标闪耀偏星形 |
| ui-0402 | 正在输入 | 对话等待时显示跳动圆点和真实状态 | studio.js · liveProgress | 改写 | PolyForm NC 1.0.0，仅非商业，保留声明和原文 | [预览](file:///D:/Projects/UI2AI/kb/items/ui-0402/preview/index.html) | ui-0413 信号扫描适合搜索、ui-0425 双弧旋转占位更小 |
| ui-0408 | 折叠面板 | 工具面板折叠和展开 | island.css · atlasSheet details | 改写 | PolyForm NC 1.0.0，仅非商业，保留声明和原文 | [预览](file:///D:/Projects/UI2AI/kb/items/ui-0408/preview/index.html) | ui-0522 展开全文面向长文、ui-0581 折叠展开适合大块内容 |
| ui-0410 | 骨架加载 | 成长今日任务请求中的骨架占位 | progress.js · loadAgenda | 改写 | PolyForm NC 1.0.0，仅非商业，保留声明和原文 | [预览](file:///D:/Projects/UI2AI/kb/items/ui-0410/preview/index.html) | ui-0535 线性加载更轻量、ui-0516 描边加载适合轮廓 |
| ui-0411 | 下划线标签 | 地图筛选和广场分类的拉伸下划线 | island.js · underline / stretch | 改写 | PolyForm NC 1.0.0，仅非商业，保留声明和原文 | [预览](file:///D:/Projects/UI2AI/kb/items/ui-0411/preview/index.html) | ui-0387 粘滞标签栏适合长页、ui-0595 弹性标签改用面状指示 |
| ui-0416 | 翻页日历 | 成长周历的翻页日期 | island.js · calendar / setup | 改写 | PolyForm NC 1.0.0，仅非商业，保留声明和原文 | [预览](file:///D:/Projects/UI2AI/kb/items/ui-0416/preview/index.html) | ui-0396 滚轮计数器适合数字、ui-0438 槽轮翻页突出机械感 |
| ui-0420 | 密码可见 | 登录密码可见性与眨眼 | motion.js · password / app.js · login | 改写 | PolyForm NC 1.0.0，仅非商业，保留声明和原文 | [预览](file:///D:/Projects/UI2AI/kb/items/ui-0420/preview/index.html) | ui-0419 挂锁解锁强调权限、ui-0407 密码输入适合短码 |
| ui-0424 | 复制完成 | 复制回答成功后切换对勾 | island.js · copied | 改写 | PolyForm NC 1.0.0，仅非商业，保留声明和原文 | [预览](file:///D:/Projects/UI2AI/kb/items/ui-0424/preview/index.html) | ui-0437 擒纵确认偏机械、ui-0417 星标闪耀更明亮 |
| ui-0428 | 步骤进度 | 路线步骤状态、当前点脉冲 | shelf.js · routeTrace / map.js · routePreview | 改写 | PolyForm NC 1.0.0，仅非商业，保留声明和原文 | [预览](file:///D:/Projects/UI2AI/kb/items/ui-0428/preview/index.html) | ui-0403 分段圆环省宽度、ui-0367 潮汐进度突出比例 |
| ui-0431 | 头像堆叠 | 续练和个人页的叠放头像 | island.js · faces / setup | 改写 | PolyForm NC 1.0.0，仅非商业，保留声明和原文 | [预览](file:///D:/Projects/UI2AI/kb/items/ui-0431/preview/index.html) | ui-0397 卡片扇形强调深度、ui-0386 景深堆叠弱化后排 |
| ui-0470 | 连续打卡 | 按实际有足迹的自然日去重统计连续学习 | island.js · streak | 改写 | PolyForm NC 1.0.0，仅非商业，保留声明和原文 | [预览](file:///D:/Projects/UI2AI/kb/items/ui-0470/preview/index.html) | ui-0416 翻页日历突出日期、ui-0396 滚轮计数器突出变化 |
| ui-0513 | 地图选点 | 地图总览的抬起图钉和定位涟漪 | shelf.js · routeTrace | 改写 | PolyForm NC 1.0.0，仅非商业，保留声明和原文 | [预览](file:///D:/Projects/UI2AI/kb/items/ui-0513/preview/index.html) | ui-0730 地图聚合用于密集点、ui-0378 涟漪面板突出落点 |
| ui-0534 | 新消息提示 | 长对话回到底部的最新消息胶囊 | motion.js · enter / island.css · messageIn | 改写 | PolyForm NC 1.0.0，仅非商业，保留声明和原文 | [预览](file:///D:/Projects/UI2AI/kb/items/ui-0534/preview/index.html) | ui-0510 角标强调数量、ui-0426 滚动提示突出方向 |
| ui-0183 | 弧形焦点画廊 | 登录肖像和教练广场滑动选人 | motion.js · gallery / discover.js | 仅参考 | MIT，允许商用，保留版权与许可 | [预览](file:///D:/Projects/UI2AI/kb/items/ui-0183/preview/manual.html) | ui-0184 环形滑廊显示更多、ui-0186 堆叠换卡集中看一张 |
| ui-0197 | Sonner 堆叠弹窗 + Vaul 景深抽屉 | 附件和工具下拉关闭与背景景深 | motion.js · drawer / ui.js | 仅参考 | MIT，允许商用，保留版权与许可 | [预览](file:///D:/Projects/UI2AI/kb/items/ui-0197/preview/manual.html) | ui-0190 Motion 弹簧微交互与共享展开强调入口关联、ui-0191 Lenis 惯性阻尼平滑滚动画廊侧重长内容 |

## 移动端 30 · 按钮交互

以下位置相对于 `apps/reference/`。主操作、播放、选择区与普通行使用不同反馈。保留原本的双岛、地图手势和已有专用动画。附件保留真实选择器，录音波纹不表示音量，筛选保持单选且可再次点击取消。

| 编号 | 组件 | 用途 | 项目位置 | 复用方式 | 许可与商用 | 预览 | 两个候选与差别 |
|---|---|---|---|---|---|---|---|
| ui-0377 | 挤压播放 | 专注计时、节拍器启停 | practice.js · actions.js release | 改写 | PolyForm NC 1.0.0，仅非商业，保留声明和原文 | [预览](file:///D:/Projects/UI2AI/kb/items/ui-0377/preview/index.html) | ui-0389 果冻按钮回弹更强、ui-0385 波形拖动适合音频定位 |
| ui-0378 | 涟漪面板 | 普通按钮、图标、列表和弹层的触点反馈 | actions.js ink · actions.css | 改写 | PolyForm NC 1.0.0，仅非商业，保留声明和原文 | [预览](file:///D:/Projects/UI2AI/kb/items/ui-0378/preview/index.html) | ui-0375 磁力点阵强调距离、ui-0389 果冻按钮强调位移 |
| ui-0389 | 果冻按钮 | 主操作轻微挤压回弹 | actions.js release | 改写 | PolyForm NC 1.0.0，仅非商业，保留声明和原文 | [预览](file:///D:/Projects/UI2AI/kb/items/ui-0389/preview/index.html) | ui-0377 挤压播放强调纵向回弹、ui-0378 涟漪面板保留原轮廓 |
| ui-0391 | 菜单变形 | 更多工具加号、面板关闭图标 | actions.css menuCross · .chatComposer | 改写 | PolyForm NC 1.0.0，仅非商业，保留声明和原文 | [预览](file:///D:/Projects/UI2AI/kb/items/ui-0391/preview/index.html) | ui-0383 径向菜单展开选项、ui-0395 墨水开关强调状态 |
| ui-0422 | 云端上传 | 附件入口分批上浮 | actions.css uploadLift · app.js chatAttachmentMenu | 改写 | PolyForm NC 1.0.0，仅非商业，保留声明和原文 | [预览](file:///D:/Projects/UI2AI/kb/items/ui-0422/preview/index.html) | ui-0376 下载进度环显示比例、ui-0516 描边加载适合未知时长 |
| ui-0423 | 拖入删除 | 删除私教的桶盖反馈，保留独立确认 | ui.js · actions.js release | 改写 | PolyForm NC 1.0.0，仅非商业，保留声明和原文 | [预览](file:///D:/Projects/UI2AI/kb/items/ui-0423/preview/index.html) | ui-0378 涟漪面板弱化危险图形、ui-0389 果冻按钮强调回弹 |
| ui-0430 | 语音脉冲 | 开始采集后的录音波纹 | media.js recordVoice · actions.css voicePulse | 改写 | PolyForm NC 1.0.0，仅非商业，保留声明和原文 | [预览](file:///D:/Projects/UI2AI/kb/items/ui-0430/preview/index.html) | ui-0385 波形拖动适合回听、ui-0393 铃铛通知适合短提示 |
| ui-0432 | 标签多选 | 广场多选能力、收起后单独移除、时长切换 | discover.js chooseGuideTask · actions.css chipCheck | 改写 | PolyForm NC 1.0.0，仅非商业，保留声明和原文 | [预览](file:///D:/Projects/UI2AI/kb/items/ui-0432/preview/index.html) | ui-0387 粘滞标签栏强调单选位移、ui-0380 拉伸开关适合独立选项 |
| ui-0516 | 描边加载 | 登录、收藏和喜欢请求的等待反馈 | actions.js busy · actions.css actionChase | 改写 | PolyForm NC 1.0.0，仅非商业，保留声明和原文 | [预览](file:///D:/Projects/UI2AI/kb/items/ui-0516/preview/index.html) | ui-0425 双弧旋转节省空间、ui-0535 线性加载突出进度 |
| ui-0536 | 置顶 | 私教置顶与取消后的列表让位 | library.js manageCoach · actions.js reorder | 改写 | PolyForm NC 1.0.0，仅非商业，保留声明和原文 | [预览](file:///D:/Projects/UI2AI/kb/items/ui-0536/preview/index.html) | ui-0540 拖动排序适合手动管理、ui-0538 侧栏收起强调侧向让位 |

## 移动端 31 · 信息层级和手势

以下位置相对于 apps/reference/。

| 编号 | 组件 | 用途 | 项目位置 | 复用方式 | 许可与商用 | 预览 | 两个候选与差别 |
|---|---|---|---|---|---|---|---|
| ui-0511 | 底部弹层 | 地图浮窗随手势收放 | motion.js browse · island.css | 改写 | PolyForm NC 1.0.0，仅非商业，保留声明和原文 | [预览](file:///D:/Projects/UI2AI/kb/items/ui-0511/preview/index.html) | ui-0538 侧栏收起以横向为主、ui-0427 卡片滑动强调前后顺序 |
| ui-0403 | 分段圆环 | 每周目标按天点亮 | studio.js weekDial · studio.css | 改写 | PolyForm NC 1.0.0，仅非商业，保留声明和原文 | [预览](file:///D:/Projects/UI2AI/kb/items/ui-0403/preview/index.html) | ui-0367 潮汐进度表现比例、ui-0428 步骤进度突出顺序 |
| ui-0522 | 展开全文 | 任务依据与其他任务分层展开 | progress.js loadAgenda · studio.css | 改写 | PolyForm NC 1.0.0，仅非商业，保留声明和原文 | [预览](file:///D:/Projects/UI2AI/kb/items/ui-0522/preview/index.html) | ui-0490 树形展开适合层级内容、ui-0511 底部弹层适合长文 |
| ui-0387 | 粘滞标签栏 | 每周天数与来信时长的弹性选中条 | motion.js radioRail · rhythm.css | 改写 | PolyForm NC 1.0.0，仅非商业，保留声明和原文 | [预览](file:///D:/Projects/UI2AI/kb/items/ui-0387/preview/index.html) | ui-0411 下划线标签适合顶栏、ui-0432 标签多选适合选择多天 |
| ui-0540 | 拖动排序 | 步骤重排答完后调整顺序 | motion.js bindOrderGrip · app.js drawOptions | 改写 | PolyForm NC 1.0.0，仅非商业，保留声明和原文 | [预览](file:///D:/Projects/UI2AI/kb/items/ui-0540/preview/index.html) | ui-0446 穿线排序强调排序路径、ui-0611 磁吸排序强调吸附 |
| ui-0520 | 单选跳跃 | 选择题的选中标记 | app.js drawOptions · actions.css | 改写 | PolyForm NC 1.0.0，仅非商业，保留声明和原文 | [预览](file:///D:/Projects/UI2AI/kb/items/ui-0520/preview/index.html) | ui-0480 三态勾选适合整组选择、ui-0481 划选勾选适合连续多选 |
| ui-0480 | 三态勾选 | 复习卡和日历全选、半选 | review-kit.js · review-kit.css | 改写 | PolyForm NC 1.0.0，仅非商业，保留声明和原文 | [预览](file:///D:/Projects/UI2AI/kb/items/ui-0480/preview/index.html) | ui-0481 划选勾选适合连续选择、ui-0520 单选跳跃适合互斥选项 |

## 许可及替换

- [MIT 原文](apps/reference/island-MIT.txt) · Copyright (c) 2026 夏夏的AI灵感。源自 xiaxia-motion/xiaxia-motion-library 的 a590b58。双岛开合和开关对应 37-nav-split、26-switch-apple。原示例 0183、0197 所带 Outfit 字体未复制，后续如使用需保留 SIL OFL 1.1，禁止单独出售字体。
- [DawnUI 原文](apps/reference/DawnUI-LICENSE.txt) · Required Notice: Copyright 2026 清晨方白晓 (Fang Baixiao in the morning)。表中 ui-0364 至 ui-0540 的 35 项均按 PolyForm Noncommercial 1.0.0 保留版权和许可原文，仅供非商业学习、研究和教学。商业使用前须另获作者授权。候选中的 DawnUI 组件同样适用。两份许可均随应用打包，可在我的 → 开源许可查看。
- 打开 Gallery 按编号、名称、描述或标签检索，按类型筛选或勾选「只看可手动」。卡片打开后按左右方向键切换。点「＋ 添加」标记后从首页复制编号，或直接说“把 ui-0322 换成 ui-0317”。替换时重核许可并更新本表。

### 交互节奏复核

ui-0322 双岛开合的手动切换采用原版 smoothstep 与 194 + 32 × 跨格距离毫秒。apps/reference/island.js 保存当前显示位置，ui.js 在换页时交接，motion.js 用同一时长同步页头和正文。点按相邻项 226 毫秒，跨四格 322 毫秒。抽屉进场与蒙层共用 280 毫秒，下拉退场 220 毫秒。没有新增上游代码依赖。登录继续采用 ui-0420。生产发行前须处理上表中的非商业许可。

### 七日集章

| 编号 | 组件 | 用途 | 位置 | 复用方式 | 许可 | 预览 | 可替换候选 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| ui-0214 | 多米诺翻牌进度条 | 亮起已完成的集章位 | apps/reference/club.js、club.css | 仅参考离散进度的翻转，原创三格 CSS，无上游源码、素材或音效 | 原例 MIT，直接复用须保留版权与许可 | [手动预览](file:///D:/Projects/UI2AI/kb/items/ui-0214/preview/manual.html) | ui-0212 乐高像素积木进度条适合增加阶段数，ui-0216 果冻糖霜进度条适合轻松活动 |

三格同时出现，跟随减少动态效果设置。星径标识与勋章独立绘制。

### 发行替换备选

此前核对过的候选中，ui-0314 伸缩标签适合广场筛选，切换后只展开所选项。ui-0214 已用于上面的集章动效参考。ui-0206 机械翻牌开关适合明确的二态设置。三者卡片均列为 MIT，采用时须保留版权与许可。密码输入和搜索优先使用原生控件，保留自动填充、读屏和减少动态效果。
