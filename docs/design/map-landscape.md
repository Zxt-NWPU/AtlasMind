# 浅蓝远山地图与桌面居中预览

用户本轮给出的[准确参考](map-landscape-reference.png)是白色页面、淡蓝灰远山和中央留白。上一轮误用了暖白纸纹，当前已更正；旧纸纹仅在历史报告中保留，不再由客户端加载。

## 实现

地图使用本地 [`map-landscape.webp`](../../apps/reference/map-landscape.webp)，1122×1402、756,438 字节。素材由内置 imagegen 按本轮截图生成，再无损转换 WebP，没有裁剪参考界面，也没有将示意节点烘焙进背景。

[`map-landscape.css`](../../apps/reference/map-landscape.css) 定义浅冷白回退底色与完整铺满画布的静态山景。白色中央留白衬托真实节点，淡蓝灰山岚分布于四周。图层拖动、缩放和状态变化仍由原地图处理；图标保持原有十种本地线稿。顶部和底部操作区沿用白色。

桌面偏左来自 Chrome MCP 的 `390x820` 设备视口模拟，而非应用缺少居中样式。清除 `emulate.viewport` 后使用正常桌面窗口，应用现有 `margin:auto` 与 `place-items:center` 即可生效。真实 Chrome MCP 测得窗口内容宽 1697px、应用宽 450px，水平中心偏差约 0.17px。弹层位于应用容器内，继续随应用居中。无需增加额外的定位偏移。

## 核对与证据

Chrome MCP 已实际打开地图，核对新背景加载为 1122×1402，并保留正常桌面预览。以下截图由独立 Chrome 自动化使用合成账号生成：

- [桌面居中全图](../mobile/issue17-landscape/desktop.png)
- [320px](../mobile/issue17-landscape/map-320.png)、[390px](../mobile/issue17-landscape/map-390.png)、[432px](../mobile/issue17-landscape/map-432.png)
- [长中文 320px](../mobile/issue17-landscape/long-320.png)
- [居中的节点详情](../mobile/issue17-landscape/detail-desktop.png)

检查通过：桌面应用与详情水平居中；三种手机宽度满宽且无横向溢出；长中文可读与操作可达；素材以 WebP 返回；阻断背景图片后保留浅冷白底色；无 JavaScript 页面错误。`tests/browser_map.py` 通过，保留图标、1–80 节点、四种宽度、大字、手势、低动效和返回恢复等既有断言。本轮仅更正静态背景与预览设置，没有重复执行上一轮已通过的完整服务端测试。OPPO 真机与系统输入法仍未验证。

## 生成记录

使用内置 imagegen，输入为本轮用户给出的浅蓝远山界面，仅作为背景风格和构图参考。提示词如下：

```text
Use case: stylized-concept. Asset type: production decorative background for an existing interactive learning-map canvas. Input image 1 is STYLE AND COMPOSITION REFERENCE ONLY: the user's approved white AtlasMind map with very pale blue-gray watercolor mountains around its edges. Generate ONLY the blank background artwork behind the graph, without any user interface. Portrait 4:5 composition, flat bright cool-white center, extremely soft and low-contrast icy-blue / blue-gray watercolor paper mountain silhouettes. Match the reference's subtle layered distant ridges entering from the LEFT upper quarter, RIGHT middle edge, LEFT lower quarter and RIGHT lower corner. The center vertical 40 percent remains almost white and quiet at ALL heights for dark node labels. Peripheral ridges melt into airy white mist toward that center. Fine soft watercolor edges, matte elegant paper, restrained pale wash, no dark outlines. Mountains must be recognizable but as faint as the reference, not saturated or photographic. Entire image is usable as a full-bleed canvas background. No text, no characters, no letters, no icons, no links, no arrows, no circles, no UI, no phone, no border, no frame, no interface screenshot, no buildings, no people, no trees, no sun, no hard gradients or dark shadows, no yellow/cream paper texture. This is a background material to place behind real DOM/SVG nodes, NOT a mockup. Preserve the reference's bright white and pale misty blue mountain feeling.
```
