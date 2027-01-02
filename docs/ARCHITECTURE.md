# litchi-download 架构设计（P6 + 桌面端 + 安全加固修订）

**开发版增量（2027-01-02）**：下文为历史快照，当前开发版状态以 README、项目总结与开发日志为准。桌面启动即显示采集面板（资源库 / 采集看板 / 来源详情与下载），支持批量采集（最多 30 个来源、按序去重、停止后续保留失败和未处理项）、资源筛选、原链复制（含无水印候选筛选）、按来源保存标签/备注与看板分组、抖音原视频跳转入口、可选本机历史（默认关闭）及 JSON/CSV 导出；资源库由 Rust/WASM 维护最近 30 个来源，WebView 负责历史、筛选与分页。新增第 9 个 IPC 命令 `open_douyin_video(url)`，仅接受 HTTPS 抖音域名白名单（默认端口、无凭据），经 `/usr/bin/open` 在默认浏览器打开原视频页面；第 8 个 `export_resources(rows, format)` 宿主限定为系统下载目录内新建 JSON/CSV（不接受页面路径、不覆盖已有文件）。`/v1/resolve` 与 MCP `resolve_url` 支持 `includeMediaUrls`（默认 `false`，开启后原链可能含临时凭据）；metadata 增加 `statistics`（views/likes/comments/shares/favorites，缺失为 `null`）；MCP 返回 `structuredContent`，`health.mcp.networkEnabled` 反映 `--allow-network`。macOS 包内提供独立 `Contents/MacOS/litchi-mcp` 与 `Contents/Resources/skills/litchi-download`，不依赖桌面窗口；不改变 Go 回环采集范围。公开 v0.5.4 安装包不含这些开发版改动。详见[桌面说明](../desktop/README.md)。

- 日期：2026-12-28（P0/P1 已验收；P2/P3/P4/P5 交付；P6 发布准备；桌面端 Tauri 2 壳 + Rust/WASM 页面已实现，并完成隐藏窗口原生 WKWebView 真实验证与短程性能采样；随后完成一轮安全加固修订）
- 阶段：技术预览（候选分支 `preview/technical-preview-0.5.0` / 草稿 PR #1，CI `test` + `desktop` 已通过；未合并、未打 tag、未发布、未改仓库设置）。功能范围：统一核心操作 + CLI / stdio MCP / 仅回环 REST + OpenAPI 三种薄适配器 + AIHOT 推送客户端 + Tauri 2 壳 / Rust/WASM 桌面前端（链接解析、格式选择、下载进度与队列取消、空态/错误、分页 + 虚拟列表；**已用隐藏窗口原生 WKWebView 验证真实 IPC/页面加载/交互与短程采样；可见前台窗口、真实 rAF 帧时间、长时稳定性与打包签名未测**）；采集仍为 P3 的 headless Go 回环固定上游受限反向代理，**仅支持用户主动开启、显式配置的本机自有 HTTP 测试源**；**不含外部目标/通用转发/CONNECT/HTTPS 解密/CA/系统代理修改**；AIHOT 只做推送客户端，不改 AIHOT
- 许可：Apache-2.0（详见 `LICENSE`、`NOTICE`）

## 1. 边界与合规红线（先于功能）

P0 与 P1 及未来所有阶段共同遵守：

- **不实现嗅探**、**不复制上游核心代码**（yt-dlp 只作为外部依赖安装调用，res-downloader 仅作只读调研，见 `docs/调研-上游对比与平台覆盖-2026-12-27.md`）、**不拦截第三方 TLS**、**不绕过 DRM / 付费墙 / 验证码 / 风控**。
- 未来的本地采集能力只在**自有环境或明确授权环境**中、且由**用户主动开启**时运行；默认关闭。禁止安装 CA 证书、禁止修改系统代理、禁止抓取第三方 TLS 流量。
- 不内置账号与 Cookie，不读取浏览器 Cookie；P1 的第三方平台探测只做匿名公开页访问，且**只有 robots.txt 明确允许探测 User-Agent 时才请求页面**，否则跳过并如实记录。
- P1 不下载任何第三方媒体（版权媒体一律不下载）；下载与 ffmpeg 实测只使用**自制合成媒体 / 本地 fixtures**。
- 不安装 CA；不弹窗（全部无头、CLI/测试验证）；不改 `litchi-aihot`；不触发任何推送、tag 或 Release；不推送远端。
- 研究材料与上游代码仅在 `reference/`（已 gitignore）或本机只读目录中查看，不入库、不作为运行时依赖。
- P3 本地采集边界：Go 采集服务默认禁用，必须 `--enable` + 显式回环 `--upstream` + 会话令牌（`LITCHI_CAPTURE_TOKEN`）才启动；控制端口与数据端口都只绑定 `127.0.0.1`；数据面是固定上游的受限反向代理，只接受 `GET`，拒绝非配置上游、CONNECT、路径穿越，不跟随重定向；不生成/安装 CA、不改系统代理、不做 HTTPS 解密；不转发客户端 Cookie/Authorization 等敏感头，不记录查询参数；按响应 Content-Type 分类，限制单资源/总字节/资源数/并发；验证仅使用自制合成媒体与本地回环测试源，不连接任何平台账号或第三方媒体。
- P4 适配器边界：stdio MCP 无网络监听、由客户端显式拉起，只暴露固定工具并校验 `additionalProperties: false`；REST 服务器默认关闭，必须显式 `--enable --port` 与 `LITCHI_REST_TOKEN`（≥32 字符），只绑定 `127.0.0.1`，校验 `Host`/`Origin` 并要求 Bearer 鉴权；三种入口复用同一核心操作，不接受任意命令、任意文件路径（输出根目录由服务启动参数/环境变量决定，作业 ID 不接受路径）。**安全加固**：由于 yt-dlp 出站请求无法在应用层可靠约束，MCP/REST 的 URL 解析/格式/下载入口默认禁用（`network_disabled`），只允许操作者显式 `--allow-network` 为受信本机/桌面流程开启，不使用主机名黑名单等字符串过滤冒充出站约束；MCP/REST 采集入口不接受调用方传入上游，只读操作者配置的 `LITCHI_CAPTURE_UPSTREAM`（回环 `http://host:port`），未配置即拒绝。
- P5 AIHOT 推送边界：仅推送客户端，目的地由本机环境 `LITCHI_AIHOT_BASE_URL` 固定配置、令牌仅来自 `LITCHI_AIHOT_INGEST_TOKEN`（≥16 非空白字符），不进入命令行/MCP/Python API 参数、持久队列、日志或响应；请求不跟随任何重定向；Agent 不能选择目的地或覆盖固定 `sourceId/sourceName=litchi-download`；**安全加固**：MCP `push_to_aihot` 强制仅 dry-run（`dryRun=false` 返回 `aihot_dry_run_only`），实推只保留显式 CLI 人工 `--send`（及显式 Python API `dry_run=False`）且本机环境已配置；每批 ≤50、单次 ≤500；默认 ≤10 请求/分钟（重试计入）并有界处理 429/5xx/连接失败；本地队列位于按用户隔离的 `LITCHI_DOWNLOAD_STATE_DIR` 下 `aihot-queue.json`（`0600`，原子写入、`O_NOFOLLOW` 读取、拒绝符号链接/非本人/相对路径目录），独占文件锁拒绝并发写（`queue_busy`）；未知提交状态不自动重放；不读取/打印真实 token，不向真实 AIHOT 发写请求验证，不改 AIHOT 代码/`.env`/信源/数据库；`external` 信源默认不公开，需管理员在 AIHOT 后台改为 `editorial`。

## 2. 总体架构

```text
┌──────────────────────────────┐
│ Rust 桌面 UI (desktop/)      │  已实现：Tauri 2 壳 + Rust/WASM 页面（无头构建/测试）
│ Tauri 2 壳 + Rust/WASM 页面  │  页面用 Rust（wasm-bindgen/web-sys → WASM），不用 TypeScript
└──────────────┬───────────────┘
               │ 本地回环 HTTP/JSON（复用统一接口，不复制业务逻辑）
┌──────────────────────────────┐
│ 适配器（P4/P5）              │  CLI / stdio MCP / 仅回环 REST + OpenAPI
│  ├─ CLI (cli.py)             │  version/capabilities/health/platforms/formats/
│  ├─ stdio MCP (mcp_server)   │  resolve/download/normalize/sniff/aihot/mcp/serve
│  └─ REST (rest_server.py)    │  固定工具/路由，统一输入校验与错误信封
└──────────────┬───────────────┘
               │ 全部调用同一套核心操作（不复制业务逻辑）
┌──────────────▼───────────────┐
│ Python 统一核心 (core/)      │  业务模型 / 校验 / 路由 / 任务编排 / 输出契约
│  ├─ operations.py            │  resolve_url/list_formats/download/job_status/
│  │                           │  cancel_job/platform_matrix/sniff_*/aihot_push/health
│  ├─ aihot.py (P5)            │  AIHOT 固定映射/分批/限流/有界重试/本地队列
│  ├─ yt-dlp 外部依赖封装      │  resolver / downloader / metadata / manifest
│  ├─ 平台登记与合规探测       │  platforms --json / probe
│  └─ 回环采集控制客户端       │  sniff start/list/stop/download（P3）
└──────────────┬───────────────┘
               │ P3：用户显式开启 + 显式配置回环 HTTP 测试源（默认关闭）
┌──────────────▼───────────────┐
│ Go 本地采集服务 (capture/)   │  独立 headless 进程，仅回环监听；固定上游受限反向代理
└──────────────────────────────┘
```

数据流原则：

1. 所有入口（CLI / MCP / HTTP / 桌面 UI）调用同一套 Python 核心业务函数与同一份 JSON 契约（`contracts/task.schema.json`、`contracts/metadata.schema.json`、`contracts/manifest.schema.json`）。
2. Rust UI 不直接调用 Go 采集服务，也不重复实现解析、路由或合规判断。
3. 第三方平台媒体获取只通过统一核心封装的 yt-dlp 公开接口进行；不复制 yt-dlp 源码，不静默降级为嗅探或 TLS 拦截。
4. AIHOT 推送属于核心的独立可选出口（P5 客户端实现），默认 dry-run；不改 AIHOT 仓库、不默认实推。

## 3. 组件职责

### 3.1 Python 统一核心（`core/`）

- 唯一业务事实源：领域模型、参数校验、能力探测、平台登记、路由策略、异步任务状态机、结果与错误格式。
- P1 模块：
  - `ytdlp_backend.py`：yt-dlp 外部依赖的薄封装（延迟导入、版本查询、静默 logger），**不复制任何 yt-dlp 源码**；依赖在 `pyproject.toml` 锁定为 `yt-dlp==2026.12.12`。
  - `resolver.py` + `metadata.py`：调用 yt-dlp 解析公开 URL，规范化输出统一 metadata（`contracts/metadata.schema.json`）。
  - `downloader.py` + `manifest.py`：调用 yt-dlp 下载（默认 `bestvideo*+bestaudio/best`、合并 `mp4`），并提供 ffmpeg 音视频合并封装；输出带每文件 SHA-256 的 `manifest.json`（`contracts/manifest.schema.json`）。
  - `platforms.py` + `data/platforms.json` + `data/platform_probes.json`：15 个目标平台登记（yt-dlp 支持度、域名、探测 URL）与已记录的合规探测结果；`platforms --json` 无网络依赖。
  - `probe.py`：可复现的合规探测实现（robots.txt 门禁 + 单次匿名 GET + 静态元数据解析，默认不下载媒体）。
  - `douyin.py`（P2）：抖音分享文本/短链公开规范化；只允许 `https` 与白名单域名、拒绝 URL 凭据/非默认端口、最多 4 跳、检测循环、非法跳转在请求前拒绝；输出规范视频页 URL `https://www.douyin.com/video/<id>`，图文 note 返回 `unsupported_note` 边界。
  - `plugins/litchi_douyin/yt_dlp_plugins/extractor/litchi_douyin.py`（P2）：yt-dlp 插件提取器 `LitchiDouyinShareIE`，匹配短链与 `iesdouyin` 分享视频页，规范化后委派上游 `DouyinIE`；不复制上游源码。
  - `sniff.py`（P3）：Go 采集服务的 CLI 侧控制客户端。`start` 显式校验回环 `http://` 上游并启动 Go 进程（令牌经 `LITCHI_CAPTURE_TOKEN` 传入，不进入命令行/日志）；Agent 入口通过 `sniff_start_configured()` 只读 `LITCHI_CAPTURE_UPSTREAM`；会话状态以 `0600` 原子写入按用户隔离的状态目录（含令牌，不打印，读取校验所有者、普通文件与回环控制地址；采集资源名保留 `manifest.json` 不覆盖清单）；`list`/`download`/`stop` 通过回环控制 API 并携带 Bearer 令牌；`download` 校验大小与 SHA-256 后写文件并按 manifest 契约写 `manifest.json`（`engine.name=litchi-capture`）；`stop` 请求关闭并验证控制/数据端口已释放、抓取存储目录已删除、状态文件已清理。
  - `operations.py`（P4）：统一核心操作与输入边界：`resolve_url`、`list_formats`、`download`（异步作业入队，`JobManager` 线程内调用 `downloader.download`，通过 progress hook 上报进度并支持协作式取消，输出目录固定为 `<output_root>/<jobId>`，作业结构遵循 `contracts/task.schema.json`，`kind=download`）、`job_status`、`cancel_job`、`platform_matrix`、`sniff_start`、`sniff_list`、`sniff_stop`、`health`；URL 仅允许 `http/https` 且拒绝凭据/控制字符/超长，format 选择器白名单字符集，job ID 白名单不得含路径；`error_payload` 统一错误码与消息脱敏。
  - `aihot.py`（P5）：AIHOT 外部推送客户端。仅接受 `title`/`url`（必填）/`publishedAt`/`author` 映射，固定 `sourceId=sourceName=litchi-download`；每批 ≤50、单次 ≤500；默认 dry-run，不读环境/不写队列/不联网；实推只从 `LITCHI_AIHOT_BASE_URL` 与 `LITCHI_AIHOT_INGEST_TOKEN` 读取目的地与令牌，全程持有队列独占锁、不跟随重定向；默认 ≤10 请求/分钟（60 秒滑动窗口，重试计入，持久化在本地队列）；对 429/5xx/未发出连接失败有界退避重试；超时/连接中断/重试耗尽 5xx/畸形 200 标记 `unknown` 且不自动重放；本地队列固定 `LITCHI_DOWNLOAD_STATE_DIR/aihot-queue.json`（目录 `0700`、文件 `0600`，原子写入，上限 100 批/1000 条），不含 token/base URL；结果明确 `partial`/`unknown` 与队列计数。`state.py` 统一提供按用户隔离状态目录（拒绝符号链接/非目录/非当前用户/相对路径）、`O_NOFOLLOW` 读取、原子 `0600` 写入与独占文件锁。
  - `mcp_server.py`（P4/P5）：stdio MCP JSON-RPC 适配器（每行一条 JSON），`initialize` / `notifications/initialized` / `ping` / `tools/list` / `tools/call`；固定 11 个工具（`sniff_start` 无参数，`push_to_aihot` 仅 dry-run、`dryRun` 只能为 `true`，schema 不含目的地/token/队列路径）与 `additionalProperties: false` 输入 schema；URL 网络工具默认禁用，仅 `mcp --allow-network` 开启；不监听网络、不记录参数/令牌；未知工具/非法参数返回 `isError: true` 的 JSON 错误信封，协议错误返回标准 JSON-RPC 错误码；stdout 仅输出协议消息。
  - `rest_server.py`（P4）：仅回环 REST 适配器（stdlib `ThreadingHTTPServer`），默认关闭；`serve --enable --port PORT` + `LITCHI_REST_TOKEN`（≥32 字符）才启动；只绑定 `127.0.0.1`，校验 `Host` 与 `Origin`（同源回环），所有路由要求 `Authorization: Bearer`（常量时间比较）；`/v1/resolve`、`/v1/formats`、`/v1/downloads` 默认 403 `network_disabled`，仅 `serve --allow-network` 开启；`/v1/sniff/start` 只接受 `{}` 并使用 `LITCHI_CAPTURE_UPSTREAM`；仅接受 `application/json`、请求体上限 64 KiB；日志只记 `METHOD <path-no-query> <status>`；OpenAPI 由 `contracts/openapi.json` 提供并服务在 `GET /openapi.json`。
  - `cli.py`：薄适配器，P5 提供 `version`、`capabilities`、`health`、`platforms [--json]`、`normalize INPUT`、`formats URL`、`resolve URL`、`download URL --output DIR`、`sniff start --upstream URL [--capture-binary PATH]`、`sniff list`、`sniff stop`、`sniff download ID --output DIR`、`aihot push [--dry-run] [--json] [--send]`（stdin 读 items JSON，默认 dry-run；`--send` 为显式人工实推路径）、`mcp [--output-dir DIR] [--allow-network]`、`serve --enable --port PORT [--output-dir DIR] [--allow-network]`。
  - 统一核心操作：`resolve_url`、`list_formats`、`download`、`job_status`、`cancel_job`、`platform_matrix`、`sniff_start`、`sniff_list`、`sniff_stop`、`aihot_push`、`health`。
- 适配器保持薄层：CLI / MCP / HTTP 共用 `operations.py` 的同一核心函数，禁止各自复制逻辑。接入说明与客户端配置见 `docs/agent-integration.md` 与 `skills/litchi-download/SKILL.md`。
- 许可 Apache-2.0；要求 Python ≥ 3.11（由 `uv` 管理运行时；P1 用 CPython 3.12.16 验证）。

### 3.2 Go 独立本地采集服务（`capture/`）

- P3 实现为独立 headless 进程 `capture/cmd/litchi-capture`（Go 1.22 模块、仅标准库），**默认禁用**：缺少 `--enable` 或未显式给出回环 `--upstream`、令牌缺失/过短时直接拒绝启动（退出码 2，stderr JSON 错误信封）。
- 首版范围：**只支持用户主动开启、显式配置的本机自有 HTTP 测试源**。`--upstream` 必须是 `http://` + 回环主机（`127.0.0.1` / `::1` / `localhost`）+ 显式端口，拒绝凭据、路径、查询与片段；不提供通用转发或外部目标。
- 监听与鉴权：
  - 控制端口与数据端口都只绑定 `127.0.0.1`，默认 `0` 由系统分配随机端口；启动就绪后向 stdout 输出一行 JSON（含端口、pid、规范化上游、临时抓取目录；**不含令牌**）。
  - 控制面所有端点要求 `Authorization: Bearer <LITCHI_CAPTURE_TOKEN>`（常量时间比较），缺失/错误返回 401。端点：`GET /health`、`GET /api/resources`、`GET /api/resources/{id}`、`GET /api/resources/{id}/content`、`POST /api/shutdown`。
  - 数据面同样要求 `Authorization: Bearer <LITCHI_CAPTURE_TOKEN>`（缺失/错误 401），并校验 `Host` 必须为回环数据端口或已配置上游 authority，带 `Origin` 时必须为回环数据源（否则 403 `host_not_allowed` / `origin_not_allowed`）。
- 数据面（受限反向代理）：
  - 只接受 `GET`；仅允许目标为已配置的固定上游（proxy-form 绝对 URI 的主机:端口必须匹配，origin-form 直接回退到固定上游）；拒绝 CONNECT、其他方法、路径中的 `.`/`..`、反斜杠与 NUL、超长路径/查询（2048/1024 字节上限）。
  - 向上游只发固定上游的 `GET`（保留路径与查询用于请求，但**不存储查询参数**），不转发客户端 Cookie/Authorization/Proxy-* 等任何请求头，固定 `User-Agent: litchi-capture/0.3.0`；HTTP 客户端禁用环境代理（`Proxy: nil`）与自动解压，不跟随重定向（3xx 原样透传不抓取）。
  - 按响应 `Content-Type` 分类：`video/*`→`video`、`audio/*`→`audio`、`image/*`→`image`、HLS m3u8 MIME→`playlist`，其余→`other`；仅 2xx 且非 `other` 的资源写入资源列表与临时抓取目录（文件权限 `0600`），`other` 与非 2xx 透传但标 `X-Litchi-Capture: ignored` 且不记录。
  - Resource 记录只含 `id / path（无查询） / kind / contentType / sizeBytes / sha256 / capturedAt`，不保存请求头、查询串、客户端地址；服务不逐请求写日志。
  - 资源占用限制（硬上限）：单资源默认 8 MiB（上限 64 MiB）、总字节默认 32 MiB（上限 256 MiB）、资源数默认 64（上限 1024）、并发默认 4（上限 16）、上游超时默认 10s（上限 60s）；超限返回 413/429/503 且不落盘；并发已满直接 503。
- 停止与资源释放：`POST /api/shutdown`（或 SIGINT/SIGTERM）触发优雅关闭，关闭控制/数据监听、释放连接与临时抓取目录；不安装 CA、不修改系统代理、不做 HTTPS 解密或 CONNECT 隧道，不需要 USB 设备。
- 快手后续方案仍仅在 `docs/platform-coverage.md` §6.3 记录，本阶段不实现代理/TLS 截获/CA。

### 3.3 Rust 桌面 UI（`desktop/`，已实现基础前端）

- **Tauri 2 壳**（`src-tauri/`，Tauri 2.13.1）+ **页面用 Rust 编写并编译为 WASM**（`ui/`，`wasm-bindgen 0.2.131` + `web-sys` 直接操作 DOM；**不使用 TypeScript / React**）。选型原首选 Leptos CSR；实际实现取最小依赖方案 `wasm-bindgen/web-sys`，仍满足 Rust/WASM 路线。
- 共享模型（`crates/model`）：与核心契约一致的 `Metadata` / `Task` / `JobPage` 类型、输入校验、`VirtualWindow`（64px 行高、420px 视口、4 行 overscan）、`QueueCache`（每页 100、最多 16 页）。
- 受限宿主（`crates/host`）：固定回环核心客户端（仅 `http://127.0.0.1:<显式端口>`，禁用重定向，Bearer 令牌仅来自进程环境且不序列化/不记录）、`QueueStore` 视图缓存与 100ms 活动作业轮询合批。
- 类型化受限桥接（唯一页面接口，当前开发版共 9 个；公开 v0.5.4 为前 7 个）：`core_health`、`resolve_link(url, cookies_from_browser?, cookies_file?)`、`submit_download(url, format?, cookies_from_browser?, cookies_file?)`、`cancel_job(job_id)`、`queue_page(offset, limit)`、`pick_cookie_file()`、`reveal_download(job_id)`、`export_resources(rows, format)`、`open_douyin_video(url)`；不注册 shell / fs / http / opener 等插件，capability 仅 `core:default` + `main` 窗口，`withGlobalTauri=false`，CSP 仅允许本地资源与 Tauri IPC；不接受任意命令、任意路径、任意本机目标或远端 UI。`reveal_download` 仅接受宿主缓存中的成功任务 ID，路径只来自核心任务 payload 输出目录（manifest 输出目录必须一致）（拒绝绝对路径、`..`、符号链接与目录外目标，禁止 `.app` 目标，统一 `open -R`）。`export_resources` 仅接受 JSON/CSV 与受限内容，宿主生成文件名在系统下载目录新建文件，不覆盖已有文件。`open_douyin_video` 仅接受 HTTPS 抖音域名白名单（默认端口、无凭据），经 `/usr/bin/open` 在默认浏览器打开原视频页面，拒绝任意 URL 或非抖音站点。
- 页面行为：启动即显示采集面板，支持批量采集、资源库搜索/筛选、原链复制、标签/备注/采集看板、抖音原视频跳转入口、可选本机历史和 JSON/CSV 导出；同时保留链接解析、显式 Cookie 来源选择（默认匿名）、格式选择、解析/下载进行中状态、下载进度（轮询/分页刷新）、队列取消、失败中文说明与重试、下载完成后在访达中显示、空态/错误态；长队列用虚拟列表 + 分页（`queue_page`）；页面只展示与交互，业务逻辑全在 Python 核心，标注与历史在本机 WebView 保存。
- 隐藏窗口原生 WebView 测试宿主（`src-tauri/src/bin/webview-headless.rs`，`visible:false`、`focus:false`、`Accessory`、从不 show/focus；仅测试宿主多 1 个 seed 命令并用同名包装调用 shared `cancel_job_impl` 记录 IPC 时刻、用 `reveal_download` 测试包装记录目标路径但不打开访达、用 `open_douyin_video` 测试包装校验抖音域名而不打开浏览器）与 `scripts/webview-headless-verify.mjs`：真实 WKWebView → 真实 Tauri IPC → Rust 宿主 → Python 核心 + 合成媒体 fixture，0.5.4 分支 3/3 轮通过加载/解析进行中状态/中文错误/下载/在访达中显示目标校验/失败后重试/取消/10k 虚拟列表/`open_douyin_video` 校验（0.5.3 历史 10/10 轮通过加载/解析/格式/下载/取消/错误/10k 虚拟列表；取消点击→DOM 101–247ms，p50 119 / p95 247，≤300ms 目标；`cancel_job` IPC 返回仍为 `running` 非终态），根因与短程采样见 `desktop/README.md`。**可见/前台窗口、输入法/无障碍、真实 rAF 帧时间（隐藏视图 0 帧被挂起）、4 小时/50,000 事件等长时稳定性、WebKit XPC 内存与打包签名未测**；服务端完全停滞无数据时的协作取消未测。

### 3.4 AIHOT 对接（P5 推送客户端，单独说明见 `docs/aihot-push.md`）

- Python 核心的可选 HTTP 客户端，按 `litchi-aihot/docs/sources.md`「外部推送接口」：`POST {LITCHI_AIHOT_BASE_URL}/api/ingest/items`，Bearer token 仅来自本机环境变量 `LITCHI_AIHOT_INGEST_TOKEN`，不入库、不进参数/队列/日志/响应；单次 ≤50 条、默认 10 请求/分钟（重试计入）、有界 `Retry-After` 退避；不跟随重定向；`sourceId=sourceName=litchi-download` 固定。
- `sourceId` 不存在时由 AIHOT 自动建 `external` 信源，**默认不公开**（`isolated`，不进公开页/今天/精选/热点/推送）；需管理员在 AIHOT 后台改为 `editorial` 才会出现在站上——本项目不改 AIHOT 代码/`.env`/信源/数据库。
- 默认 dry-run；MCP 强制仅 dry-run；实推只保留显式 CLI `--send`（或显式 Python API `dry_run=False`）且本机环境已配置；本地持久队列、独占锁与未知提交状态见 `docs/aihot-push.md`。验证仅用 dry-run 与本机专用测试 HTTP 服务，不向真实 AIHOT 发写请求、不读取或打印真实 token。

## 4. 统一接口契约

- 共享契约：
  - `contracts/task.schema.json`：任务状态结构（`id / kind / status / progress / error / createdAt / updatedAt / payload`）；P4 为下载作业在 `kind` 增加 `download`。
  - `contracts/metadata.schema.json`：解析结果统一元数据（平台、extractor、标题、作者、时长、互动统计 `statistics`、可用 formats、字幕语言、引擎版本等）；`formats[].mediaUrl` 默认 `null`，仅在显式 `includeMediaUrls` 时返回，`watermark=false` 仅表示无水印端点候选。
  - `contracts/manifest.schema.json`：下载清单（任务 ID、来源、输出目录、每文件 `path/kind/sizeBytes/sha256`、yt-dlp 与 ffmpeg 版本、创建时间）。
  - `contracts/openapi.json`（P4）：仅回环 REST 的 OpenAPI 3.1.0 契约，覆盖全部 11 条路由与 Bearer 鉴权，由 `GET /openapi.json` 原样提供。
- CLI 输出约定（P1 落地，P3/P4 扩展）：
  - `version`：版本号文本。
  - `capabilities` / `health` / `platforms --json` / `formats URL` / `resolve URL` / `download URL --output DIR` / `sniff start|list|stop|download`：stdout 输出 JSON 对象（直接为能力/健康、平台登记+探测结果、metadata/formats、manifest、抓取会话/资源列表对象，不再包一层成功信封）。
  - 失败：stdout 无半成品，stderr 输出 `{"ok": false, "error": {"code": "...", "message": "..."}}`，退出码 1（`serve` 配置错误退出码 2）。
  - P3 `sniff`：`start` 输出运行会话信息（`status/service/version/pid/controlUrl/proxyUrl/upstream/storeDir/startedAt`，绝不输出令牌）；`list` 输出 `{session, resources, stats, limits}`；`download` 输出 manifest（`contracts/manifest.schema.json`，`source.platform=local-capture`、`engine.name=litchi-capture`）；`stop` 输出 `{status:"stopped", pid, portsReleased:{control,data}, storeRemoved, stateRemoved}`。状态文件默认位于系统临时目录 `litchi-download-<uid>/sniff-session.json`（权限 `0600`，可用 `LITCHI_DOWNLOAD_STATE_DIR` 覆盖）。
- P4/P5 MCP / REST 统一操作：
  - 核心操作：`resolve_url`、`list_formats`、`download`、`job_status`、`cancel_job`、`platform_matrix`、`sniff_start`、`sniff_list`、`sniff_stop`、`aihot_push`、`health`。
  - MCP 工具名与核心操作同名（`sniff_list`/`sniff_stop`），AIHOT 推送工具为 `push_to_aihot`（参数 `items` 与只能为 `true` 的 `dryRun`；`sniff_start` 无参数）；`resolve_url` 可选 `includeMediaUrls`（默认 `false`），返回 `content[0].text` 与 `structuredContent`，`health.mcp.networkEnabled` 反映 `--allow-network`；macOS 安装包提供独立 `litchi-mcp` 与随包 Skill。REST 路由映射（P5 未新增推送路由）：`POST /v1/resolve`（支持 `includeMediaUrls`）、`POST /v1/formats`、`POST /v1/downloads`（202 返回任务；三者默认 403 `network_disabled`，仅 `--allow-network` 开启）、`GET /v1/jobs/{jobId}`、`POST /v1/jobs/{jobId}/cancel`、`GET /v1/platforms`、`POST /v1/sniff/start`（body `{}`，使用 `LITCHI_CAPTURE_UPSTREAM`）、`GET /v1/sniff`、`POST /v1/sniff/stop`、`GET /health`、`GET /openapi.json`。
  - AIHOT 推送结果：dry-run 返回 `status=dry_run` 与每批 payload；实推返回 `status`（`succeeded`/`partial`/`unknown`/`rate_limited`/`pending`/`failed`）、`batches[]`、`summary`、`queue`、`unknown[]`，被拒/限流/未知提交分别明确标注。
  - 作业：`download` 只接收 `url` 与可选受限 `format`，输出目录由服务启动参数/`LITCHI_DOWNLOAD_OUTPUT_DIR` 固定；任务在进程内以 `queued → running → succeeded|failed|canceled` 迁移，成功时 `payload.manifest` 写入同一清单契约；取消通过 progress hook 协作式中止，已终止作业幂等返回原状态；yt-dlp HTTP 读缓冲固定为 8KB（`buffersize=8192`、`noresizebuffer=True`）以避免自适应大缓冲拖慢取消检查。
  - 输入边界：URL 仅 `http/https`、无凭据/控制字符、≤2048；format 白名单字符集、≤120；job ID `[A-Za-z0-9_-]{1,64}`；sniff 上游沿用 P3 回环校验；不接受任意命令、任意文件路径或任意采集上游。
- 选路规则：优先 API 提取器（P1 即 yt-dlp 封装）；仅在用户显式开启且目标已授权时进入本地采集（未来）；不支持或失败则明确报错，**绝不静默降级为嗅探或 TLS 拦截**。
- 合规探测边界（P1）：仅匿名公开页、robots.txt 门禁、单次 GET、无 Cookie/登录/JS/CA/代理；未测/被 robots 拒绝/失败的平台在文档与 `platforms --json` 中如实标注。
- IPC 安全（P3 已落地采集控制面，P4 扩展 REST）：回环地址 + 随机端口 + 会话令牌/环境令牌（Bearer，常量时间比较）；REST 校验 Host/Origin、仅 JSON 与 64 KiB 上限、默认关闭显式启动；参数结构化传递；服务日志只记方法+去查询路径+状态，不记录令牌/请求头/请求体/查询参数；资源记录与错误响应不含 Cookie/token/查询参数。

## 5. Rust UI 技术栈、异步模型与性能指标（基础实现与隐藏原生 WebView 短程采样已落地；前台帧时间/长时未测）

### 5.1 候选对比

| 方案 | 技术栈 | 优势 | 风险 / 不足 |
|---|---|---|---|
| **Tauri 2（选定）** | Rust 宿主 + **Rust→WASM 页面（Leptos CSR 首选）** | 保留 Tauri 生态与系统 WebView 壳；宿主 async/tokio 承载队列与本地接口；页面与宿主同为 Rust，单一语言栈；不需要 TypeScript 工具链；安装包小 | Rust/WASM 前端生态（虚拟列表、输入法、无障碍、组件库）成熟度低于 TS 生态，需要自建或选型验证；WASM 产物体积需优化；三端 WebView 渲染需回归；许可与版本待后续阶段按实际 LICENSE 复核（预期 MIT/Apache-2.0） |
| egui | 纯 Rust 立即模式（非 WASM） | 纯 Rust、启动快、依赖少 | 文本排版/输入法/无障碍较弱；虚拟列表与复杂表单需自建；长期维护成本高 |
| iced | 纯 Rust 保留式（非 WASM） | 纯 Rust、Elm 架构、跨平台 | 生态与虚拟列表成熟度较低；复杂列表性能需额外验证 |
| Slint | 声明式 UI + Rust | 原生渲染、工具链完整 | 许可含 GPLv3/商业/免版税多轨，商用需法务复核；社区与异步生态较小 |
| Dioxus | Rust→WASM / 原生 | 纯 Rust、可在 Tauri WebView 内以 WASM 运行 | 桌面端性能与生态数据少于 Tauri+Leptos，风险偏高 |

**选型结论：保留 Tauri 2 壳；页面部分统一用 Rust 编写并编译为 WASM，首选 Leptos CSR，不使用 TypeScript/React。** 这样宿主与页面保持单一 Rust 语言栈，同时复用 Tauri 2 的窗口、打包与系统能力。若后续验证发现 WASM 方案在输入法、无障碍或大列表性能上不达标，再单独评审是否降级为 egui 等原生 Rust 方案。

实现说明（2026-12-28）：当前落地使用 `wasm-bindgen` + `web-sys` 直接构建 DOM，而非 Leptos CSR，以最小依赖完成 Rust/WASM 页面；若后续确认需要组件生态，可按评审结论迁移。`crates/host` 以 `QueueStore` 缓存视图状态、100ms 轮询活动作业；页面按活动状态 120ms / 空闲 400ms 分页刷新可见页，虚拟列表仅渲染视口行。§5.4 下表的完整性能验收尚未在真实 Tauri 窗口测量，目前只有模型基准与无头 Chrome + mock 桥接证据（见 `desktop/README.md`）。

### 5.2 异步任务模型

```text
queued → running → succeeded
   │         ├──→ failed
   │         ├──→ canceled
   │         └──→ paused → running
   └────────────→ canceled
```

- Python 核心是任务状态权威来源；Rust/Tauri 侧仅缓存视图状态，通过统一接口提交/查询/取消。
- Rust 宿主使用 tokio 管理事件订阅、轮询/推送桥接与有界通道（背压），进度更新合批（约 100ms 或 10Hz，避免逐字节重绘）；WASM 页面通过 Tauri IPC/事件接收合批后的视图更新。
- 取消使用 CancellationToken 语义；失败保留结构化错误；仅幂等操作允许自动重试。

### 5.3 队列与虚拟列表

- 队列：支持追加、暂停/恢复、取消、清空已完成；持久化仅保存任务元数据与游标，分页加载。
- 虚拟列表：只渲染视口 + 少量 overscan 行；稳定行 key；增量 patch 而非整表刷新；窗口不可见时暂停进度重绘。WASM 侧需对 DOM 节点更新做合批，避免整表重渲染。

### 5.4 性能验收指标（P2 实测，P1 未测量）

固定测试机（Apple Silicon / 16GB 及以上，60Hz 或更高；实测时记录具体型号与 OS）：

| 指标 | 目标（P95，除非注明） | 测量方法 |
|---|---|---|
| 冷启动到可交互 | ≤ 1.5s | 启动计时脚本，10 次取 P95 |
| 10,000 条队列加载并首屏可交互 | ≤ 500ms；内存增量 ≤ 50MB | 生成 10k 条任务 JSON，记录加载与渲染时间 |
| 10k 行列表滚动帧时间 | P95 ≤ 16.7ms，掉帧 ≤ 1% | 自动化滚动采样帧耗时 |
| 进度事件到 UI 更新 | ≤ 200ms，合批频率 ≤ 10Hz | 注入事件流，对比时间戳 |
| 空闲常驻内存 | ≤ 150MB；空闲 CPU ≤ 2% | 空队列静置 5 分钟采样 |
| 4 小时 / 50,000 次事件后内存增长 | ≤ 10% | 压力注入前后对比 RSS |
| 取消任务反馈 | ≤ 300ms | 点击取消到状态变更计时 |

2026-12-28 item 164 补充（非完整验收）：隐藏原生 WKWebView + 自有合成慢源 10 轮，点击取消到 DOM「已取消」101–247ms（p50 119 / p95 247），核心真实 `canceled` 终态 17.2–72.6ms，`cancel_job` IPC 返回仍为 `running`；修复根因是 yt-dlp 自适应读缓冲过大，已固定 8KB 读缓冲。上表其余指标（真实前台帧时间、空闲内存/CPU 5 分钟、4 小时/50,000 事件、冷启动 10 次正式 P95 等）仍未按本表方法完整验收；服务端完全停滞时的协作取消未测。

## 6. 仓库骨架（P5 现状）

```text
.github/workflows/                 P6 发布准备（ci.yml 测试；release.yml 仅 v* tag 且 CI 通过后幂等发布）
core/                              Python 统一核心与 CLI/MCP/REST 适配器
  pyproject.toml                   requires-python >= 3.11；依赖 yt-dlp==2026.12.12
  src/litchi_download/
    __init__.py / __main__.py / cli.py
    operations.py                  统一核心操作、输入边界、下载作业管理器（P4/P5）
    aihot.py                       AIHOT 推送客户端：dry-run、分批、限流、重试、本地队列（P5）
    mcp_server.py                  stdio MCP 适配器（P4/P5）
    rest_server.py                 仅回环 REST + OpenAPI 适配器（P4）
    ytdlp_backend.py               yt-dlp 依赖薄封装（延迟导入、静默 logger、插件目录配置）
    resolver.py / metadata.py      统一 metadata 解析与规范化
    downloader.py / manifest.py    下载、progress hook、ffmpeg 合并封装、manifest（SHA-256）
    douyin.py                      抖音分享文本/短链安全规范化（P2）
    platforms.py / probe.py        平台登记、合规探测逻辑
    sniff.py                       回环采集服务 CLI 控制客户端（P3）
    data/platforms.json            15 个平台登记
    data/platform_probes.json      2026-12-27 合规探测证据
  plugins/litchi_douyin/yt_dlp_plugins/extractor/litchi_douyin.py
                                   yt-dlp 插件提取器（P2，不复制上游源码）
  tests/                           CLI、metadata、probe、resolver/downloader/ffmpeg、douyin/plugin、sniff、adapters(P4)、aihot(P5) 测试
capture/                           Go 独立采集服务（P3：回环固定上游受限反向代理）
  go.mod / cmd/litchi-capture/main.go
  cmd/litchi-capture/main_test.go  Go 单测（分类、配置拒绝、代理/鉴权/限额/并发/停止释放）
  bin/                             本地构建产物（gitignored，不提交）
desktop/                           Rust UI（Tauri 2 壳 + Rust/WASM 页面；已实现并无头验证）
  README.md
  Cargo.toml / Cargo.lock          workspace（model / host / ui / src-tauri）
  crates/model/                    共享 DTO、校验、VirtualWindow、QueueCache、分页模型
  crates/host/                     受限回环核心客户端、QueueStore、轮询合批、端到端测试
  ui/                              Rust/WASM 页面 + 静态 HTML/CSS/boot.js/library.js
  src-tauri/                       Tauri 2 壳、9 个类型化命令、export.rs、capability、CSP、图标
  scripts/                         rust-env.sh、build-ui.sh、headless-smoke.mjs、litchi-mcp
  .toolchain/                      项目隔离 Rust/wasm-bindgen 工具链（gitignored）
skills/litchi-download/            Agent 技能说明（安装包内同样随附）
contracts/
  task.schema.json                 Python / Go / UI 共享任务契约（P4 增 download kind）
  metadata.schema.json             统一媒体元数据契约
  manifest.schema.json             下载清单契约（engine.name 支持 yt-dlp / litchi-capture）
  openapi.json                     仅回环 REST OpenAPI 3.1.0 契约（P4）
docs/
  ARCHITECTURE.md                  本文件
  DEVELOPMENT-LOG.md               P0–P6 记录
  agent-integration.md             Claude Code / Codex / Cursor 配置与 CLI/MCP/REST/AIHOT 接入说明（P4/P5）
  aihot-push.md                    AIHOT 推送环境变量、队列/状态机、external→editorial 说明（P5）
  platform-coverage.md             平台覆盖与合规探测结果
  RELEASE-CHECKLIST.md             P6 发布清单、实测证据、缺口与补齐顺序（未发布）
  调研-上游对比与平台覆盖-2026-12-27.md
skills/
  litchi-download/SKILL.md         Agent 使用本项目的 SKILL 文档（P4）
README.md / README.en.md           中文 / 英文 README（P6，已测/未测边界如实标注）
SECURITY.md                        安全边界与漏洞报告（P6）
```

依赖方向：`core` 不依赖 `capture` 与 `desktop` 的实现；`desktop` 只依赖核心公开接口；`capture` 仅由核心在用户显式授权时调用（未来）。

## 7. 构建与发布（技术预览：候选分支 / 草稿 PR #1，未合并、未发布）

- 打包形态（未来）：uv 管理的 Python 运行时（含锁定版本 yt-dlp 依赖）+ Go 单文件二进制（sidecar）+ Tauri 2 桌面壳（Rust 宿主 + 编译后的 Rust/WASM 前端资源）；不引入运行时上游源码。当前无打包产物。
- `.github/workflows/ci.yml`（P6 新增，安全加固修订补充桌面 job）：`contents: read`；Go 格式 / vet / test / build；Python 3.12 + 固定 `yt-dlp==2026.12.12` + `ruff==0.17.8`；ruff、JSON 契约校验与 60 个本机回环/防御性回归测试；新增 Linux `desktop` job：`cargo fmt --check`、model/host 单测与 loopback_core 集成、WASM 构建、生产壳与隐藏测试宿主编译检查（`--all-targets`）；不访问第三方站点或媒体。
- `.github/workflows/release.yml`（P6 新增，参考 b-shell 本地只读模式）：仅 `v*` tag 触发；先通过复用的 CI 工作流，之后 release job 才获得 `contents: write`；校验版本与 tag 一致、已存在 Release 幂等跳过、`--verify-tag`；不依赖官网 / Gitee 等站点外网。
- **当前状态**：候选分支 `preview/technical-preview-0.5.0` 已推送（草稿 PR #1）；GitHub Actions CI 的 `test` 与 `desktop` job 已通过（`495d5c8`，run `52209184533`）；`release.yml` 尚未触发；未合并到 `main`、未打 tag、未创建 Release、未修改仓库设置。发布动作与缺口顺序见 `docs/RELEASE-CHECKLIST.md`。

## 8. 上游许可与清洁室约束

- 本项目 Apache-2.0（`LICENSE`）。`NOTICE` 已列明上游。
- yt-dlp（本机只读快照 `yt_dlp/version.py` 为 `2026.12.12`，`RELEASE_GIT_HEAD=0a046790f7f0bbf3b8e8e5d518ed3e1d4f7beb2e`）：`LICENSE` 为 The Unlicense（公有领域）。P1 通过 `pyproject.toml` 依赖 `yt-dlp==2026.12.12` 在运行时安装调用，**未复制或内嵌任何 yt-dlp 源码**。
- res-downloader（本机只读快照 `go.mod` 声明 `go 1.22.0`）：`LICENSE` 为 Apache License 2.0；仅作只读调研，P1 未使用其代码。
- 未来若复用/改编任何上游代码：先确认许可兼容，保留原版权与许可声明、在文件头与提交信息注明改动，并同步 `NOTICE`；不得使用上游名称/Logo 作为本项目品牌。P0/P1 均未复制任何上游代码。

## 9. 未验证项与下一阶段

- P1 未验证项详见 `docs/DEVELOPMENT-LOG.md` 对应章节：15 个平台的 yt-dlp extractor 未实测，robots 拒绝的 5 个平台未探测；ffmpeg 4.4 与 ffprobe N-128812 版本不一致（仅用合成媒体验证了基本下载与合并，未验证复杂编码/合并兼容）。P1 的 Rust 工具链缺失 / MCP / HTTP / AIHOT 等历史缺口已在后续阶段补齐；桌面端为 2026-12-28 后续补充，见下条。
- P2 未验证项详见 `docs/DEVELOPMENT-LOG.md` P2 章节与 `docs/platform-coverage.md` §6.4：真实抖音短链在线跳转未测（无稳定公开样本，仅离线 fixtures 与 robots 门禁）；抖音视频 CDN 媒体直链未提取/未验证（合规边界，不调用未授权接口）；抖音图文/多图 note 无合规公开来源，只记录边界未实现；快手仅记录后续自有/明确授权流量方案，未实现任何代理/TLS 截获/CA。
- P3 仅验证了**本机回环、显式配置的自有 HTTP 测试源**（自制合成媒体 + curl/CLI 端到端 + Go/Python 测试）；本地验证不等于任何第三方平台覆盖。HTTPS 上游、外部目标、CONNECT、代理自动发现、真实平台页面/登录态/受保护媒体、快手采集、抖音图文 note 与真实短链均未实现或未验证；Go 采集服务不包含 CA、TLS 解密、系统代理修改，也不需要 USB 设备。
- P4 验证仅限本机无头：stdio MCP 真实子进程握手与工具调用、仅回环 REST 契约与鉴权/来源检查、作业成功与取消、输入边界、日志脱敏、CLI 显式启动守卫与既有回归；使用回环合成媒体 fixture，未下载任何第三方媒体。未验证：外部网络访问/公网绑定、多客户端并发压测、MCP 官方 SDK 互操作（按 MCP JSON-RPC 基础协议自行实现并实测握手）、Windows/Linux 平台、真实平台 extractor 与采集。
- P5 验证仅限本机：dry-run payload 映射/分批校验、`core/tests/test_aihot.py` 中本机专用测试 HTTP 服务的固定映射/成功/部分成功/限流（重试计入）/有界重试/429/5xx/401/409/400/连接拒绝/超时/畸形 200/重定向不跟随/本地队列权限与不含 token/CLI/MCP/Python API；安全加固后 MCP `dryRun=false` 被拒绝且不发请求、队列锁冲突返回 `queue_busy`、状态目录拒绝符号链接/相对路径；不向真实 AIHOT 发写请求、不读取或打印真实 token、不改 AIHOT。未验证：真实 AIHOT 实例写请求与 `INGEST_TOKEN`、多机/NFS/Windows 锁语义与高并发竞争、外部网络/网关差异。
- P6 发布准备已完成并推进到候选分支技术预览：双语 README、SECURITY.md、CLI / Agent 文档核对、CI 与 Release 工作流、发布清单；CI 工作流已在候选分支 GitHub Actions 运行通过（`495d5c8`，run `52209184533`），Release 工作流仅静态检查且尚未触发（需 `v*` tag）；当前未合并、未打 tag、未发布、不改仓库设置、不改 AIHOT。缺口与建议顺序见 `docs/RELEASE-CHECKLIST.md`。
- 安全加固修订（2026-12-28 续，交回独立复审）：MCP AIHOT 强制 dry-run、CLI 人工 `--send` 保留；MCP/REST 采集仅用 `LITCHI_CAPTURE_UPSTREAM`；Go 数据面会话令牌 + Host/Origin 校验；状态目录按用户隔离/拒绝不安全路径/原子写入 + AIHOT 队列独占锁；MCP/REST URL 网络入口默认禁用（`--allow-network` 显式开启，保留受限测试与桌面合法流程，不做简单字符串过滤）；修复 `.gitignore` 误忽略 `desktop/src-tauri/src/bin/webview-headless.rs`、采集资源 `manifest.json` 命名冲突、过期双语/SKILL/平台文档与发布说明、硬编码本机路径；CI 增加桌面编译覆盖并已在候选分支 GitHub Actions 通过（run `52209184533`）。当前位于候选分支 / 草稿 PR #1，未合并、未打 tag、未发布、未改 AIHOT、未弹窗。
- - 桌面端（2026-12-28）：在项目隔离目录安装官方 Rust 工具链（不改全局、不用 sudo），实现 Tauri 2 壳 + Rust/WASM 页面并通过 model/host 单测（7）、真实 Python 核心 REST + ffmpeg 合成媒体回环集成测试（解析/格式/下载/取消/分页）、WASM 构建、Tauri 壳无头编译与无头 Chrome（mock IPC）冒烟；随后用**隐藏窗口原生 WKWebView 测试宿主**验证真实 Tauri IPC 与页面加载/解析/格式/下载/取消/错误/10k 虚拟列表（3/3 轮通过，无可见窗口），并完成短程采样（启动、主进程 RSS、IPC 往返、进度刷新、取消、分页加载、同步渲染），详见 `docs/DEVELOPMENT-LOG.md` 与 `desktop/README.md`。
- item 164 取消响应（2026-12-28 续）：拆分基线为点击→`cancel_job` IPC ~1.3ms（返回 `running`，非终态）→核心真实 `canceled` 690–701ms→宿主缓存 48–84ms→DOM 71–105ms，总 845–852ms；根因是 yt-dlp 自适应读缓冲放大，修复为固定 `buffersize=8192`、`noresizebuffer=True`。10 轮隐藏短程复测点击→DOM 101–247ms（p50 119 / p95 247，≤300ms），解析/下载/错误/重复取消 10/10 通过；Python 并行波动 2 次复跑未复现（间歇未定位）。**仍未测**：可见前台窗口、真实 rAF 帧时间（隐藏视图 rAF 被挂起 0 帧）、4 小时/50,000 事件与 5 分钟空闲内存/CPU、WebKit XPC 内存、服务端完全停滞无数据时的协作取消；打包配置 `bundle.active=false`、图标不完整、无 `.app`/`.dmg` 与签名。
- **当前停在桌面端续作交回总监复核点**；发布执行（提交 / 推送 / tag / Release）与缺口补齐（前台可见窗口/帧时间/长时稳定性、停滞服务端取消边界、打包/签名、抖音 note / 真实短链、快手与第三方覆盖）需总监 / 业主另行批准。
