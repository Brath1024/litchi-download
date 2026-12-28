---
name: litchi-download
description: Use litchi-download's unified core through CLI, stdio MCP tools, or the loopback-only REST API to inspect the platform matrix, manage the operator-configured loopback capture session, or prepare AIHOT ingest dry-run previews; URL resolve/format/download network tools are disabled by default and require the operator to start MCP/REST with --allow-network, and MCP AIHOT pushes are dry-run only. Use only for content the user is authorized to access; never let the agent choose an AIHOT destination, capture upstream, or token.
---

# litchi-download SKILL

## When to use

- 需要解析公开 HTTP(S) 媒体 URL 的元数据或可用格式。
- 需要提交、查询或取消一次下载作业（输出目录由服务端启动参数决定）。
- 需要查询 15 个目标平台的支持度与已记录的合规探测结果。
- 用户明确要在本机自有回环 `http://` 测试源上开启/查看/停止 P3 受限采集会话。

不要用本技能绕过登录、DRM、付费墙、验证码、robots/风控，也不要下载无授权或受版权保护的第三方媒体。

## Entry points

All adapters reuse the same core operations: `resolve_url`, `list_formats`, `download`, `job_status`, `cancel_job`, `platform_matrix`, `sniff_start`, `sniff_list`, `sniff_stop`, `aihot_push`, `health`. MCP exposes `aihot_push` as tool `push_to_aihot`; the Python API is `litchi_download.aihot.push(items, dry_run=True)`.

1. **stdio MCP**（Claude Code / Codex / Cursor 配置见 `docs/agent-integration.md`）：
   `PYTHONPATH=core/src core/.venv/bin/python -m litchi_download mcp --output-dir <abs-dir>`（URL 网络工具默认禁用；仅受信本机操作者显式加 `--allow-network` 才开启）
2. **CLI**：`PYTHONPATH=core/src core/.venv/bin/python -m litchi_download <command>`
3. **REST**（默认关闭，显式启动）：设置 `LITCHI_REST_TOKEN`（≥32 字符）后运行 `serve --enable --port <port> --output-dir <abs-dir>`；OpenAPI 位于 `GET /openapi.json` 或 `contracts/openapi.json`。所有请求需 `Authorization: Bearer <token>`，仅监听 `127.0.0.1` 并校验 Host/Origin。

## Typical flows

- **先解析再下载**：`resolve_url(url)` → 需要时 `list_formats(url)` → `download(url, format?)` 得到 `jobId` → 轮询 `job_status(jobId)` 直到 `succeeded`/`failed`/`canceled`。MCP/REST 默认返回 `network_disabled`（yt-dlp 出站无法可靠约束，不能靠字符串过滤解决）；仅操作者显式以 `--allow-network` 启动的受信本机/桌面流程可用，CLI 直接调用保留。成功时 `payload.manifest` 符合 `contracts/manifest.schema.json`，其中 `files[].sha256` 可校验。抖音公开分享视频/短链会优先尝试匿名公开分享页 SSR 前置（0 Cookie/0 签名；格式带 `watermark` 布尔标记，`playwm` 显式为 `true`，默认仅尝试无端点水印标记候选；可用 `LITCHI_DOUYIN_PUBLIC_SSR=0` 禁用）；仅公开分享视频，失败/限流/结构变化返回 `cookies_required` 时应提示人类在桌面端显式选择本机浏览器或 cookie 文件，不要尝试通过 MCP/Agent 读取或传递本机凭据。
- **取消**：`cancel_job(jobId)` 对排队/运行中作业生效；已结束作业原样返回。
- **健康检查**：`health` 返回 `adapters`（`cli=available`、`mcp=stdio`、`http=loopback-only`）与依赖版本；`aihot_push` 为 `{status: available, default_mode: dry-run}`。
- **平台矩阵**：`platform_matrix` 返回 15 个平台的 yt-dlp 支持度与探测结果，不发起任何网络请求。
- **回环采集**（仅用户显式授权）：`sniff_start()` 无参数，只能启动操作者在启动服务前通过 `LITCHI_CAPTURE_UPSTREAM` 配置的回环 `http://host:port`；未配置返回 `capture_not_configured`，Agent 不能自选上游。`sniff_list` 查看会话；`sniff_stop` 释放端口与临时目录。Go 数据面要求会话令牌并校验 Host/Origin。CLI `sniff start --upstream ...` 是人工显式路径。只能采集本机自有/授权测试源，不连接第三方账号或媒体。
- **AIHOT 推送**：`push_to_aihot(items, dryRun?)` **强制仅 dry-run**（`dryRun=false` 返回 `aihot_dry_run_only`）；实推只保留显式 CLI 人工 `aihot push --send` 或显式 Python `aihot.push(items, dry_run=False)`，且本机已配置 `LITCHI_AIHOT_BASE_URL` 与 `LITCHI_AIHOT_INGEST_TOKEN`（默认 ≤10 请求/分钟，重试计入）。dry-run 做校验、映射、分批并输出 payload（≤50 条/批，固定 `sourceId/sourceName=litchi-download`）。Agent 不能传入或选择目的地、token、sourceId/sourceName、队列路径；不得读取/打印 token。实推可能返回 `succeeded`/`partial`/`unknown`/`rate_limited`/`pending`/`failed`；`unknown`（可能已提交）不会自动重放，需人工核对 AIHOT 后台。AIHOT 自动创建的 `external` 信源默认不公开，必须由管理员在 AIHOT 后台改为 `editorial` 才会出现在站上。

## Input boundaries

- `url`：仅 `http`/`https`，不得包含用户名/密码或控制字符，最长 2048 字符。
- `format`：仅 `[A-Za-z0-9_.+-/*[]=<>:,~ ]{1,120}`（yt-dlp 格式选择器，不接受任意命令）。
- `jobId`：`[A-Za-z0-9_-]{1,64}`，不接受路径。
- 下载输出根目录由服务启动参数/环境变量 `LITCHI_DOWNLOAD_OUTPUT_DIR` 决定，接口不接受任意输出/采集文件路径；Cookie 仅支持人类显式授权的本机来源：CLI `--cookies-from-browser` / `--cookies-file` 或 REST/Python API 的 `cookiesFromBrowser` / `cookiesFile`（互斥、不默认、不自动探测、只读、不进入日志/payload/manifest）。**MCP 不暴露任何 Cookie 参数/路径/默认读取**，Agent 不应尝试索取或传递本机凭据；遇到 `cookies_required` / `cookies_permission_denied` 应提示人类在桌面端显式选择本机浏览器或 cookie 文件并完成钥匙串授权。
- 采集二进制路径不在接口参数中。
- AIHOT items 只接受 `title`、`url`（必填）与 `publishedAt`、`author`；目的地与令牌只能来自本机环境变量，队列固定在按用户隔离的 `LITCHI_DOWNLOAD_STATE_DIR` 下的 `aihot-queue.json`（`0600`，原子写入，独占锁拒绝并发写 `queue_busy`）。
- 状态目录（默认临时目录 `litchi-download-<uid>`）拒绝符号链接/非本人/相对路径；会话状态文件 `0600` 原子写入，读取时校验所有者与回环控制地址。
- 采集下载文件名不得与 `manifest.json` 冲突；`build_manifest` 拒绝输出名为 `manifest.json`。
- 失败返回结构化错误 `{"ok": false, "error": {"code", "message"}}`（MCP 为 `isError: true` 的文本内容）。

## Not implemented / boundaries

- 公共外部网络监听、任意网络目的地转发与 Agent 自选采集上游（MCP/REST 默认禁用）。
- 桌面 UI 已实现基础 Tauri 2 + Rust/WASM 前端并通过无头/隐藏 WKWebView 验证，但未打包/未签名、未做可见前台窗口验收。
- 平台矩阵不等同真实可用覆盖：仅 15 平台登记与 2026-12-27 探测快照，未运行真实 extractor；抖音仅分享文本 / 规范 `/video/<id>` / 短链安全规范化（note 拒绝，真实短链与媒体 CDN 未测），快手不支持；不承诺全平台覆盖、原画或无水印。
- 任何证书安装、系统代理修改、第三方 TLS 拦截或外部目标采集。
- REST/OpenAPI 没有 AIHOT 推送路由；不修改 AIHOT 代码、`.env`、信源或数据库，不自动把 `external` 改为 `editorial`。
- 不向真实 AIHOT 做演示性写入；验证只用 dry-run 与本机专用测试 HTTP 服务。
