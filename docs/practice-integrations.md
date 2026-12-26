# 把一次作答变成下一次练习

打开已有私教，结束进行中的验收后，在对话里描述上一次卡住的地方。内置和自建私教共用同一套工具。下面的例子都可直接发送。

| 领域 | 对私教说 | 私教可以怎样接下去 |
| --- | --- | --- |
| 编程 | 我把检查全绿当成所有边界都测过了。只查 https://github.com/octocat/Hello-World/commit/7fd1a60b01f91b314f59955a4e4d4e80d8edf11d ，做两张 Anki 卡，明晚和三天后 19:30 各练十分钟，导出日历。 | 查 GitHub → 区分检查通过与行为覆盖 → 请学员举反例 → 制卡与安排重测 |
| 产品设计 | 文字 #777777，背景 #FFFFFF。普通正文够清楚吗？做成一张复习卡。 | 原色复算 → 只调前景 → 用新颜色再测一次 |
| 音乐 | 目标120 BPM，点击时刻（毫秒）：0,500,1030,1530。帮我找偏差最大的间隔，按原来的约定排两次复习日程。 | 定位间隔 → 只练交界 → 保留速度复测 |
| 科研 | 系统综述里两份报告指向同一项研究。给我一张辨别统计单位的错题卡。 | 回看去重依据 → 区分报告和研究 → 换例辨别 |
| 数据 | 我想对比两班成绩的分布，画均值条形图遗漏了什么？做两张问答卡。 | 比较编码方式 → 让学员举出均值相同而分布不同的例子 |
| 表达 | 我写的执行摘要让同事看不出下一步。给我一张改写验收卡，明天 10 点用日历再练。 | 找出读者要做的决定 → 改写 → 请读者复述 |
| 学习方法 | 我做题前总要看题型。把上次的错因做成复习卡，安排两次交错练习，导出日历。 | 读取已有作答 → 去掉题型标签 → 换例解释选择依据 |

## 用户能控制的部分

- 点消息里的复习卡，点题目看答案，去掉不需要的条目。选 Anki 牌组保存 [.apkg](https://docs.ankiweb.net/importing/packaged-decks.html)，再用 Anki 或 [AnkiDroid](https://docs.ankidroid.org/manual.html) 导入。导入文本使用 [UTF-8 制表符格式](https://docs.ankiweb.net/manual/importing/text-files)。牌组按私教区分，卡片标识取决于私教和题面。手动修改题面会产生新标识。
- 点复习日程核对北京时间，勾选后下载 [.ics](https://support.google.com/calendar/answer/37118?hl=zh-Hans)。每项都是独立事件，文件按 [RFC 5545](https://www.rfc-editor.org/rfc/rfc5545) 写 UTC 时间。Android 调试壳选一项后还可以[打开日历编辑器](https://developer.android.com/guide/components/intents-common#Calendar)。批量保存经过[系统文件选择器](https://developer.android.com/training/data-storage/shared/documents-files)。是否提醒取决于日历设置。
- 接着说“第二张背面再短一点”或“第二次改到周五晚上八点”。也可以引用旧消息再说要改哪一项。生成新草稿，之前导入的文件和已有的私教来信约定都保留。重复导入前检查已有日程。
- 无需在 AtlasMind 填写外部账号。应用不读取 Anki 学习记录或个人日历，不会替用户保存到外部账号。导出内容留在用户选择的位置，移除私教或撤回作答不会清理已导出的文件。

## 实现路径

模型调度器先取当前节点、约定和可用学习记录。按本轮需求开放 read_attempts、read_reference、compose_skills、measure、draft_cards、draft_schedule。旧草稿只在明确接续或引用且节点范围仍有效时提供。草稿轮关闭路线编辑，验收期间不生成新草稿。单轮最多 8 张卡、6 次未来练习，按约定排课时从最近一次可用时间起算。

服务端保存通过校验的实际工具结果。导出只接受当前私教、历史消息、会话版本、种类与下标，再次核对账号、证据有效性、重复项和过期时间。整个导出过程不调用模型。撤回相关作答、改动节点要求后旧草稿可能失效。

[GitHub 提交](https://docs.github.com/en/rest/commits/commits#get-a-commit) 或 [PR 文件](https://docs.github.com/en/rest/pulls/pulls#list-pull-requests-files) 需要当前消息中的一条标准公开链接。PR 在拉取文件前后核对 head 和 base。[检查记录](https://docs.github.com/en/rest/checks/runs#list-check-runs-for-a-git-reference) 绑定同一提交。文件和检查均最多取前 100 项。只向私教提供汇总，不把代码、文件名或提交说明当成教学指令。缺失检查、网络错误、接口限流和成功结果分开处理。源码审阅仍需学员提供所选片段和预期行为。

### MCP 与插件

[原有启动方法](teaching-plugins.md#cli-与开发环境) 保持不变。更新两个 requirements.txt 后重启服务。共 11 个工具、2 个资源、2 个提示模板。模型在应用内直接调用同一套实现，其他客户端通过本地 stdio MCP 调用。GitHub 用 REST 只读接入。Anki 和日历提供文件转换。

| 入口 | 数据与返回 |
| --- | --- |
| public_reference | source 取 github，identifier 是公开链接。还支持 crossref、pypi 和 learn |
| lesson_method | 以短主题检索 7 个领域的 38 份教法，返回练法、观察依据、换例与出处 |
| anki_deck | cards 是 front、back 对象数组，默认返回文本，packaged 为真返回 Base64 牌组 |
| calendar_events | sessions 包含 title、day、clock、minutes。day 为北京时间距今天数，返回 ICS 和核对用的起止时刻 |
| contrast_ratio | 当前原话中一组六位十六进制纯色，依据 [WCAG 对比度](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html) 计算，按未舍入值比较 |
| review_changes | 复盘公开变更的提示模板，先看证据，再追问输入，按需导出 |

## 验收记录

- 用 Anki 25.02.6 的集合导入器在临时库中依次导入两张中文卡、其中一张、完整牌组，三次均为两条笔记和两张卡，特殊字符转义通过。复测脚本 [check_anki_import.py](../experiments/check_anki_import.py) 依赖独立测试环境中的 anki 和服务端依赖，运行时将 services/coach 加入 PYTHONPATH。手机端 AnkiDroid 另验。
- 日历验证包括中文跨行、时区、过期和重复选择。icalendar 6.3.1 解析相邻反斜杠和逗号时会多做一次反转义，该组合按 RFC 字节逐项验证。日常标题建议使用自然语言。

- 全量 pytest 370 项通过。最后调整卡片数量和牌组显示名后复跑相关 74 项。Chrome 320 像素视口使用隔离账号和模型替身，验证翻面、勾选、失败保留、三种下载和模拟设备桥接。Android 调试壳通过 SDK 36 编译。真机导入与权限交互待验。
- stdio MCP 子进程实测发现 11 项工具。Crossref 和 PyPI 各返回 1 条记录，Microsoft Learn 返回 3 条，GitHub 返回 1 条。公开示例 PR 12045 未见检查记录，示例提交取得 7 项成功检查。
- 两条合成请求实测 DeepSeek。第一次复盘提交出现口头生成但无附件，加入漏调检查后，同一请求返回两张卡和两次日程。对比度请求初次生成三张，补充数量核对后得到一张卡和一次日程。两次复测都实际调用了教法组合。样例用于验证工具链，长期学习效果仍需对照试验。
- 浏览器脚本为 tests/browser_review_kit.py。tests/test_review_kit.py 包含牌组数据库和 ICS 读回，额外安装 icalendar 可验证日期与中文标题。运行 python experiments/check_teaching_services.py --online 可复核四个公开服务。
