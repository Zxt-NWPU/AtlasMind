# 测试设备与接入顺序

## OPPO 体验与前端选型交接

[赛事附件二](https://staticfile.eduplus.net/athena/richText/cc88086f3e5f4341b6b70bc964e85100.pdf)列出互联开放能力、超级碰一碰等支持。优先打磨一条手机上每天用得到的路径，专项 SDK 单独验证。

| 优先级 | 体验 | 验证方式 |
|---|---|---|
| 先做 | 从系统分享把讲义、图片或录音交给指定私教，确认选中内容后才上传。返回手势先收起地图，再回原会话。 | OPPO 真机测试权限拒绝、分屏、输入法遮挡、旋转、中断、误分享取消、断网重开与大字体。 |
| 再做 | 练习中离开应用，仍能看计时并一键回到本次任务。 | 评估[流体云](https://open.oppomobile.com/documentation/page/info?id=13270)可接入场景和资格。无法接入时用普通通知或应用内继续入口。 |
| 有两台设备再做 | 用户主动把一个练习片段碰一碰分享给同伴盲评，或手机录音后在平板接着读材料。 | 检查授权、断连、撤回、版本冲突。只传选中作品。 |

前端候选方案用相同的三页样例验证长列表、输入法与返回、地图缩放与原位恢复。再比较录音、系统分享、进程恢复、厂商 SDK 可接入性与包体。设备先选团队能持续借到的一台 OPPO 主力机，再补一台较低配置或不同 ColorOS 版本的机型。记录机型、系统、冷启动、掉帧、内存、耗电和重连结果。暂未指定型号。


## 现在准备什么

1. 团队完成 [OPPO 开放平台](https://open.oppomobile.com/)个人开发者注册和认证。进入管理中心 → 产品列表 → 远程真机。等有测试 APK 后选设备并上传，使用合成数据。原型直接用浏览器评审，无需上传。
2. [远程真机文档](https://open.oppomobile.com/documentation/page/info?id=11472)说明网页操作、截图、日志和命令行。[额度规则](https://open.oppomobile.com/documentation/page/info?id=12044)允许认证个人开发者使用免费额度，[FAQ](https://open.oppomobile.com/documentation/page/info?id=11934)列出每天 600 分钟。使用前看控制台实际余额。结束后主动释放设备。
3. 本地用 Android Studio 的 [Device Manager](https://developer.android.com/studio/run/managing-avds?hl=zh_cn) 和 [SDK Manager](https://developer.android.com/studio/intro/update?hl=zh-cn) 管理通用 Android 镜像、平台和构建工具。尚未核实有面向本赛题的公开 ColorOS 本地系统镜像。通用模拟器用于界面、返回、断网和恢复验证。
4. 厂商 SDK 按最终能力选取。等团队确定包名、签名和服务后核对开放资格、授权与接入方式，再决定依赖管理或手工下载。暂时不用下载全套，也不用为 HTML 原型申请应用密钥。
5. 麦克风拾音、后台提醒、NFC 及跨设备接力留给能在手里操作的实体机。先借一台，记录机型和系统版本。测试遵守[平台使用规范](https://open.oppomobile.com/documentation/page/info?id=12043)。
