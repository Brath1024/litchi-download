# 下载站中英首页首屏

静态 HTML 和原生 CSS。以 [Apple HIG](https://developer.apple.com/design/human-interface-guidelines/layout) 为主，按内容高度排版、保留安全区和可触达的操作。以 [Material 3 自适应布局](https://developer.android.com/develop/ui/compose/layouts/adaptive/use-window-size-classes) 辅助决定何时堆叠。沿用网站导航断点及字体、按钮和品牌色。间距和圆角统一使用本站 4px 基准。

## 实现映射

源文件为 website/src/assets/style.css 的 .is-home，表中省略 --hero- 前缀。scripts/build-site.mjs 在构建时将 heroStack 和 heroCompact 展开为媒体条件。

| 用途 | token 和 CSS 像素值 |
| --- | --- |
| 栅格 | columns 桌面 5:7，容器 --container 上限 1240，margin 和 gutter 各 32，top/bottom 128/64 |
| ≤980px | 单列，文案先于截图，top/bottom 112/40 |
| ≤640px | margin 16，gutter 24，top 104，操作整行 |
| 分组 | related 8，group 16，section 24，手机 section 16 |
| 字体 | title 40–64，单列 32–56，leading 1.08，weight 600；body 16/15，reading 1.6，常规 400；note 13/12，caption 11 |
| 操作与安全区 | touch 44×44，action 最小高 48；safe 取左右安全区与边距最大值，上部增加顶部安全区，底部至少留出底部安全区 |
| 外观 | radius 外框 16，inner 内框与按钮 12；frame 使用 --line，shadow 黑色 45% 下移 24 模糊 64 |
| 层级 | --ink 底色、--text 标题、--lychee-soft 强调、--muted 正文、--paper 主下载、--amber 警告，warning 与 warning-rule 为低透明度暖色底与边 |

## 组件验收

标题、介绍、下载和安全提示共用左边线。主下载优先，保留架构、版本、安装校验和签名限制。真实窗口宽度跟随列宽，高度由原图决定，标注独立截图版本。禁止固定图片高度、裁图、强制撑满视口、把发布版本当截图版本或在媒体条件中使用 CSS 变量。

构建后运行 check-site 和 test-site。中英文在 Chromium 和 WebKit 核对 1440、390、320、平板、1280×720、2048×1224 及二倍屏。检查对齐、组内外间距、操作层级、单列折叠。校验图高与天然比例误差 ≤2 CSS px，下载按钮完整可见，焦点清晰，无横向溢出。
