# 逐项人工核验记录

本机时区 UTC+08:00。网页和 PDF 于 2026-12-28 查阅。2026-12-29 更换 6 条视频候选并核对平台详情，四条用视频文字稿，两条用原生分集。没有播放视频。表内的备选 ID 均指同场景已读取正文的非视频条目。

## 答辩改稿

| ID | 实际核验 | 核对范围 | 结果/边界 | 替代项 |
| --- | --- | --- | --- | --- |
| `def-nankai-conclusion` | 网页读取工具实际打开 | 南开页面标题、2025版规范、2.11.5“结论”关于核心观点、研究局限和建议的正文 | 页面正文可读；Chrome MCP渲染与下载附件未测 | `def-fudan-predefense`, `def-hhstu-review` |
| `def-fudan-predefense` | 网页读取工具实际打开 | 页面作者/来源、研究不足与难点反馈、线上预答辩报道段 | 可读的是文字报道，不是预答辩视频 | `def-nankai-conclusion`, `def-hhstu-review` |
| `def-nju-question-example` | 网页读取工具实际打开 | 南京大学化学化工学院案例页及博士答辩追问描述 | 可读到产业量产与创新问题；仅作问题结构案例，不是通用答题范本 | `def-fudan-predefense`, `def-nankai-conclusion` |
| `def-hhstu-review` | 网页读取工具实际打开 | 黄河科技学院教学督导简报标题及答辩流程/质量检查内容 | 可读公开文字；2020案例不代表当前统一政策 | `def-nankai-conclusion`, `def-nju-question-example` |
| [`def-video-ab-metrics`](https://cloud.tencent.com/developer/video/22992) | 播放详情与视频文本。开发者社区直播小编（发布账号），腾讯云机器学习应用工程师培训，页面未列讲师姓名，页面日期 明确用时只描述任务耗时。另行记录学生选择哪版或对两版的偏好评分，并说明固定顺序可能影响判断。 | 17:15–19:18，中间还有 18:05 标记 | 课堂先区分实验组和对照组，再以电商下单率说明指标选择。把这一步用来检查答辩中的偏好判断，原题没有随机分组。 | `def-nankai-conclusion`、`def-fudan-predefense` |
| [`def-video-outline`](https://cloud.tencent.com/developer/video/78569) | 播放详情与视频文本。廖雪梅（主讲），腾讯云开发者社区（发布账号），页面日期 2023-09-21 | 36:09–37:12，终点为下一段的时间标记 | 主讲人用自上而下的大纲梳理观点和理由。将写作方法迁移到答辩，逐句找依据，删除没有数据支持的推断。 | `def-nju-question-example`、`def-hhstu-review` |

## 论文读图

| ID | 实际核验 | 核对范围 | 结果/边界 | 替代项 |
| --- | --- | --- | --- | --- |
| `graph-stats-percent-point` | 网页读取工具实际打开 | 国家统计局页面“百分数”与“百分点”定义、21.8%至18.2%举例 | 页面正文明确百分点与百分比的区别；没有对具体合成题使用外部数据 | `graph-cau-figure-units`, `graph-nuc-chart-labels` |
| `graph-cau-figure-units` | 网页读取工具实际打开PDF文本 | 中国农业大学研究生院2025版规范第5页图表文字 | 读到术语/符号/单位一致、表格参数注明单位要求；模板附件未下载或检查 | `graph-shiep-axis-units`, `graph-stats-percent-point` |
| `graph-shiep-axis-units` | 网页读取工具实际打开PDF文本 | 上海电力大学规范第5页坐标轴、图的自明性文字 | 文本可读；规范标记为2019年修订，不能替代最新学科规范 | `graph-cau-figure-units`, `graph-nuc-chart-labels` |
| `graph-nuc-chart-labels` | 网页读取工具实际打开 | 中北大学学报格式规范，检索到图表坐标量/符号/单位条款 | 页面正文可读；属于期刊投稿格式，不直接规定合成题的变量含义 | `graph-cau-figure-units`, `graph-stats-percent-point` |
| [`graph-video-line-labels`](https://cloud.tencent.com/developer/video/52684) | 播放详情与视频文本。尚硅谷（课程来源），腾讯云开发者课程（发布账号），页面未列个人讲师，页面日期 2022-12-02 | 20:03–21:07，终点为下一段的时间标记 | 课堂以 12 个月为横坐标，切换各数据点的数值显示。迁移时先辨清组别和指标，不能把两图里的 50% 视为同一次观测。 | `graph-shiep-axis-units`、`graph-nuc-chart-labels` |
| [`graph-video-percent-format`](https://cloud.tencent.com/developer/video/52686) | 播放详情与视频文本。尚硅谷（课程来源），腾讯云开发者课程（发布账号），页面未列个人讲师，页面日期 2022-12-02 | 06:02–08:03，中间还有 07:00 标记 | 课程演示四块饼图都带百分号时，显示格式与各部分按总量归一化仍可不同。用反例检查是否应把两个率相加。 | `graph-stats-percent-point`、`graph-cau-figure-units` |

## 节拍练习

| ID | 实际核验 | 核对范围 | 结果/边界 | 替代项 |
| --- | --- | --- | --- | --- |
| `rhythm-swu-metronome` | 网页读取工具实际打开 | 西南大学音乐学院新闻中的“善用节拍器”条目 | 页面文字建议细分大拍、用不同节奏练速度稳定/音均匀；报道对象是小提琴，不据此声称尤克里里演奏法 | `rhythm-pep-note-values`, `rhythm-ujn-syllabus` |
| `rhythm-pep-note-values` | 网页读取工具实际打开PDF文本 | 人教教学设计的音符、休止符、均拍及节奏朗读目标/过程 | 页面内容可读，主要面向小学唱游音乐；迁移仅限基础拍点/时值，不是尤克里里教程 | `rhythm-swu-metronome`, `rhythm-tissimo-counting` |
| `rhythm-tissimo-counting` | 网页读取工具实际打开 | Tissimo中文文章标题、作者、开篇计数法；公开页面列出节奏练习说明 | 正文可读；来源为商业音乐产品团队，练习纸下载和演奏演示未独立检查 | `rhythm-pep-note-values`, `rhythm-ujn-syllabus` |
| `rhythm-ujn-syllabus` | 网页读取工具实际打开 | 济南大学音乐学院大纲中的基本节奏型、节拍转换、连音转换 | 公开文字可读；是打击乐大纲，无完整练习谱，也非尤克里里专项 | `rhythm-swu-metronome`, `rhythm-tissimo-counting` |
| [`rhythm-video-meter`](https://www.bilibili.com/video/av19160407?p=4) | 播放详情与视频选集。假如我是个瘦子（上传者），来源栏标注薛利飞音乐人，未独立核实授权，页面日期 两小节共 8 拍。只记录口数，未做下扫，不记录演奏达标。 | 详情当前选中 4/38，原生目录“04.拍号 小节”，时长 04:46 | 平台第 4 集单独讲拍号与小节。先定位每小节的第一拍，便于分清两轮练习各从哪里开始。 | `rhythm-swu-metronome`、`rhythm-pep-note-values` |
| [`rhythm-video-reinforce`](https://www.bilibili.com/video/av19160407?p=7) | 播放详情与视频选集。假如我是个瘦子（上传者），来源栏标注薛利飞音乐人，未独立核实授权，页面日期 先退回只数拍或减速，稳定后再加下扫。可写自述尝试下扫及节拍不稳，没有外部证据不能写已达标。 | 详情当前选中 7/38，原生目录“07.节奏强化1”，时长 11:10 | 第 7 集是独立的节奏强化练习。右手下扫是本项目追加的迁移动作，章节目录没有标明尤克里里演示。 | `rhythm-ujn-syllabus`、`rhythm-tissimo-counting` |

## 复核路径和证据边界

- **腾讯云开发者社区**。从每个播放详情页核对标题、作者栏和“视频文本”。在 22992 中按 17:15、18:05、19:18 依次找分组、下单率、实验单元。78569 的 36:09 段说明先写一句话观点，再列分论点。52684 的 20:03 段先切换数据点值，后提到横轴十二个月。52686 的 06:02 与 07:00 两段比较百分比格式和四块数据的总和。平台说明文字由机器转译，故不据此转录代码、逐字引用或断言画面内容。
- **哔哩哔哩**。分别打开带 `?p=4`、`?p=7` 的播放地址，核对页面分集标题、视频选集当前项、时长和上传账号。两页母课同为《基础乐理入门（共38集）》，第 4 集位于切分节奏与强弱拍之间，第 7 集位于反复记号与倚音之间。保留查询参数才能直达对应视频。来源栏的授权说明仅为上传者自述。没有核实节拍口令、速度或乐器指法。
- **获取范围**。网页读取工具可读上述六页的公开文本，可能来自不同日期的缓存。复核日指本次阅读日期。未登录，未取得实际播放、跨地区或移动端播放器证据。Chrome MCP 因配置目录正被占用而无法新建隔离页，未关闭既有浏览器。另用独立 Chrome 尝试加载四个腾讯云地址及两条 B 站分集跳转后的地址，均在页面导航阶段返回 `ERR_CONNECTION_CLOSED`。未下载视频、未调用付费服务。
- **筛选**。上轮 6 个 B 站候选无可靠片段，已更换并赋新 ID。另查[乌克岛刷奏与拨弦](https://www.ukuleleislands.com/online_teaching/info.php?id=35)，只见版本说明和嵌入播放器，未见分段或文稿。[罗老师吉他课](https://www.bilibili.com/cheese/play/ss185043757) 标价 99 元，节奏训练课未标完整试看。[中央音乐学院课程](https://video.ccom.edu.cn/c/a/content_298.shtml) 上轮核到登录与付费要求。这些均未列入清单。
