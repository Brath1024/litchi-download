# desktop/ — Tauri 2 壳 + Rust/WASM 页面

**当前本地开发版（2027-01-02，未发布安装包）**：桌面启动即显示采集面板，包含批量采集、资源库筛选、标签/备注/采集看板、原链复制、抖音原视频跳转入口、可选本机历史与 JSON/CSV 导出；macOS 包内提供独立 `Contents/MacOS/litchi-mcp` 与 `Contents/Resources/skills/litchi-download`。已在本机构建并安装 0.5.4 未签名开发版；公开 v0.5.4 DMG 仍是较早下载器构建，不含这些改动。不提供 Gatekeeper 绕过指引；真实系统剪贴板、第三方实网批量、长时稳定性等边界见下。

历史发行候选记录（2026-12-29）：公开 v0.5.4 下载器构建的最终候选 `litchi-download-0.5.4-macos-arm64-unsigned-unnotarized.dmg`（36,831,239 bytes，SHA-256 `7a4b60648d737780790600903889672d99f182873fe28dfe27de1ccb3196e406`）通过隐藏原生 WKWebView 11/11，最终 DMG 可见前台首启/解析/下载/访达定位、批量队列、取消、断网恢复与重试、重复文件、404 解析重试、`⌘Q` 后核心清理；QuickTime 音画播放在同版功能候选上验证。该历史记录对应公开包，不代表当前开发版新增能力已发布。

- 技术栈：Tauri 2.13.1 壳 + 页面用 Rust 编译为 WASM（`wasm-bindgen 0.2.131` + `web-sys` 直接操作 DOM），**不使用 TypeScript / React**。
- 假设：架构文档首选 Leptos CSR；本次为保持依赖链最小、构建可复现，改用 `wasm-bindgen` + `web-sys` 直接构建 DOM，仍满足「页面用 Rust/WASM、不用 TS」。
- 页面只做展示与交互；解析、格式、下载、取消、任务状态全部经宿主调用 Python 统一核心 REST（`127.0.0.1` 回环），不复制业务逻辑。

## 采集资源库（开发版）

每行粘贴一个获授权的 HTTP(S) 链接，或一段用空格隔开单个链接的分享文案。点击「开始采集」或按 ⌘/Ctrl + Enter。按输入顺序去重后最多 30 条，超限整批不发送。每批使用开始时选择的 Cookie 来源，逐条解析，不自动下载。点击「停止后续」后等待已发出的请求结束，失败和未处理项留在输入框，可修正后继续，不必重跑成功项。

「资源库」按格式展示媒体和封面，每页 40 条。搜索标题、平台、作者或链接，可叠加类型和水印状态。点击作品查看来源详情和下载格式。复制筛选链接会按地址去重；导出保留所有命中行，包含其他页。JSON 保留原值，CSV 使用 UTF-8 BOM、转义引号并防护公式前缀。

在资源库、来源详情或「采集看板」点「标注」编辑标签和备注。每个来源最多 8 个标签，每个 24 字，用逗号或顿号分隔；备注最多 1000 字。相同输入链接的各格式共享标注，重新采集时保留。搜索包含标签与备注。看板按标签分列，多标签来源会在各对应列出现，未打标签的来源归入「未归类」。即使没有媒体原链也可在看板标注。复制和导出仍按匹配的资源行操作，不因多标签重复计入。JSON 的 `tags` 为数组，CSV 的标签列用中文逗号连接，两者均包含备注。

抖音来源在资源库行、采集看板卡片和来源详情提供「原视频」入口；点击后经宿主 `open_douyin_video(url)` 在默认浏览器打开抖音原视频页面（优先使用解析得到的规范作品页链接）。非抖音来源不显示该入口；打开失败时在采集状态区显示中文提示，可继续复制链接手动打开。

默认只保留本次会话。勾选「本机保留历史」后，最近 30 个来源、解析结果和标注在本机 WebView localStorage 明文保存，不含 Cookie 配置，恢复时不重新联网。原链可能带临时凭据或过期；重复采集同一来源可刷新。取消勾选删除本机历史，保留内存结果。「清空采集」同时清空记录与标注，不删除下载任务或已导出文件。

桌面向本机 `POST /v1/resolve` 显式请求 `includeMediaUrls: true`，默认请求不返回原链值。`formats[].mediaUrl` 可能是流清单、短期签名链接或依赖登录态，复制不包含 Cookie 或请求头。无水印候选是端点标记，不代表已检查画面。

## 目录

```text
desktop/
  Cargo.toml                         workspace（model / host / ui / src-tauri）
  crates/model/                      共享类型、输入校验、VirtualWindow、QueueCache、分页模型
  crates/host/                       受限回环核心客户端、QueueStore、100ms 轮询合批、错误脱敏
  crates/host/tests/loopback_core.rs 真实 Python 核心 REST + 合成媒体 fixture 端到端测试
  ui/                                Rust/WASM 页面（ui/src/lib.rs）+ 静态 HTML/CSS/boot.js
  src-tauri/                         Tauri 2 壳、9 个类型化命令、最小 capability 与 CSP
  src-tauri/src/bin/webview-headless.rs
                                     隐藏窗口原生 WKWebView 测试宿主（不 show/focus；仅测试宿主多 seed 命令，并包装 shared cancel_job_impl 与 reveal_download 记录 IPC 时刻/目标路径，不真正打开访达）
  scripts/rust-env.sh                项目隔离工具链环境
  scripts/build-ui.sh                编译 wasm32 + wasm-bindgen，产出 ui/dist
  scripts/headless-smoke.mjs         无头 Chrome + mock `__TAURI_INTERNALS__.invoke` 冒烟与 10k 虚拟列表验证
  scripts/webview-headless-verify.mjs
                                     真实 Python 核心 + 合成媒体 fixture + 隐藏 WKWebView 端到端与短程性能采样
  .toolchain/                        项目隔离的 rustup/cargo、wasm-bindgen、rustfmt（gitignored）
```

## 桥接与最小权限

- 生产宿主命令（唯一给页面的接口，Tauri IPC，**仅 9 个**）：
  - `export_resources(rows, format) -> filename`（仅 JSON/CSV，最多 20000 条、字段内容共 16 MiB。宿主生成文件名，在系统下载目录新建，不接受路径，不覆盖已有文件。隐藏测试宿主改用临时目录并读回核对。）
  - `core_health() -> HealthSummary`
  - `resolve_link(url, cookies_from_browser?, cookies_file?) -> Metadata`（调用核心 `POST /v1/resolve`，返回含 `formats` 的 metadata；两个 Cookie 参数仅在用户显式选择后传入）
  - `submit_download(url, format?, cookies_from_browser?, cookies_file?) -> Task`（`POST /v1/downloads`）
  - `cancel_job(job_id) -> Task`（`POST /v1/jobs/{id}/cancel`）
  - `queue_page(offset, limit) -> JobPage`（宿主视图缓存分页，`1..=200`，100ms 轮询核心 `GET /v1/jobs/{id}` 合批）
  - `pick_cookie_file() -> Option<String>`（仅用户点击「选择 cookie 文件…」时调起 macOS 原生文件选择器，仅返回路径；取消返回 `null`）
  - `reveal_download(job_id) -> ()`（仅接受已缓存的成功任务 ID；以 payload 输出目录为唯一可信根，manifest `outputDir` 必须一致，文件只接受目录内无 `..` 的相对普通文件，拒绝绝对路径/符号链接/目录外目标；目录目标禁止 `.app` 且统一用 `/usr/bin/open -R` 显示而不激活应用包；不启用 shell/fs 插件、不接受任意 UI 路径；未就绪/不存在/不可信/非 macOS 返回中文错误）
  - `open_douyin_video(url) -> ()`（仅接受 HTTPS 抖音域名白名单：`www.douyin.com` / `douyin.com` / `m.douyin.com` / `v.douyin.com` / `www.iesdouyin.com` / `iesdouyin.com`，要求默认端口、无凭据；经 `/usr/bin/open` 在默认浏览器打开；拒绝任意 URL 或非抖音站点；失败返回中文错误）
  - 仅测试宿主 `webview-headless.rs` 额外注册 `headless_seed_queue`（给 10k 队列性能测试写入合成任务），并用同名测试包装命令调用与生产完全相同的 `commands::cancel_job_impl`/`reveal_target_from_queue` 记录 IPC 时刻与目标路径（不真正打开访达）；生产 `litchi-desktop` 不注册 seed 命令且直接注册 `cancel_job` 与 `reveal_download`。
- 核心 URL 网络入口默认禁用：桌面是受信本机合法流程，需由人工启动核心时显式加 `--allow-network`（见下方手动运行），否则 `resolve_link` / `submit_download` 会收到 `network_disabled`；采集与 AIHOT 边界不受影响。
- 核心地址与令牌只来自宿主进程环境：`LITCHI_DESKTOP_CORE_URL`（默认 `http://127.0.0.1:8765`，仅允许 `http://127.0.0.1:<显式端口>`，拒绝路径/查询/凭据/非回环）与 `LITCHI_REST_TOKEN`（≥32 非空白字符）；令牌不进页面、不进日志、不进错误消息、不进队列，`Debug` 脱敏。
- 不安装/不启用 Tauri shell、fs、http、opener 等插件；capability 仅 `core:default` 且只绑定 `main` 窗口；`withGlobalTauri=false`，页面通过 `__TAURI_INTERNALS__.invoke` 调用上述固定命令；CSP 禁止远端资源（`default-src 'self'`，仅额外允许 `wasm-unsafe-eval`、样式内联属性、Tauri IPC）。
- 宿主核心客户端只访问固定回环 origin，禁用重定向（`redirects(0)`）；不接受任意命令、任意文件路径、任意本机目标或远端 UI；下载输出目录仍由核心服务启动参数固定。
- 取消仅针对非终态任务，终态重复取消幂等；输入在页面与宿主两侧按核心相同规则校验（URL ≤2048 且仅 http/https 无凭据/控制字符、format 白名单、job ID `[A-Za-z0-9_-]{1,64}`）。
- 窗口配置 `visible:false`、`focus:false`；生产 `run()` 在 setup 中调用 `show()`/`set_focus()` 正常显示窗口（候选 DMG 可见前台运行已验证）；隐藏测试宿主从不调用 show/focus，并在事件循环前设置 macOS `ActivationPolicy::Accessory`，无 Dock 图标/焦点抢占。

## 已实现界面行为

- 链接解析：空输入 / 非法协议 / 核心错误均显示明确错误态；成功显示标题、平台、extractor、作者、时长与格式下拉框。
- Cookie 来源（可选，默认匿名）：下拉框显式选择本机浏览器（Chrome/Safari/Edge/Firefox/Chromium/Brave/Opera/Vivaldi/Whale）或点击「选择 cookie 文件…」使用原生选择器；浏览器与文件互斥，文件仅显示 basename（不渲染完整路径），清除按钮可恢复匿名。仅在点击解析/下载时传给核心；绝不自动读取默认浏览器，也绝不进入 DOM 全文/payload/manifest/日志。`cookies_required`、`cookies_permission_denied`、`cookies_unavailable`、`invalid_cookie_source` 均有中文错误标签与可操作说明（钥匙串授权指引见核心消息）。
- 格式选择：默认「默认最佳（video+audio → mp4）」+ metadata 中每个唯一 `formatId`，标签含分辨率/扩展名/编码/大小；metadata format 的 `watermark` 字段显式追加「带水印」或「无水印候选」（抖音公开分享页 SSR 前置候选：`public-play-1080p/720p` 标 `false`，`public-playwm-*` 标 `true`）；所选格式随 `submit_download` 传给核心。抖音公开分享视频优先匿名 SSR，失败/限流/结构变化回退显式 Cookie 路径，不自动读默认浏览器。
- 下载进度与队列：任务加入后显示队列计数、状态徽章（排队中/下载中/已完成/失败/已取消）、进度条与百分比；宿主 100ms 轮询活动作业，页面活动时 120ms / 空闲时 400ms 分页刷新；若滚动/轮询期间有抓取在途，`queue_fetch_pending` 会在完成后立即补取最新可见页。
- 取消：活动行显示「取消」按钮；点击后调用 `cancel_job`，显示「取消中…」，终态后更新为「已取消」；错误显示在队列错误条。
- 空态 / 错误态：解析区空态与队列空态；解析错误、下载提交错误、队列刷新错误、核心未配置/不可用与任务失败原因均有独立可见状态。真实核心把解析 404 映射为 `download_failed`，页面标签中性显示为「解析/下载失败（download_failed）」（不改核心行为）。
- 长队列：宿主分页（每页 100，最大 200）；页面 `QueueCache` 最多缓存 16 页；`VirtualWindow` 按 64px 行高、420px 视口、4 行 overscan 只渲染可见行；滚动只请求可见页，不整表渲染。

## 构建与验证（无头，可复现）

项目隔离工具链安装（不改全局、不用 sudo；`.toolchain/` 已忽略）：

```bash
cd desktop
mkdir -p .toolchain/downloads .toolchain/rustup .toolchain/cargo
cd .toolchain/downloads
curl -fsSL -O https://static.rust-lang.org/rustup/dist/aarch64-apple-darwin/rustup-init
curl -fsSL -O https://static.rust-lang.org/rustup/dist/aarch64-apple-darwin/rustup-init.sha256
shasum -a 256 -c rustup-init.sha256 && chmod +x rustup-init
RUSTUP_HOME=../rustup CARGO_HOME=../cargo ./rustup-init -y --no-modify-path --profile minimal --default-toolchain stable --target wasm32-unknown-unknown
# wasm-bindgen CLI 与 Cargo.lock 中 wasm-bindgen 版本一致（0.2.131，官方 GitHub Release）
curl -fsSL -O https://github.com/rustwasm/wasm-bindgen/releases/download/0.2.131/wasm-bindgen-0.2.131-aarch64-apple-darwin.tar.gz
tar -xzf wasm-bindgen-0.2.131-aarch64-apple-darwin.tar.gz
cp wasm-bindgen-0.2.131-aarch64-apple-darwin/wasm-bindgen ../cargo/bin/wasm-bindgen
# rustfmt 组件（隔离工具链内）
RUSTUP_HOME=../rustup CARGO_HOME=../cargo ../cargo/bin/rustup component add rustfmt
```

构建与回归（在 `desktop/` 下执行）：

```bash
source scripts/rust-env.sh
cargo fmt --all -- --check
cargo test -p litchi-desktop-model -p litchi-desktop-host
PATH="$HOME/.local/bin:$PATH" cargo test -p litchi-desktop-host --test loopback_core -- --nocapture
cargo test -p litchi-desktop-model --release perf_ -- --nocapture
./scripts/build-ui.sh
cargo build -p litchi-desktop-shell              # 含 litchi-desktop 与 webview-headless
cargo build --release --bin litchi-desktop       # release 可执行文件（无 bundle/签名）
node scripts/headless-smoke.mjs                  # 无头 Chrome + mock IPC（辅助回归，不替代原生 WebView）
node scripts/webview-headless-verify.mjs         # 隐藏原生 WKWebView + 真实核心 + 合成媒体 + 短程采样
LITCHI_WEBVIEW_FULL_RUNS=10 node scripts/webview-headless-verify.mjs  # 取消/下载等重复采样（样本数由脚本输出）
```

### 基础验证证据（2026-12-28，Apple Silicon macOS，rustc/cargo 1.101.0）

| 检查 | 结果 |
|---|---|
| 工具链 | 从 `static.rust-lang.org` 下载官方 `rustup-init` 并经 SHA-256 校验；安装到 `desktop/.toolchain/`（rustc/cargo 1.101.0，target `aarch64-apple-darwin` + `wasm32-unknown-unknown`，rustfmt 1.12.0，无全局修改） |
| model/host 单测与集成 | model `5` + host 单测 `2` + 真实核心 `loopback_core` `1` 通过（真实 `python -m litchi_download serve --enable --allow-network --port 0` + ffmpeg 合成 `clip.mp4` 回环 fixture：错误令牌 `unauthorized`、解析、格式选择、下载 manifest 文件字节一致、慢源进度/取消/幂等/`not_found`、分页） |
| 格式 | `cargo fmt --all -- --check` 通过 |
| WASM 构建 | `ui/dist/app_bg.wasm` 283 KB、`app.js` 33 KB 及静态 HTML/CSS/boot.js |
| Tauri 壳构建 | debug 二进制 `desktop/target/debug/litchi-desktop`（31 MB）、测试宿主 `webview-headless`（32 MB）；release `desktop/target/release/litchi-desktop`（6.0 MB，arm64 Mach-O）；均未打开可见窗口 |
| 无头 Chrome 冒烟 | 真实 `ui/dist` + 严格 CSP + mock `__TAURI_INTERNALS__.invoke`：空态/错误态、解析/格式、提交/进度/取消/终态、10k 队列（顶部 11 行、滚动 15 行、约 11ms）通过 |
| 10k 队列模型基准（release） | `virtual_window` p50 0ns / p95 42ns / p99 42ns（20,000 次采样）；10k 任务 JSON 序列化 4.26ms / 反序列化 5.12ms（3,107,781 字节）；100 页填充 3.51ms |

### 隐藏原生 WKWebView 真实验证（2026-12-28）

方法：`src-tauri/src/bin/webview-headless.rs` 使用与生产相同的 Tauri 2 context/capability/CSP/9 个生产命令（仅测试宿主多 1 个 seed 命令，并用同名包装调用 shared `cancel_job_impl` 记录 IPC 时刻、用 `reveal_download` 测试包装记录目标路径而不打开访达、用 `open_douyin_video` 测试包装校验抖音域名而不打开浏览器），窗口 `visible:false`、`focus:false`，事件循环前设置 `ActivationPolicy::Accessory`，**从未调用 show/focus**；`scripts/webview-headless-verify.mjs` 启动真实 Python 核心 REST（随机令牌、端口 0）与 ffmpeg 合成 `clip.mp4`/`slow.mp4` 本机回环 fixture，通过 `WebviewWindow::eval_with_callback` 驱动真实打包的 Rust/WASM 页面，真实 WKWebView → 真实 Tauri IPC → Rust 宿主 → 真实 Python 核心。0.5.3 历史运行 `startup` 3 次 + `full` 10 次（`LITCHI_WEBVIEW_FULL_RUNS=10`）全部 `ok:true`；0.5.4 分支运行 `startup` 3 次 + `full` 3 次全部 `ok:true`（覆盖见下）。

真实路径覆盖（3/3 轮通过）：

- 页面加载：`href=tauri://localhost/`、`readyState=complete`、`hasTauri=true`；WASM 页面经真实 IPC 调 `core_health` 后显示「核心已连接 · v0.5.4」（0.5.3 历史为 v0.5.1/v0.5.3）。
- 错误路径（0.5.4）：空输入 / `ftp://` → 「链接格式无效：请输入以 http:// 或 https:// 开头的完整公开链接，且不要包含账号密码。」；真实核心解析 404 → 「目标内容不存在、已删除或当前不可访问（HTTP 404）。请检查链接是否仍能在浏览器打开。」（不显示 `download_failed` 或英文 yt-dlp 原文），显示「重试解析」按钮，meta 卡片保持隐藏。
- 解析/格式：真实解析 `clip.mp4` 得标题 `clip`、格式下拉 `[""(默认), "mp4"]`；提交后立即观察到 `resolve-progress` 可见、`resolve-empty` 隐藏、解析按钮禁用并显示「解析中…」。
- 下载与保存位置：真实核心 + yt-dlp + ffmpeg 合成媒体成功，行状态「已完成」、显示「已保存 1 个文件 · …/downloads/<jobId>」，无取消按钮；成功行出现「在访达中显示」按钮，点击后经真实 IPC 记录目标为实际保存的 `clip [clip].mp4` 文件路径并显示「已在访达中显示保存位置。」（隐藏宿主不真正打开访达）。
- 失败与重试：fixture `/flaky-<pid>.mp4` 首次解析成功、下载返回 404 → 行显示中文「目标内容不存在…」且含「重试下载」按钮；点击后不重新解析、沿用原 URL 与格式重新提交，重试任务成功并显示「已保存 1 个文件」，失败行仍可再次重试。
- 进度/取消：真实解析并下载 `slow.mp4`，观察到多个进度刷新；点击取消后行终态「已取消」、取消按钮消失、已有成功行仍为「已完成」。
- 10k 队列：测试 seed 10k 后队列 `10002`；顶部仅 11 个 `.queue-row`、spacer `640128px`；5 个滚动目标均仅 15 行且首尾索引正确（如 4996–5010）、0 占位。

短程性能采样（item 164 修复后：10 次 `full` + 3 次 `startup`，本机隐藏 WKWebView；原始样本见脚本输出）：

| 指标 | 采样结果（n / min / p50 / p95 / max） | 说明 |
|---|---|---|
| 启动到健康可交互（startup-only，3 次） | 481.8 / 491.5 / 527.7 / 527.7 ms；进程 wall 505–547 ms | 冷启动有波动（多轮样本约 0.49–1.78s），受 WebKit 冷启动影响 |
| 启动到健康可交互（full 轮内，10 次） | 434.3 / 462.1 / 777.0 / 777.0 ms | 同进程内测量 |
| 下载完成（合成 clip，10 次） | 159 / 196 / 306 / 306 ms | 点击下载到 DOM「已完成」，含真实核心下载 |
| 页面 IPC `core_health` 往返（200 次） | 2 / 3 / 5 / 13 ms | 真实 WKWebView invoke → Tauri → Python 核心 HTTP → 返回 |
| 进度刷新 DOM 间隔（slow，30 个间隔） | 124 / 128 / 345 / 350 ms | MutationObserver 记录百分比变化时刻；受核心进度回调/宿主 100ms 轮询/页面 120ms 刷新影响 |
| 取消点击→DOM「已取消」（10 次） | **101 / 119 / 247 / 247 ms** | **≤300ms 目标达成**（隐藏短程；样本 [119,125,123,126,118,116,109,247,102,101]；不代表前台/停滞服务器） |
| 分页加载（5 目标×10 轮，50 次） | 7 / 9 / 14 / 15 ms | scroll 到可见页加载完成（MutationObserver） |
| 已加载页同步滚动处理+DOM 重建（100 次） | 0 / 1 / 1 / 2 ms | 仅同步 JS 处理器与虚拟列表重建耗时，**不是**帧时间 |
| 真实 rAF 帧时间 | **未测**：10 轮 rAF 回调均为 0 帧 | 隐藏/未显示 WKWebView 被 WebKit 挂起 rAF；无法无头测帧时间，不用 Chrome 或其它值替代 |
| 主进程 RSS（`ps rss`，10 次） | ready 98304–105904 KB；10k 后 112320–127440 KB；结束 99776–126960 KB | **仅 Tauri 应用主进程**，不含 macOS WebKit WebContent XPC 进程内存；差值受回收/分配波动影响 |
| 隐藏视图 `setTimeout(0)` 探针（20 次） | 0–2 ms | 改用 MutationObserver 后测量期间定时器未明显钳制；仍不能代表前台渲染 |
| 其它隐藏平台事实 | `paging_raf` 0 帧；隐藏视图无 Dock/焦点 | 真实前台可见窗口的合成、输入法、无障碍、真实帧率未测 |

### item 164 取消响应优化（2026-12-28 续）

- **修复前基线拆分**（隐藏原生 WKWebView，`slow.mp4`，3 轮）：点击→`cancel_job` IPC 返回仅 **1.2–1.4ms** 且结果仍是 `running`（请求已接受、**不是终态**）；点击→**核心真实 `canceled` 终态 690–701ms**；核心终态→宿主缓存更新 48–84ms；宿主缓存→DOM「已取消」71–105ms；点击→DOM **845–852ms**。
- **根因**：核心协作取消只在 yt-dlp `progress_hook` 检查取消标志；yt-dlp HTTP 下载器默认 `buffersize=1024` 且启用 `best_block_size` 自适应放大读缓冲（突发/受限流下可涨到很大），进度回调要等下一个大块填满，核心取消终态因此延迟约 0.7s。桌面侧轮询只占 ~0.12–0.19s，不是主因。
- **最小修复**：`core/src/litchi_download/downloader.py` 的 yt-dlp 选项固定 `"buffersize": 8192`、`"noresizebuffer": True`（小固定读块提高协作取消检查频率；不改取消语义、不把请求已接受当终态）。
- **修复后 10 轮结果**：点击→DOM **101–247ms**（p50 119 / p95 247）；`cancel_job` IPC 返回 0.59–1.38ms 且 10/10 仍为 `running`；核心真实终态 17.2–72.6ms（p50 43.5 / p95 72.6）；核心终态→宿主缓存 0.0–102.7ms（p50 22.3）；宿主缓存→DOM 42.8–92.8ms（p50 58.1）；最慢样本 247ms = 核心 51.5 + 宿主缓存 102.7 + DOM 92.8ms 尾部叠加，仍 ≤300ms。每轮 DOM 均未早于核心终态出现「已取消」；重复取消（终态再调 `cancel_job`）10/10 返回 `canceled`；解析/格式/真实下载/404 失败路径 10/10 通过。
- **剩余边界**：若服务端完全停止发送数据，协作取消仍要等下一次读返回或 `socket_timeout`（15s）触发，该停顿场景未测、不保证 ≤300ms；隐藏短程样本不代表前台可见窗口/长时稳定性，也未验证 ≥100KB/s 以外网络条件与吞吐影响。

### 打包配置与产物检查（未签名/未发布）

- `src-tauri/tauri.conf.json`：`bundle.active=false`、`targets="all"`、`icon=[]`；`productName=litchi-download`、`version=0.5.1`、`identifier=com.brath.litchidownload`、`frontendDist=../ui/dist`（存在）、CSP 严格本地。
- 图标：仅有运行时 `src-tauri/icons/icon.png`（460B，本地生成 128×128）；**无** `.icns`/`.ico`/多尺寸图标，`bundle.icon` 为空，打包前需补齐。
- 产物：`desktop/target/release/litchi-desktop`（6.0 MB）为可执行文件；`find target` 无 `.app` / `.dmg` / `.pkg` / `.msi` / `.deb` 安装包；Tauri bundle 未启用。
- 签名/公证/更新：无 `signingIdentity` / `notarize` / entitlements / 证书 / 更新配置；本轮未做签名、公证、打包发布或 Release。
- 依赖边界：`src-tauri/Cargo.toml` 无 `tauri-plugin-*`（shell/fs/http/opener 等）；capability 仅 `core:default` + `main`；无远端 URL。

## macOS 安装包（unsigned/unnotarized macOS arm64 DMG 技术预览，v0.5.4 待合并/未发布）

- **定位**：`v0.5.0` 已发布为 GitHub prerelease（unsigned/unnotarized `.pkg`，附件与 Release 保留不覆盖）。按业主最新要求，本次改为 **DMG** 并准备 `v0.5.1`；仍明确标注 `unsigned` / `unnotarized`、仅支持 macOS 11.0+ Apple Silicon、系统可能阻止运行，**不提供任何绕过 Gatekeeper 的指引**；签名/公证路径保留在 [`docs/macos-release-signing.md`](../docs/macos-release-signing.md) 作为未来可选方案（实际签名路径 NOT RUN）。
- **构建模式**：`./desktop/scripts/build-macos-installer.sh --unsigned-prerelease` 构建本预览 DMG（无需凭据/Secrets，输出 `litchi-download-0.5.1-macos-arm64-unsigned-unnotarized.dmg` + `SHA256SUMS.txt`，自动运行 `verify-macos-prerelease.sh`，以 `hdiutil` 生成只含 `litchi-download.app` 的只读压缩 DMG）；`--stage-only` 仅产 staged `.app`；默认无参数路径保留 fail-closed 签名发布构建。
- **0.5.4 最终候选**（2026-12-29）：`litchi-download-0.5.4-macos-arm64-unsigned-unnotarized.dmg`，**36,831,239 bytes**，SHA-256 `7a4b60648d737780790600903889672d99f182873fe28dfe27de1ccb3196e406`；`verify-macos-package.mjs` `ok:true` 11/11（隐藏启动 1073.28ms、下载 123ms、取消 233ms、`/flaky-<pid>.mp4` 失败后重试成功、无残留核心）；同版隐藏 WKWebView 3/3（启动 p50 542.7ms、下载 217–376ms、取消 124–235ms）。最终 DMG 从只读挂载复制到临时目录隔离启动，实跑可见首启、404 解析重试、解析/下载、访达定位、批量队列、取消、断网恢复/重试、重复文件与 `⌘Q` 清理；未替换 `/Applications`，未绕 Gatekeeper。证据与截图见 [`docs/evidence/v0.5.4-candidate/REPORT.md`](../docs/evidence/v0.5.4-candidate/REPORT.md)。
- **预览构建与无头验收（v0.5.1 历史，Apple Silicon / macOS 27.3，2026-12-28）**：产物 `litchi-download-0.5.1-macos-arm64-unsigned-unnotarized.dmg`，**37,330,306 bytes**，SHA-256 `d26984f1070f445152502f91c17a49374eef72b34a76dc0059f93dad553bca01`；`verify-macos-prerelease.sh` 通过（`media=dmg`、SHA-256、`hdiutil verify`、只读无浏览挂载、无公证票券、`signed=false`/`notarized=false`/`stapled=false`、挂载 app 的 `bundle_check_ok macho=4 arch=arm64 minos<=11.0 deps=system-only`、许可证清单检查）；隐藏原生 WKWebView 11/11 通过：健康「核心已连接 · v0.5.1」、解析 `clip.mp4` options `["", "mp4"]`、合成媒体下载成功、manifest SHA-256 与 4,184 B 合成 clip 一致（`d88c185d140fc490ec0c96998be1357634dfc0bed06d8f787919ae496efeef30`）、`ffmpeg.available=false`、取消→DOM 244ms、启动就绪 1222.3ms、下载 220ms、无残留进程；无窗口、验证阶段无 `/Applications` 安装。`v0.5.0` 的历史 pkg 构建与公开下载记录保留在 `docs/RELEASE-CHECKLIST.md` §10–§13。
- **捆绑内容**：`Contents/MacOS/litchi-desktop`（release arm64，Tauri 2 壳，资源内嵌 Rust/WASM 页面）；`Contents/Resources/python/`（uv 的 CPython 3.12.16 arm64 运行时，裁剪 Tk/pip/venv/headers/idlelib/ensurepip/libpython dylib 等，保留 stdlib + OpenSSL/sqlite/ctypes）；`Resources/site-packages/yt_dlp`（固定 `yt-dlp==2026.12.12`）；`Resources/core/src/litchi_download`、`Resources/core/plugins`、`Resources/contracts/openapi.json`；`Resources/licenses/`（项目 `LICENSE`/`NOTICE`、CPython `LICENSE.txt`、yt-dlp `UNLICENSE`、`Rust-Cargo.lock.txt`、`Rust-dependencies.txt` 及 crate 随包提供的许可证文件）。
- **自动启动捆绑核心**（`src-tauri/src/core_runtime.rs`）：当进程环境未显式设置 `LITCHI_REST_TOKEN`，且可执行文件位于 `<App>.app/Contents/MacOS/` 布局并发现上述 `Resources` 时，生成 64 位十六进制随机令牌，用捆绑 Python 以 `-B -s -m litchi_download serve --enable --allow-network --port 0` 启动仅回环的 REST 核心（`LITCHI_REST_TOKEN` 只经子进程环境传入，不写入命令行/日志/页面）；读取 ready JSON 确认 `event=ready`、`service=litchi-rest`、`host=127.0.0.1`、端口非 0；退出时 supervisor 终止子进程。显式设置 `LITCHI_REST_TOKEN` 时仍走原手动/环境配置路径（行为不变）。输出目录保持核心默认 `~/Downloads/litchi-download`（验证时用 `LITCHI_DOWNLOAD_OUTPUT_DIR` 隔离到临时目录）。
- **验证方法**：`node scripts/verify-macos-package.mjs [dmg|pkg|staged-app]`：对 `.dmg` 用 `hdiutil attach -nobrowse -readonly -mountpoint <tmp>` 只读无浏览挂载（或对 `.pkg` 用 `pkgutil --expand-full` 解包、或直接输入 staged `.app`），**验证阶段不安装到 `/Applications`**，检查 Info.plist/架构/捆绑布局/签名与 Gatekeeper 状态；将同提交构建的 release `webview-headless` 隐藏测试宿主复制到临时解包 `.app/Contents/MacOS/`，用与生产相同的 `AppState` 自动启动逻辑、同一套 UI/5 个生产 IPC 命令，以 `PATH=/usr/bin:/bin`、临时 `HOME`/`TMPDIR`/输出/状态目录运行（不 show/focus、ActivationPolicy=Accessory）；验证仅使用 ffmpeg 在临时目录生成的 `clip.mp4`/`slow.mp4` 本机回环合成媒体，退出时卸载临时挂载。
- **本机验证命令与结果（unsigned 预览）**：
  - `./desktop/scripts/build-macos-installer.sh --unsigned-prerelease` → 输出上述 DMG 与 `SHA256SUMS.txt`；`./desktop/scripts/verify-macos-prerelease.sh <dmg> SHA256SUMS.txt 0.5.1` → `prerelease_verification_ok media=dmg ... signed=false notarized=false stapled=false unsigned_unnotarized_label=true bundle_checked=true license_manifest_checked=true`。
  - `LITCHI_EXPECTED_VERSION=0.5.1 node desktop/scripts/verify-macos-package.mjs <dmg>` → `ok:true`，11 项 checks 全 true（首启健康、解析、合成下载、manifest SHA-256 一致、取消/错误、ffmpeg 未捆绑且单文件下载不需要、无残留进程）；所有测试仅使用临时生成的合成媒体，未复制/发布受保护媒体。
- **支持范围**：仅 macOS 11.0+ **arm64（Apple Silicon）**（`Info.plist` `LSMinimumSystemVersion=11.0`，主二进制与 Python 运行时 `LC_BUILD_VERSION minos 11.0`、Mach-O arm64）；无 x86_64 / universal，无 Windows / Linux 安装包。
- **签名与公证状态（本预览明确未签名/未公证，不作为本次门槛）**：DMG 与挂载内 `.app` 均无公证票券/无 staple；app 主二进制仅为链接器 ad-hoc 签名（`Signature=adhoc`、`TeamIdentifier=not set`、`Info.plist=not bound`），`codesign --verify --deep --strict` 退出 1，`spctl --assess --type execute` 退出 1（Gatekeeper 拒绝）；`v0.5.0` pkg 为 `Status: no signature`。**未弱化 Gatekeeper、未移除 quarantine、不提供绕过 Gatekeeper 指引**；发布页与文件名必须保留 `unsigned-unnotarized` 标注。未来如需正式签名发布，按 `docs/macos-release-signing.md` 配置 Developer ID/公证凭据即可，本机实际签名路径 NOT RUN。
- **许可核查（再分发文本已补齐）**：项目 Apache-2.0；捆绑 CPython PSF-2.0（并随包 python-build-standalone `20261026` 的 22 个上游许可文件含 CPython/OpenSSL 3/SQLite/expat/libffi 等 + `python-licenses.rst`，来源资产/哈希见 `PROVENANCE.md`）；yt-dlp 2026.12.12 Unlicense（`METADATA` 确认 `License-Expression: Unlicense`、`--no-deps` 未安装任何可选依赖，UNLICENSE 原文随包）；Rust macOS 218 个外部 crate（`Rust-dependencies.txt` 221 行含 3 个本地 workspace crate）无 GPL/AGPL/LGPL，MPL-2.0 5 个（cssparser/cssparser-macros/dtoa-short/option-ext/selectors）；**218/218 个外部 crate 均已在包内 `Resources/licenses/rust-dependencies/<name>-<version>/` 带有非空许可文本**：205 个归档自带文件 + `plist` 归档的 `LICENCE`（修正大小写匹配）+ 从固定上游 commit 补齐的 alloc-stdlib、objc2 系列（`LICENSE.md`）与 selectors（Mozilla 官方 MPL-2.0 原文）；`PROVENANCE.md` 记录每个文件的固定上游 URL 与 SHA-256，`SOURCE-OFFERS.md` 列出 5 个 MPL-2.0 crate 的 crates.io 源码归档 URL、上游 commit 与 Cargo.lock 校验和；`check-macos-bundle.sh` 强制每个外部 crate 有许可文本、无 GPL/AGPL/LGPL。上游 objc2 `LICENSE.md` 原文保留其 Apple SDK 衍生作品许可不确定性提示（非缺失许可文本，建议法务知悉）。`res-downloader` 仍仅只读参考未复用；`ffmpeg`/`ffprobe` 未捆绑（多流合并需用户自备）。已更新根 `NOTICE`。
- **未验证 / 限制（v0.5.1 历史）**：当时未执行可见前台窗口或生产 `litchi-desktop` 的可见首次启动（按无弹窗约束；隐藏测试宿主验证了同一 `AppState` 自动启动捆绑核心、同一页面与同一生产命令）；验证阶段未真实挂载后双击/复制到 `/Applications`；发布后按业主本次明确授权安装到 `/Applications/litchi-download.app`（仅该应用名，先检查同名；若同名先询问），不绕过 Gatekeeper、不装全局依赖；未签名/未公证；无 `.icns` 图标（通用图标）；无自动更新；第三方真实平台未验证；可见窗口 rAF/长时稳定性等既有边界不变。
- **发布流程（v0.5.1 DMG，待 PR 合并/未打 tag/未发布）**：① 总监合并 `Brath1024/macos-dmg-0.5.1` PR 到 `main`（不改动已发布 `v0.5.0` tag/Release）；② 从合并后的准确 `main` SHA 核对 CI/构建/哈希后，推送唯一匹配的 `v0.5.1` tag；③ `.github/workflows/release.yml` 触发 `gate`（版本/tag、tag 提交已合并 main、已发布 Release 幂等跳过、遗留 draft 失败）→ `ci` → `build-macos`（arm64 runner，默认回退 `macos-15`；不需要任何 Secrets；`--unsigned-prerelease` 构建 DMG + `verify-macos-prerelease.sh` 挂载/SHA/许可校验 + 隐藏 WKWebView 对 DMG 内 `.app` 的合成媒体验收；上传 `.dmg` + `SHA256SUMS.txt`）→ `verify-macos-artifact`（下载 artifact 复核 SHA-256/unsigned-unnotarized 标签/挂载 bundle 兼容/许可证）→ `release`（校验后创建 `--draft --prerelease` Release 带附件，下载 draft 附件复核 SHA-256 与字节一致后公开为 GitHub prerelease；失败自动删 draft；避免源码版抢发或重复发布）；④ 发布后由负责人以公开下载的 DMG 与远端 `SHA256SUMS.txt` 核对 SHA-256，再将经同样核验的 DMG 内 `.app` 安装到 `/Applications/litchi-download.app` 并核对本地完整性/文件/SHA。在此之前**不打 tag、不创建 Release、不上传安装包、不改已有 tag/Release、不配置签名 Secrets**。

## 未验证 / 限制

- **可见前台已验证、长时性能仍未验证**：最终候选 DMG 已跑可见首启与主路径；真实 rAF 帧时间、输入法、无障碍、Dock/菜单和长时稳定性仍未测。
- **隐藏视图平台限制**：隐藏 WKWebView 的 `requestAnimationFrame` 被挂起（10 轮 0 帧），因此**真实帧时间未测**；隐藏窗口的定时器/渲染可能与前台不同；取消 101–247ms 与进度刷新 124–350ms 是隐藏短程结果，需前台复测。
- **长时运行边界未测**：4 小时/50,000 次事件内存增长、空闲 5 分钟内存/CPU（≤2%）、长时间隐藏后 WebKit 挂起/恢复、多任务长时间稳定性、真实 10k 队列加载内存增量验收（≤50MB）均未测。
- **RSS 范围**：只采样主进程 RSS，不含 WebKit WebContent XPC 内存；总内存占用未测。
- **真实第三方平台**：自动化回归只使用合成 `clip.mp4` / `slow.mp4` 本机回环 fixture；另用业主提供的 1 条公开视频匿名验证 DouyinPublicSSR 下载与音画，未使用账号或 Cookie，临时媒体已删除，未验证其他作品或其他平台。
- **打包/平台**：`v0.5.0` unsigned/unnotarized macOS arm64 `.pkg` prerelease 已发布并验证；`v0.5.4` DMG 候选已本机验证（待合并/未发布），仍无签名/公证；默认签名构建路径保留但 NOT RUN；Release 工作流按 tag 经 gate+CI+unsigned DMG 构建/挂载验收/隐藏验收+独立 verify→draft prerelease 附件校验→公开，不要求 Secrets；PR CI 的 Linux desktop job 与 Go/Python tests 已多次通过，macOS 隐藏 WKWebView 与打包未纳入 PR CI；Windows 与 Linux 桌面 GUI 运行未验证。
- **取消剩余边界**：最终 DMG 可见前台点击已能进入「已取消」，并向 `⌘Q` 清理完成；自有合成慢源隐藏回归 124–235ms（n=3）。服务端完全停滞无新数据时协作取消依赖下一次读/socket_timeout（15s），该场景仍未测；长时稳定性仍未验证。

## 手动运行（需先启动核心，注意会打开应用窗口）

`tauri.conf.json` 中窗口初始隐藏，生产 `run()` 在 setup 中调用 `show()`/`set_focus()` 显示；隐藏测试宿主不调用 show。

```bash
cd core
PYTHONPATH=src LITCHI_REST_TOKEN='<至少32字符的随机令牌>' \
  .venv/bin/python -m litchi_download serve --enable --allow-network --port 8765 --output-dir "$PWD/../downloads"
# 另开终端
cd desktop
LITCHI_REST_TOKEN='<同一令牌>' \
  ./target/release/litchi-desktop
```

在开发树中未设置 `LITCHI_REST_TOKEN` 时应用仍可启动，页面会显示「核心未配置」错误态，不会发起网络请求；在未签名安装包候选的 `.app` 内且未设置该环境变量时则自动启动捆绑核心（见「macOS 安装包候选」）。
