# OPPO 接入清单

## 先确认端侧流体云

第一阶段选短课续练。用户在练琴、读论文或模拟答辩时切到其他应用，返回能继续原题，可以直接计时和统计中断。第二阶段才评估小布建议的桌面卡或负一屏，用来提醒已经约定的复习。远程主动消息单独评估 PUSH。三种入口分别征得同意，同一事件只走一条通道。

1. 先向组委会确认能否走参赛团队通道。常规[接入准备](https://open.oppomobile.com/documentation/page/info?id=13572)要求首次接入完成企业认证。学校能否作为主体、个人开发者能否走竞赛特批需要书面答复。Edge 登录状态不能证明已认证。主账号开发者 ID 自行填在申请表中，AppID 是云侧方案才要求的字段。
2. 向[OPPO 服务团队](https://open.oppomobile.com/documentation/page/info?id=13560)（fwst@oppo.com）确认教育短课能否使用 TASK 无进度条模板，能否限制锁屏展示，以及返回入口、签名和测试机型要求。获准后提供正式包名，[申请包名白名单](https://open.oppomobile.com/documentation/page/info?id=13570)。下方文案可直接使用。未代发邮件、注册应用或提交任何信息。
3. 申报量按事件估算。一次开始、一次换问、一次结束共 3 次，暂停后再恢复增加 2 次。同问刷新不重复发。日请求数按实际会话汇总，全天平均 QPS 为总次数除以 86400，峰值用最忙一秒的实测或明确标注的压测估计。不可把本地模拟数据填作线上流量。
4. 走[官方接入流程](https://open.oppomobile.com/documentation/page/info?id=13573)，获批后按[环境搭建](https://open.oppomobile.com/documentation/page/info?id=13590)准备 ColorOS 14+ OPPO 设备及厂商提供的联调 APK，核对智慧数据增强、智慧决策、智慧建议服务版本。无需现在从第三方下载 SDK 或系统应用。含个人密钥的内测包不要给第三方或云真机。

## 无账号的命令行演练

在 AtlasMind 根目录执行以下命令。第二条仅通过 adb 读取已授权单台设备的品牌、机型和系统属性。可以用 --adb 指定 adb.exe。

```powershell
python -m experiments.coloros
python -m experiments.coloros --device
```

[预演器](../experiments/coloros.py)按[进度模板](https://open.oppomobile.com/documentation/page/info?id=13567)输出测试数据。6 个快照生成 5 条事件。同问只同步一次，创建、刷新、暂停销卡、恢复新建、结束销卡分别对应动作 0、1、2、0、2。Example.Progress、999900001、示例图标和回跳均是离线占位。发卡不能沿用调测 ID。平台需先确认 TASK 可以用于教育、正式字段、图标及跳转地址。[里程碑](https://open.oppomobile.com/documentation/page/info?id=13568)中 OS15 胶囊最长 5 分钟。应用内 15 分钟失效策略独立生效，不反复创卡续时。

核准后的[端侧适配](https://open.oppomobile.com/documentation/page/info?id=13558)应由原生层调用 IntelligentIntent 的 shareIntent，Bundle 只含 intentData，取返回 result 中的 code。0 表示受理，最终展示需真机核实。拒绝、过期、关闭、限流、版本不符时停止发布，保留应用内入口。正常结束用 actionStatus 2。异常中断按[销卡协议](https://open.oppomobile.com/documentation/page/info?id=13578)使用 deleteIntent、intentName 和 entityIds，彻底删除的实体不复用。当前没有发起 Provider 调用。

## 已接通的普通 Android 路径

在私教菜单选择小课续练，开始后点“通知栏续练”。仅对本节有效。已授权时使用低打扰通知，锁屏隐藏，通知正文仅有问次与返回动作。点击以随机一次性标识进入应用，再用当前会话核对私教、有效期、版本、原题与小课状态。点击只读，不提交答案。拒绝权限仍能在应用内练习。

同机操作完成后或前台恢复时复核。另一设备结束小课时，未联网的本机通知可能留到超时，点击必须重验。已通过 Android 36 SDK 源码编译和模拟系统桥的浏览器联调，未验收真机通知、ColorOS 弹出、后台保活或杀进程后的返回。

## 参赛资料与测试设备

1. 确认学校的参赛报名和区域赛通知。按[第二十届参赛通知](https://ss.dlut.edu.cn/info/1371/35562.htm)，区域赛复赛团队可选择申请附件二列出的部分能力。请向组委会核对附件二最新版本、申请表、截止时间和团队主体。尚未确认附件含教育练习或流体云。
2. 在 [OPPO 开放平台](https://open.oppomobile.com/) 核对当前账号的主体认证。请学校确认由哪个单位申请。队员无需互发账号、验证码、私钥或密钥。
3. 正式登记前定下参赛版应用名、唯一包名、签名证书。当前公开调试壳 dev.atlasmind.reference 只供联调。去[移动服务](https://open.oppomobile.com/newservice/msp)核对应用创建表单，按表单要求提供对应签名证书的公开指纹。换签或换包名须重新核对。测试上传只用干净的参赛包和合成账号。
4. 借一部能安装测试包的 OPPO，记录机型、ColorOS 版本、系统构建号、通知授权与流体云设置。普通 Android 模拟器可测选题、地图、冷启动和返回，不能验收 ColorOS 系统入口。若无真机，向赛区询问远程真机机型、测试白名单与录屏权限。

## 给开放平台或组委会的场景说明

> AtlasMind 是一对一能力训练应用。用户明确开始一节短课后，可能切换至论文、相机或录音工具，希望系统表面显示“练习中”和一个返回原题入口。只展示问次和活动状态，不披露学生身份、题目、学习成绩或材料。暂停、结束、切换账号、题目失效或连续十五分钟无操作时停止展示。请确认教育练习可申请的能力、主体资质、包名和签名要求、白名单机型、测试流程及可用模板。若走意图共享，请提供获准的实体和里程碑定义。

## 收到答复后再选通道

| 路径 | 接入前核对 | 对 AtlasMind 的影响 |
| --- | --- | --- |
| [流体云卡片](https://open.oppomobile.com/documentation/page/info?id=12965) | 资格、机型、模板、联调工具、展示时长、返回入口 | 若获准使用泛在服务卡片，按文档核对 ColorOS 14 起的 API 2.0、Pantanal DevStudio、live 类型和小/大通知模板。先验证创卡、更新、销卡，再接入课堂。 |
| [端侧意图共享](https://open.oppomobile.com/documentation/page/info?id=13558) | 确认教育类 [entityName 和里程碑](https://open.oppomobile.com/documentation/page/info?id=13568)、字段清单、用户开关 | 按[数据定义](https://open.oppomobile.com/documentation/page/info?id=13569)用同一 entityId 贯穿创建、更新、结束。仅传白名单字段。无授权、版本不符、用户关闭或限流时退回应用内入口。 |
| [云侧意图共享](https://open.oppomobile.com/documentation/page/info?id=13564) | 仅在平台指定且团队有正式服务端时选用 | 云端鉴权和保密配置放服务端。端侧、云侧不得为同一练习重复创卡。 |
| [OPPO PUSH](https://open.oppomobile.com/bbs/forum.php?mod=viewthread&tid=1906) | 历史指南面向企业开发者，测试和正式权限分开。当前资格请以登录后的控制台为准 | 仅在需要服务端远程来信时申请。已约定的设备提醒可先沿用 Android 通知，不依赖厂商推送。 |

## 联调验收

- 先用[应用内活动接口](oppo-live.md)核对状态。客户端按账号及练习分区处理 revision，拒绝旧响应。剩余时间以 expires_ms 减 server_ms 换算，使用本机单调时钟。返回时重新核对账号和原题，不能凭系统入口直接推进学习进度。
- 在获批测试机上录制开始、切后台、返回原题、追问、暂停、恢复、结束。单测撤回证据、换账号、断网、进程重启和权限关闭。观察旧卡是否清除、原作是否保留、状态是否重复上报。
- 目前不必下载厂商 SDK。收到明确准入方式前，保持应用内协议和普通提醒。没有教育权限时不套用其他行业的卡片。
