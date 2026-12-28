# 逐项人工核验记录

日期：2026-12-28（本机时区 UTC+08:00）。这份日志说明实际打开到什么程度，不将搜索结果、网络状态码或产品介绍当成视频播放证据。

## 答辩改稿

| ID | 实际核验 | 核对范围 | 结果/边界 | 替代项 |
| --- | --- | --- | --- | --- |
| `def-nankai-conclusion` | 网页读取工具实际打开 | 南开页面标题、2025版规范、2.11.5“结论”关于核心观点、研究局限和建议的正文 | 页面正文可读；Chrome MCP渲染与下载附件未测 | `def-fudan-predefense`, `def-hhstu-review` |
| `def-fudan-predefense` | 网页读取工具实际打开 | 页面作者/来源、研究不足与难点反馈、线上预答辩报道段 | 可读的是文字报道，不是预答辩视频 | `def-nankai-conclusion`, `def-hhstu-review` |
| `def-nju-question-example` | 网页读取工具实际打开 | 南京大学化学化工学院案例页及博士答辩追问描述 | 可读到产业量产与创新问题；仅作问题结构案例，不是通用答题范本 | `def-fudan-predefense`, `def-nankai-conclusion` |
| `def-hhstu-review` | 网页读取工具实际打开 | 黄河科技学院教学督导简报标题及答辩流程/质量检查内容 | 可读公开文字；2020案例不代表当前统一政策 | `def-nankai-conclusion`, `def-nju-question-example` |
| `def-video-kx-write` | 仅搜索索引元数据 | 索引返回标题“论文答辩PPT及答辩技巧”、账号“开心写论文”；简介自述职称未经独立核实 | 未打开视频播放页、未看画面或章节；片段留空。Chrome MCP约10秒超时，落到 `chrome-error://chromewebdata/` | `def-nankai-conclusion`, `def-fudan-predefense` |
| `def-video-network-mentor` | 仅搜索索引元数据 | 索引返回“15分钟教你制作毕业答辩PPT”、账号“网络硕导”和简介片段 | 未打开播放页、未看视频/字幕；不得从标题长度估时间码。Chrome MCP超时 | `def-nju-question-example`, `def-hhstu-review` |

## 论文读图

| ID | 实际核验 | 核对范围 | 结果/边界 | 替代项 |
| --- | --- | --- | --- | --- |
| `graph-stats-percent-point` | 网页读取工具实际打开 | 国家统计局页面“百分数”与“百分点”定义、21.8%至18.2%举例 | 页面正文明确百分点与百分比的区别；没有对具体合成题使用外部数据 | `graph-cau-figure-units`, `graph-nuc-chart-labels` |
| `graph-cau-figure-units` | 网页读取工具实际打开PDF文本 | 中国农业大学研究生院2025版规范第5页图表文字 | 读到术语/符号/单位一致、表格参数注明单位要求；模板附件未下载或检查 | `graph-shiep-axis-units`, `graph-stats-percent-point` |
| `graph-shiep-axis-units` | 网页读取工具实际打开PDF文本 | 上海电力大学规范第5页坐标轴、图的自明性文字 | 文本可读；规范标记为2019年修订，不能替代最新学科规范 | `graph-cau-figure-units`, `graph-nuc-chart-labels` |
| `graph-nuc-chart-labels` | 网页读取工具实际打开 | 中北大学学报格式规范，检索到图表坐标量/符号/单位条款 | 页面正文可读；属于期刊投稿格式，不直接规定合成题的变量含义 | `graph-cau-figure-units`, `graph-stats-percent-point` |
| `graph-video-matplotlib-axis` | 仅搜索索引元数据 | 索引标题涉及论文绘图折线图时间轴标签；账号名索引为“五连单排一班” | 未核实播放页、画面、字幕或具体章节；片段留空，不能把绘图软件操作等同单位判断 | `graph-shiep-axis-units`, `graph-nuc-chart-labels` |
| `graph-video-histogram` | 仅搜索索引元数据 | 索引标题和账号“数学老师恩哲kaka” | 仅候选统计直方图基础；没看到图示、具体教学内容或片段，播放页未打开 | `graph-stats-percent-point`, `graph-cau-figure-units` |

## 节拍练习

| ID | 实际核验 | 核对范围 | 结果/边界 | 替代项 |
| --- | --- | --- | --- | --- |
| `rhythm-swu-metronome` | 网页读取工具实际打开 | 西南大学音乐学院新闻中的“善用节拍器”条目 | 页面文字建议细分大拍、用不同节奏练速度稳定/音均匀；报道对象是小提琴，不据此声称尤克里里演奏法 | `rhythm-pep-note-values`, `rhythm-ujn-syllabus` |
| `rhythm-pep-note-values` | 网页读取工具实际打开PDF文本 | 人教教学设计的音符、休止符、均拍及节奏朗读目标/过程 | 页面内容可读，主要面向小学唱游音乐；迁移仅限基础拍点/时值，不是尤克里里教程 | `rhythm-swu-metronome`, `rhythm-tissimo-counting` |
| `rhythm-tissimo-counting` | 网页读取工具实际打开 | Tissimo中文文章标题、作者、开篇计数法；公开页面列出节奏练习说明 | 正文可读；来源为商业音乐产品团队，练习纸下载和演奏演示未独立检查 | `rhythm-pep-note-values`, `rhythm-ujn-syllabus` |
| `rhythm-ujn-syllabus` | 网页读取工具实际打开 | 济南大学音乐学院大纲中的基本节奏型、节拍转换、连音转换 | 公开文字可读；是打击乐大纲，无完整练习谱，也非尤克里里专项 | `rhythm-swu-metronome`, `rhythm-tissimo-counting` |
| `rhythm-video-qutan` | 网页读取工具打开了B站文本页元数据；未播放 | 标题、账号“趣弹音乐尤克里里”和简介“干货分享：刘峰” | 播放器/章节/谱例未核验；Chrome MCP导航超时，片段留空 | `rhythm-swu-metronome`, `rhythm-pep-note-values` |
| `rhythm-video-taozi` | 仅搜索索引元数据 | 索引标题、账号名和部分选集介绍 | 未在播放页确认章次或时间；没有从索引摘要抄用时间码，片段留空 | `rhythm-ujn-syllabus`, `rhythm-tissimo-counting` |

## 浏览器与访问尝试

1. 优先使用 Google Chrome MCP。导航到 B 站 `BV1RJ411Y76Q`、`BV1J3411K7Bd` 和 YouTube `NFRaIHJ3hgE` 时均未加载内容；工具返回导航超时，YouTube控制台有 `net::ERR_CONNECTION_CLOSED`，B站显示 Chrome 错误页。没有使用登录账号，也没有尝试绕过平台访问控制。
2. Google搜索页的Chrome尝试曾出现限流错误页。本轮不将搜索结果页面当作候选来源。
3. 为继续完成独立资料项，使用了网页读取工具打开并核对上面记为 `reader_text_opened` 的院校/机构页面与PDF文本。网页读取工具得到正文不等于桌面Chrome视觉渲染、移动端适配或视频播放验证。
4. 未用 HTTP 200 判定内容。没有下载视频、保存视频文件、登录私人账号、使用付费服务或将外部材料复制进清单。
5. 额外核对了[中央音乐学院网络视频平台的“拿谱就唱——视唱练耳轻松学”视频详情](https://video.ccom.edu.cn/c/a/content_298.shtml)。详情页清楚写出“仅限登录用户观看”，并显示“应版权要求，本内容需要付费观看（3元）”（正文第25–45行）；因此它不是可免费公开播放的候选，也没有放进清单。国家高等教育智慧教育平台清华答辩视频课程搜索结果虽然有课程简介，但页面读取被重定向到无正文的课程门户，没有验证具体视频/片段，故未纳入。

## 需要补做的人工步骤

每个视频候选都需要一位能直接访问对应平台的复核者：打开播放详情页，核实标题与上传者、实际播放/公开限制；实际观看目标片段或逐字稿，或者确认平台原生章节名称；据此填写 `recommended_fragment` 与 `verification.video_content_checked` / `verification.video_content_basis`。核验日期更新为实际操作当天。若无法播放，不把该视频计入正式条目，保留原因并换成另一条有可核实详情的公开资料。
