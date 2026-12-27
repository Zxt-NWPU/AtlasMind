# 邮件统一收尾：公开附件事实、来源范围与逐项错误

基线 `3097b79` 加三组本轮共享成果。此次补齐 #21 C08–C13 中实际存在的三个公共 API 缺口：三类练习附件有界报告、可核对的来源范围、批次失败的文件位置。服务端协议由同轮 API 收尾组实现，客户端使用实际响应，未用正式页面内的演示数据代替。

## 页面与协议

- `app.js:lesson()` 在每份原附件下提供默认折叠的核对结果，数据只取 `media/materials[].practice_result`。旧记录没有字段时不猜、不读取 `excerpt`。
- `media.js:materialFacts()` 根据 `kind` 展示 Audacity 点标签、MusicXML 小节时值、Zotero 题录的事实。位置按服务端一基准序号，每类最多八项；显示已截断项数，不凭 DOI 相同自动合并题录。
- 点标签展示点数、最短/最长间隔及点对位置，明确不代表已分析录音或演奏。MusicXML 展示已核对/跳过/时值差异及原因，弱起保持“跳过”，分数时值例如 `3/2` 保留原单位。此处没有输出音符或曲谱。
- `sourceBoundary()` 只按已公开 `kind/read_status` 标记资料目录、局部摘录和出版/发行元数据，保留旧 kind 兼容。未知范围不宣称完整正文，外链仍保留 HTTPS 与 `noopener noreferrer` 保护。
- `api()` 保留对象 `detail.file_errors`；`act()` 在原有请求恢复处理后把错误交给 `showFileErrors()`。以本次上传序号与原 File 对象身份定位托盘条目，显示对应文件名和错误。有效文件、坏文件及手写草稿都保留，用户决定移除或修改；整批失败不自动重发，不推进路线或版本。旧字符串 `detail` 仍走现有提示路径。
- 错误条目采用全宽两行布局，错误文字使用正常字号，避免窄屏把说明挤成过高细列。未改聊天恢复、地图、节拍或 Android 原生桥。

实际操作依据已再次查看 [Audacity 标签轨道](https://manual.audacityteam.org/man/label_tracks.html)与 [Google Drive 文件预览](https://support.google.com/drive/answer/2423485?hl=en)，记录已追加到 `docs/mobile-ui.md`。复用现有原附件、折叠分区和托盘，不增加独立配置页或新的装饰主题。

## 验证

仓库根目录 PowerShell，设置 `PYTHONPATH=services/coach`、`PYTHONUTF8=1`：

| 命令 | 结果 |
| --- | --- |
| `.venv/Scripts/python.exe tests/browser_public_materials.py` | 通过。真实临时 FastAPI、SQLite、Chrome 与脚本模型；三种附件经过上传、服务端解析、公开 history，再由页面显示。覆盖分数时值、弱起跳过、重复和缺 DOI、来源范围、两份坏文件索引 2/3、草稿与附件保留、失败不调模型且 revision 不变；320/390 无横向溢出，错误区正常宽度 |
| `.venv/Scripts/python.exe tests/browser_practice_files.py` | 通过，三类附件原流程继续可用 |
| `.venv/Scripts/python.exe tests/browser_mail_attachments.py` | 通过，包含旧字符串 422、逐项移除、原托盘预览与混排、阅读位置恢复 |
| `node --check apps/reference/media.js`、`node --check apps/reference/app.js` | 通过 |
| `git diff --check` | 通过；其他共享文档有 CRLF/LF 提示，不是补丁错误 |

新用例使用合成休止时值元数据、合成点标签和题录；附件中的合成私密标记既不进入公开 history，也不进入脚本模型输入。来源均为合成 `example.org` 记录，不访问外站，不使用真实用户附件或付费模型。

截图：[点标签](mobile/mail-20261227-materials-final/recording-390.png)、[小节时值](mobile/mail-20261227-materials-final/meter-390.png)、[题录](mobile/mail-20261227-materials-final/bibliography-390.png)、[来源边界 320](mobile/mail-20261227-materials-final/sources-320.png)、[来源边界 390](mobile/mail-20261227-materials-final/sources-390.png)、[逐文件错误 320](mobile/mail-20261227-materials-final/file-errors-320.png)。

这些是桌面 Chrome 手机视口的功能与布局结果，不代表 OPPO 真机、系统文件选择器、真实输入法或真实录音的验收。当前改动没有发布到外部服务；统一 Git 提交和推送由主对话执行。

## #20 创建、目标和删除补验

根对话补充要求核对 C 组报告中尚未独立验收的 B03/B04/B05/B06/B13/B16。新增 `tests/browser_mail_creation_final.py`，使用真实临时 FastAPI/SQLite、两个隔离 Chrome context 与脚本模型。没有继续修改产品代码。

| 条目 | 本次独立验收结果 |
| --- | --- |
| B03 | 无图探索线程完成一轮追问后返回列表、重开原线程；另一个浏览器 context 重新登录并打开同线程。始终只有一个私教和一次原开场 POST，不重复调用模型或发送消息 |
| B04 | 脚本严格 `ask → ask → create`，单独断言前两次仍无地图，第三次生成目标；浏览器只创建一个私教，三次发送恰好对应三次教学调用 |
| B05 | 点击“核对学习目标”可查看服务端目标和节点，使用原话调整时保留原有手写草稿，再追加可编辑的调整提示 |
| B06 | 用线程 Event 暂缓旧路线建议，发送后继续编辑新草稿，再释放旧建议。当前目标不被待确认建议替换；最新草稿保存在会话暂存，点“修改目标”取消旧建议后恢复最新草稿并追加提示。没有旧响应覆盖输入或自动确认目标 |
| B13 | 两个真实服务端状态同名、目标为不同长中文文本，在 320/390px 都展示不同目标前缀，时间和管理按钮仍在行内且可达，无横向溢出 |
| B16 | 删除确认显示真实私教名和影响范围；取消后两线程保留。网络失败不删除任何线程，确认按钮恢复可用，并提供重读列表；用户明确重试后仅目标线程进入最近删除，另一线程保留 |

运行 `.venv/Scripts/python.exe tests/browser_mail_creation_final.py`，结果 `Creation final passed: exploration revisit, ask/ask/create, goal drafts, same names, delete recovery`。`py_compile` 与 `git diff --check` 通过。测试没有使用真实模型、用户材料或生产数据库；同名私教与长目标仅为临时测试夹具。

新增截图：[同名目标 320](mobile/mail-20261227-materials-final/same-name-320.png)、[同名目标 390](mobile/mail-20261227-materials-final/same-name-390.png)、[删除网络失败](mobile/mail-20261227-materials-final/delete-failed-390.png)。这些补验关闭上述六项的桌面 Chrome 功能缺口，不扩大为系统输入法或 OPPO 真机结论。待确认路线时按已有产品设计暂时收起输入框，草稿在取消/修改后恢复；测试未将这个状态误判为草稿丢失。
