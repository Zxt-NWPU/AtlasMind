# 专项练习界面核验

## 开发前参考

2026-12-25 打开了下列 Duolingo 官方页面及其中的公开截图。未登录或使用第三方账号。截图用于观察操作，不使用其素材。

| 页面 | 来源与操作路径 | 已查看的状态 | 计划取舍 |
| --- | --- | --- | --- |
| 专项入口、答辩回看 | [练习页说明](https://blog.duolingo.com/guide-to-duolingo-practice-hub/) → 底部练习入口或更多 → 错题；[错题画面](https://storage.ghost.io/c/7a/33/7a33d0f4-927d-4fe8-a6bf-96131b5e76d4/content/images/2026/02/mistakes1.png) | 已打开错题列表及开始练习画面，入口和练习内容分开 | 保留更多练法与练习记录，回看原题和原话，减少重复身份和卡片 |
| 读图与提示 | [数据练习说明](https://blog.duolingo.com/8th-grade-math/) → Making sense of real-world data；[数据题画面](https://storage.ghost.io/c/7a/33/7a33d0f4-927d-4fe8-a6bf-96131b5e76d4/content/images/2026/07/Making-sense-of-real-world-data.png)；[解释答案](https://blog.duolingo.com/explain-my-answer-now-free/) → 作答后点解释 | 已打开数据题组图，以及错误作答和解释中的原答与正确形式画面 | 保留冻结数据、按需展开两级提示；选项只填写草稿，提交另行确认 |
| 节拍对照 | [音乐课程](https://blog.duolingo.com/music-course/) → 音符练习；[练习说明](https://blog.duolingo.com/ways-to-practice-in-duolingo/) → 选择已完成节点复习 | 已查看音乐课程说明与公开封面、复习入口截图；音乐题演示 GIF 未能通过公开查看工具打开 | 每次只呈现当前观察问题，保留文字输入与回看，不把自述显示为演奏合格 |

计划核对 [专项练习](../apps/reference/adaptive.js)、[练习记录](../apps/reference/practice.js)、[历史](../apps/reference/history.js) 及专项样式。服务端冻结题面、判分和学习状态只读核对。截图使用隔离测试账号和数据库，记录宽度与操作路径。

## 实际改动

- `adaptive.js` 的 `livePractice` 使用简洁题面和白底，保留地图入口、两级提示、回看、结束确认及可编辑草稿。`skillChoices` 只读取题目给出的选项，`skillInput` 只填写输入框，不发送请求。题目编号变化后不复用旧输入。
- `practice.js` 的 `skillRecordLabel`、`skillRecordNote` 和 `markList` 区分受助、独立与节拍自述。专项详情不提供主线依据入口。历史仍可回看原句和完整问答。
- `adaptive.css` 限定对练与专项选择器，去除重复身份、蓝色渐变和叠卡，保留读图数值、提示和按钮状态。其他页面沿用现有样式。
- 成长和历史的专项标签、主线对照过滤由共享页面对应分工处理。回归已检查成长挑战记录不显示“本关通过”。

## 场景与结果

| 场景 | 真实本地接口操作与核对结果 |
| --- | --- |
| 言澈答辩 | 更多工具 → 更多练法 → 模拟答辩。提交“8名学生，证明大家喜欢新版”，按本次原句追问偏好；二稿改为“8名学生用时缩短，尚未测量偏好”。练习记录 → 详情 → 回看整轮问答能找到两稿。使用脚本模型验证协议，未评估真实模型对论证的判断。 |
| 砚青读图 | 百分点题显示 40% 和 50%。输入 10% 后出现单位提示；两级提示保留 10个百分点草稿。提交记录为受助，换题后输入清空，15个百分点记录为本题独立完成。另一隔离账号的增长率题输入 25% 记录为本题完成。成长 → 挑战 → 原记录没有整关通过文案。 |
| 小禾节拍 | 分别记录只数也停、数拍连续但右手停、右手连续但换弦停。核对各自下一步和历史提示。详情明确说明仅记录自述，未验证演奏。三条记录均为 `case_only`，不改变 `done`、`mastery` 或复习安排。 |
| 恢复与降级 | 返回后继续对练保留草稿；断网后先检查原编号，重连后由用户选择手动重试。模拟服务已提交但浏览器丢失响应，客户端读取同编号回执，没有再次提交。双击只发送一次。缺少新增字段时回到通用对练表单。 |

## 选项接口与收尾

分组交付时，接口没有单位或动作选项枚举，`Challenge.items` 对 `dialogue` 又要求为空，因此先保留文字输入。统一收尾在 `drills.record()` 补齐可选的 `input_options`，只由服务端签发并保存到活动题和历史 `issued` 快照；没有改变 `Challenge.items`、模型出题权限或评分规则。接口示例如下。

```json
{"exercise":{"id":"example","case_kind":"points","input_options":["个百分点","%"]}}
```

读图题返回 `{"input_options":["个百分点","%"]}`，节拍题返回 `{"input_options":["连上了","停了","没试"]}`；答辩不返回快捷枚举。最终浏览器测试直接使用真实本地接口核验选项及不提前提交，不再拦截注入枚举。只有旧字段缺省场景保留明确的响应拦截。已经保存的旧题不补造选项，仍可文字作答。详见[接口约定](../contracts/README.md)和[统一收尾](issue16-final.md)。

## 截图与复现

截图由隔离账号和临时 SQLite 生成。修改前来自 `browser_teaching.py`，修改后来自 `browser_issue16_skills.py`。均为桌面 Chrome 的手机视口。

| 操作 | 修改前 | 修改后 |
| --- | --- | --- |
| 砚青 → 更多练法 → 百分点，390 像素 | [原页面](mobile/issue16-skills/before/paper.png) | [题目](mobile/issue16-skills/after/paper-390.png) · [提示与草稿](mobile/issue16-skills/after/paper-hints-390.png) |
| 小禾 → 节拍诊断，320 像素 | [原页面](mobile/issue16-skills/before/uke.png) | [浏览器字体放大至 125%](mobile/issue16-skills/after/rhythm-320-large.png) |
| 言澈 → 模拟答辩，432 像素 | [原页面](mobile/issue16-skills/before/pitch.png) | [题目](mobile/issue16-skills/after/pitch-432.png) |

从仓库根目录运行。

```powershell
$env:PYTHONPATH='services/coach'
.\.venv\Scripts\python.exe -m pytest -q tests/test_teaching_engine.py
.\.venv\Scripts\python.exe tests/browser_teaching.py
.\.venv\Scripts\python.exe tests/browser_issue16_skills.py
node --check apps/reference/adaptive.js
node --check apps/reference/practice.js
git diff --check
```

分组交付时 20 项单测、浏览器两套、两个 JS 语法及差异检查通过；收尾增加四组正式枚举接口回归后，该单测文件为 24 项。浏览器使用临时端口、独立数据库和账号。专项数值、节拍与快捷选项走真实本地 API，答辩使用脚本模型。旧字段缺省测试使用明确标注的响应拦截。320、390、432 像素检查无横向溢出，432 像素另缩短视口模拟键盘区域并检查提交按钮可滚动到可见位置。合入最新远端后的完整复测结果集中记录于[统一收尾](issue16-final.md)。

未验证真实模型的评分和追问质量、真实音视频分析、Android 输入法及 OPPO 真机。浏览器字体放大和缩短视口仅为模拟。独立分支和 PR 由主对话统一处理，本组未创建分支或提交。
