# 本地运行与验证

## 服务端

使用 Python 3.11，在仓库根目录运行。推荐用独立虚拟环境。初次安装需要联网。

```powershell
python -m pip install -r services/coach/requirements.txt
python -m pip install -r services/teaching_mcp/requirements.txt
./start.ps1 -UseSkillsMap
```

上面的开关适用于放在 SkillsMap 项目内部的独立仓库。只从上层项目的 deploy/local/.env 读取 SKILLSMAP_DEEPSEEK_API_KEY，不调用旧应用或旧数据库。独立部署时在进程环境设置 DEEPSEEK_API_KEY，再执行 ./start.ps1。密钥不进入前端、日志、APK 或仓库。

浏览器打开 [本机服务](http://127.0.0.1:18762)，新用户注册，点「创建我的第一位私教」。可先说“想学点数据分析”，再告诉私教自己有哪些基础。也可以一次说清目标和起点。直接询问“联网查 pandas 入门文档”“给我一道排序挑战”“生成一页能翻开的 HTML 自测卡片”。

使用 [DeepSeek JSON 输出](https://api-docs.deepseek.com/zh-cn/guides/json_mode/) 和 [搜索](https://api-docs.deepseek.com/zh-cn/guides/search/)。使用 [DeepSeek 工具调用](https://api-docs.deepseek.com/zh-cn/guides/tool_calls/)。每条消息最多 6 次对话请求和 10 次工具调用，其中联网检索最多 2 次。普通对话默认启用联网，模型按需检索。点输入框下方的“联网”可关闭，关闭时不会提供搜索工具。点“深度思考”切换推理模式。仅列出返回的资料，用户可展开核对原文。语音转写、点击朗读会调用额外的官方服务。使用真实 API 会产生费用。未配置本地推理或自动切换服务。

带标准答案的单选、多选、排序和找错题由服务端本地判分，直接提交选项及可选理由可省去一次模型请求。标准答案保存在服务端，补充理由随原作保存。开放题、旧版无标准答案的题、附有材料或明确要求联网的提交继续使用私教点评。已有标准答案时，关卡结果仍按本地比对确定。历史记忆检索、搜索结果去重与排序也在本地执行。

## 广场与练习

「广场」可以搜索能力、收藏教练、答一道体验题。点击「加入我的私教」后获得独立路线，试练答案只会预填到草稿。自建私教仍从对话开始。在「＋」选择「临场对练」，交一答才出下一问。点「给我提示」可得到针对当下困难的线索，已写的内容仍在。想回看并修改全部答案再提交，选择「逐题挑战」。详见[动态对练](adaptive.md)。

在「成长」选择 5、10、20 或 30 分钟，点推荐任务继续。卡在同一项时，可在「前后对照」回看多次作答。路线全部通过后可让私教拓展一个新阶段，也可以复习最后一步。每张图当前最多 80 步。

在私教对话的「＋ → 反复练习」自定一段内容，或从固定题点评点「再练这段」。重练使用原题和标准，可回看原作和两次点评。临场对练和开放式固定练习可按需查看两级提示。详见[反复练习与分级提示](rehearsal.md)。

## 可选头像绘制

不配置时可以从十张内置头像中选择。要使用[魔搭 Qwen-Image](https://www.modelscope.cn/models/qwen/qwen-image)，在私有路径存放魔搭令牌文本，启动时指定该路径。

```powershell
./start.ps1 -UseSkillsMap -ModelScopeFile 'C:\私有目录\modelscope.txt'
```

也可设置进程环境变量 `ATLAS_MODELSCOPE_FILE` 或 `ATLAS_MODELSCOPE_TOKEN`。先读令牌变量，再读文件。会话右上角「… → 更换头像」可让私教自行设计，或指定彩铅、黏土、复古。可写一句形象灵感。DeepSeek 根据目标、阶段、当前任务、私教性格、教法、私教内偏好与灵感设计形象，魔搭接收英文画面描述。不要在这些字段填写敏感信息。只在主动点击生成时消耗模型额度，账号每分钟最多发起一次。绘制期间可继续聊天，稍后重新打开同一入口查看结果，成功后十分钟内可采用。生成失败保留原头像。

体验课与教练对话的「＋」有专项练习。限时题卡与读图题可带入对话。构图对照只在浏览器预览两张照片，点「附到对话草稿」后还需手动发送。当前标签页可在刷新后恢复同一题的文字、选择顺序、逐题挑战进度和求助标记。附件需要重新选择。

## 复习和来信

[私教来信](rhythm.md)默认关闭。可从「我的」选定私教和每周时间，也可以在对话中商量后确认。定时器和本机 API 一起启动，请保持服务运行。会话右上角「学习记忆」可查看遗漏和对应作答。

## 会话与地图

- 私教可以先追问再建图。创建后，模型只通过工具修改当前私教的地图。可点击引用按钮追问某条回复。手机回车换行，电脑 Ctrl + Enter 或 ⌘ + Enter 发送。
- 点会话顶部的节点进入地图。在聚焦视图点选相邻节点可查看先修和后续，双指缩放或单指拖动。点“问私教”可把该节点放进输入框，发送前可以修改。点“学习路线”查看按先修排序的清单。
- “我卡住了”可换例子、拆步骤或补先修。点回复上方的调整记录查看具体变动。更换长期目标或替换整条路线需确认。普通调整可撤销最近一次，完成验收后不再回滚之前的进度。

点选地图节点，再点「详情与其他操作」或「查看详情」可查看示范、步骤、易错点、达标标准和历史。旧图点「请私教补全练法」可补充该节点。点「写笔记」只保存到账号，不参与推理。开启联网时可直接「找学习资料」，查阅后可从原节点重新打开。尤克里里第二步提供带指法图和四拍预备的跟练。

## 私教管理

在私教列表点右侧的「…」，或从聊天右上角进入，可以置顶、取消置顶和删除。「我的 → 最近删除」支持恢复和彻底删除，没有自动过期。移入后对话、收藏、作品、该私教的通过记录退出日常查询。恢复时重新纳入显示，跨私教能力记录仍只保留最近 30 项。全局偏好独立保存。彻底删除清理当前数据库的会话、附件、收藏和回收记录，已有离线备份独立保留。

## 学习记录

成长周历按本机日历、周一到周日统计有对话或作答的日期，同一天只计一次。点日期可回看。旧消息无时间标记时保留在全部足迹。收藏、每周目标和学习偏好随账号保存，私教自己的偏好优先。旧版错误回复保留在原会话里，可以接着描述实际目标和基础。

成长页「复习」按北京时间计算复习日期。未通过可立即重练，借助提示后次日再练。独立通过按不同日期累计，间隔依次为 1、3、7 天。同一天多次通过不升级间隔。复习已完成节点会单独出题，退出、重试和通过均不推进主线。已有挑战时先完成手上的练习。改图后只沿用目标、节点及传递先修保持一致的记录。旧版缺少范围标记的作答仍可查阅，不自动纳入复习。

## 可选音视频理解

[百炼具体选项和 Windows 加密配置脚本](qwen.md)

默认 DeepSeek 负责建图、检索、图片理解和对话，普通录音走转写。原始音视频分析需要[百炼北京地域的 Qwen3.8-Omni-Flash](https://help.aliyun.com/zh/model-studio/qwen-omni)。在启动服务的进程环境中设置 `ATLAS_QWEN_WORKSPACE` 为工作空间 ID、`ATLAS_QWEN_KEY` 为对应的百炼 API Key，然后重新启动。不要将密钥放入前端或仓库。

两项同时存在时，选择文件可上传 MP3、MP4，录音与 WAV 也走千问。仅发送该次所选媒体和问题前 500 字给千问，观察摘要随后交给 DeepSeek。浏览器支持的文件可点开回放。单个文件上限 8 MiB，建议上传一小段演奏。分析失败会提示用户，不自动降级到文字判分。当前实现为异步录制后的分析，不含实时通话。启用前须用真实录音与视频核对模型权限、费用和分析质量。

## 材料

| 入口 | 实际处理 |
| --- | --- |
| JPG、PNG、WebP | 默认 deepseek-flash 发送原图，单张上限 1600 万像素，其他模型名保守关闭图片 |
| TXT、Markdown、CSV、PDF | 文本支持 UTF-8、带 BOM 的 UTF-16 和 GB18030（含常用 GBK）。单份最多 12 万字，PDF 最多 25 页。将每轮 24000 字的上限均分给文档，超过预算时用 BM25 选相关段落并补取分散位置的内容。PDF 可点选提取文字预览，最多显示前 12000 字。扫描件可截成图片 |
| 语音消息、作品录音 | 浏览器麦克风转成 16 位 PCM WAV，或选择 WAV 文件，最多 120 秒。未配置千问时用 [ASR](https://api-docs.deepseek.com/zh-cn/guides/asr/) 转写后评价内容，无法评音高、发音或演奏 |
| 点击朗读 | 用 [语音合成](https://api-docs.deepseek.com/zh-cn/guides/tts/) 朗读这条回复 |
| 学习文件 | 模型可产出 HTML 和 TXT。只保留排版、表格、代码和折叠标签，禁用脚本、外部请求及表单。浏览器可另存，Android 调试壳以应用内预览为主 |

在对话加号里选择照片、文件或音频，也可粘贴图片。每轮最多 4 份，单份最多 8 MiB，合计最多 16 MiB，音视频限 1 份。点击附件预览或移除，历史附件可通过「再次附上」发送。当前页面发送失败可重新提交，离开会话或刷新会清空未发送的文件。材料只在提交当轮送入模型，后续依赖文字反馈。选中的材料、原作和对话保存在本机 private/atlas.db，卸载客户端不会删除电脑端记录。当前是受信任的本地开发环境，避免上传敏感材料。请勿将端口映射到公网。上线还需要 HTTPS、注册与额度管控、敏感数据治理、删除与找回账号、异步任务恢复和运行监控。

## Android 参考壳

[调试工程](../apps/reference-android) 只加载设备本机 18762 端口，电脑需要持续运行服务。它不决定正式客户端技术栈。Android Studio 打开该独立目录，选 Gradle 8.13、JDK 17 或 21 和 SDK 36。也可以在该目录用 gradle assembleDebug 构建。调试包只用于联调，不上架。

开启 USB 调试，连接电脑并授权，以下命令在仓库根目录执行。多设备时在 adb 后加 -s 和目标序列号。

```powershell
adb reverse tcp:18762 tcp:18762
adb install -r apps/reference-android/build/outputs/apk/debug/AtlasMindReference-debug.apk
adb shell am start -n dev.atlasmind.reference/.MainActivity
```

每次断开 USB 后重新建立反向端口。也可以直接在设备浏览器打开 http://127.0.0.1:18762。云真机直接安装 APK 无法访问开发电脑的回环地址，后续需独立测试服务。当前不包含 OPPO 专属 SDK。

## Android 本地提醒

长按应用图标进入「练习提醒」并开启。Android 13 起要求通知授权。拒绝授权时继续使用应用内来信。应用在前台同步该账号已约定的下一次时间，锁屏只显示通用提醒。点通知后按登录账号定位原私教。关闭设备提醒会取消已登记的闹钟。[Android 通知授权](https://developer.android.com/develop/ui/compose/notifications/notification-permission) · [通知渠道](https://developer.android.com/develop/ui/compose/notifications/channels)

系统按非精确闹钟调度，后台、省电、进程结束与设备重启情况取决于系统。设备重启且应用未被强制停止时可重登记仍在未来的提醒。设备离线时待下次同步才知道其他设备对约定的改动。课题通知默认不含作答或题目。当前没有 OPPO 云推送注册。[Android 调度说明](https://developer.android.com/develop/background-work/services/alarms) · [OPPO 推送接入说明](https://open.oppomobile.com/bbs/forum.php?mod=viewthread&page=1&tid=1910)

## 回归

```powershell
python -m pip install pytest playwright ruff
python -m pytest -q
ruff check services tests
$env:PYTHONPATH='services/coach'
python tests/browser_flow.py
python tests/browser_today.py
python tests/browser_map.py
```

浏览器回归使用本机 Chrome 与隔离 SQLite，替换模型决策，不消费 API。检查追问后建图、地图缩放、HTML 隔离、排序重试、进阶、刷新恢复、六种专项练习和多种手机宽度。真实推理另用合成输入核对。

[Issue #1 验收记录](issue-1.md)列出了今日练习、地图往返、成长对照和学习记忆的检查步骤。两个专项脚本分别检查任务乱序与重试，以及跨页定位、复杂路线和手势。

## 服务边界

- OpenAPI 可在本机 /docs 查看。认证使用短昵称和密码，后续请求携带 Bearer 会话。API 只绑定本机地址，运行单进程。每个用户串行推理，相同请求编号和内容重复提交返回已保存的会话。尚无跨进程运行任务去重。
- 对话先 POST /api/coaches，后 POST /api/coaches/{id}/turn。传 request_id、revision、text。command 默认 talk，可选 submit、skip、confirm、cancel、undo、inherit、forget、end_review。files 为 name、data（Base64）对象数组，兼容旧 file，两者不能同时传。review_node 指定已通过节点发起复习。submit 绑定 exercise_id，picks 是从零起的选项索引，按顺序传递，helped 记录求助。
- 固定练习使用 `command: rehearse`，传 `rehearsal.attempt_id` 或 `rehearsal.task`。后者包括 `title`、`prompt` 和 `criteria`。分级提示用 `command: hint`，绑定 `exercise_id`，按顺序传 `hint_level: 1` 和 `hint_level: 2`。
- 结果整体校验后才显示，未做逐字流式输出。可选录音和短视频理解，手写笔迹原始轨迹、任意可执行网页暂未接入。跨会话记忆与定时站内消息已接通，系统推送仍待开发。
