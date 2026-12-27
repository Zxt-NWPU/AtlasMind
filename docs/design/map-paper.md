# 暖白纸纹背景

用户选择四张背景方案中的第三张。[所选效果图](map-paper-reference.png)用于核对暖白纸感和轻微中央留白；产品中的图标、状态、连线、标题和按钮仍由真实数据与前端绘制。

最终素材为 [`apps/reference/map-paper.webp`](../../apps/reference/map-paper.webp)，1254×1254，约 1.03 MiB。采用内置 imagegen 生成独立、无文字的纸纹材质，再无损转换为 WebP，没有裁剪界面图片或把示意节点烘焙进背景。素材存放于仓库，可以离线加载。CSS 位于 [`map-paper.css`](../../apps/reference/map-paper.css)，底色、纹理与尺寸集中定义；缺图时保留暖白底色。

## 生成提示词

使用内置工具，所选第三张效果图仅作为风格参考：

```text
Use case: stylized-concept material texture, production background asset.
Input image 1 is a STYLE REFERENCE ONLY: the approved third AtlasMind mockup with a warm-white paper graph background. Generate the blank PAPER TEXTURE ONLY to implement that background in a real mobile app. A square, flat, seamless tile of premium very fine warm-white drawing paper, close to #F6F3ED, extremely delicate microscopic paper grain and soft ivory fibers. Quiet matte surface, evenly lit, homogeneous and tileable on all four edges; subtle texture visible but low contrast enough to place dark UI labels and graph nodes over it. Match the warm neutral paper feeling of the reference's central graph area. This must be a usable background material, not another interface mockup. No text, no letters, no diagrams, no symbols, no UI, no node circles, no frame, no border, no objects, no shadows, no central spotlight, no directional lighting, no vignette, no wrinkles, no dirt, no stains, no yellow sepia tint, no strong noise, no lines or grid. Fill the entire square image edge to edge with only the original delicate paper surface.
```

纹理为静态装饰，固定于画布；缩放只作用于真实图层，纸纹不跟着放大成噪点。顶部、操作栏和底部面板沿用白色。背景本身不新增动画、指针事件或联网请求，系统减少动态时仍保留相同纸感。
