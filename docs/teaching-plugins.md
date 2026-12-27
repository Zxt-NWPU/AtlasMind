# 教学 Skill 与软件接入 · 第 22 轮

第 26 轮增加 [远程文档与复测教学](remote-teaching.md)。目前提供 19 个工具、3 个资源和 3 个提示模板。

第 23 轮已接入 [Anki、日历、GitHub 和对比度测量](practice-integrations.md)。本页保留第 22 轮的实验基线。

第 25 轮增加 [节点资料与诊断追问](node-readings.md)。MCP 客户端可以用 match_resources 批量查主题，再用 select_probe 比较几个候选问题。当时有 17 个工具、2 个资源、3 个提示模板。

第 24 轮增加语速、F1 和[多指标复测](evidence-24.md)。MCP 客户端可先调用 inspect_record 获取候选，再选择 speech_pace 或 classification 等指标。复测时 compare_readings 接收 method、previous 和 current，要求两条原始记录基准可比。follow_up 提示模板把复测接到换例练习和导出。

## 可以在私教对话里直接试

| 输入或操作 | 预期行为 | 不足时怎么办 |
| --- | --- | --- |
| 我用调音器，目标频率440 Hz，实测频率442 Hz。算出偏差，再追问我。 | 复算高约 7.85 音分，下一步保持基准再测 | 没有一对读数就先补数据 |
| 我在钢琴上练左右手协调，分手都行，合起来第三拍会慢。 | 聚焦合手交界，尝试固定速度只叠一层 | 自述只能用于定位，不授予演奏通过 |
| 上传未压缩的 .musicxml，问“哪些小节值得回看？” | 给出不同于拍号预期的时间位置，标记跳过的非标准小节 | 需自行确认是否有意弱起或结束 |
| 从 Audacity 导出点标签 TXT，附言“请核对 Audacity 点标签” | 比较标记间隔，定位最长处 | 区间和重叠点要整理后再传。未提及 Audacity 或点标签时 TXT 仍按普通文本处理 |
| 从 Zotero 导出 CSL JSON，问“检查题录” | 统计题录条数、重复 DOI 次数和待核对项 | 只取前十条题名与 DOI 作为样例，不能凭题录判断论文结论 |
| 请只查 Crossref 题录，核验 DOI 10.1038/nature12373 的题名和年份 | 官方题录进入消息来源 | 连接失败保留无法核实状态 |
| 请只引用 Microsoft Learn，查 C# 异步 await，给我一个观察任务。 | 从官方文档寻找依据，练习预测执行次序 | 如果无法连接，不能假称读过文档 |
| 查 PyPI httpx 的发行版本和 Python 要求。 | 比对发行元数据 | 还需学员提供本机版本才可比较 |
| 优化前耗时120毫秒，优化后耗时90毫秒。算降幅并追问我。 | 降幅 25%，追问输入或测量条件 | 不把单次结果外推为整体提速 |

## 领域与教法

[教法库](../services/coach/atlas/handbook.py)含 24 条教学卡，引用 22 个不同的公开资料地址。每条包含识别词、原理、练法、观察标准、迁移任务和出处。资料以自编教学摘要为主。只加载相关条目，不把整库放入提示词。

| 领域 | 教学卡 | 代表性来源 |
| --- | --- | --- |
| 音乐 7 | 稳拍、小节时值、调音、音程、和弦转位、分层协调、录音标记 | [Berklee 练习](https://www.berklee.edu/news/confessions-serial-rusher)、[音高与频率](https://phys.unsw.edu.au/jw/notes.html)、[和弦转位](https://www.musictheory.net/lessons/42) |
| 科研 3 | 题录核验、因果主张、效应量 | [Cochrane 手册](https://www.cochrane.org/authors/handbooks-and-manuals/handbook/current/chapter-06) |
| 数据 3 | 百分点、单位换算、样本代表性 | [国家统计局](https://www.stats.gov.cn/zs/tjws/tjbk/202301/t20230101_1912934.html)、[NIST](https://www.nist.gov/pml/owm/metric-si/si-units) |
| 编程 5 | 异步次序、最小复现、边界测试、性能对照、依赖版本 | [Python 单测](https://docs.python.org/3/library/unittest.html)、[计时](https://docs.python.org/3/library/timeit.html) |
| 表达 3 | 受众改写、答辩证据链、口语复述 | [清晰写作](https://digital.gov/guides/plain-language) |
| 学习方法 3 | 闭卷提取、间隔复习、定义达标表现 | [间隔练习](https://www.learningscientists.org/blog/2016/7/21-1)、[卡内基梅隆大学教学目标](https://www.cmu.edu/teaching/designteach/design/learningobjectives.html) |

24 条教学卡共享原有 9 类教学动作。它们不是 24 个独立评分器。学习者在普通对话中给出新意图后，先匹配当前原话，再补当前节点和阶段目标，最多选三个候选。按练习表现提供观察、对照、提示、验收或换例建议。模型可以在一次指导中选择 read_reference、measure、compose_skills。作答证据和未完成动作仍依照原题、节点与范围校验。

例如，学生从“学音乐”说到“钢琴合手会断”。私教可以选分层协调和隔离变量。学生已经提供分手对照，就聚焦合手出错的位置。遇阻缩小到交界，稳定后换一个未练过的交界。核对成绩仍以原题标准为准。自建私教无需选类别或安装插件。

## 连接边界

- **远端 MCP 客户端**。服务端连接 [Microsoft Learn 官方 MCP](https://learn.microsoft.com/en-us/training/support/mcp-developer-reference)。只使用 microsoft_docs_search。允许 C# 异步、Excel 透视表和查找、Power BI、.NET 测试、TypeScript、VS Code 七个固定公开主题。按官方域名过滤，最多三条，缓存成功结果 30 分钟。不会向该端点传学生原话、文件或密钥。网络和官方可用性会影响响应。
- **公开 HTTP 服务**。[Crossref](https://www.crossref.org/documentation/retrieve-metadata/rest-api/) 查询一条 DOI，[PyPI](https://docs.pypi.org/api/json/) 查询单个发行名。标识来自这一轮的学员文字，模型不能替换。联网关闭、带附件、引用旧消息、正在作答时不提供这两个外部查找和 Microsoft Learn 查找。普通网页搜索沿用现有设置。点名并明确查询单项支持的服务时先取对应记录，要求仅查该来源时不再扩大搜索。
- **软件导出文件**。[MuseScore](https://handbook.musescore.org/file-management/file-export) 支持未压缩分谱 MusicXML，依据 [W3C 时值说明](https://www.w3.org/2021/06/musicxml40/musicxml-reference/elements/duration/) 核对最长小节位置，跳过不支持的节拍和隐式小节。不能判定每个声部或实际声音。[Audacity](https://manual.audacityteam.org/man/importing_and_exporting_labels.html) 只解析秒单位且严格递增的点标签。[Zotero](https://www.zotero.org/support/kb/exporting) 读取 CSL JSON。三种文件工作流不需要登录这些软件，原件仍按已有附件机制保存到用户会话。云端模型可见所选文件名与分析摘要。
- **对外 MCP 服务**。本机 stdio 导出 8 个工具。paired_gain、conversion、beat_gap、tuning、runtime 负责复算。lesson_method 查教学卡，practice_report 查上传内容，public_reference 访问固定的公开服务。两个资源提供教学目录与测量方法，coach_review 提供反馈提示词。MCP 服务不拥有私教账号读写权。

## CLI 与开发环境

在仓库根目录使用 Python 3.11。手机无需启动本机 stdio 服务。使用远端 Microsoft Learn MCP 的教练服务进程也要安装第二个依赖文件。没有 SDK 时普通教学、资料卡和文件解析仍可运行。

```powershell
python -m pip install -r services/coach/requirements.txt -r services/teaching_mcp/requirements.txt
$env:PYTHONPATH="services/coach"
python -m experiments.check_teaching_services
python -m experiments.check_teaching_services --online
python -m pytest tests/test_subject_plugins.py tests/test_instruments.py -q
python tests/browser_practice_files.py
```

默认检查只拉起本机子进程，读取工具和资源清单。加 --online 才会通过同一个 MCP 会话查一条公开 DOI、一个 Python 包和一个官方文档主题。这个检查不调用大模型。接入其它 MCP 主机时，命令使用独立环境的 python，参数为 services/teaching_mcp/server.py 的绝对路径，PYTHONPATH 指向 services/coach 绝对路径。浏览器用例需要 Chrome、Playwright 和隔离的测试环境。

## 本轮验证记录

- 合入协作者 0835a3b，先在 617d24d 解决小课续练通知与节拍器入口的重叠。browser_study、browser_issue16_continuity 和 browser_map 均通过。
- 新版全量 pytest 346 项通过，调整 MCP 会话结束方式后再跑 50 项插件相关测试通过。真实 Chrome 在 360 像素宽度下通过三种附件的选择、提交、服务端解析和历史回读。浏览器这组使用模型替身与隔离账号。
- 真实 stdio 子进程发现 8 个工具、2 个资源、24 张卡。通过 public_reference 取到 Crossref 题录 1 条、PyPI 发行信息 1 条、Microsoft Learn 文档 3 条。Learn 端点拒绝单独的 GET 事件流，SDK 的 POST 工具调用正常。连接有延时，测试中出现过一次未取得文档的情况，界面没有把它记成成功。
- 用合成请求实测 DeepSeek，私教调用调音工具得到 +7.85 音分，调用 Crossref 核对了题名与 2013 年出版记录。早期微软查询用了网页搜索并混入第三方链接，改为点名服务优先后复测，三条均为 learn.microsoft.com。只证明这几次调用和来源约束，尚无第 22 轮学习效果对照。
- 当前交付为代码与网页验证。未实测手机系统文件选择器、移动网络下的 MCP 可用性或用户长期学习效果。

## 下一步优先级

1. **Anki**。先做用户主动预览、导入 [UTF-8 文本卡片](https://docs.ankiweb.net/importing/text-files.html)，保留来源与去重标识。复习结果回流单独设计，不向外部软件授予全库读写。
2. **Zotero**。先验证学生是否频繁重复导入，再考虑仅访问指定集合的授权连接。现有题录已能验证整理需求。
3. **日历和任务**。先导出由用户确认的复习安排。写入日历前展示时区、时间与重复规则，并与手机原有提醒去重。
4. **GitHub 编程作业**。先允许学习者选择自己的一份变更和测试结果做复盘，限制读取范围，不在服务端执行上传的代码。

地图重构由 [Issue #17](https://github.com/Zxt-NWPU/AtlasMind/issues/17) 单独跟进。本轮只拓展文件选择类型，保持地图接口和布局不变。
