# 三场景公开学习资料候选

2026-12-29 复核视频，12 条网页与 PDF 沿用 2026-12-28 的正文核验记录。共 18 条，答辩改稿、论文读图、节拍练习各 6 条，分别包含 4 条文字资料和 2 条中文视频。

**6 条视频有内容定位依据，0 条经本机实看。** 腾讯云开发者社区的 4 条用详情页内带时间戳的机器转写，哔哩哔哩的 2 条用同一课程中各自有播放地址、选中序号和时长的独立分集。逐项依据见[核验记录](verification-log.md)。本机 Chrome 无法加载播放器，登录、地域限制和手机端播放均未确认。

## 视频片段

| 场景 | 直接打开播放详情 | 平台时间段或分集 | 看后练什么 |
| --- | --- | --- | --- |
| 答辩改稿 | [实验分组和指标选择](https://cloud.tencent.com/developer/video/22992) | 17:15–19:18 | 先说明要验证的问题，再选能直接回答它的指标。 |
| 答辩改稿 | [主张与论据的大纲](https://cloud.tencent.com/developer/video/78569) | 36:09–37:12 | 按一句话主张、分论点和依据组织改稿。 |
| 论文读图 | [折线图的横轴和读数](https://cloud.tencent.com/developer/video/52684) | 20:03–21:07 | 区分横轴类别、数据点读数与指标单位。 |
| 论文读图 | [饼图百分号与分母](https://cloud.tencent.com/developer/video/52686) | 06:02–08:03 | 核对百分号背后的分母，再决定是比较两个率还是看一个整体的构成。 |
| 节拍练习 | [拍号与小节](https://www.bilibili.com/video/av19160407?p=4) | 第 4 集，时长 04:46 | 按拍号划分小节，区分数拍和实际演奏。 |
| 节拍练习 | [节奏强化](https://www.bilibili.com/video/av19160407?p=7) | 第 7 集，时长 11:10 | 保持拍点并增加一个动作，分别记录口数和右手练习。 |

时间段按视频文本的相邻分段标记定位，结束时间指下一段开始。分集时长仅用于认出对应视频。课堂示例和项目自测分开记录，尤其是两个读图片段只用于核对坐标、数值和分母。计算百分点请配合下方国家统计局的定义。节拍课用于基本乐理和节奏练习，下扫动作由本项目另加。

[resources.json](resources.json) 中每条都给出了作者或上传者、直接来源、练习、自测及判据、核验日期和同场景替代 ID。视频打不开时，按 `alternative_ids` 查找已读过正文的替代材料。总日期为最近一批复核日，具体以每条的 `checked_date` 为准。

## 练习映射

- 答辩改稿：合成题是 8 人按固定顺序试用，两版同任务用时中位数 12→8 分钟。已有数据只支持报告用时变化，不能推出偏好；自测都要求区分已测结果与未测变量。
- 论文读图：合成第一题 40%→50%，第二题 50%→65%。相差分别为 10 和 15 个百分点。没有图轴定义时不根据数值大小猜单位。
- 节拍练习：复用“只数拍”和“数拍后加入右手下扫”的两种自述场景。资源不把自述写成实际演奏达标，也不声称采集过声音。

## 离线校验

在项目根目录运行 [校验脚本](validate_resources.py)。

```powershell
python docs/resources35/validate_resources.py
python docs/resources35/validate_resources.py --strict-targets
```

两条命令均应报告每场景 6 条、中文视频 2 条、内容核验 2 条。严格模式依据已有的实看、原生章节或文字稿标准计数。脚本只检查清单结构与数量，不联网。确认实看须另查每条的 `verification.playback_checked`，本批均为 `false`。

## 已核验网页/资料

2026-12-28 通过网页读取工具打开并阅读了以下公开文本。

- [南开大学研究生学位论文写作规范（2025）](https://sfs.nankai.edu.cn/2025/0402/c7262a566018/page.htm)：结论章节须明确、精炼，交代局限与建议。
- [复旦大学研究生“云上”预答辩报道](https://news.fudan.edu.cn/2020/0322/c5a104443/page.htm)：页面描述专家围绕研究不足、难点给反馈；这是新闻报道，不是答辩录屏。
- [南京大学化学化工学院线上博士答辩报道](https://chem.nju.edu.cn/22/18/c12639a467480/page.htm)：页面记载量产可行性和创新性追问。
- [黄河科技学院教学督导简报](https://jwc.hhstu.edu.cn/info/1075/1989.htm)：答辩教学督导记录，适合检查研究方法/材料与结论对应。
- [国家统计局“百分数”与“百分点”](https://www.stats.gov.cn/zs/tjws/tjbk/202301/t20230101_1912934.html)：定义和示例可直接支持读图差值练习。
- [中国农业大学2025研究生论文规范](https://gradsch1.cau.edu.cn/module/download/downfile.jsp?classid=0&filename=bdf8d062316f402c9b5d5c73c6ccd8b8.pdf#page=6) 与 [上海电力大学研究生论文规范](https://xxgk.shiep.edu.cn/_upload/article/files/81/b2/d25a3e62498cb8652fd4f1d25182/3fadf240-8560-4120-b813-d28e424bc723.pdf#page=5)：用于图表量、符号和单位核查。
- [中北大学学报（自然科学版）论文格式规范](https://xuebao.nuc.edu.cn/info/1295/3284.htm)：用于轴标和图表单位检查。
- [西南大学音乐学院节拍器大师课报道](https://music.swu.edu.cn/info/1066/2644.htm)：页面总结了细分大拍、稳定速度和音均匀度练习。
- [人教教学易“节奏密码”公开教学设计](https://www.pep.com.cn/rjyy/jxzy/ja/202410/W020241018577971441571.pdf#page=3)：包含均拍、时值、休止符和节奏朗读。
- [Tissimo 中文节奏计数指南](https://tissimo.co/zh-Hans/articles/how-to-count-rhythm-in-music-note-values-rests-time-signatures-syncopation-and-triplets)：实际阅读了拍内细分、节奏练习步骤；属于产品团队文章。
- [济南大学音乐学院《打击乐节奏基础》教学大纲](https://music.ujn.edu.cn/info/1096/2699.htm)：阅读了基础节奏型、节拍转换和细分训练层次。
