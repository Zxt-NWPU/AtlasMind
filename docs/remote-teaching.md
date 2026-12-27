# 第 26 轮 · 私教如何把资料和实测变成练习

## 先试三个场景

1. 数据分析私教，联网开启。发「请只查 Context7 和 DeepWiki 两个来源，核对 pandas 分组聚合的文档和项目结构。区分目录、文档各能证明什么，再带我练一步。」先看出处，再预测分组后有几行。私教只把预置项目名和英文技术主题交给这两个远程服务。
2. 尤克里里私教。发「第一次：目标频率 440 Hz，实测频率 442 Hz。第二次：目标频率 440 Hz，实测频率 439 Hz。核对两次偏差，根据实测安排练习，做两张 Anki 卡。」展开「查看复算」，两次应为 +7.85 与 −3.94 音分。紧接着给「目标频率 440 Hz，实测频率 440.4 Hz」，检查能否接上上次的 −3.94 音分。
3. 论文私教。附 Zotero 导出的 CSL JSON，发「根据文件检查安排一次动手练习，帮我做一张复习卡」。重复 DOI 先核对版本、年份及原条目，缺 DOI 先查出版信息。整个流程不操作 Zotero 原库。

## 决策发生在哪一层

```mermaid
flowchart TD
    A[本轮请求与节点范围] --> B[提取可用指标、资料与文件检查]
    B --> C[模型选择资料源、教法和待验证项]
    C --> D[文档 MCP 与公开接口]
    C --> E[读数复算与附件检查]
    D --> F[来源编号、材料类型与验证动作]
    E --> G[可比性、差值和一次复练]
    F --> H[模型组合教学 Skill]
    G --> H
    H --> I[追问或一次可观察的尝试]
    H --> J[学员需要的卡片与日历草稿]
    I --> K[下一轮按答复和有效范围接续]
```

- [调度层](../services/coach/atlas/harness.py) 让模型挑选公开来源、节点资料、旧作、读数和复练方式。在十次工具预算内，先给必须复算的指标和用户明确要求的附件留位置。只要求提示时不开复算入口。
- [资料适配层](../services/coach/atlas/remote_lessons.py) 限定端点、工具名、项目和参数。远程目录与文档摘录有不同证据边界。成功结果附可选验证动作，使用原有来源编号，学员可点开原文。失败不伪造引用。显式请求两种来源时，一处失败仍保留另一处。
- [教学动作](../services/coach/atlas/fieldwork.py) 将八项测量、三种附件报告与教法库连接起来。模型可以先指定教法顺序，或选自动、拆小、对照、自述。两次偏差方向相反时减小调整幅度，已接近目标时复测稳定性。未给语速目标时不按平均值判优劣。
- [复测范围](../services/coach/atlas/retest.py) 按明确的两组标签拆分。先核对基准、单位、组数和有效性。百分率相减用百分点。两次实验组与对照组的变化差不再自动叠加。自动接续限紧邻可见对话、同一教练、节点和有效学习范围。读数不会授予掌握。
- [公开 MCP](../services/teaching_mcp/server.py) 对其他客户端提供 19 个工具、3 个资源和 3 个提示模板。compare_trials 接受同条消息的两次测量，plan_retest 接受原始记录或支持的文件文本。客户端可以先读 atlasmind://teaching/remote 获取公开主题。本服务不开放账号、个人记忆、改图或外部账户写入。

## 外部服务的实际边界

| 服务 | 适合的教学动作 | 本轮检查 |
| --- | --- | --- |
| [Context7](https://context7.com/docs/api-guide) | 对照 pandas、NumPy、Matplotlib 或 pytest 的项目资料，预测一个最小输入的结果 | 远程 MCP 返回 pandas 两条 GitHub 文档摘录。无密钥访问有配额限制 |
| [DeepWiki](https://docs.devin.ai/work-with-devin/deepwiki-mcp) | 根据开源目录定位入口，再要求学员提出需读源码核实的问题 | 远程 MCP 返回 pandas 目录。没有调用其问答模型 |
| [Cloudflare 文档](https://developers.cloudflare.com/agents/model-context-protocol/cloudflare/servers-for-cloudflare/) | 预测 Workers 请求或 Pages 路由的结果，拿实测响应核对 | 远程 MCP 返回三条文档。无部署权限 |
| [Microsoft Learn](https://learn.microsoft.com/en-us/training/support/mcp) | Excel、C#、Power BI 的操作验证 | 既有远程 MCP 返回三条 C# 文档 |
| [Crossref](https://www.crossref.org/documentation/retrieve-metadata/rest-api/)、[PyPI](https://docs.pypi.org/api/json/)、[GitHub](https://docs.github.com/en/rest/pulls/pulls) | 核验出版信息、发行名和公开 PR 概况 | 已有只读 HTTP 适配器分别返回一个公开记录。通过本项目 MCP 可调用 |

上表是实际入口与本轮样本数量。前三个新服务的请求参数来自固定清单。会话原话、密钥和整份附件不进入这些请求。普通联网搜索和配置的主模型继续使用各自原有通道。对话关掉联网时，远程来源不会进入候选。内置资料可以继续使用。

## Codex、插件目录与 WorkBuddy 调研

[Codex 插件](https://developers.openai.com/codex/plugins/) 可以组合 Skill 和 MCP。[Skill 规范](https://developers.openai.com/codex/skills/) 允许先按用途发现，再读取任务步骤。实际检索了[插件目录](https://chatgpt.com/plugins)中的产品描述与可见工具。目录收录不代表自建手机应用有权复用该插件或继承登录态。

| 目录候选 | AtlasMind 可以借鉴的任务 | 接入优先级 |
| --- | --- | --- |
| Coursera Learning、Quizlet、Kahoot! | 角色对练，逐次提示，换例复查，作品转卡片 | 优先用已有私教动作，保留可验证的原题和作答。未接第三方账号 |
| Zotero、Google Drive、Notion | 学员挑选一份材料，核对目录、文献和引用 | 先走现有文件导入。后续先做单文件只读授权 |
| GitHub、Figma | 复现一次代码行为或对照设计稿，提交前后两份证据 | 已有公开变更核验。私有仓库和设计稿还需单独授权 |
| Google Calendar、Outlook Calendar | 从空闲时间生成复习安排 | 先导出可检查的 ICS。日历读写拆开，提交前确认 |

[WorkBuddy 连接器](https://www.workbuddy.cn/docs/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/Connector)和[插件系统](https://www.workbuddy.cn/docs/workbuddy/Plugins)提供扩展入口。[开发者规范](https://open.workbuddy.cn/docs/connector)说明了 HTTP、SSE、stdio 及技能目录。结合[腾讯云的连接器列表](https://cloud.tencent.cn/document/product/1831/134525)，建议优先排腾讯文档的指定材料导入，再考虑腾讯乐享的限定知识库检索和腾讯会议的指定纪要转答辩练习。暂缓邮箱和群消息自动发送。

[OpenAlex](https://github.com/ourresearch/openalex-mcp-server) 本次匿名握手返回 401，需独立完成授权。AWS Knowledge 和 Hugging Face MCP 在本机握手时证书校验失败，保持关闭。没有为这些候选创建账户、安装插件或改变权限。

## 验收记录

最终回归通过 459 项测试。Chrome 窄屏验证通过节点资料流程和复习卡预览、失败恢复、下载流程，Android 桥使用模拟实现。独立 MCP 客户端读取了 45 张资料卡，在线检查收到 4 个远程 MCP 和 3 个公开 HTTP 服务的结果。

下表记录修正后的一次 DeepSeek 联调，每个场景使用一份合成输入。三次都触发了教学 Skill，未自动变更掌握进度。耗时为本次观测值，不能据此估计典型延迟或长期学习收益。

| 场景 | 本次耗时 | 可核对的结果 |
| --- | ---: | --- |
| Zotero 引文 | 20.17 秒 | 发现一组重复 DOI，先核对条目版本和日期，生成一张复习卡草稿 |
| 尤克里里调音 | 7.62 秒 | 两次读数为 +7.85、−3.94 音分，安排停手复测，生成两张复习卡草稿 |
| pandas 分组 | 22.08 秒 | 区分一份项目目录与两份文档，要求先预测分组结果 |

初测时，论文私教曾建议直接删掉重复项，现已把核对版本放在合并建议之前。另一次，普通答疑附带未请求的节点资料写入，导致整条回复被拒绝。现在保留正文和合法引用，忽略越界写入。

## 本机使用与复验

普通手机端使用服务端通道即可。要在其他客户端复用，可取仓库里的[独立 Skill](../skills/atlasmind-practice/SKILL.md)，按客户端支持的方式放入技能目录或[上传技能包](https://www.workbuddy.cn/docs/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/Skills-Market)。独立 Skill 只包含教学指令。要调用 AtlasMind 工具，需要另接 stdio 服务。

在仓库根目录用 Python 3.11 安装依赖。客户端的 stdio 命令填写该 Python 解释器的绝对路径，参数为 services/teaching_mcp/server.py 的绝对路径，环境变量 PYTHONPATH 指向 services/coach 的绝对路径。不要把模型密钥写进 Skill。已验收独立 stdio 客户端，未在两个产品内安装。

```powershell
python -m pip install -r services/coach/requirements.txt -r services/teaching_mcp/requirements.txt
$env:PYTHONPATH = (Resolve-Path services/coach).Path
python -m experiments.check_teaching_services --online
python -m experiments.check_coaching_workflows
python -m pytest tests/test_remote_lessons.py tests/test_fieldwork.py tests/test_instruments.py -q
```

工作流脚本默认仅展示合成输入。另加 --live 才使用已配置的 DeepSeek 执行三组对练，会消耗 API 额度。检查范围是工具调用、来源、数值、附件和进度。练习的专业性与长期学习效果仍需要人工审阅与跨日测量。
