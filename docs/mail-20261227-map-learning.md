# 12 月 27 日地图与学习交付

> 本文保留原分组交付时的结果。统一收尾又补齐资料公共协议、公开完成动作、质量验收与 Android 编译，最终状态以 [统一收尾报告](mail-20261227-final.md) 为准。

基线 `3097b79`。保留浅蓝远山、十种本地图标和现有地图返回。先交 #18 与 #24 F07/F08，再按队列处理 #21、#22。

## 界面参考

已打开 [Google Maps 查找与分享位置](https://support.google.com/maps/answer/7047426?hl=en)，核对长按地图、点击底部面板和定位当前位置的步骤。节点信息放在底部，地图位置保持可见。

已打开 [Google Docs 链接与书签](https://support.google.com/docs/answer/45893?hl=en)，核对插入、查看、修改链接和来源详情的步骤。资料入口显示标题和域名，首条直达，其他资料展开查看，外链独立打开。公开帮助页提供操作步骤，未登录第三方账号。

## #18 与 #24 F07/F08

| 条目 | 结果 |
| --- | --- |
| 节点资料 | `practice.js:nodeReadings/nodeResourceUrl/findMaterials` 保留首条直达、其余折叠、来源与协议检查、外链隔离。无资料和资料折叠区均可查找，联网关闭时不发请求。 |
| 跟练草稿 | `map.js:askNode/mapDraftTopic` 保留原输入，按私教和节点范围恢复。编辑生成前缀后解绑。跟练用 `topic_node`，查资料单独使用 `resource_node`，由用户确认发送。消息输入与请求集成由 C 组维护。 |
| 最近复测 | `practice.js:loadNodeRecent` 按需读 #24 接口，核对节点、版本与当前面板；直接展示服务端 pair，不计算成绩。基准变化只展示当次；旧接口回退到精确 focus/scope 匹配的公开记录，无匹配则提供重试。迟到响应不会覆盖其他节点。 |
| 成长回跳 | `progress.js:pairSection/renderComparison` 复用 `mapLink`，保留原私教、节点和 scope。对照仍沿用原有证据权限核验及卡片、日历入口。 |
| F07/F08 | 真实临时 API + Chrome 验证乱序、404、110 条撤回历史、两同名节点、调音与语速、改变基准、草稿解绑、成长回跳和返回。#24 服务端测试及详细字段见[服务端报告](mail-20261227-server.md)。 |

复现时进入成长，打开合成私教地图，搜索同名节点，展开资料和最近复测。切换另一节点后释放旧请求，检查当前读数。点「跟着练」检查草稿与主题绑定，修改主题后确认解绑；手动发送后检查请求。成长页的前后对照旁点「回到对应节点」，返回应回到成长页。

命令在仓库根执行，先设置 `$env:PYTHONPATH='services/coach'` 和 `$env:PYTHONUTF8='1'`。

- `.\.venv\Scripts\python.exe tests/browser_node_readings.py` 通过。真实临时 FastAPI、SQLite、脚本模型与 Chrome，外链拦截，无外部搜索；覆盖 320/390px 和 125% 字号。
- `.\.venv\Scripts\python.exe tests/browser_map.py`、`tests/browser_node_library.py`、`tests/browser_review_kit.py` 均通过。后者的 Android 桥接为模拟。
- `node --check` 检查 `map.js`、`practice.js`、`progress.js`，`git diff --check` 通过。
- 合成截图：[320px 资料](mobile/mail-20261227-map-learning/resources-320.png)、[390px 资料](mobile/mail-20261227-map-learning/resources-390.png)、[390px 复测](mobile/mail-20261227-map-learning/recent-390.png)。
- 尚未验证 OPPO 真机、真实输入法和外站实际访问。Android 外链返回依赖现有 WebView 桥接。提交分支与 PR 留待统一处理，本轮未执行 Git 发布操作。

## #21 附件、资料阅读与复习导出

参考交互已实际打开并核对：[Audacity 标签轨道](https://manual.audacityteam.org/man/label_tracks.html)的点标签顺序和定位；[W3C 图片教程](https://www.w3.org/WAI/tutorials/images/)的功能图命名；[Anki 学习手册](https://docs.ankiweb.net/studying.html)中题面与答案揭示；[Google Calendar 保存活动](https://support.google.com/calendar/answer/72143?hl=en)的显式保存；[Google Drive 预览格式](https://support.google.com/drive/answer/2423485?hl=en)。链接用于核对步骤和信息层级，不复制外部素材。

### 条目状态

| 项 | 本轮结果 | 范围/待协作 |
| --- | --- | --- |
| C01 | 可选照片、文件、音频、视频；托盘按图片、文档、音视频分组。练习记录从更多工具单独引用，成为聊天消息引用，不伪装成上传文件。文件选择取消后草稿与托盘保留。 | 练习记录不是附件 tray 中的第四类实体项。 |
| C02–C04 | 独立移除、保留原发送顺序编号；同名同元数据选择提示后可决定是否保留；单文件、合计大小和格式错误定位到文件名。 | 文件选择取消用浏览器自定义 cancel 事件模拟。 |
| C05 | 横图和竖图预览、1.5x 单手放大、关闭返回托盘。 | Chrome 合成 PNG；没有实体相机或原生文件选择器测试。 |
| C06 | 纯文本、Markdown 和 CSV 本地分段预览；位置按账号和内容 SHA-256 保存，重开同名不同内容不会串页。PDF 继续由现有本地预览接口抽取文本。 | 仅 Chrome 页面生命周期测试。 |
| C07 | 已回答的资料小测将来源折叠为“原文片段（局部，不是全文）”，展开后才见来源位置。 | 旧/未作答记录没有公开 passage 时维持空，不制造摘录。 |
| C08 | 选择阶段按文件名报告超限、类型和总量错误。模拟整批服务 422 后，三个文件仍留在托盘，长文档仍可独立打开阅读。 | 服务端语义解析错误目前只有整请求 422 字符串；缺逐文件错误条目。 |
| C09–C11 | 现有服务端会计算 Audacity 点标签、MusicXML 小节和 Zotero CSL JSON；测试确认模型仅收到有界摘要，不含合成私密标签。 | 正式 `history_view` 移除 `media.excerpt`，前端只见 `practice_tool` 和文件名，尚不能显示数字事实。没有编造结果。 |
| C12–C13 | 现有来源卡按服务器返回的 HTTPS 来源展示域名、序号、标题和摘要；隐藏凭据、私网地址、HTTP、非标准端口；来源撤回后不提供当前引用。 | 当前来源没有可靠 `kind`、内容范围/读状态字段，无法把目录与已读正文准确区分。 |
| C14 | 生成 HTML 保持空 sandbox 与 no-referrer。浏览器夹具覆盖折叠详情、长代码、宽表和试图写父页面的脚本；脚本未运行。 | 合成内容在临时脚本模型中，不含生产作品。 |
| C15–C18 | 卡片正背折叠、洗牌保留原项目勾选、多选按原身份导出；日历项和卡片导出独立，日期依服务端 epoch/时区产生，空选禁用。 | 浏览器模拟下载；没有调用系统日历创建事件。 |
| C19 | 每次导出前重读私教状态，来源撤回后立即过滤失效 kit；请求失败时其他有效项目仍可选。 | 沿用现有 API 权限与 revision 检查。 |
| C20 | Chrome 下载中文名 `复习卡.apkg`、`复习卡.txt`、`复习日程.ics`；`review-kit.js` 优先调用 `AtlasDevice.saveReviewNamed(ext, encoded, filename)`，不存在时保留两参数 `saveReview`。JS mock 验证两条分支和命名参数。 | C 已在共享树加 `MainActivity.saveReviewNamed`，含文件名校验；Java 构建与 OPPO 真机仍由 C 的 #23 E13/E20 联调验证。 |

### 对正式 API 的缺口

目前 `/turn` 对每个附件逐个调用 `media.inspect()`，但任一业务解析失败会整批返回普通 HTTP 422 文本。要准确定位不能解析的条目，建议最小错误字段为：

```json
{"detail":{"message":"部分文件无法读取","file_errors":[{"index":1,"name":"节拍.txt","code":"invalid_label","message":"点标签必须按时间递增"}]}}
```

`history_view()` 会从公开材料里移除 `excerpt`。Audacity/MusicXML/Zotero 的合成报告在私有 `excerpt` 中，公开页没有数字结果。若正式页面需要呈现，最小公开字段示例：

```json
{"practice_result":{"kind":"recording","point_count":3,"longest_gap_ms":"550","longest_after":[2]}}
{"practice_result":{"kind":"meter","checked_bars":4,"skipped_bars":1,"differences":1,"examples":[{"part":1,"bar_index":3}]}}
{"practice_result":{"kind":"bibliography","count":5,"duplicate_occurrences":1,"duplicate_examples":[{"first_index":1,"duplicate_index":4}],"missing_doi":1,"invalid_doi":0}}
```

只公开必要派生事实，不公开全文、作者私密笔记或原始附件。`row.sources` 当前只有标题、URL、摘要。目录/文档摘录/原始网页与读到的正文不可互相猜测，建议服务器返回来源实际类别和内容范围：

```json
{"kind":"directory_entry","read_status":"listing_only","title":"目录条目","url":"https://example.org/catalog/item","summary":"公开摘要"}
```

已有 `kind` 时客户端按真实类型标注；缺失时只展示摘要与域名，不宣称已读全文。以上为服务端协作项，本轮没有修改后端。

### 可复现回归

仓库根目录设置 `$env:PYTHONPATH='services/coach'`、`$env:PYTHONUTF8='1'` 后：

- `.\.venv\Scripts\python.exe tests/browser_mail_attachments.py` 通过。真实临时 FastAPI + 临时 SQLite + Chrome；用户合成材料；模型替身设为任何调用都失败。覆盖附件错误定位、重复选择、横竖图、阅读位置恢复、模拟 422 后继续查看、取消选择保留草稿、卡片洗牌/下载名、320/390 CSS px 无横向溢出。
- `.\.venv\Scripts\python.exe tests/browser_review_kit.py` 通过。脚本模型；卡片、日历、撤回过滤、错误恢复、长代码/宽表/恶意脚本隔离，Android 仅 JS mock。
- `.\.venv\Scripts\python.exe tests/browser_practice_files.py` 通过。临时服务和脚本回复核对三类输入，确认私密标记不进入公开历史。
- 重新回归 `tests/browser_node_readings.py`、`tests/browser_map.py`、`tests/browser_node_library.py` 均通过；C 修复聊天渲染之后成长跳转和节点资料仍可用。
- `node --check` 对 map/practice/progress/media/reading/review-kit 执行通过；`py_compile` 和 `git diff --check` 通过。

附件托盘图：[320px](mobile/mail-20261227-map-learning/attachments-320.png)、[390px](mobile/mail-20261227-map-learning/attachments-390.png)。操作步骤：进合成私教 → 更多工具选择文件 → 混选两份文档和图片 → 查看分组编号/删除 → 点文档看分页 → 关闭重开仍停在第二页 → 选竖图缩放 → 拒绝批次后仍可阅读 → 调窄到 320px 检查。没有录制 OPPO、系统文件选择器或系统日历；这些仍待真机验证。

## #22 今日练习、专项、复习与成长

开工前实际打开官方 [Duolingo 回看以前课程](https://blog.duolingo.com/how-to-review-lessons-on-duolingo/)与 [Practice tab](https://blog.duolingo.com/guide-to-duolingo-practice-hub/)帮助页，查看路径标签、已完成/后续单元、纠错复习和按技能随时练习的状态；另打开 [Anki Study Now 与翻卡流程](https://docs.ankiweb.net/manual/studying)检查先见题面、主动显示答案、再选复习反馈的状态。官方帮助页未登录其真实应用账号。借鉴到当前项目的是到期/复练要作为独立入口、题面和答案分步显示；不借用 XP/连胜作为学习结果。

本轮先核对现有实现，没有重复做第二份入口。沿用服务端对象与权限：today 的 task/launch，resume 的活动练习，evidence 的 source/reference，review list 的日期、节点与 revision。只在 #22 D08 的节拍器补了显式开启的可选触觉节拍和静态低动态反馈。

| 项 | 验收记录 |
| --- | --- |
| D01 | `loadAgenda()` 保留服务端 launch 原样启动；分钟菜单为 5/10/20/30，热身展示 launch 实际预算。`browser_today_launch.py` 通过。 |
| D02–D03 | `study.js` 只在按钮点击 start/resume；阅读不续期，暂停态入口仍显示暂停/继续，页面隐藏停止 live activity 计数，恢复继续同一个 exercise。双击只发一次，保存并刷新保留题面、hint 和作答；`browser_study.py`、`browser_issue16_continuity.py` 通过。 |
| D04 | 对练只显示 path 中当前问题和当前输入，历史问答由「回看整轮问答」打开。`adaptive.js:livePractice/dialogueLog` 与专项合成流程通过；未单独给一般追问写新用例。 |
| D05–D06 | 答辩 anchor 与引用原句在单次 feedback 中显示，点击原句按 ID 定位；读图题给服务器 choices，保存输入，回答后换题清空新输入。`browser_issue16_skills.py` 答辩/读图路径通过。 |
| D07 | 节拍说明中的点击记录与录音 transcript 分开标注，文字记录不会声称已验证演奏；可走已授权录音采集。`browser_issue16_skills.py` rhythm 路径通过，真实麦克风未测。 |
| D08 | `practice.js:beatLab` 的 WebAudio 预排与可视拍点共用事件时刻；显式启用触觉才调用 `navigator.vibrate`，停止/关面板会清除节拍和振动。系统减少动态或低资源时拍点保留颜色但去除缩放。`browser_mail_beat.py` 用假 AudioContext/振动 API 验证 60→200 BPM、强弱拍、静态反馈、停止清理；这不是硬件同步测量。 |
| D09–D10 | 当前题的第一/第二级 hint 按服务端状态更新，hint 不清输入；完成记录分别显示本题受助和独立完成。专项结果保持 `scope=case_only`，不加到整关通过数。`browser_issue16_skills.py` 三类情境通过。 |
| D11 | `repeatPractice()` 只以固定练习的 source turn 启动复练；原回答留在记录页可供对照。代码边界已审阅，本轮未新增独立 replay 浏览器断言。 |
| D12 | 地图暂跳经确认后才 POST；撤销重新读取，不把 skipped 计入 done。`browser_map.py` 的跳过与撤销 API 流程通过。 |
| D13–D14 | due list 由服务端 dates/revision 构建，未来项只有地图查看，不显示启动；到期 launch 原样打开。返回恢复练习/附件/引用/滚动栈，再重读变化版本。`browser_mail_launch.py` 与 `browser_today_launch.py` 通过。 |
| D15 | 目标/路线变更需要预览和确认，取消回到当前状态；`browser_today_launch.py` 和项目合成回归通过。 |
| D16 | 实战提交前展示交付物与标准，长正文分段返回；用稳定 request id 并先查回执。`browser_projects_evidence.py` 通过。 |
| D17–D18 | 成长对照只在同一 node/scope 有配对数据时呈现；单条记录不画趋势。项目作品按提交 source 展示时间线，旧原稿不充当前依据。`browser_projects_evidence.py`、`browser_issue16_skills.py` 通过。 |
| D19 | 更正/撤回后刷新来源权限和 kit/reference；迟到响应用 coach/revision/source 校验。`browser_projects_evidence.py` 对撤回、更正和 403/409 路径通过。 |
| D20 | 来信按 replyable/answerable 分路，今日/到期项目才进入启动，通知未授权时状态保持关闭。`browser_mail_launch.py` 与 `browser_issue16_continuity.py` 通过。 |

节拍静态反馈的 API stub 不代表 OPPO 振动表现。当前 WebView Java 桥没有节拍振动接口；振动入口使用浏览器 `navigator.vibrate`，需要主开发在目标机确认支持和时延。没有引入默认震动，也没有申请原生权限。

复现顺序：选择 30 分钟今日练习并启动热身 → 打开小课、暂停、返回后继续相同题 → 运行答辩/读图/节拍专项的双层提示与第二问 → 更多工具/更多练法/训练室/节拍器，开启触觉并改 BPM → 到期复习进入后回原列表 → 打开作品/证据并撤回合成来源。附图：[小课状态](mobile/mail-20261227-map-learning/study-active.png)、[读图练习](mobile/mail-20261227-map-learning/paper-390.png)、[读图提示](mobile/mail-20261227-map-learning/paper-hints-390.png)、[答辩](mobile/mail-20261227-map-learning/pitch-432.png)、[节拍长字](mobile/mail-20261227-map-learning/rhythm-320-large.png)。

验证命令（仓库根目录，`PYTHONPATH=services/coach`、`PYTHONUTF8=1`）：

- `browser_today_launch.py`、`browser_study.py`、`browser_mail_launch.py`、`browser_projects_evidence.py`、`browser_issue16_skills.py`、`browser_issue16_continuity.py`、`browser_flow.py`、`browser_mail_beat.py` 均通过。所有新增/专项脚本使用临时 SQLite 与合成账号；模型脚本替身，节拍测试替换 AudioContext 和振动 API。
- `browser_map.py`、`browser_node_readings.py`、`browser_node_library.py`、`browser_review_kit.py`、`browser_practice_files.py`、`browser_mail_attachments.py` 通过。
- `browser_issue17_navigation.py` 通过。`browser_issue17_details.py` 在行 356 仍被双重 `data-message-index=0` 选择器卡住；已通知 A 组按 `article.response` 限定。它的开场面板动效与 reduced-motion 检查先通过，此失败不在 B 的测试所有权。
- `browser_mail_conversation.py` 经 C 修正 quote 目标和 scroll 锚点后，最新复跑通过（59 次脚本回复）。前一版有一次旧 quote 定位/即时 scrollTop 断言失败，当前复现脚本已明确指定目标 ID。

桌面 Chrome 的 CSS 宽度和字体模拟不能证明 Android 输入法、系统 back、WebView 音频焦点、触觉时延或 OPPO ColorOS 行为。OPPO 真机和手机录屏未完成；没有以浏览器测试替代这些设备结论。
