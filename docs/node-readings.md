# 第 25 轮 · 从节点资料到下一次尝试

## 在手机上怎么用

1. 在教练广场选择任一私教，从地图进入节点详情。首条链接显示标题与域名，阅读动作和更多链接按需展开。首批六条内置路线共 18 个节点。
2. 点「跟着练」会把练习请求填进输入框。可以补充自己的尝试，再决定是否发送。打开原站不改变学习进度。
3. 自建时直接描述目标和起点。私教能按节点配置阅读任务。旧的自建路线可在节点点「找学习资料」补充，原来未绑定的引用仍在对话中。

## 私教怎样组合工具

| 场景 | 模型可选的动作 | 服务端边界 |
| --- | --- | --- |
| 建图与增量改图 | 按公开主题搜索，用 match_resources 一次匹配至多八个主题，按阅读价值选编号 | 每节点至多选三个本轮来源。未知编号、重复、错节点和模型写入的 URL 无效 |
| 核对公开记录 | 规划轮可组合两个 public_catalogues 键，主轮继续读资料或准备练习 | 只使用当前输入中解析出的 DOI、PyPI 项目、支持的文档主题或公开 PR。关闭联网不查外部服务 |
| 资料跟练 | read_node_sources 查看指定节点的链接与任务，read_attempts 查看作答，compose_skills 安排教法 | 同一轮重复查看作答复用首次结果。网页正文未读取，索引不产生掌握证据 |
| 卡住但原因未明 | select_probe 从短问题中选一个，收到回答后再拆动作、做对照或换情境 | 单独诊断回合只发送选中问句，下一轮按同一节点和有效范围接续。假设和估计值不存进画像 |
| 复练 | 按实际数据调用 measure，结合学员要求制作 Anki 卡片或日历草稿 | 草稿仍由学员选择和导出 |

私教直接调用应用内函数。外部 MCP 客户端通过 stdio 复用资料匹配和选题实现。read_node_sources 限私教内部使用，不向外部 MCP 开放账号或学习记录。Microsoft Learn 仍走原有远程 MCP 通道。

## 可复核的设计依据

沿用 SkillsMap 的 agent_resources、resource_ranking 和 active_diagnosis 中的三个思路。

- **资料范围**。地图只存教学结构，服务端按节点内容范围单独存资料。修改目标、评分要求或必要先修使旧范围失效，待确认的资料先暂存，取消丢弃，撤销回到上次快照。内置链接只投影到相同版本、目标和教学要求的节点。
- **相关性**。将主题与候选标题、摘要分开匹配。标题命中权重为 3，摘要为 1，筛选后再结合人工选定的操作指南。结果只表示词项重合。对于已覆盖的官方操作指南，若用户要求官方来源，按来源站点过滤转载。对其他站点仍需检查原文。
- **追问选择**。模型提出 2 至 4 个可能原因，给每个问题估计各原因下回答“是”的概率。取等权先验，答案的二元熵减去各条件熵的平均值，再除以 1 加预计作答分钟数。排除已问原句和无区分度的问题。概率未经校准，同义改写仍可能漏过。

## 本轮试用

使用合成输入调用真实 DeepSeek。第一次 pandas 三步路线选到了转载。补入[表格读写](https://pandas.pydata.org/docs/getting_started/intro_tutorials/02_read_write.html)、[行列选择](https://pandas.pydata.org/docs/getting_started/intro_tutorials/03_subset_data.html)、[缺失值](https://pandas.pydata.org/docs/user_guide/missing_data.html)和[分组统计](https://pandas.pydata.org/docs/getting_started/intro_tutorials/06_calculate_statistics.html)等原站资料后，第二次三步选择了四个 pandas.pydata.org 链接。接着关闭联网，私教取回节点任务、核对零次历史作答并给出第一步练习。

尤克里里换弦案例中，初次追问在学员作答前猜测原因。改为服务端直接呈现选中问句后，复测第一轮只问能否跟出换弦前的最后两拍。第二轮输入右手独奏正常、加入左手就停，私教查阅分层协调资料，安排只改变落指时间的对照，并生成两张 Anki 草稿。两组试用说明调用路径可行，尚未测量学习收益。

## 复验

在项目运行环境设置 PYTHONPATH 指向 services/coach，MCP 测试需安装项目可选依赖。下列两个在线检查只访问固定公开目标。

```powershell
python -m pytest tests/test_node_library.py tests/test_instruments.py -q
python tests/browser_node_library.py
python -m experiments.check_node_sources --online
python -m experiments.check_teaching_services --online
```

本轮 413 项 pytest 通过，Chrome 的节点资料、地图、学习、复习草稿与主流程五组通过。节点专项用隔离账号覆盖 320 和 390 像素宽度、中文长标题、展开收起、独立窗口、跟练草稿和进度不变。外链跳转在浏览器脚本里使用合成网页。

单独联网检查六位内置私教与九条操作指南的 25 个去重网址。首次直连有一篇摄影资料返回 403，改为[美国新闻教育协会的摄影叙事讲义](https://jea.org/wp-content/uploads/photojournalism/cjet-photo-story-original.pdf)后，25 个网址均返回同站 HTTP 200 和非空响应。替换后补跑 46 项节点与 MCP 专项通过。检查只覆盖本次固定清单，不保证动态搜索结果或其他网络环境可用。
