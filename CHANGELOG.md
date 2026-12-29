# 变更日志

## [0.5.4] - 2026-12-29（发布候选，未发布）

### 普通用户使用路径补齐

- **保存位置与在访达中显示**：下载完成后队列行继续显示保存目录，并新增「在访达中显示」按钮 → 生产命令 `reveal_download(job_id)`（宿主命令 6 → 7）。目标路径只从核心任务缓存解析：以 payload `outputDir` 为唯一可信根，manifest `outputDir` 必须与之规范路径一致，文件只接受该目录内无 `..` 的相对普通文件（拒绝绝对路径、符号链接与目录外目标），缺失时只回退到非 `.app` 输出目录；macOS 统一用 `/usr/bin/open -R` 在访达中显示（绝不 `open` 目录激活应用包），不启用 shell/fs/opener 插件、不接受任意 UI 路径；任务未完成/位置不存在/路径不可信/非 macOS 返回中文错误与 `invalid_manifest`/`unsafe_target` 等错误码。隐藏测试宿主使用同名包装记录目标路径而不真正打开访达。
- **可操作中文错误**：核心新增统一失败分类（`operations.classify_media_failure`），将 403/401（未选 Cookie → `cookies_required`，已选 → `access_denied`）、404/不可用 → `media_unavailable`、429 → `rate_limited`、5xx → `server_error`、超时/断网 → `network_timeout`/`network_error`、不支持链接 → `unsupported_url`、图文笔记 → `unsupported_content`、格式不可用 → `format_unavailable`、缺 ffmpeg → `ffmpeg_unavailable` 等映射为可操作中文说明；CLI/REST/MCP/桌面任务 `error` 统一记录 `<code>: <中文说明>`，不再把 `download_failed` 或英文 yt-dlp 原文作为唯一提示；已有 Cookie 错误码与中文文案保持不变。
- **失败后重试**：失败下载行新增「重试下载」，沿用原 URL 与格式重新提交（使用当前显式 Cookie 来源，不自动读取浏览器、不重新粘贴链接）；解析失败错误框旁新增「重试解析」。取消任务仍保持取消状态，不自动重试。
- **进行中状态**：解析时显示「正在解析链接，请稍候…」、解析按钮禁用并显示「解析中…」、空态占位隐藏；下载队列区分「等待开始…」与「正在下载…」，未知总大小时进度条显示循环不确定动画，百分比仍实时更新。
- **发布脚本瞬时重试**：新增 `desktop/scripts/hdiutil-retry.sh`，仅对 `hdiutil create ... Resource busy` 最多重试 3 次（默认退避 2s，可配），其它错误立即失败、重试耗尽仍保持原失败退出码（修复 macOS bash 3.2 下在 `if` 后取 `$?` 导致退出码被吞为 0 的问题，改为在 `else` 分支捕获失败码）；`verify-macos-prerelease.sh` 校验不放宽。`test-macos-release-gates.sh` 显式通过 `/bin/bash` 3.2 子进程运行 fake-hdiutil 用例并断言精确退出码：瞬时第 3 次成功（rc=0）/ 持续 Resource busy 最多 3 次并保持 rc=7 / fatal 不重试并保持 rc=42。

### 验证与边界

- 版本 0.5.3 → 0.5.4（core/pyproject、`__version__`、OpenAPI、桌面 Cargo workspace/lock、Tauri 配置、相关测试与脚本默认版本）；**未打 tag、未发布 Release、未替换本机 `/Applications`**。最终候选 DMG 已在本机构建并隔离验证：`litchi-download-0.5.4-macos-arm64-unsigned-unnotarized.dmg`（36,831,239 bytes，SHA-256 `7a4b60648d737780790600903889672d99f182873fe28dfe27de1ccb3196e406`）；`verify-macos-package.mjs` 11/11（隐藏启动 1073.28ms、下载 123ms、取消 233ms、失败重试、无残留核心），同版隐藏原生 WKWebView 3/3（启动 p50 542.7ms、下载 217–376ms、取消 124–235ms）；最终 DMG 在临时目录隔离启动并实跑可见主路径与正常退出清理。
- 离线回归：Python **102 tests OK（skipped=8）**（新增 `test_user_errors.py` 5 例：失败分类中文映射、Cookie 错误保留、图文笔记、任务错误记录），`ruff check`/`format --check` 通过；Rust `cargo test -p litchi-desktop-model -p litchi-desktop-host` 通过（新增 `reveal_target` 相对/越界/未完成/缺失回归）；隐藏原生 WKWebView `startup` 3 + `full` 3 全部 `ok:true`（新增解析进行中状态、中文错误、解析重试入口、在访达中显示目标校验、失败行「重试下载」并复用原 URL/格式成功）；无头 Chrome 冒烟通过（mock 新增 `reveal_download` 与重试断言）；`test-macos-release-gates.sh` → `ALL_RELEASE_GATE_TESTS_OK`。
- 抖音真实短链匿名复测：仅使用业主提供的 `https://v.douyin.com/huYyB1zSRL8/`，匿名 resolve + 下载成功，1080p h264 / 37,973,645 bytes / SHA-256 `ccaf21dca0bc4db83230a83c62c60ecbcf76c64ad882b528092d0a6ea8d7dc36`（与 0.5.3 记录一致）；临时媒体已删除、未入库；未批量爬取、未读取 Cookie。
- 独立复审 NO-GO 根因修复（2026-12-29）：① `hdiutil-retry.sh` 退出码在 bash 3.2 被吞为 0 → 改为 `else status=$?` 传回原码并由 `/bin/bash` 3.2 门禁断言 0/7/42；② `reveal_target` 只信任 payload `outputDir`、校验 manifest `outputDir` 一致、拒绝绝对路径/`..`/符号链接/目录外文件与 `.app` 目录，open 统一 `-R`；③ 新增 `queue_action_error` 与轮询 `queue_error` 分离，重试/访达/取消错误不被成功 poll 清掉，无头 Chrome 增加「等待多次 queue_page 后错误仍可见」负向回归；④ `SECURITY.md` 同步 7 个生产命令与 `reveal_download` 边界。
- 复审追加收口（2026-12-29）：`test-macos-release-gates.sh` 移除全部裸 `[[ ]]` 断言（macOS bash 3.2 失败不触发 `set -e` 的假绿），改用显式 `if ...; then ... exit 1; fi` 断言辅助函数并对 `bash -n`/grep 检查显式传播失败；新增 `test-macos-release-gates-mutation.sh`：在隔离临时最小副本注入旧 `hdiutil-retry.sh` 退出码 bug，证明门禁以非零退出且不打印 `ALL_RELEASE_GATE_TESTS_OK`（退出 1，命中 `assertion failed: persistent Resource busy exit code`），未注入副本完整通过并打印 sentinel；`docs/ARCHITECTURE.md` 与 `website/src` 全部生产 IPC 命令数量/列表同步为 7 个（新增 `pick_cookie_file`、`reveal_download` 及边界说明），重建 `website/public` 并通过 `check-site.mjs`（12 页 / 416 内链 / 0 warning），两次构建哈希一致；未构建 DMG、未打 tag、未发布、未合并。
- 发布候选复验补丁：DMG 隔离验收夹具补齐 `/flaky-<pid>.mp4` 首次成功、第二次 404，使候选包内的失败重试路径可真实通过；生产宿主在 Tauri `ExitRequested`/`Exit` 事件中显式关闭捆绑核心，修复 macOS `⌘Q` 后核心孤儿进程；队列轮询不再于指针按住期间重建整行（最长 1 秒后自愈），修复取消/重试/访达按钮在 pointerdown 与 pointerup 间被替换导致点击丢失，`headless-smoke.mjs` 增加节点保持与恢复重建回归。最终 DMG 已复跑 11/11，并在临时安装目录实跑首启、404 解析重试、批量队列、取消、断网恢复、重复文件、访达定位和 `⌘Q` 清理；音画播放在同版功能候选上验证 1 个合成文件与 1 个获准公开样本。仍无签名/公证、未捆绑 ffmpeg，真实 rAF/长时稳定性、服务端完全停滞取消与 Windows/Linux GUI 未验证。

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
