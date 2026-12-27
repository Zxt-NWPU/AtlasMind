# 邮件验收补充：锚点、线程隔离与预览资源

本轮仅补充 #19 / #23 可在本机验证而此前尚未覆盖的行为。使用临时 FastAPI、临时 SQLite、合成账号和脚本模型，Chrome 手机视口 390×820 及横屏 820×390。没有真实模型、生产账号、OPPO 真机或系统输入法操作。

## 新增专项与发现的实际问题

新增 [`tests/browser_mail_final_quality.py`](../tests/browser_mail_final_quality.py)，每次独立创建合成会话。覆盖以下实际路径：

| 编号 | 检查与结果 |
| --- | --- |
| A05 | 挂起真实 `/history?limit=20&before=...` 请求，连续 8 次顶部滚动，只产生 1 次请求；释放后消息 ID 唯一，加载有增量。 |
| A04 | 通过真实 `chat(savedAnchor)` 重建会话，再在锚点上方插入延迟加载的合成长图。加载后同一 turn 的 offset 误差不超过 3 CSS px；另一个反例验证用户实际 wheel 后不再恢复过期锚点。当前正式消息以附件按钮呈现，注入长图用于验证异步布局兼容，并不表示产品已经有内嵌长图样式。 |
| A19 | 点击“更多工具 → 最近一次有效作答”，核对真实题面、本人回答、私教反馈和实际 turn ID。 |
| A15 | 用 Event 冻结脚本模型回复，返回列表并切换另一私教、输入草稿，再释放原回复。结果只写回原私教，不抢占当前页面或覆盖另一草稿。 |
| E05 | 横竖屏往返，检查多行草稿、已选文本文件和地图选中节点；从地图返回后文件及草稿仍在。这是浏览器 resize，不等于 Android 系统旋转。 |
| E12 | 对 PNG 图片、静音 WAV、有效的无声 MP4、隔离 HTML 分别开关预览 10 次。每轮关闭后没有活动 Blob URL 或连接的预览节点/iframe。视频能力在该临时页面的合成配置中开启，不调用模型。检查的是 URL 和 DOM 生命周期，不是系统解码器、内存泄漏或真实音频焦点测量。 |
| E10 | 真正调用测试 API 退出登录，再浏览器后退；旧会话、列表、地图和认证状态均不可见。 |

第一次长图检查稳定发现同一 turn 锚点偏移约 107px：学习者消息与回答共享 `data-message-index`，记录时可取到回答，恢复时却取到更早的学习者块。根对话在 `history.js` 将锚点加入 `kind` 并恢复精确的 learner/coach 块，兼容旧锚点回退。同时 `conversation.js` 仅以真实用户输入标记取消布局恢复，而不把图像导致的自动滚动误判为用户操作；图片 load 后等布局稳定再恢复。修复后完整专项通过，仍保留原来的 ≤3px 断言和用户 wheel 取消反例。

另局部修正 `tests/browser_mail_conversation.py` 的加载同步：返回阅读锚点时可能已经触发真实的顶部自动加载。旧用例继续等待点击一个已被替换或隐藏的按钮，会造成测试竞态。现仅在消息尚无增量、没有请求进行中且当前控制可见可用时激活加载按钮，之后仍断言有增量、最多增加 20 条、原 ID 子集保留和全体 ID 不重复，没有放宽业务断言。

## 复现与结果

仓库根目录：

```powershell
$env:PYTHONPATH='services/coach'
$env:PYTHONUTF8='1'
.\.venv\Scripts\python.exe tests/browser_mail_final_quality.py
.\.venv\Scripts\python.exe tests/browser_mail_conversation.py
```

新增专项完整输出 8 条 `PASS`，其中 A04 正反两例分开记录。对话原专项同步修正后完整通过，输出 `#19 synthetic API, pagination, source focus, drafts and widths passed; model calls 61`。两个脚本 `py_compile` 和 `git diff --check` 均通过；后者仅有共享 `docs/mobile-ui.md` 的换行符提示。新增专项用本机既有 `ffmpeg` 创建 0.2 秒纯白无声视频，未使用或重构第三方音乐和视频。

合成证据：[结果 JSON](mobile/mail-20261227-final-quality/results.json)、[最近作答](mobile/mail-20261227-final-quality/recent-answer-390.png)、[横屏地图](mobile/mail-20261227-final-quality/map-landscape.png)、[竖屏地图](mobile/mail-20261227-final-quality/map-portrait.png)。早期调试失败图不作为最终通过证据。

## 保留的验收边界

本报告不把原报告里所有“部分验”提升为已验：真实输入法、系统返回、Android 文件选择器、TalkBack、原生通知与 OPPO/ColorOS 接口仍需对应设备。B03/B04 的独立探索/连续追问计数、B05/B06 的目标并发、B13 同名长目标、B16 删除失败等未在这个新增专项中复验；已有原流程结果与具体限制仍见 C 组报告及统一收尾报告。E09 的真实网络录屏、E11 实机性能和 E12 系统级内存/句柄不由本机脚本替身证明。
