# 本地运行与验证

## 服务端

使用 Python 3.11，在仓库根目录运行。推荐用独立虚拟环境。初次安装需要联网。

```powershell
python -m pip install -r services/coach/requirements.txt
./start.ps1 -UseSkillsMap
```

上面的开关适用于放在 SkillsMap 项目内部的独立仓库。只从上层项目的 deploy/local/.env 读取 SKILLSMAP_DEEPSEEK_API_KEY，不调用旧应用或旧数据库。独立部署时在进程环境设置 DEEPSEEK_API_KEY，再执行 ./start.ps1。密钥不进入前端、日志、APK 或仓库。

浏览器打开 [本机服务](http://127.0.0.1:18762)，新用户注册，点「创建我的第一位私教」。可先说“想学点数据分析”，再告诉私教自己有哪些基础。也可以一次说清目标和起点。直接询问“联网查 pandas 入门文档”“给我一道排序挑战”“生成一页能翻开的 HTML 自测卡片”。

使用 [DeepSeek JSON 输出](https://api-docs.deepseek.com/zh-cn/guides/json_mode/) 和 [搜索](https://api-docs.deepseek.com/zh-cn/guides/search/)。每轮最多一次搜索和两次对话请求，模型主动选择，也可点加号指定搜索。仅列出返回的资料，用户可展开核对原文。语音转写、点击朗读会调用额外的官方服务。使用真实 API 会产生费用。未配置本地推理或自动切换服务。

带标准答案的单选、多选、排序和找错题由服务端本地判分，直接提交选项及可选理由可省去一次模型请求。标准答案保存在服务端，补充理由随原作保存。开放题、旧版无标准答案的题、附有材料或明确要求联网的提交继续使用私教点评。已有标准答案时，关卡结果仍按本地比对确定。历史记忆检索、搜索结果去重与排序也在本地执行。

## 材料

| 入口 | 实际处理 |
| --- | --- |
| JPG、PNG、WebP | 默认 deepseek-flash 发送原图，单张上限 1600 万像素，其他模型名保守关闭图片 |
| TXT、Markdown、CSV、PDF | 本机提取文字后发送，最多 24000 字、PDF 25 页。扫描件可截成图片 |
| 语音消息、作品录音 | 浏览器麦克风转成 16 位 PCM WAV，或选择 WAV 文件，最多 120 秒。用 [ASR](https://api-docs.deepseek.com/zh-cn/guides/asr/) 转写后评价内容，无法评音高、发音或演奏 |
| 点击朗读 | 用 [语音合成](https://api-docs.deepseek.com/zh-cn/guides/tts/) 朗读这条回复 |
| 学习文件 | 模型可产出 HTML 和 TXT。只保留排版、表格、代码和折叠标签，禁用脚本、外部请求及表单。浏览器可另存，Android 调试壳以应用内预览为主 |

每轮最多一份 8 MiB 附件。材料只在提交当轮送入模型，后续依赖文字反馈。选中的材料、原作和对话保存在本机 private/atlas.db，卸载客户端不会删除电脑端记录。当前是受信任的本地开发环境，避免上传敏感材料。请勿将端口映射到公网。上线还需要 HTTPS、注册与额度管控、敏感数据治理、删除与找回账号、异步任务恢复和运行监控。

## Android 参考壳

[调试工程](../apps/reference-android) 只加载设备本机 18762 端口，电脑需要持续运行服务。它不决定正式客户端技术栈。Android Studio 打开该独立目录，选 Gradle 8.13、JDK 17 或 21 和 SDK 36。也可以在该目录用 gradle assembleDebug 构建。调试包只用于联调，不上架。

开启 USB 调试，连接电脑并授权，以下命令在仓库根目录执行。多设备时在 adb 后加 -s 和目标序列号。

```powershell
adb reverse tcp:18762 tcp:18762
adb install -r apps/reference-android/build/outputs/apk/debug/AtlasMindReference-debug.apk
adb shell am start -n dev.atlasmind.reference/.MainActivity
```

每次断开 USB 后重新建立反向端口。也可以直接在设备浏览器打开 http://127.0.0.1:18762。云真机直接安装 APK 无法访问开发电脑的回环地址，后续需独立测试服务。当前不包含 OPPO 专属 SDK。

## 回归

```powershell
python -m pip install pytest playwright ruff
python -m pytest -q
ruff check services tests
$env:PYTHONPATH='services/coach'
python tests/browser_flow.py
```

浏览器回归使用本机 Chrome 与隔离 SQLite，替换模型决策，不消费 API。检查一轮追问后建图、地图缩放、HTML 隔离、排序重试、进阶、刷新恢复和三种窄屏。真实推理另用合成输入核对。

## 服务边界

- OpenAPI 可在本机 /docs 查看。认证使用短昵称和密码，后续请求携带 Bearer 会话。API 只绑定本机地址，运行单进程。每个用户串行推理，相同请求编号和内容重复提交返回已保存的会话。尚无跨进程运行任务去重。
- 对话先 POST /api/coaches，后 POST /api/coaches/{id}/turn。传 request_id、revision、text。command 默认 talk，可选 submit、skip、confirm、cancel、undo、inherit、forget。submit 绑定 exercise_id，picks 是从零起的选项索引，按顺序传递，helped 记录求助。
- 结果整体校验后才显示，未做逐字流式输出。当前用图片、语音转写和文字文档，视频、手写笔迹原始轨迹、任意可执行网页暂未接入。能力概况保存近期关卡记录与偏好，跨会话长期摘要和主动推送仍待开发。
