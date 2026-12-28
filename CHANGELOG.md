# 变更日志

## [0.5.3] - 2026-12-28

### 显式本机 Cookie 支持（抖音 Fresh cookies）

- 桌面端「Cookie 来源」可显式选择本机浏览器（Chrome/Safari/Edge/Firefox/Chromium/Brave/Opera/Vivaldi/Whale）或通过原生文件选择器选择用户自己的 cookie 文件；默认匿名，绝不自动读取默认浏览器，仅在用户主动解析/下载时随请求传给本机 yt-dlp。
- 核心新增 `cookies.py` 白名单校验与只读传递：Cookie 内容不读取/打印/保存/上传/入 manifest/任务 payload/日志；显式 cookie 文件禁用 yt-dlp 回写并抑制其原始解析告警；MCP 不暴露任何 Cookie 参数/路径/默认读取；CLI `--cookies-from-browser` / `--cookies-file` 与 REST `cookiesFromBrowser` / `cookiesFile` 仅显式传入。
- 错误映射：Fresh cookies → `cookies_required`（可操作中文提示）；Keychain 需交互/权限被拒 → `cookies_permission_denied`（含钥匙串授权指引）；浏览器数据库/文件无效 → `cookies_unavailable`；非法来源/同时指定 → `invalid_cookie_source`；不再泛化为 `download_failed` / `resolve_failed`。
- 新增匿名公开分享页前置候选 `douyin_public.py`（仅标准库，0 Cookie/0 签名/0 第三方依赖）：抖音公开视频/短链优先解析 `window._ROUTER_DATA` → `play_addr.uri` → 公开 `aweme.snssdk.com/aweme/v1/play/`；默认按 1080p → 720p 尝试；SSR `playwm`/带水印候选显式标 `watermark=true` 且默认跳过，若无水印候选重定向到含水印标记端点则拒绝而非误标；失败/限流/结构变化回退 yt-dlp/显式 Cookie 提示；`LITCHI_DOUYIN_PUBLIC_SSR=0` 可禁用；metadata format 增加 `watermark`，manifest `source.watermark` 与 engine `litchi-douyin-public`。`moehans-official/DouyinSolver` 实测 GitHub 404 未引入。
- 桌面生产宿主命令 5 → 6（新增 `pick_cookie_file`），`resolve_link` / `submit_download` 增加可选显式 Cookie 参数；核心/桌面/UI 离线回归与脱敏测试补齐（Python 97 tests，Rust model/host，Chrome 无头冒烟）；格式标签显式区分「带水印」/「无水印候选」。
- 版本 0.5.2 → 0.5.3（在图标 PR #4 提交 `0c740b7` 基础上堆叠，保留新图标）；OpenAPI 契约与告警/安全文档同步；最终本机候选 `litchi-download-0.5.3-macos-arm64-unsigned-unnotarized.dmg`（36,974,705 bytes，SHA-256 `b9ba581291200ad6a0130cad57f7abcd16b0eb81fe667281ceb85358591ee4b6`）隐藏 WKWebView 11/11 验收通过并替换本机 `/Applications/litchi-download.app`（旧 0.5.2 已备份，图标保留），详见 `docs/DEVELOPMENT-LOG.md` §16/§17、`docs/cookie-diagnosis-2026-12-28.md` 与 `docs/douyin-public-ssr-2026-12-28.md`。
- 业主短链真实匿名实测（2026-12-28 20:54 CST）：公开分享页 SSR + `/play/?ratio=1080p` 匿名成功，1080p h264 25fps / 37,973,645 bytes / SHA-256 `ccaf21dc...`，抽帧 OCR 未见抖音水印（临时媒体已删、未入库）；`LITCHI_DOUYIN_PUBLIC_SSR=0` 时回退 `cookies_required`。
- 真实短链诊断（2026-12-28）：匿名 → `cookies_required`；显式 Safari → `cookies_required`（无可用新鲜 Cookie）；显式 Chrome → 触发 macOS Keychain SecurityAgent 授权弹窗，未交互情况下等待 80s 被终止，未读取任何凭据内容；应用对拒绝/锁钥串错误返回 `cookies_permission_denied` 中文授权指引。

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
