# 模型与服务边界

第 22 轮新增 [24 张教学卡与外部服务接入](../../docs/teaching-plugins.md)。Microsoft Learn 需要在服务进程的环境里安装 services/teaching_mcp/requirements.txt。

本页记录设计目标。开发版采用 FastAPI、SQLite 和 DeepSeek，实际支持范围见[运行指南](../../docs/running.md)。

| 决策 | 模型可以做什么 | 程序负责什么 |
| --- | --- | --- |
| 初次交流 | 自选追问、能力探测、取名、头像描述、阶段目标与初图。信息充足可一轮完成 | 初图可达、有首个动作才保存为正式私教。支持草稿恢复与去重 |
| 资料和指导 | 判断何时检索，引用资料并讲解、示范或追问 | 对返回的资料去重并按标题、摘要与查询的相关度排序，保留出处。导入内容作为学习材料处理 |
| 路线 | 提议增删节点、选择并行分支、调序和插入补练 | 验证必要先修无环、稳定拓扑排序、局部写入、版本与撤销。跨越未满足先修时给模型反馈并请其重选 |
| 重大变更 | 解释改长期目标或删整条路线的影响 | 只在用户肯定答复后应用该版提案，拒绝、过期或切换私教后不提交 |
| 验收 | 出题、提供可明确核对的客观题答案，评价开放题和作品 | 根据服务端答案判分。单选和找错比对单项，多选比对选项集合，排序比对完整顺序。记录作答与求助情况，按先修关系推进 |
| 主动联系 | 依据进度提出时间、内容和是否取消 | 依照约定、系统权限和免打扰规则发送，已完成不重复提醒 |

模型可在一次请求中组合读取画像、检索资料、检查地图、安排练习、写回反馈与更新记忆。工具按当前用户和私教限定资源。系统只提供按需读取和可校验的操作，不开放任意代码执行或任意外发。相机、录音和向他人分享由用户主动触发。每轮设置时间和调用成本上限，失败保留可恢复状态。

## 已接通的工具

| 工具 | 用途 |
| --- | --- |
| read_graph | 查看节点、直接先修、下一步与间接受影响的节点 |
| read_attempts | 只取当前节点有效范围内最近三次作答、反馈和缺项 |
| edit_graph | 一次提交若干新增、改名、练法更新、替换先修、删除和目标调整操作。模型只发变动字段 |
| recall | 按关键词从本私教的历史里回看最多 3 条相关对话或作品摘要 |
| web_search | 调用官方检索接口，跨次去重，引用编号按首次出现顺序固定 |

工具仅存在于当轮上下文，验收时不提供写图工具。批次在副本上校验，悬空引用、重复编号和循环会返回工具错误。模型可以修正后继续处理。最终回复通过校验后，服务把有效批次合并为一次可撤销修改。若最后的编辑失败或会话已过期，整轮不写入。历史仅保存可见回复、检索与改动摘要等业务字段。进度用已登录用户、私教和消息三者共同定位，仅适用于单进程参考服务。

## 画像如何更新

默认提供的历史上下文最多包含十轮，优先保留最近六轮。其余位置优先放入与当前问题相关的旧对话，相关记录不足时补最近的对话。默认检索只在当前私教最近八十轮内进行，沿用 SkillsMap 的 BM25 排序方法，支持中文双字切分和英文关键词。

记录内容、能力范围、来源记录、适用私教、观察时间、用户更正与失效状态。全局总结和私教内覆盖分开存放，单次约束用完即过期。能力细化到动作与情境，例如能跟拍扫弦，尚未独立弹唱。相似的能力只能作为追问线索。用户要求遗忘时同时处理摘要、检索缓存和待执行动作，避免旧上下文再次写回。

图变动、学习记录和会话回复以同一轮标识对应。提交前重新检查所属用户、版本、原任务和原作。版本冲突保留原记录，让模型读取最新状态再判断。中断后按轮次查询结果，避免重复收费和重复创建。

## 移动参考端新增接口

| 方法与路径 | 用途 |
| --- | --- |
| GET /api/guides | 返回精选模板及版本，包含公开体验题 |
| POST /api/guides/{key}/like | 设置当前用户的喜欢状态 |
| POST /api/coaches | 空对象建立探索会话，传 guide 复用活动会话或建立模板快照 |
| GET /api/today?minutes=10 | 按分钟预算，用分组背包选择当前能做的练习 |
| POST /api/coaches/{cid}/lesson | node 和 revision 指定需要补全的旧节点 |
| POST /api/coaches/{cid}/note | 使用 node、revision、text 写当前笔记，空文本删除。历史笔记删除用 archive 替代 node |
| POST /api/coaches/{cid}/draw | 兼容同步绘制，使用 style、revision、可选 idea，返回 ticket、picture、caption |
| POST / GET /api/coaches/{cid}/portrait-preview | 后台生成和查询预览。默认 style=3 由模型决定画风。状态有 idle、painting、ready、failed，ready 后才返回确认票据 |
| POST /api/coaches/{cid}/portrait | avatar、revision 选择固定头像，传 ticket 确认预览 |

在 turn 请求中传 resource_node 与 search=true 可只为指定节点查资料。完成当前路线后可传 extend_route=true，限追加 1 至 4 个带先修的新节点及阶段名称。逐题挑战的 kind 为 scenario，items 与 criteria 一一对应。提交时按原顺序传 responses 数组、原 exercise_id 和版本，服务端还原问题，与反馈逐项绑定。服务端不接受客户端提供的通过状态。

## 临场对练

`POST /api/coaches/{cid}/turn` 新增 interview、hint 和 end_dialogue，沿用 request_id 与 revision。interview 可用 anchor_id 追问最近一次有效作答，返回 kind=dialogue 的单道问题。hint 绑定 exercise_id，当前问题只给一次提示，后续轮次保留曾获帮助的事实。submit 带 exercise_id、text 或附件，wrap=true 请求收尾。下一问使用新的题号，最终按初始标准逐项判断。end_dialogue 结束且不评分。

对练无改图工具。点评可建议补练，服务端仅在本轮主线未通过时接受一个小任务，编排先修边，保存可撤销快照。_resumes 和 suspended 仅留服务端。具体决策与限制见[动态对练](../../docs/adaptive.md)。

## 记忆和约定

| 接口 | 行为 |
| --- | --- |
| GET /api/coaches/{cid} | 返回 learning、reviews，已约定时可有 routine、mail、letter。学习记录按当前有效范围生成 |
| POST /api/coaches/{cid}/remember | 传 revision 和 remember，仅修改本私教。空字符串清除 |
| POST /api/coaches/{cid}/routine | 传 revision 和 routine。days 为不重复的 1 至 7，周一为 1，clock 为北京时间 HH:MM，minutes 可选 5、10、20、30。routine 为 null 时停用 |
| GET /api/reviews | 本账号今天和未来七天复习日程 |
| GET /api/letters | 本账号仍有效的未读来信 |
| POST /api/coaches/{cid}/letters/{letter}/read | 打开会话后标为已读，不改变教学版本 |

turn 返回的 routine 只是建议。接到有 question 的来信可用 interview 和 letter_id 打开原题，服务端按本账号、私教、最近来信、节点范围和作答重新核对。到时发信和日程刷新均不触发模型请求。后台任务由 FastAPI lifespan 启停。详见[第七轮](../../docs/rhythm.md)。

今日安排和复习日程可附 `basis`。临时练习、来信回看和回复的字段与确认流程见[协作接口](../../docs/coach-continuity-api.md)。
