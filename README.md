# AtlasMind

[远程 MCP 与复测教学](docs/remote-teaching.md) · [可移植教学 Skill](skills/atlasmind-practice/SKILL.md) · [开发分工](TASKS.md)

[12 月 27 日统一交付与验收](docs/mail-20261227-final.md) · [节点/附件公共协议](docs/mail-20261227-api-contract.md) · [离线配对盲评](docs/teaching-eval.md)

把两次练习一起发给私教。「第一次目标频率 440 Hz，实测 442 Hz。第二次目标频率 440 Hz，实测 439 Hz。下一次怎么调？」点「查看复算」核对读数，再发第三次结果。也可以上传 MusicXML、Audacity 标签或 Zotero CSL JSON，从自己的作品开始练。

[节点资料与诊断追问](docs/node-readings.md) · [多工具复测与竞品对照](docs/evidence-24.md) · [Anki、日历与 GitHub 实战](docs/practice-integrations.md) · [教学 Skill、MCP 与插件](docs/teaching-plugins.md) · [早期教学实测](docs/evidence-21.md) · [OPPO 准入与设备联调](docs/oppo-setup.md)

打开知识地图，点节点进入详情。点资料标题打开原站，点「跟着练」把当前节点带入对话。自建私教可以直接说“我会基础语法，想用 pandas 分析订单。帮我安排三步，配官方文档和练法。”

试试把同一次作业中的多个问题交给私教。例如“TP=37，FP=8，FN=11。讲了120个词，用时45秒。请分别核对正类 F1 和平均语速。”下次发来同口径数据时，补一句“对照上次复测两个指标”。在对话中点「查看复算」可以核对两次输入、算法与读数。

把「我想学会」变成「我能独立完成」。为一项长期能力创建一位 AI 私教，从一次对话开始，用后续练习和作品调整学习路线。

开发或改动任何页面、组件前，先查看同类产品的实际操作，按[客户端协作约定](apps/AGENTS.md)记录[参考来源与设计取舍](docs/mobile-ui.md)。评审使用[变更清单](.github/pull_request_template.md)。

| 私教 | 对话 | 教练广场 |
| --- | --- | --- |
| ![私教列表](docs/mobile/quiet/home.png) | ![私教对话](docs/mobile/quiet/talk.png) | ![教练广场](docs/mobile/quiet/square.png) |

打开[本机开发版](http://127.0.0.1:18762)，从目标自由创建私教，或试练广场里的六位教练。每条起步路线可独立编辑。素材和界面取舍见[教练广场设计](docs/coach-square.md)。

| 聚焦地图 | 练习详情 | 换弦跟练 |
| --- | --- | --- |
| ![先修和下一步](docs/mobile/issue-1/lessonmap.png) | ![步骤与验收](docs/mobile/issue-1/lesson.png) | ![八小节跟练](docs/mobile/chords.png) |

从会话顶部、有效来信、复习日程或练习详情打开地图。搜索节点名称，在地图与学习路线之间切换，底部显示选中节点的目标和操作。打开详情可以看示范、记笔记、查资料或回到原对话。说“把这一步拆小一点”，私教可单独改图。阶段完成后可以拓展新的任务，保留之前通过的节点。

## 私教会在约好的时间找你

说「每周一三五晚八点提醒我复习十分钟」，确认时间后，私教就能按约定发来一道针对之前作答的复习题，或接着上次练习。消息送到应用内。点「成长」看今天的安排和复习日程，点「我的 → 私教来信」管理时间。[查看学习记忆和来信规则](docs/rhythm.md)。

| 学习记忆 | 约好时间 | 复习问题 |
| --- | --- | --- |
| ![记忆](docs/mobile/issue-1/memory.png) | ![约定](docs/mobile/routine.png) | ![来信](docs/mobile/issue-1/question.png) |

## 私教如何追问

私教现已支持[专项练习与跨领域教法](docs/teaching-engine.md)。在「更多工具 → 更多练法」选择模拟答辩、百分点、增长率或节拍诊断。自建私教也能按当前目标选择教法。专项只记录这次练习的结果。

[教学架构评估](docs/coach-skills.md) · [早期实验](experiments/coach_skills/README.md) · [ColorOS 流体云方案与小课接口](docs/oppo-live.md)

选「临场对练」，每次只答一问。私教会引用你回答里的细节，决定下一问、给你提示或结束点评。需要补基础时，会把短练习放在原题前，完成后回到原题。[查看交互与头像设计](docs/adaptive.md)。

| 临场对练 | 私教调整路线 | 头像预览 |
| --- | --- | --- |
| ![追问](docs/mobile/live-follow.png) | ![补练](docs/mobile/live-adapt.png) | ![头像](docs/mobile/portrait-preview.png) |

| 逐题挑战 | 逐问反馈 | 阶段完成 |
| --- | --- | --- |
| ![答辩](docs/mobile/scenario.png) | ![反馈](docs/mobile/feedback.png) | ![下一阶段](docs/mobile/graduation.png) |

以上截图使用隔离测试账号与预设模型响应。

## 对话与成长

在「成长」选好今天可用的时间，按今日安排选择热身、续练或复习，原题会保留。展开任务能查安排依据，完成后可回看前后两次答卷。进入「我的 → 学习记忆」可按私教管理长期条件。[查看 Issue #1 的改动、同宽截图和测试结果](docs/issue-1.md)。

| 过程与资料 | 成长周历 | 我的 |
| --- | --- | --- |
| ![实际检索](docs/mobile/detail.png) | ![学习足迹](docs/mobile/issue-1/growth.png) | ![账号偏好](docs/mobile/issue-1/profile.png) |

左图是 DeepSeek 真实试用，中、右为合成账号。联网和深度思考默认开启。展开过程可查看检索、资料数和教学依据，引用编号可直接定位到资料。音视频扩展配置见[运行指南](docs/running.md)。

## 专项训练

| 限时答辩 | 读图盲测 | 构图对照 |
| --- | --- | --- |
| ![限时答辩](docs/mobile/cue.png) | ![证据与结论](docs/mobile/blind.png) | ![构图对照](docs/mobile/pair.png) |

练习题卡、图表和构图预览可直接试用。打开教练对话的「＋」可将练习带入草稿，发送后再请私教追问。

同一题或自定的一段内容可以按原标准重练，交两次即可打开「前后对照」。临场对练和开放式固定练习提供按需的两级提示。见[反复练习与分级提示](docs/rehearsal.md)。

## 附件与复习

| 练习工具 | 多份材料 | 最近删除 |
| --- | --- | --- |
| ![练习工具](docs/mobile/tools.png) | ![附件对比](docs/mobile/uploads.png) | ![恢复私教](docs/mobile/recycle.png) |

以上为测试账号。支持一次对照四份材料、预览和再次附上。已通过的节点可以在「成长 → 复习」里换个场景再练。列表右侧「…」可置顶或删除私教，恢复入口在「我的」。[千问申请与安全配置](docs/qwen.md)

## 运行开发版

[启动和验证指南](docs/running.md) · [第十、十一轮功能与测试](docs/rounds-10-11-delivery.md) · [任务清单](TASKS.md) · [移动端参考实现](apps/reference) · [Android 调试工程](apps/reference-android)

当前开发版连接 DeepSeek，魔搭独立生成可选头像，支持账号、学习记录、模型自主追问和建图、多轮查图与增量编辑、联网资料、八种验收、图片与文档、录音转写、朗读、HTML 翻卡和作品回看。默认只对本机开放。Android 调试包需要电脑端服务和 USB 端口反向映射。正式移动端选型保持独立。

![开发版试用中的地图、排序练习和翻卡页](docs/live.png)

图中为首轮真实调用的界面，复测版已将客观题验收标准移到作答后。[验收记录](docs/verification.md)

## 试用离线交互原型

下载仓库 ZIP 并解压，或克隆仓库。直接用浏览器打开 [prototype/index.html](prototype/index.html)，保留同目录的脚本、样式和头像。GitHub 文件页显示源码。无需安装依赖或配置密钥。

1. 点右上角「＋」，说出自己的目标，或跟随吉他弹唱示例。回答后直接进入私教会话。
2. 进入小夏的会话，说「今天只有五分钟」，试试撤销。说「让我自己试」，在右上角「查看私教记忆」检查本地偏好。
3. 点地图预览。切换局部、全图与线性路线，试试拖动、缩放、跳过与恢复。
4. 在「我的」查看学习画像，或选择「体验初次打开」。刷新回到示例账号。

![从聊天创建到初版地图](docs/journey.png)

以上截图来自早期原型。离线原型用本地示例演示，输入任意目标会套用通用示意图，未接模型、账号、真实通知或持久化。示例角色代表用户已有会话。正式客户端框架待团队选型。

## 协作入口

| 位置 | 内容 |
| --- | --- |
| [产品设计](docs/product.md) | 私教创建、记忆、改图、验收与演示 |
| [移动端](apps/mobile/README.md) | 前端选型任务、交互与地图设计 |
| [私教服务](services/coach/README.md) | 模型决策、工具调用与数据边界 |
| [端到端示例](contracts/README.md) | 共享数据与状态变化草案 |
| [OPPO](docs/device.md) | 云真机、SDK、设备测试策略 |
| [赛程与调研](docs/roadmap.md) | 交付节点和待验证需求 |
| [验收清单](tests/README.md) | 原型核对和后续场景 |
| [头像来源](prototype/avatars.md) | 生成方式与提示词 |

独立维护本仓库。从最新的 `main` 建短分支，变更通过 PR 说明原因、验证方法和影响。交互变化附截图，协议变化同步修改示例。禁止提交账号凭证、签名材料、个人学习数据和未获再分发许可的厂商 SDK。
