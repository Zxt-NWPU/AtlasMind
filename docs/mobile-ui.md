# 移动界面参考与验收

主开发、前端协作者和评审者执行[客户端协作约定](../apps/AGENTS.md)。每次改界面，在写代码前核对参考产品的同一操作，记录入口、状态和取舍。参考链接失效就补充可复核的来源。

## 本轮参考

### 节点内直接阅读

- [Moodle 课程网址](https://docs.moodle.org/503/en/URL_resource) 将外部资源放在具体学习活动里。节点详情沿用同一入口，点标题直接打开原站，减少在对话里翻找引用的步骤。
- [GOV.UK 链接](https://design-system.service.gov.uk/styles/links/) 用能单独读懂的标题表示目标，保留站点域名和外链图标，长标题换行，避免一排同名按钮。
- [GOV.UK 详情展开](https://design-system.service.gov.uk/components/details/) 默认只显示最相关的资料，阅读任务与其他来源按需展开。展开后使用正文大小，节点原有练习入口保持可达。

本轮查阅公开的手机界面截图、产品体验记录和官方帮助。没有登录第三方账号。外部界面只用于比对操作。

| 页面或组件 | 参考 | AtlasMind 的取舍 |
| --- | --- | --- |
| 聊天顶部、正文和输入 | [豆包手机截图](https://down.7po.com/apps/1403.html)、[手机对话首页](https://www.51wan.com/gonglue/ezma335/) | 保留单个私教身份。右侧依次是地图、练习记录、更多。气泡靠右，私教正文直接排在白底上。 |
| 回复和工具 | [豆包对话工具](https://www.mydown.com/appjc/474/271974.shtml)、[DeepSeek 输入区示例](https://finance.sina.com.cn/jjxw/2025-02-05/doc-ineimuvw2461864.shtml) | 朗读和复制直接放在正文后。长按或点更多可引用、收藏。附件入口用图标和短名称，其他练法按需展开。联网与思考开关保留在对话设置。 |
| 会话列表、搜索和广场 | [豆包产品体验记录](https://www.woshipm.com/ucd/6102782.html) | 私教列表只展示名字、消息预览和日期。搜索仍包含长期目标。广场保留分类、搜索、喜欢和头像，加入状态用对勾。 |
| 成长周历与目标 | [Apple 健身摘要与目标](https://support.apple.com/zh-cn/guide/iphone/ipha5dddb411/27/ios/27) | 今日可做的练习优先，周进度和修改目标放在同一区域。点日期可回看。 |
| 我的、偏好和设置行 | [微信设置分组示例](https://www.sohu.com/a/716202464_222118) | 每行一个操作。只有已设置偏好、周期或非零计数才显示对应内容，空值不加解释。 |

## 评审时查看

- 从会话进入聊天，确认可打开地图、练习记录、更多工具和消息操作，并能回到当前草稿。
- 320、390 和 432 像素宽度下检查顶栏、消息和输入框。检查中文长文本、附件、键盘和可访问名称。
- 后续变更逐项追加来源、日期和验收截图。按任务使用实际设备或注明模拟环境。

## 手机视口对照

截图来自 390 × 810 的 Chrome 视口，使用测试账号和合成对话。实际模型可用的附件类型会影响图标数量。

| 调整前 | 调整后 | 资料和练习 |
| --- | --- | --- |
| ![旧版欢迎页](mobile/quiet/previous-welcome.png) | ![新欢迎页](mobile/quiet/welcome.png) | ![附件和练习](mobile/quiet/menu.png) |

| 对话 | 成长 | 我的 |
| --- | --- | --- |
| ![中文对话](mobile/quiet/talk.png) | ![成长日历](mobile/quiet/growth.png) | ![设置列表](mobile/quiet/me.png) |

## 专项练习 · 2026-12-24

开发前核对 [Duolingo 专项训练入口和错题练习画面](https://blog.duolingo.com/guide-to-duolingo-practice-hub/)，参考按目标选择练习、按题型限制输入和完成后继续练。沿用上表的对话工具入口，按当前节点提供适用题型。专项结果只说明本次任务，避免显示为主线通关。屏幕上不显示内部教法或材料编号。

对照 [Datawrapper 的响应式条形图与数值标注](https://www.datawrapper.de/charts)。为手机保留两条同尺度横条和直接标注的读数。柱宽只来自服务端冻结数据，支持朗读。单位与动作按钮采用上面专项训练的按题型输入方式，点击只填写，提交仍由学员决定。

实测使用 Chrome 手机视口，见[读图初题 390px](mobile/skills/paper.png)、[单位纠错](mobile/skills/paper-retry.png)、[动作对照 320px](mobile/skills/uke-retry.png)、[答辩初稿 432px](mobile/skills/pitch.png)。真机输入法、ColorOS 系统卡片和大字号仍需设备验证。

## 导师头像 · 第十六轮

开工前查看 [Preply 导师档案](https://help.preply.com/en/articles/7863157-what-is-profile-score) 的居中头肩、目光清晰及中性背景要求，以及 [iPhone 联系人照片](https://support.apple.com/en-my/guide/iphone/iph18b749db1/27/ios/27) 的选取与确认流程。保留原有照片预览、确认和撤销入口。消息列表、聊天与广场共用同一套 3D 职业肖像，小图先看面孔，大图能辨认专业工具。白底、炭黑正文与淡蓝灰的选中态沿用原界面，系统字体。重点只放在头像，去掉重复的图案背景。

## 手机知识地图与按钮

开发前核对 [Obsidian 局部图](https://obsidian.md/help/plugins/graph) 的邻接深度、[Miro 分支](https://help.miro.com/hc/en-us/articles/360017730753-Mind-map)、[React Flow 缩放与适配](https://reactflow.dev/api-reference/components/controls) 和[按缩放层级切换细节](https://reactflow.dev/examples/interaction/contextual-zoom)。学员打开时先看当前点周围的真实依赖，纵向链只多显示一级以保留方向感。全图先适配，点选放大，学习路线可逐项跳转。保留原始地图和草稿，不为美化虚构关系。

- [菲茨定律](https://lawsofux.com/fittss-law/) 与 [Android 触控目标](https://developer.android.com/guide/topics/ui/accessibility/apps) 用于限定底部主操作和画布控件的位置，新控件以 48 CSS 像素为目标，真机还需按 dp 检查。
- [希克定律](https://lawsofux.com/hicks-law/) 和 [邻近原则](https://lawsofux.com/law-of-proximity/) 用于区分模式、定位和节点操作。首屏只突出一个主要动作，次要入口按用途成组。
- 对照 [Android 短标签按钮](https://developer.android.com/develop/ui/compose/components/chip)、[Material 图标按钮](https://m3.material.io/components/icon-buttons/guidelines)。放大、定位、关闭等使用图标和读屏名，教学语义和危险操作保留圆角短文字。遵循 [WCAG 拖动替代](https://www.w3.org/WAI/WCAG22/Understanding/dragging-movements)，通过搜索和列表即可选中每个节点。
- 微信式会话原位返回，参考 [Duolingo 练习](https://blog.duolingo.com/guide-to-duolingo-practice-hub/) 的任务入口和 [Android 计时通知](https://developer.android.com/reference/android/app/Notification.Builder) 的系统计时器。小课主动开启时才允许显示，停止或超时清理。
- 地图使用浅色画布、石墨色选中节点和暖橙流光，保留系统中文字体。布局从上到下为视图切换、可操作画布、当前步骤。缩小后，分支节点优先显示标题，完成标记移到角上。
- 大图导航另核对 [React Flow MiniMap](https://reactflow.dev/api-reference/components/minimap) 的视口定位和节点着色。只有图超出屏幕时显示缩略导航，点击可移动视口，不改变学习位置。小比例概览用顺序号取代不可读的长标题。

浏览器手机视口验收图使用合成节点和示例账号。[局部图](mobile/graph-focus.png) · [整张图](mobile/graph-full.png) · [教练广场](mobile/mentors-3d.png)

## 手机地图与大字布局

对照 [Miro 思维导图](https://help.miro.com/hc/en-us/articles/360017730753-Mind-map) 选择父节点和沿分支操作的过程、[React Flow 动态连线](https://reactflow.dev/examples/edges/animating-edges) 与[语义缩放](https://reactflow.dev/examples/interaction/contextual-zoom)，保留可追踪的路径，重点靠节点明暗和运动方向区分。首版深色铺得太满，改为整页白底和浅色等高线，石墨色 #252429 标记选中项，浅灰 #F5F4F6 表示分组，暖橙 #FF965C 表示活动光点，紫灰 #796D90 描出依赖。底部状态和操作左对齐，地图标题居中。无校色、校标或相关装饰。打开地图先看当前任务，上方切换视图，画布下方追踪与缩放，最后呈现节点目标与操作。锁定路径后前后浏览不改变学习进度。

参考 [Android 内容缩放](https://developer.android.com/develop/ui/compose/accessibility/scalable-content)的重排示例、[Duolingo 专项练习入口与错题页](https://blog.duolingo.com/guide-to-duolingo-practice-hub/)和[Android 动效](https://developer.android.com/develop/ui/compose/animation/quick-guide)。列表主次改用空间和字重区分，练习选择分行，时间预算横排转两列，消息首屏以当前任务和操作优先，导航保留读屏名。弹层从操作侧出现，切换节点、练习和视图有明确反馈。系统减少动效或手动暂停后保留静态图和全部功能。

对照 [GitHub 登录](https://github.com/login) 的账号、密码和注册入口顺序、[Canva 登录](https://www.canva.com/login/)的入口层级以及 [Preply 导师照片](https://help.preply.com/en/articles/7863157-what-is-profile-score)，将登录页大横幅改为私教头像组和单列操作，用户可以在输入前看到产品中真实使用的形象。

## 第 18 轮对话与地图

参见[用户痛点、竞品操作与验证方案](coach-loop.md)。对话引用 C1、S1，地图和动效引用 C2、C3，资料和上下文展示引用 H1。

## 第 21 轮 · 离开小课再回来

核对了 [OPPO 服务接入准备](https://open.oppomobile.com/documentation/page/info?id=13572)、[OPPO 任务模板](https://open.oppomobile.com/documentation/page/info?id=13567)、[Android 通知授权时机](https://developer.android.com/develop/ui/compose/notifications/notification-permission)和[实时活动的适用条件](https://developer.android.com/develop/ui/views/notifications/live-update)。仅在用户开始小课后显示设备入口。用低打扰普通通知保留“返回练习”，拒绝权限就退回应用内。锁屏隐藏通知内容。通知点击恢复原题前重新核对有效期、账号和练习，暂停和退出马上撤下。未获准前，OPPO 的模板仅用于离线联调。

## Issue 16 · 白灰界面

合入最新远端后的兼容修复、正式快捷选项接口与最终测试结果见[统一收尾记录](issue16-final.md)。

本轮实际核对[豆包手机对话及返回截图](https://mbzhu.net/frontend/web/index.php?id=218&r=site/datashow)、[附件操作说明](https://post.smzdm.com/p/a5ren9wl/)和[长按操作说明](https://www.douyin.com/shipin/7642533656728913935)。采用白底、深灰文字、浅灰分隔和按需展开的工具。参考状态、修改前后截图及验收见[对话与界面](issue16-ui.md)、[专项练习](issue16-skills.md)、[小课连续性](issue16-continuity.md)。后两项由对应分组维护。

地图节点另核对 [Duolingo 路径设计](https://blog.duolingo.com/new-duolingo-home-screen-design/)和[新课、已完成节点截图](https://blog.duolingo.com/ways-to-practice-in-duolingo/)。点击节点后按状态给出动作，保留 AtlasMind 的定位和状态属性。

## 第 22 轮 · 练习材料导入

对照 [MuseScore 导出](https://handbook.musescore.org/file-management/file-export)、[Audacity 标签](https://manual.audacityteam.org/man/importing_and_exporting_labels.html)和 [Zotero 导出](https://www.zotero.org/support/kb/exporting)。沿用现有文件入口，增加未压缩 MusicXML 与题录文件，点标签复用 TXT。仅分析用户主动选择的材料，失败保留可更正原因。地图重构由 #17 跟进。

## 第 23 轮 · 对话中的复习卡与日程

- 查阅 [AnkiDroid 导入](https://docs.ankidroid.org/manual.html) 和 [Anki 牌组包](https://docs.ankiweb.net/importing/packaged-decks.html)。对话里只显示卡片数量，点开后先看题、点题翻答案，勾选独立于翻面，确认后保存牌组或导入文本。用户能剔除不准的卡。
- 查阅 [Google 日历导入](https://support.google.com/calendar/answer/37118?hl=zh-Hans)、[Android 日历编辑器](https://developer.android.com/guide/components/intents-common#Calendar) 和 [系统文件选择器](https://developer.android.com/training/data-storage/shared/documents-files)。沿用先预览日程、再交给系统确认的流程。单次可在系统日历编辑，批量保存 ICS，过期时段不可选。
- 对照 [GitHub 变更审阅](https://docs.github.com/en/pull-requests/collaborating-with-pull-requests/reviewing-changes-in-pull-requests/reviewing-proposed-changes-in-a-pull-request)，沿用消息来源入口回到原始变更，统计和检查分开陈述。保留检查缺失状态。

沿用白底、墨灰正文、蓝色选择态和细分隔，复用消息附件和底部面板。左对齐题目与日期，操作放在底部。主界面不叠加说明或新的常驻工具栏。

## 第 24 轮 · 按需说明和动效

已核对 [GOV.UK Details](https://design-system.service.gov.uk/components/details/) 默认折叠、[Accordion](https://design-system.service.gov.uk/components/accordion/) 分项展开，以及 [WAI Disclosure](https://www.w3.org/WAI/ARIA/apg/patterns/disclosure/) 的键盘操作。适用于历史复盘的提示、固定练习范围、指法与讲义补充说明。使用原生 details 和 summary，每次只需点开相关内容，正文保持 16px，关键状态、确认和错误始终可见。白底墨灰字，细线区分不同操作，不加重复标题。动效仅延长面板和内容切换，维持按压反馈，减少动态模式关闭过渡。地图分工见 [协作任务](https://github.com/Zxt-NWPU/AtlasMind/issues/17#issuecomment-8092011477)。

### 复算详情
对照 [WebAIM 对比度检查器](https://webaim.org/resources/contrastchecker/) 输入、比值和达标项分列的方式，以及上述 Details 收起与展开状态。复用对话已有「本次依据」，收起时只有一个短入口；展开按指标展示原始数值、计算方法、结果、可比的历史读数及适用范围。保留原始单位，禁止把两个读数直接写成掌握结论。

### 教学实测报告
参考 [GOV.UK 表格](https://design-system.service.gov.uk/components/table/)、[USWDS 响应式表格](https://designsystem.digital.gov/components/table/)和[折叠区](https://designsystem.digital.gov/components/accordion/)中的行标题、数字右对齐与独立展开。对比页按场景筛选，同一题并列查看回答。手机端缩减到三列，把口径和样本限制放在可展开项。测试数据只在实验文件中展示。

## Issue 17 · 地图画布与续学

地图参考 [NotebookLM 思维导图](https://support.google.com/notebooklm/answer/16212283)、[Duolingo 练习路径](https://blog.duolingo.com/guide-to-duolingo-practice-hub/)和 [Google Maps 手势帮助](https://support.google.com/maps/answer/7566112?hl=en)。结合用户提供的 SKILL TREE 截图，使用白灰画布、细线圆徽章、统一立方体和圆外标题。选中轮廓与正在练标记分别呈现。

操作、方案、截图和测试见[地图画布](issue17-map.md)。节点详情见[节点详情](issue17-details.md)，跨页返回见[续学导航](issue17-navigation.md)，设计约束见[节点方案](issue17-node-visuals.md)。

### 节点图形变化

再次核对用户提供的 SKILL TREE 手机截图：圆心图形有变化，但线宽、尺寸、留白和外环一致。实际查看当前 Chrome 地图后，保留原有白灰配色、圆形徽章和独立状态角标，新增一组本地抽象线稿图形。节点身份决定固定图形，标题表达内容，不按图形虚构学习阶段。修改前截图见 [单一图标](mobile/issue17-icons/before.jpg)。所有图形自行绘制，不复制参考素材。

## Issue 17 邮件补充 · 地图动效与文字

参考 [Google Maps 手势帮助](https://support.google.com/maps/answer/7566112?hl=en)、[WAI-ARIA 展开模式](https://www.w3.org/WAI/ARIA/apg/patterns/disclosure/)和 [Android 字体缩放说明](https://developer.android.com/develop/ui/compose/accessibility/scalable-content)。地图切换、选中摘要和离散定位采用原时长的 1.2 倍。拖动、双指和按压直接响应。长标题可在摘要内滚动，状态、目标和主操作保留，说明按需展开。

证据与测试见[地图画布](issue17-mail-map.md)、[节点详情](issue17-mail-details.md)和[续学导航](issue17-mail-navigation.md)。桌面 Chrome 的触摸模拟与系统字体模拟不能替代 OPPO 真机验证。

### 暖白纸纹背景

上一轮将用户所指背景误判为“暖白纸纹”，此项记录仅保留为历史。用户随后给出的准确参考为[浅蓝远山界面](design/map-landscape-reference.png)，最终实现以该参考为准。

### 背景更正与桌面预览

实际查看用户本轮两张截图：一张是浏览器左靠的手机模拟页面，另一张是用户指定的浅蓝远山地图。采用后者的白色中部留白、四周淡蓝灰山岚、白色控件和深灰节点。使用内置 imagegen 生成独立空白山景素材，保留真实图层与十种本地图标，节点不烘焙进图片。CSS 与本地素材为 `map-landscape.css` 和 `map-landscape.webp`。

桌面预览关闭 Chrome MCP 的窄设备视口模拟，使用应用已有的居中布局；手机仍使用实际 320–432px 视口验证。应用与节点详情面板均随页面居中，不增加偏移或改写触控坐标。记录和证据见[浅蓝远山适配](design/map-landscape.md)。

### 邮件统一收尾 · 有界附件事实与逐项错误

重新实际打开并查看 [Audacity 标签轨道](https://manual.audacityteam.org/man/label_tracks.html)的点/区域标签说明及逐标签定位步骤、[Google Drive 预览帮助](https://support.google.com/drive/answer/2423485?hl=en)的文件预览和关闭回原列表操作。复用附件原件按钮下的默认折叠核对结果：展开才显示服务器给出的点号、小节号或题录序号；弱起与无法判定显示跳过。使用明确来源范围区分目录、局部摘录和出版元数据；不从网址猜测已读全文。整批拒绝时在原托盘对应文件上显示具体错误，用户草稿和有效附件继续保留。实际协议与合成截图见 [本轮材料联调](mail-20261227-materials-final.md)。

## 2026-12-27 附件、资料阅读与复习导出

实际打开 [Audacity 标签轨道帮助](https://manual.audacityteam.org/man/label_tracks.html)，核对点标签与顺序导航；[W3C 图片教程](https://www.w3.org/WAI/tutorials/images/)说明功能图需要可辨名称；[Anki 学习手册](https://docs.ankiweb.net/studying.html)核对题面与答案分开显示；[Google Calendar 保存活动帮助](https://support.google.com/calendar/answer/72143?hl=en)核对保存是明确用户动作；[Google Drive 预览帮助](https://support.google.com/drive/answer/2423485?hl=en)核对预览能力按格式区分。外站只用于查看交互步骤，未复制图片或素材。项目保留本地附件顺序、分组序号、明确的导出动作和折叠题背。

文件与阅读交互、范围差距和合成测试见[附件与复习报告](mail-20261227-map-learning.md)；跨会话与输入恢复由[对话与恢复报告](mail-20261227-conversation.md)记录。桌面 Chrome 视口、脚本接口替身和模拟文件选择器都不能代替 OPPO 真机系统桥接。

## 2026-12-27 地图资料与学习回跳

核对 [Google Maps 位置面板](https://support.google.com/maps/answer/7047426?hl=en)和 [Google Docs 链接详情](https://support.google.com/docs/answer/45893?hl=en)。地图保留选中位置，资料显示标题和域名，其他资料和读数按需展开。操作与测试见[地图与学习报告](mail-20261227-map-learning.md)。

## 2026-12-27 今日练习与复习

实际打开 [Duolingo 回看以前课程](https://blog.duolingo.com/how-to-review-lessons-on-duolingo/)与 [Practice tab](https://blog.duolingo.com/guide-to-duolingo-practice-hub/)官方帮助，核对回看入口和纠错练习；打开 [Anki Study Now](https://docs.ankiweb.net/manual/studying) 核对先题面、后答案、再反馈。取舍是保留当前 task 的续练、到期复习和独立作答状态，不引入连胜/积分。审计与复现见[附件、资料及学习流程报告](mail-20261227-map-learning.md)。Chrome 的 AudioContext/振动替身不代表真机硬件时序。

## 2026-12-27 对话、草稿和线程列表

实际打开[豆包 chooseMessageFile 官方文档](https://open.doubao.com/apps-plugin/docs/js-api/media/chooseMessageFile)，查看支持平台、会话文件选择、宿主确认与取消状态；再看[鸿蒙版豆包消息操作说明](https://tech.ifeng.com/c/8makV7YPiBo)，核对历史消息长按后朗读/复制以及消息页右上朗读入口。后者是凤凰网平台用户发布的文章，不代表当前所有豆包版本。取舍是引用和消息操作留在对应消息菜单，附件交付必须由用户在选择面板确认，取消不得清空对话草稿；历史分页继续按稳定消息 ID 定位，不将空状态或工具状态作为回答引用。没有把外部图片或素材复制进应用。

390px 合成对话前后截图、测试步骤和性能样本见[对话与恢复报告](mail-20261227-conversation.md)。
