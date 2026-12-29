# 从第一次试练到年度回看

## 使用路径

- 新账号登录后可直接试练论文读图、项目答辩或尤克里里。也可输入目标，点「自建私教」转入可编辑的对话草稿，手动发送后才进入访谈。
- 在「我的」点击头像，设置展示名、签名、头像图案和封面。「晴川」「暮光」「星夜」沿用到分享卡，制卡时可单独换色。
- 从「成长」或「我的」打开年度报告，切换年份、选择月份。点击图下的当月统计，可搜索当月足迹。查看详情后返回，保留月份、搜索条件和滚动位置。
- 从年报或有效单次练习、作品的足迹详情生成 1080 × 1440 的 PNG。年报可隐藏练习与作品统计，填写感想会替换月度小图。单次卡可选择题目或作品名及日期。展示名默认关闭。登录名、签名、对话、原始答案和文件正文不会自动写入卡片。
- 在浏览器本地绘制，支持文件分享的环境可调用系统面板，其他环境保留保存图片。Android 壳会打开系统文件选择器，由用户指定 PNG 的保存位置。生成和保存图片均不自动发布。

## 数据与接口

| 接口 | 行为 |
| --- | --- |
| GET /api/coaches | learner_card 为当前账号的展示资料，独立于登录信息和私教记忆 |
| POST /api/learner-card | 使用 revision 防止同时编辑覆盖。收到 409 时返回「我的」重新读取 |
| GET /api/yearbook?year=2025 | 默认当年。返回年度及 12 个月汇总，不含聊天正文，响应禁止缓存 |
| GET /api/journal?period=2025-04 | 使用相同的 study_day 规则筛选当月足迹。省略 period 保留原足迹列表 |

年度报告按北京时间划分自然日，同日多位私教只计一个学习日。统计当前保留的用户对话、作答和生成作品。排除无时间、未来时间、固定演练、已限制引用及其后续依赖、失效练习。归入最近删除的私教不参与年报，恢复后重新统计。最长连续天数只在所选年份内计算。

练习次数包含重试和受助作答。主页「已通过」累计路线通过节点，主页「作品与资料」包含上传资料，年报「生成作品」只统计生成文件。同一条记录可以同时含作答和作品。

## 设计参考与验证

- [Apple 初次引导](https://developer.apple.com/design/human-interface-guidelines/onboarding) 对应直接试练与可选的目标草稿。
- [Discord 个人资料](https://support.discord.com/hc/en-us/articles/4403147417623-Custom-Profiles) 对应独立的展示身份、头像与封面。
- [Duolingo 年度报告](https://blog.duolingo.com/year-in-review-behind-the-scenes/) 和 [Strava 分享流程](https://support.strava.com/en-us/articles/15401840-sharing-your-strava-activities) 对应个人数据回顾与用户确认后的图片分享。

使用项目测试环境运行 `python -m pytest -q tests/test_yearbook.py tests/test_api.py` 和 `python tests/browser_yearbook.py`。浏览器脚本使用临时数据库、合成学习记录和拦截的文件分享接口。实际下载文件经 PNG 解码和尺寸检查。OPPO 真机仍需验证系统分享目标、相册保存与输入法弹出。
