# 为 AtlasMind 开通千问音视频理解

**待定**　百炼音视频理解尚未配置。独立头像生图使用魔搭，见[运行指南](running.md)。

适用于 Windows 本机开发版。现有 DeepSeek 负责对话、联网、建图、图片和判题。需要私教听演奏、看手部动作时，再接入千问。无需部署模型、创建智能体、训练或购买套餐。

## 在阿里云选择什么

1. 在[阿里云百炼控制台](https://bailian.console.aliyun.com/)用已实名认证的阿里云主账号登录。首次进入会开通百炼。选择 **华北 2（北京）**，使用 **默认业务空间**。
2. 在模型广场搜索 **qwen3.8-omni-flash**，服务范围选 **中国内地**。AtlasMind 调用的是[非实时全模态模型](https://help.aliyun.com/zh/model-studio/qwen-omni)，使用 OpenAI 兼容的 Chat Completions、流式文本输出。无需选实时通话、语音合成、ASR、视觉专用模型或 Coding Plan。
3. 在「免费额度」搜索完整模型名，核对剩余额度和到期时间。若支持，在操作列打开 **免费额度用完即停**，确认显示已开启。该开关默认关闭。按[百炼费用表](https://help.aliyun.com/zh/model-studio/model-pricing)，符合条件的用户有 100 万 Token 新人额度，有效期 90 天，输入输出共用。实际以账号为准。若尚无可用额度或无法开启开关，先确认是否接受按量计费再试用。[额度及开关规则](https://help.aliyun.com/zh/model-studio/new-free-quota)
4. 回到百炼首页，在右上角查看当前业务空间信息，复制 **业务空间 ID（Workspace ID）**。也可从「业务空间管理」找到北京的默认业务空间。应用 ID、账号 UID、空间显示名均不可代替。[查找业务空间 ID](https://help.aliyun.com/zh/model-studio/obtain-the-app-id-and-workspace-id)
5. 仍在北京地域，进入「API Key」→「创建 API Key」。个人开发用主账号、默认业务空间。权限建议选「自定义」，允许访问上述模型。若控制台无法单选该模型，个人调试可按官方默认选「全部」，团队后续改用独立子账号和受限权限。若有备注栏填 AtlasMind-dev。确认后立即复制完整值，关闭弹窗后新版只显示脱敏值。使用百炼 API Key，勿填阿里云 AccessKey。[官方创建说明](https://help.aliyun.com/zh/model-studio/get-api-key)

## 在本机配置

打开 PowerShell，在 AtlasMind 根目录执行以下命令。按提示先粘贴业务空间 ID，再粘贴 API Key，每次按回车。密钥输入隐藏。不要把密钥写进命令行、聊天、前端、截图或 Git。

```powershell
Set-Location D:\Projects\skillsmap\AtlasMind
.\configure-qwen.ps1
```

脚本用 Windows 当前用户凭据加密后写入已忽略的 `private/qwen.xml`。密钥只供本机当前 Windows 用户启动服务时读取。重新配置会替换此文件。它不能用于其他电脑。已有进程环境变量 `ATLAS_QWEN_WORKSPACE` 与 `ATLAS_QWEN_KEY` 时，启动脚本优先使用该对变量。

完成后重启开发服务。若由 Codex 启动，可以直接告诉 Codex「配置好了，重启并测试千问」，无需发送凭据。若自己启动，先在旧服务窗口按 Ctrl+C，待服务停止再执行以下命令。

```powershell
.\start.ps1 -UseSkillsMap
```

刷新[本机配置页](http://127.0.0.1:18762/api/config)，看到 `omni` 为 `qwen3.8-omni-flash` 说明配置已加载。验证调用还需在对话的加号中选择一段无敏感信息的短录音或 MP4，问“请指出哪一段节拍不稳，给我一个纠正练习”。此步会消耗额度。先试 5 至 10 秒，单件不超过 8 MiB。当前只分析提交后的作品，未接入视频通话。千问接收选中的音视频和问题前 500 字，观察结果交给 DeepSeek。未接入千问时，WAV 走语音转写。

遇到问题先检查两项凭据的地域与空间是否一致、模型权限、额度和到期时间。重新生成密钥后需再次运行配置脚本并重启。分享排障信息时只提供错误文字，不要提供密钥。
