# 接入说明：CLI / stdio MCP / 仅回环 REST + OpenAPI / AIHOT 推送（P5）

`litchi-download` 的入口都只是薄适配器，调用同一套 Python 核心操作：
`resolve_url`、`list_formats`、`download`、`job_status`、`cancel_job`、`platform_matrix`、`sniff_start`、`sniff_list`、`sniff_stop`、`aihot_push`、`health`。

- CLI 与 stdio MCP 由使用者显式启动；REST 服务器默认关闭，必须显式传入 `--enable --port` 与 `LITCHI_REST_TOKEN`。
- 不接受任意命令、任意文件路径或任意采集上游：下载输出固定写入服务启动时确定的输出根目录（每次作业建独立子目录），接口只接收 URL / 受限格式选择器 / 作业 ID；**Cookie 例外仅限调用方显式授权的本机来源**：CLI `--cookies-from-browser` / `--cookies-file`，REST/Python API `cookiesFromBrowser` / `cookiesFile`（二者互斥、不默认、不自动探测、只读、Cookie 内容不进入日志/payload/manifest/响应）。Agent 使用的 **MCP 不暴露任何 Cookie 参数/路径/默认读取**，传入 `cookiesFromBrowser` / `cookiesFile` 会以 `invalid_arguments` 拒绝。
- **匿名公开分享页前置**：抖音公开视频/短链在进入 yt-dlp 前先尝试匿名公开分享页 `_ROUTER_DATA` → 公开 `/aweme/v1/play/` 候选（0 Cookie、0 签名、仅标准库；`capabilities.douyin_public_ssr` 可查看启用状态）；默认 format `bestvideo*+bestaudio/best` 按 `public-play-1080p` → `public-play-720p` 尝试，`playwm` 候选显式 `watermark=true`；metadata format 的 `watermark` 字段（`false/true/null`）与 manifest `source.watermark` 显式区分；失败/限流/结构变化回退既有 yt-dlp/显式 Cookie 流程。`LITCHI_DOUYIN_PUBLIC_SSR=0` 可显式禁用；该前置不新增接口参数、不读取/保存 Cookie，MCP 仍无任何 Cookie 参数。仅公开分享视频；图文/图集/直播/付费/私密不保证。
- **Cookie 错误可操作映射**：Fresh cookies 需要本机浏览器凭据 → `cookies_required`；Keychain 需交互/权限被拒 → `cookies_permission_denied`（中文说明授权方式）；浏览器数据库缺失/文件无效 → `cookies_unavailable`；来源非法/同时指定 → `invalid_cookie_source`。不泛化为 `download_failed`/`resolve_failed`。
- **媒体错误可操作映射**：解析/下载失败统一归类为 `cookies_required` / `access_denied` / `media_unavailable` / `rate_limited` / `server_error` / `network_error` / `network_timeout` / `unsupported_url` / `unsupported_content` / `format_unavailable` / `ffmpeg_unavailable` 等，并返回中文可操作说明；CLI / REST / MCP / 桌面任务 `error` 统一为 `<code>: <中文说明>`，不再把英文 yt-dlp 上游原文当作唯一错误文案。
- **桌面保存位置显示**：`reveal_download(job_id)` 仅接受宿主已缓存的成功任务 ID；以任务 payload 输出目录为唯一可信根，manifest `outputDir` 必须与之一致，只接受该目录内无 `..` 的相对普通文件（拒绝绝对路径、符号链接与目录外目标），目录目标禁止 `.app` 且统一 `open -R` 显示；不启用 shell 插件、不接受任意路径；非 macOS 返回 `reveal_unavailable`。
- **桌面抖音原视频入口**：资源库、采集看板卡片与来源详情对抖音来源提供「原视频」入口，经宿主 `open_douyin_video(url)` 校验 HTTPS 抖音域名白名单（默认端口、无凭据）后用 `/usr/bin/open` 在默认浏览器打开；拒绝任意 URL 或非抖音站点。该入口只影响桌面交互，不改变 MCP / CLI / REST 接口。
- **Agent 网络入口默认禁用**：yt-dlp 的出站请求（URL、重定向、提取器）无法在应用层可靠约束，因此 MCP 与 REST 的 `resolve_url` / `list_formats` / `download` 默认返回 `network_disabled`；仅受信本机 / 桌面流程显式传 `--allow-network` 才开启（不以主机名黑名单等字符串过滤冒充出站约束）。CLI 直接调用保留。
- **Agent 采集上游固定**：MCP `sniff_start` 无参数，REST `POST /v1/sniff/start` 仅接受 `{}`；两者只读操作者环境变量 `LITCHI_CAPTURE_UPSTREAM`（显式回环 `http://host:port`），未配置返回 `capture_not_configured`。CLI `sniff start --upstream ...` 是人工显式路径。
- **状态目录与并发**：状态目录默认按用户隔离（目录 `0700`、文件 `0600`），拒绝符号链接/非本人/相对路径并以原子方式写入；AIHOT 队列使用独占文件锁，并发写返回 `queue_busy`。
- P5 新增 **AIHOT 推送**：CLI `aihot push`、MCP 工具 `push_to_aihot` 与 Python API `litchi_download.aihot.push`；默认 dry-run，**MCP 强制仅 dry-run**（拒绝 `dryRun=false`），真实发送仅保留显式 CLI `--send` 人工路径且须在本机环境配置 `LITCHI_AIHOT_BASE_URL` 与 `LITCHI_AIHOT_INGEST_TOKEN`，来源固定 `sourceId/sourceName=litchi-download`。详见 [`aihot-push.md`](aihot-push.md)；REST/OpenAPI 未新增推送路由。
- 仅下载使用者有权获取的内容；不绕过访问控制、DRM、付费墙、验证码或风控；采集仍沿用 P3 的仅本机显式授权回环源边界。
- 平台与实测边界见 [`platform-coverage.md`](platform-coverage.md) 与 [`RELEASE-CHECKLIST.md`](RELEASE-CHECKLIST.md)：15 个平台仅为登记 + 2026-12-27 合规探测快照；抖音公开分享页仅做过有限匿名样本（1 条公开短链元数据与历史 1 条公开视频下载验证），不构成覆盖承诺，图文/图集等不支持；其他平台未运行真实 extractor；快手未支持；不承诺全平台覆盖、原画或统一无水印；本机采集默认关闭且不安装 CA。

下文以 `<repo>` 指代仓库绝对路径（例如 `/<path>/litchi-download`），Python 用 `core/.venv/bin/python`（CPython 3.12，依赖 `yt-dlp==2026.12.12`）。

## 1. stdio MCP

### macOS 采集器开发版（无需源码、Python 环境或启动窗口）

支持本机 stdio 的客户端可使用以下配置。仅受信客户端添加 `--allow-network`，该开关也开启下载等 URL 工具；不需要联网时用空参数数组。每个客户端自行启动一个进程，不监听端口，不共享桌面历史或任务。

```json
{
  "mcpServers": {
    "litchi-download": {
      "command": "/Applications/litchi-download.app/Contents/MacOS/litchi-mcp",
      "args": ["--allow-network"]
    }
  }
}
```

支持 Skill 的客户端可将 `/Applications/litchi-download.app/Contents/Resources/skills/litchi-download` 目录复制或链接到自己的技能目录。Skill 是操作说明，不代替 MCP 注册。其他系统使用下方源码配置。

调用 `health` 确认 `mcp.networkEnabled`，再用 `resolve_url` 参数 `{"url":"https://v.douyin.com/huYyB1zSRL8/","includeMediaUrls":true}`。读取 `structuredContent` 或解析等价的 `content[0].text`。`statistics` 中 `views/likes/comments/shares/favorites` 缺失为 `null`，仅代表本次平台返回值。原链可能带临时凭据，默认不返回格式原链；不要公开分享。仅元数据不能判断画面、口播或镜头。需要本地视频时在同一会话用作品 URL 和 `format`（选中格式的 `formatId`）调用 `download`，再查 `job_status`。

### 源码启动

启动方式（标准输入输出 JSON-RPC，2.0 / 每行一条消息）：

```bash
cd <repo>
PYTHONPATH=core/src core/.venv/bin/python -m litchi_download mcp \
  --output-dir /absolute/path/to/downloads
# 仅在受信本机测试/桌面流程显式追加 --allow-network 开启 URL 网络工具
```

也可直接运行 `PYTHONPATH=core/src core/.venv/bin/python -m litchi_download.mcp_server --output-dir ...`。

`--output-dir` 省略时取环境变量 `LITCHI_DOWNLOAD_OUTPUT_DIR`，再默认为 `~/Downloads/litchi-download`；该目录由启动者控制，MCP 工具参数里没有路径/命令/二进制字段。

### 工具列表

| 工具 | 输入 | 说明 |
|---|---|---|
| `resolve_url` | `url`, `includeMediaUrls?`（布尔，默认 false） | 解析为统一 metadata（不下载），含 `statistics`（缺失为 `null`）与 `formats[].watermark`；默认不返回 `mediaUrl`，显式开启后返回可能带临时凭据的原链；**默认禁用**（`network_disabled`），需启动时 `--allow-network` |
| `list_formats` | `url` | 返回规范化 formats 列表；**默认禁用**，需 `--allow-network` |
| `download` | `url`，可选 `format` | 提交异步下载作业（`contracts/task.schema.json`，`kind=download`）；**默认禁用**，需 `--allow-network` |
| `job_status` | `jobId` | 查询作业；成功时 `payload.manifest` 为 `contracts/manifest.schema.json` 清单 |
| `cancel_job` | `jobId` | 请求取消排队/运行中的作业；已结束作业原样返回 |
| `platform_matrix` | 无 | 15 个平台登记与已记录合规探测结果 |
| `sniff_start` | 无 | 仅启动操作者通过 `LITCHI_CAPTURE_UPSTREAM` 配置的回环 `http://host:port` 上游；未配置返回 `capture_not_configured`；调用方不能传上游 |
| `sniff_list` | 无 | 列出当前回环采集会话资源 |
| `sniff_stop` | 无 | 停止采集并释放端口与临时目录 |
| `push_to_aihot` | `items`（`title`/`url` 必填，可选 `publishedAt`/`author`），可选 `dryRun`（只能为 `true`，默认 `true`） | 校验并映射为固定 `sourceId/sourceName=litchi-download` 的 AIHOT payload；**强制仅 dry-run**，`dryRun=false` 返回 `aihot_dry_run_only`；实推须人工运行 CLI `aihot push --send` |
| `health` | 无 | 版本、适配器与依赖状态（`aihot_push.status=available, default_mode=dry-run`），以及 `mcp.networkEnabled` |

URL 仅接受 `http`/`https`，拒绝 URL 凭据与控制字符（这只是输入校验，不作为出站约束）；`format` 仅接受 `[A-Za-z0-9_.+-/*[]=<>:,~ ]{1,120}`；`jobId` 仅接受 `[A-Za-z0-9_-]{1,64}`。所有工具 schema 均为 `additionalProperties: false`，参数错误返回 `isError: true` 的 JSON 错误信封。`sniff_start` schema 无属性，传 `upstream` 等额外字段返回 `invalid_arguments`。

成功调用同时返回 `content[0].text`（JSON 文本）与 `structuredContent`（同结构对象）；旧客户端可解析前者。`statistics.views/likes/comments/shares/favorites` 缺失为 `null`，返回 0 仅代表本次平台返回值，不能据此推断真实播放量或互动率。`mediaUrl` 与 `watermark=false` 只表示格式原链/无水印端点候选，可能过期或带授权参数，不要公开分享；默认 `includeMediaUrls=false`。

### Claude Code

项目根目录 `.mcp.json`（路径改为绝对路径）：

```json
{
  "mcpServers": {
    "litchi-download": {
      "command": "<repo>/core/.venv/bin/python",
      "args": ["-m", "litchi_download", "mcp", "--output-dir", "<abs>/litchi-downloads"],
      "env": { "PYTHONPATH": "<repo>/core/src" }
    }
  }
}
```

或命令行：`claude mcp add litchi-download --env PYTHONPATH=<repo>/core/src -- <repo>/core/.venv/bin/python -m litchi_download mcp --output-dir <abs>/litchi-downloads`

### Codex

`~/.codex/config.toml`：

```toml
[mcp_servers.litchi-download]
command = "<repo>/core/.venv/bin/python"
args = ["-m", "litchi_download", "mcp", "--output-dir", "<abs>/litchi-downloads"]  # 受信本机可加 "--allow-network"
env = { PYTHONPATH = "<repo>/core/src" }
```

### Cursor

项目根目录 `.cursor/mcp.json`（与 Claude Code 的 `mcpServers` JSON 相同）：

```json
{
  "mcpServers": {
    "litchi-download": {
      "command": "<repo>/core/.venv/bin/python",
      "args": ["-m", "litchi_download", "mcp", "--output-dir", "<abs>/litchi-downloads"],
      "env": { "PYTHONPATH": "<repo>/core/src" }
    }
  }
}
```

## 2. CLI

```bash
cd <repo>
export PYTHONPATH=core/src
PY=core/.venv/bin/python

$PY -m litchi_download version
$PY -m litchi_download health
$PY -m litchi_download capabilities
$PY -m litchi_download platforms --json
$PY -m litchi_download formats <URL> [--cookies-from-browser <BROWSER> | --cookies-file <PATH>]
$PY -m litchi_download resolve <URL> [--cookies-from-browser <BROWSER> | --cookies-file <PATH>]
$PY -m litchi_download download <URL> --output <DIR> [--cookies-from-browser <BROWSER> | --cookies-file <PATH>]
$PY -m litchi_download normalize '<分享文本>'
$PY -m litchi_download sniff start --upstream http://127.0.0.1:<port> [--capture-binary <PATH>]
$PY -m litchi_download sniff list
$PY -m litchi_download sniff download <RESOURCE_ID> --output <DIR>
$PY -m litchi_download sniff stop
$PY -m litchi_download mcp [--output-dir <DIR>] [--allow-network]
$PY -m litchi_download serve --enable --port <PORT> [--output-dir <DIR>] [--allow-network]
$PY -m litchi_download aihot push --dry-run --json < items.json
$PY -m litchi_download aihot push --send --json < items.json
```

成功时 stdout 输出 JSON 对象；失败时 stderr 输出 `{"ok": false, "error": {"code","message"}}`，退出码 1（`serve` 配置错误退出码 2）。`sniff start --capture-binary` 是本地 CLI 显式启动参数，MCP/REST 不暴露该参数，只使用 `LITCHI_CAPTURE_BIN` 或仓库内 `capture/bin/litchi-capture`。`sniff start --upstream` 同样是人工 CLI 显式路径；MCP/REST 只能使用 `LITCHI_CAPTURE_UPSTREAM`。Go 数据面同样要求 `Authorization: Bearer <会话令牌>` 并校验 Host/Origin。

`aihot push` 从 stdin 读取 items JSON（数组或 `{"items":[...]}`）；不带 `--send`（或带 `--dry-run`）时只输出 payload 预览，退出码 0；`--send` 才实推，只有 `status` 为 `succeeded` 时退出码 0，`partial`/`unknown`/`rate_limited`/`pending`/`failed` 仍把结果 JSON 打到 stdout 并返回退出码 1。环境变量、队列与 AIHOT 侧 `external`/`editorial` 说明见 [`aihot-push.md`](aihot-push.md)：

- 目的地只能由 `LITCHI_AIHOT_BASE_URL` 配置，令牌只能由 `LITCHI_AIHOT_INGEST_TOKEN` 配置；参数/工具 schema 均无 base URL、token、queue 路径字段。
- 每次 ≤50 条；默认 10 请求/分钟（重试计入）；本地持久队列位于 `LITCHI_DOWNLOAD_STATE_DIR`（默认按用户隔离的临时目录 `litchi-download-<uid>`，拒绝符号链接/非本人/相对路径）下 `aihot-queue.json`（`0600`，原子写入）；队列独占锁并发写返回 `queue_busy`。
- 未知提交状态（超时、连接中断、重试耗尽的 5xx）保留队列且不自动重放；结果明确给出 `partial`/`unknown` 与队列计数。
- AIHOT 自动创建的 `external` 信源默认不公开；必须由管理员在 AIHOT 后台把参与方式改为 `editorial` 才会出现在站上，本项目不改 AIHOT。

Python API 示例：

```python
from litchi_download import aihot, operations

preview = aihot.push([{"title": "示例", "url": "https://example.com/a"}])  # dry-run 默认
receipt = operations.aihot_push(items, dry_run=False)  # 仅显式 Python API；MCP 不提供实推
```

## 3. 仅回环 REST + OpenAPI

默认关闭；启动需要同时满足：

1. `--enable` 且显式 `--port`（0–65535）；
2. 环境变量 `LITCHI_REST_TOKEN` 至少 32 个非空白字符，所有路由都要求 `Authorization: Bearer <token>`；
3. 只绑定 `127.0.0.1`，校验 `Host` 必须为 `127.0.0.1:<port>`，带 `Origin` 时必须为同源 `http://127.0.0.1:<port>`，否则 403；POST 必须 `Content-Type: application/json`，请求体上限 64 KiB；
4. `/v1/resolve`、`/v1/formats`、`/v1/downloads` 默认返回 403 `network_disabled`，仅受信本机/桌面流程显式追加 `--allow-network` 开启；`/v1/sniff/start` 只接受空对象 `{}` 并使用 `LITCHI_CAPTURE_UPSTREAM`。

```bash
export LITCHI_REST_TOKEN="$(openssl rand -hex 32)"   # 仅放本机环境变量，勿入库
PYTHONPATH=core/src core/.venv/bin/python -m litchi_download serve \
  --enable --port 8765 --output-dir /absolute/path/to/downloads
# 桌面/受信本机需要解析下载 URL 时再显式加 --allow-network
# stdout 就绪行（不含令牌）：{"event":"ready","service":"litchi-rest","host":"127.0.0.1","port":8765,...}

curl -sS -H "Authorization: Bearer $LITCHI_REST_TOKEN" http://127.0.0.1:8765/health
curl -sS -H "Authorization: Bearer $LITCHI_REST_TOKEN" http://127.0.0.1:8765/openapi.json
```

| 方法 | 路径 | 核心操作 |
|---|---|---|
| GET | `/health` | `health` |
| GET | `/openapi.json` | OpenAPI 3.1 契约（同 `contracts/openapi.json`） |
| GET | `/v1/platforms` | `platform_matrix` |
| POST | `/v1/resolve` | `resolve_url`（body：`{"url": "...", "includeMediaUrls"?: false, "cookiesFromBrowser"?: "...", "cookiesFile"?: "..."}`；默认 403 `network_disabled`，需 `--allow-network`） |
| POST | `/v1/formats` | `list_formats`（body：`{"url": "...", "cookiesFromBrowser"?: "...", "cookiesFile"?: "..."}`；默认 403 `network_disabled`，需 `--allow-network`） |
| POST | `/v1/downloads` | `download` 入队（body：`{"url": "...", "format"?: "...", "cookiesFromBrowser"?: "...", "cookiesFile"?: "..."}`，返回 202；默认 403 `network_disabled`，需 `--allow-network`） |
| GET | `/v1/jobs/{jobId}` | `job_status` |
| POST | `/v1/jobs/{jobId}/cancel` | `cancel_job`（body：`{}`） |
| POST | `/v1/sniff/start` | `sniff_start`（body：`{}`；只能使用 `LITCHI_CAPTURE_UPSTREAM`，未配置返回 400 `capture_not_configured`） |
| GET | `/v1/sniff` | `sniff_list` |
| POST | `/v1/sniff/stop` | `sniff_stop`（body：`{}`） |

日志只记录 `litchi-rest: <METHOD> <path-without-query> <status>`，不记录查询参数、请求头、请求体或令牌；错误响应不回显令牌或 Cookie 内容。`cookiesFromBrowser` 允许 `chrome/safari/edge/firefox/chromium/brave/opera/vivaldi/whale`；`cookiesFile` 必须是显式绝对路径、可读普通文件，只读交给 yt-dlp 且不写回。MCP 工具 schema 不包含这两个字段。

## 4. AIHOT 推送

- CLI：`aihot push --dry-run/--json`（默认 dry-run，`--send` 才实推，作为显式人工发送路径保留）；MCP：`push_to_aihot`（强制仅 dry-run，`dryRun=false` 返回 `aihot_dry_run_only`）；Python API：`aihot.push(items, dry_run=True)` / `operations.aihot_push(items, dry_run=True)`。
- 固定 `sourceId=sourceName=litchi-download`；映射 `title`/`url`/`publishedAt`/`author`；批 ≤50；默认 ≤10 请求/分钟（重试计入）；本地队列记录 pending/unknown，未知提交不自动重放。
- 详细环境变量、状态机、队列与 AIHOT 侧 `external`（默认不公开）→ `editorial`（须管理员在 AIHOT 后台设置）说明见 [`aihot-push.md`](aihot-push.md)。

## 5. SKILL 文档

Agent 使用本项目的技能说明见 `skills/litchi-download/SKILL.md`。
