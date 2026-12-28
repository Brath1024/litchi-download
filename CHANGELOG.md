# 变更日志

## [0.5.2] - 2026-12-28

### 品牌图标

- 重设计应用图标：深石墨黑曜石渐变圆角方块 + 4 片非对称交错的珊瑚洋红到暖橙荔枝鳞斑弧线（无中心圆点）+ 两条由右上斜向左下汇聚的青绿下载流线；留足 macOS 边距，16/32 像素可辨。
- 新增可复现 SVG 源 `desktop/src-tauri/icons/icon.svg` 与生成脚本 `desktop/scripts/generate-icons.sh`，产出 `icon.icns`、`icon.png` 及 16/32/64/128/128@2x/256/512 多尺寸 PNG。
- `desktop/src-tauri/tauri.conf.json` 配置 `bundle.icon`（首个 PNG `icons/32x32.png` 即 Tauri 默认窗口图标）；release 二进制已验证嵌入新 32×32 原始 RGBA 像素。
- `desktop/scripts/build-macos-installer.sh` 将 `icon.icns` 放入 `Contents/Resources/` 并写入 `CFBundleIconFile`（0.5.1 及更早的本地应用缺少应用图标声明，Dock/Finder 显示通用图标）；`check-macos-bundle.sh` 增加 `CFBundleIconFile` 与有效 `.icns` 断言。
- 桌面页面新增 SVG favicon（`desktop/ui/web/index.html` + `build-ui.sh` 复制 `icon.svg` 为 `favicon.svg`），不涉及业务逻辑。

### 版本与验证

- 版本由 0.5.1 升至 0.5.2（Python 核心、OpenAPI 契约、桌面 Cargo workspace/lock、Tauri 配置、相关测试与脚本默认版本）。
- 本机离线验证：Python 核心 60 项测试通过（skipped=8）；Rust model 5 / host 2 / loopback 集成 1 通过；`build-macos-installer.sh --unsigned-prerelease` 离线构建 DMG 并通过 `verify-macos-prerelease.sh`；隐藏原生 WKWebView `verify-macos-package.mjs` 11/11 通过；`test-macos-release-gates.sh` 通过；无头 Chrome 冒烟通过。
- 本机 `/Applications/litchi-download.app` 已替换为 0.5.2 本地候选（**本地非 Release 候选**，unsigned/unnotarized；旧 0.5.1 先备份到临时目录），LaunchServices 刷新后正常打开，真实 Dock 截图确认显示新图标。
