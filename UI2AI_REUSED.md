# AtlasMind 的 UI2AI 组件复用清单

更新于 2026-12-27。知识库位于 `D:/Projects/UI2AI`，检索索引为 `kb/index/index.jsonl`。[打开 UI2AI Gallery](file:///D:/Projects/UI2AI/kb/gallery.html)

## 已参考的组件

三项都只借鉴交互思路。使用 AtlasMind 的头像、原生按钮、Pointer Events 和现有业务状态重新实现，没有引入示例代码、字体、音频、图片或第三方动效依赖。

| 编号 | 组件 | 用途 | 项目内位置 | 复用方式 | 许可与商用 | 预览 | 可替换候选 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| ui-0314 | 伸缩标签 | 底栏只展开当前页名称，切页时底色滑向目标 | apps/reference/ui.js 的 page、motion.js 的 enter、atlas.css 的 .atlasNav | 仅参考 | MIT，允许商用，保留版权和许可声明 | [手动预览](file:///D:/Projects/UI2AI/kb/items/ui-0314/preview/index.html?mode=live) | ui-0315 浮岛让位、ui-0316 弹线落点 |
| ui-0183 | 弧形焦点画廊 | 登录页头像扇面，广场滑动、方向键选教练，点开详情 | apps/reference/app.js 的登录视图、discover.js 的 renderGuides、motion.js 的 gallery、atlas.css 的 .arcRail | 仅参考 | MIT，允许商用，保留版权和许可声明。原字体另见下文 | [手动预览](file:///D:/Projects/UI2AI/kb/items/ui-0183/preview/manual.html) | ui-0184 环形滑廊、ui-0186 堆叠换卡 |
| ui-0197 | Sonner 堆叠弹窗 + Vaul 景深抽屉 | 只取抽屉交互，弹出工具时背景虚化，下拉可收起，短拖回弹 | apps/reference/ui.js 的 sheet、motion.js 的 drawer、atlas.css 的 .atlasSheet | 仅参考 | MIT，允许商用，保留版权和许可声明。原字体另见下文 | [手动预览](file:///D:/Projects/UI2AI/kb/items/ui-0197/preview/manual.html) | ui-0190 Motion 弹簧微交互与共享展开、ui-0191 Lenis 惯性阻尼平滑滚动画廊 |

同源于 `xiaxia-motion/xiaxia-motion-library` 的 `a590b58`，对应 37-nav-label、23-card-arc、25-tool-sonner-vaul。索引三项均为 clear、commercial allowed、effort low。Copyright (c) 2026 夏夏的AI灵感。若以后分发原作或实质部分，应保留 [MIT 许可原文](file:///D:/Projects/UI2AI/kb/items/ui-0314/evidence/LICENSE.txt) 和版权声明，逐包核对 LICENSE、NOTICE 及媒体授权。ui-0183、ui-0197 示例所带 Outfit 字体按 SIL OFL 1.1 保留许可原文，不得单独出售字体。

## 替换时怎么选

- 底栏可选 ui-0315 浮岛让位，突出当前图标，或 ui-0316 弹线落点，保持各入口等宽，仅移动指示线。
- 广场可选 ui-0184 环形滑廊，同时呈现更多相邻候选，或 ui-0186 堆叠换卡，为单位教练留出更大画面。
- 抽屉可选 ui-0190 Motion 弹簧微交互与共享展开，强调入口与详情的连续性，或 ui-0191 Lenis 惯性阻尼平滑滚动画廊，只参考长内容滚动。两者都需自行保留对话框语义与退出手势。

## 检索与反馈

打开 Gallery 按名称、描述、标签、编号搜索，按类型或「只看可手动」筛选。点卡片预览，按 ← / → 切换，「新窗口」看原尺寸。用「＋ 添加」标记想换的组件，返回首页点「复制编号」发给我，或直接说“把 ui-0314 换成 ui-0315”。替换后同步更新本清单。
