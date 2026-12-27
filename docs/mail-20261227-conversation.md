# 2026-12-27 · 对话、草稿、广场与质量核验

> 本文保留原分组交付时的结果。统一收尾又补齐资料公共协议、公开完成动作、质量验收与 Android 编译，最终状态以 [统一收尾报告](mail-20261227-final.md) 为准。

基线 `3097b79`。按 `docs/dispatch-2026-12-27.md` 负责 #19 A01–A20、随后 #20 B01–B20 与 #23 E01–E20。当前共享工作树保留 A、B 的并行改动；未切分支、提交、推送、发布 PR 或改 GitHub。测试只用临时 SQLite、合成账号和脚本模型；Playwright 启动本机 Chrome `159.0.8154.113`。

## 参考与取舍

按 `apps/AGENTS.md` 实际打开[豆包 chooseMessageFile 官方文档](https://open.doubao.com/apps-plugin/docs/js-api/media/chooseMessageFile)的支持平台、媒体文件选择、宿主确认及取消返回状态；同时打开[鸿蒙版豆包消息操作说明](https://tech.ifeng.com/c/8makV7YPiBo)，查看对话页右上朗读和历史消息长按朗读/复制。后者是凤凰网用户发布文章，只用于辅助核对，不代表当前所有豆包版本。未复制外部图片或素材。取舍为消息动作留在单条消息菜单，文件面板取消时保留草稿，分页与引用按 turn ID 关联。入口路径与来源已追加到 [docs/mobile-ui.md](mobile-ui.md)。

## 修改文件

| 文件 | 内容 |
| --- | --- |
| `apps/reference/app.js` | `chat` 保留/恢复阅读锚点；`act` 保存发送前位置，并在读旧消息时显示新回复入口；稳定 turn ID 的消息菜单与引用；创建列表筛选、全局偏好版本核对、项目/学习入口的最小挂钩。 |
| `apps/reference/conversation.js` | 账号+私教隔离的草稿、引用、光标与附件恢复；滚动锚点；请求阶段与同 request ID 回执查询；安全来源和最近有效作答入口。 |
| `apps/reference/history.js` | `/resume` 与 `/history?limit=20&before=...` 分页，稳定 ID 去重、旧页定位、刷新/返回锚点和可选项目待办元数据。 |
| `apps/reference/ui.js` | 返回/面板清理时保存对话位置、草稿的局部生命周期挂钩。 |
| `apps/reference/discover.js` | 学习目标核对与任务筛选；已加入直返会话；头像请求取消/采用状态。 |
| `apps/reference/library.js` | 按稳定 coach ID 删除、恢复、置顶操作；失败时保留面板并提供重新核对入口。 |
| `apps/reference/discover.css` | 系统减少动态时将节拍脉冲改为静态状态。 |
| `apps/reference/index.html` | 加入 B 组的 `media-detail.css` 引用，放在 `library.css` 后。 |
| `apps/reference-android/src/main/java/dev/atlasmind/reference/MainActivity.java` | 加 `saveReviewNamed(ext, encoded, filename)`，旧两参数桥继续兼容；文件名限制在扩展白名单、纯 basename 与长度范围内。B 的 `review-kit.js` 优先调用新方法。 |
| `tests/browser_flow.py` | 补入口、全局偏好失败/冲突、学习记忆失败/409、连续双击加入等真实控件断言。记忆错误断言读取 `#recallError`，保留随错误出现的重读按钮。 |

## #19 A01–A20 对照

| 编号 | 结果与证据 |
| --- | --- |
| A01 | 已验。消息菜单按真实消息类型裁剪；空/工具行不作答案引用。`browser_mail_conversation.py`、`browser_flow.py`。 |
| A02 | 已验。引用目标不在当前页时按 ID 读取；模拟历史请求失败后 anchor 和输入仍在原处，第二次可定位。 |
| A03 | 已验。撤销被引用的证据，手写文本保留、失效引用清除。 |
| A04 | 部分验。会话保存阅读锚点、从旧消息发送不跳尾；脚本覆盖旧页及回复入口，未做真实超长图片延迟加载的人工滚动记录。 |
| A05 | 已验分页去重和旧页追加；未专门测连续快速触顶遇到多次慢网响应，代码有单请求门闩。 |
| A06 | 已验。读旧页发送后出现“有新回复 · 查看”，不自动跳尾；点击才到最新。 |
| A07 | 已验浏览器合成输入法 composing 状态与超长粘贴。9,000 字粘贴可留在草稿，超 8,000 字时显示提示并阻止 POST。真实系统中文输入法未测。 |
| A08 | 已验。跨私教/账号切换后草稿、引用与光标位置隔离恢复。 |
| A09 | 部分验。`backInAtlas()` 先收输入态，页面自己的返回控件通过浏览器流程核对；Android 系统返回按键未在 WebView 实机运行。 |
| A10 | 已验。合成模型通过真实 `/progress/{request_id}` 上报公开阶段，延迟 1.2 秒；页面显示该阶段，成功后只在该条回复保留一个折叠“本次依据”入口。测试不显示私有参数或推理文本。 |
| A11 | 代码审查通过。折叠依据面板仅呈现公开动作、读数和来源，未单独做内部字段的自动快照断言。 |
| A12 | 已验。两个来源 URL 合并，原引用编号保留为 `1、2`。 |
| A13 | 已验。无效 HTTP、凭据、私有地址和非标准端口不进入来源列表；关闭来源面板后焦点回到原引用。 |
| A14 | 部分验。坏来源被过滤且可用来源保留；没有注入单个上游 provider 失败后另一 provider 成功的专项。 |
| A15 | 部分验。会话和 owner/view 票据保护迟到响应，工作树有切私教隔离测试；没有专门暂停一条模型响应再切教练的端到端屏幕录制。 |
| A16 | 已验。发送前保存原 request ID 和 payload；刷新/断线先查同 ID 回执；测试“服务已提交但返回 502”后通过回执恢复，没有第二次模型调用。 |
| A17 | 已验。测试区分 absent、running、unknown 和返回失败，未获明确 absent 时不给自动重试。 |
| A18 | 已验。双击发送只产生一个 `/turn` 请求和一次脚本模型调用。恢复只由用户明确点击手动重试，且复用 request ID。 |
| A19 | 部分验。工具入口按有效 turn ID 打开最近作答详情；有脚本代码核对，没有单独点击该入口的断言。 |
| A20 | 已验合成长线程：390px 窗口渲染最近 20 条，脚本建立 56 条以上消息并混入附件，每 10 条一份。390px 视口跑 120 帧样本及 10 次输入响应样本；320、360、390、412、432px 及模拟 125% 字号检查无横向溢出。 |

## #20 B01–B20 对照

| 编号 | 结果与证据 |
| --- | --- |
| B01 | 已验。新账号只见“自建私教”和“选择已有场景”；已有账号进入列表。 |
| B02 | 已验。自然语言开场保留单个消息输入，不增加偏好表。 |
| B03 | 部分验。无路线会话仍落在原线程；回访与草稿刷新已测，未针对“只重新开线程而不重复开场”的单独跨浏览器登录用例。 |
| B04 | 部分验。合成脚本服从 ask/create 结果并走创建；没有对连续两轮创建次数单列计数断言。 |
| B05–B06 | 部分验。目标详情和原话修订入口由 `reviewGoal` / `revisePendingGoal` 提供，未加旧建议与最新输入并发冲突的独立浏览器用例。 |
| B07 | 已验创建后进入原会话，列表能找到新私教。 |
| B08 | 部分验。列表头像等待占位和滚动恢复有现有 UI；此轮未逐次截取所有头像加载时序。 |
| B09–B10 | 已验。隔离脚本头像生成请求延迟；取消后迟到结果不覆盖；只有点“使用新头像”才采用。 |
| B11 | 部分验。依赖服务端列表最近有效对话/来信排序，打开线程本身不发写请求；未用多私教相同时间戳进行独立排序压力测试。 |
| B12 | 已验。未读线程与来信入口测试，清一条不会清其他线程。 |
| B13 | 部分验。重复教练名时行内加入实际目标，未造重复姓名 fixture 逐屏核对长标题。 |
| B14 | 已验。本地姓名与目标搜索，清空后列表 scrollTop 恢复；不匹配最近消息文本。 |
| B15 | 已验。新建、切换、删除、回收站恢复入口用稳定 coach ID 更新。 |
| B16 | 部分验。确认面板显示真实私教和删除范围，失败保留行并给重新核对按钮；失败网络未单列 UI 用例。 |
| B17 | 已验。广场按能力任务过滤，只有现有任务 tile 可选。 |
| B18 | 已验。对同一加入按钮连续双击，断言只产生一个 `POST /api/coaches`。 |
| B19 | 已验。全局偏好与私教项分区；模拟 502 和版本变化时保留输入，重读后成功保存。 |
| B20 | 已验。私教长期记忆限定到单个教练；清理前取消不改原值；模拟 502、409 均保留草稿；确认清理后退出再进入重读为空。 |

## #23 E01–E20 设备与质量边界

| 编号 | 实际范围 |
| --- | --- |
| E01–E02 | Playwright Chrome 视口 320/360/390/412/432px、长中文、浏览器 CSS 字号 125% 已测。未测系统级字体放大或 Android 安全区 inset。 |
| E03 | 运行 `Input.imeSetComposition` 和多行/全角/emoji 文本、超长粘贴。是桌面 Chrome CDP 合成，不是中文/英文实体输入法。 |
| E04 | Web 页面内返回、线程列表/会话入口和 `backInAtlas` JS 逻辑可审查；真机系统返回栈未测。 |
| E05 | 横竖屏与 Android 键盘弹出后的草稿/附件恢复未测。 |
| E06 | `prefers-reduced-motion: reduce` 下节拍反馈 `transform:none`；对话浏览器也设 reduce。地图 reduced-motion 行为由 B 的 map 回归覆盖。 |
| E07 | 自动检查消息操作名称、焦点返回、折叠控件、`role=alert` 错误区域与 409 重读入口；未用 TalkBack/NVDA 实际朗读。 |
| E08 | 合成浏览器测 `.chatComposer .ic` 控件的 bounding box，均至少 44×44 CSS px。未测所有页面图标或实机间距。 |
| E09 | `abort`、502、同 ID 回执、running/unknown/absent 都有浏览器替身；未验证飞行模式、真实弱网和真实请求超时。 |
| E10 | 两个隔离账号间草稿/引用不串；浏览器后退在退出后不可见未覆盖。 |
| E11 | 390px 合成线程，20 条渲染、120 帧和 10 次输入响应。HEAD p50/p95：帧 4.20/4.30ms，输入 6.11/11.52ms；工作树：帧 4.20/4.30ms，输入 4.90/9.21ms。仅为本机合成基线，不代表同型号 Android。 |
| E12 | 关闭音频/来源面板有现成清理；未做图片、视频和 iframe 连开十次的内存/句柄计量。 |
| E13 | JS mock 验证命名保存与旧两参数保存回落。`MainActivity.java` 桥接已加 basename/扩展/长度校验；本机没有 Gradle wrapper 或 Gradle 命令，因此未编译，也未在 WebView 上测文件取消、重选、读失败。 |
| E14 | 外链仅允许 HTTPS、剔除 credentials/本机/非标准端口，浏览器来源面板隔离测试通过；未做 Android 应用原生桥恶意网页测试。 |
| E15 | 冷启动/回收检查条目见下方，属未执行的设备手测步骤，不冒充实机完成。 |
| E16–E18 | 页面端脚本通知替身可测流程；OPPO/ColorOS 流体云、权限、前台服务和真机设备均未测。无 OPPO 型号或系统号可报告。 |
| E19 | 已跑 `browser_flow.py`、`browser_mail_conversation.py`、`browser_practice_files.py`、`browser_review_kit.py`、`browser_map.py`、`browser_study.py`、`browser_node_readings.py` 与全量 pytest。旧 Issue16 截图未被本轮覆盖。 |
| E20 | `browser_flow.py` 在一个临时账号内走注册/创建、聊天、地图/练习、附件、复习、成长、记忆；这是自动化连贯流程，未录真人演示视频。 |

## 复现步骤与证据

在仓库根目录 PowerShell：

```powershell
$env:PYTHONPATH='services/coach'
$env:PYTHONUTF8='1'
.\.venv\Scripts\python.exe tests/browser_mail_conversation.py
```

可加 `$env:ATLAS_MAIL_BENCH='1'` 与 `$env:ATLAS_MAIL_EVIDENCE='1'` 生成基线/现状截图和性能 JSON；测试建立临时数据库、测试账号、Chrome 临时上下文，回复来自本地脚本模型。复现新回复入口：历史列表向上载入一页 → 在旧记录处输入并发送 → 页面保持旧位置并显示“有新回复 · 查看” → 点入口才跳到最新。复现回执：对 `/turn` 先 abort，查看 absent/running/unknown 文案 → 手动“重新检查”；模拟服务提交成功但响应 502，页面通过相同 ID 查回执，确认只有一次模型调用。复现个人记忆：进入“私教记忆” → 输入内容 → 依次模拟 502 / 409 → 草稿仍在；点忘掉并取消，原值不变；再确认清理，关闭面板重进核验。

- 修改前：[baseline-chat.png](mobile/mail-20261227-conversation/baseline-chat.png)
- 修改后：[current-chat.png](mobile/mail-20261227-conversation/current-chat.png)
- 320px：[chat-320.png](mobile/mail-20261227-conversation/chat-320.png)；390px：[chat-390.png](mobile/mail-20261227-conversation/chat-390.png)
- 同条件性能样本：[benchmark.json](mobile/mail-20261227-conversation/benchmark.json)
- 本轮没有生成操作录屏；没有 OPPO、ColorOS 或真实输入法截图。

### E15 待设备手测步骤

1. 在 Android 壳内登录隔离测试账号，进入一条有未发送草稿和附件的会话。
2. 切到后台并返回；检查会话、草稿、引用、附件、地图节点和滚动位置仍对应当前私教。
3. 从系统任务管理器结束进程，再冷启动；检查登录态、最近会话和学习通知恢复，不重复发送任何请求。
4. 断网后回到页面，分别核对 pending/running/unknown 提示和同 request ID 的手动查询；联网后手动复查回执，确认没有自动重发。
5. 打开通知跳回原私教与原练习，核对节点/题 ID 与 revision；使用系统返回逐层关闭输入面板、详情、线程和列表。

这五步尚未在任何 OPPO/ColorOS 设备执行；目前只作验收单，不计通过。

## 命令结果

PowerShell 命令均从 `D:\Code\软创\AtlasMind` 执行：

```powershell
$env:PYTHONPATH='services/coach'
$env:PYTHONUTF8='1'
.\.venv\Scripts\python.exe -m pytest -q
```

结果：`490 passed, 2 skipped, 1 warning in 106.54s`。警告是当前 Starlette `TestClient` 对 `httpx` 的弃用提示。

```powershell
.\.venv\Scripts\python.exe tests/browser_flow.py
.\.venv\Scripts\python.exe tests/browser_mail_conversation.py
.\.venv\Scripts\python.exe tests/browser_practice_files.py
.\.venv\Scripts\python.exe tests/browser_review_kit.py
.\.venv\Scripts\python.exe tests/browser_map.py
.\.venv\Scripts\python.exe tests/browser_study.py
.\.venv\Scripts\python.exe tests/browser_node_readings.py
```

七个专项均通过；对话结果为 `#19 synthetic API, pagination, source focus, drafts and widths passed; model calls 61`，含真实阶段进度和完成折叠入口断言。`browser_node_readings.py` 同样提示上述 Starlette 弃用警告。

```powershell
node --check apps/reference/app.js
node --check apps/reference/conversation.js
node --check apps/reference/history.js
node --check apps/reference/ui.js
node --check apps/reference/discover.js
node --check apps/reference/library.js
git diff --check
```

通过。`git diff --check` 仅提示共享 `docs/mobile-ui.md` 当前行尾下次会由 Git 转 LF；没有自动整文件改写。Android 编译未跑：仓库未发现 `gradlew`，系统找不到 `gradle` 命令。

## 未覆盖与需后续处理

- 当前分页窗口按 `/history` 游标与 turn ID 工作；为了兼容旧消费者，首次进入和部分恢复仍读取 `GET /api/coaches/{cid}` 的完整状态/历史，服务端传输量并未完全分页化。若要彻底优化，需要让会话轻量摘要接口返回创建页面必需的 `plan/current/revision/scopes`，并在入口统一组装 `/resume` 与第一页历史；不能仅由前端藏起字段。
- A10 的完成折叠在本次响应期间把安全的公开步骤并到当前消息；现有历史响应不保存这些步骤，硬刷新后无法重新构造同一折叠。若产品要求跨刷新保留，最小服务端返回可为 `history[].steps: ["已查阅「公开资料标题」"]`，且只放公开已完成动作，不包含进行中阶段、内部 ID 或推理原文。
- A10/A14/A15/A19、B03/B04/B05/B06/B08/B11/B13/B16、E04/E05/E07/E09/E12/E13/E14/E15–E18/E20 的具体限制见各表，相关待验证项不得写成全部验收。
- OPPO 真机机型、ColorOS 版本、WebView 版本与权限结果都无实测记录；开发模拟器/桌面 Chrome 不能代替。
- 本地新方法 `saveReviewNamed` 需 Android 工程构建和至少一次系统文件保存取消/成功/失败验证；当前只有 JS mock。
- 没有新增后端接口缺口需要前端伪造。历史全量传输是现有旧状态接口兼容限制，不是缺字段。

## 待发交付文本

按用户既有 `main` 偏好，本对话没有建分支、提交、推送、开 PR 或发 Issue 评论。若主对话后续决定发布，可引用：

> 已完成 #19 消息引用、草稿隔离、分页定位和请求回执恢复；#20 创建/列表/广场/偏好/私教记忆按本报告逐项核验；#23 的桌面 Chrome、合成数据库及脚本模型覆盖已通过。未完成的真机、OPPO/ColorOS、Android 编译和真实输入法项目已列为待验，不宣称设备通过。完整差异、测试命令、前后截图和性能样本见 `docs/mail-20261227-conversation.md` 与 `docs/mobile/mail-20261227-conversation/`。
