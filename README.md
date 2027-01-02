# litchi-download

[English](README.en.md) | 简体中文

**一个面向合法、获授权内容工作流的开源桌面采集器与 Agent 视频采集实现**：用 Python 统一核心封装 yt-dlp（外部依赖，不复制源码），通过 CLI、stdio MCP 与仅回环 REST + OpenAPI 薄适配器对外提供能力，配套 Tauri 2 壳 + Rust/WASM 桌面采集面板、安装包内独立 `litchi-mcp` 与随包 Skill、仅面向**本机显式授权回环 HTTP 测试源**的 Go 采集服务，以及默认 dry-run 的 AIHOT 推送客户端。

> **下载与当前状态**：[公开 v0.5.4 技术预览](https://github.com/Brath1024/litchi-download/releases/tag/v0.5.4)（[DMG](https://github.com/Brath1024/litchi-download/releases/download/v0.5.4/litchi-download-0.5.4-macos-arm64-unsigned-unnotarized.dmg) / [同版校验清单](https://github.com/Brath1024/litchi-download/releases/download/v0.5.4/SHA256SUMS.txt)）。macOS 11+ / Apple Silicon arm64，未获 Developer ID 签名、未公证、Gatekeeper 拒绝，未捆绑 ffmpeg。本包由标签提交 `bbb7985` 的干净检出在本机构建；托管 Release 验证因容量取消，未完成托管发布。公开下载包已通过哈希、镜像/版本/架构/许可检查及隐藏原生 WKWebView 11/11；该公开包未复测可见窗口和双击安装。[中文项目总结与交接](docs/PROJECT-SUMMARY.md)列出大小/哈希、改进、使用与验证边界；[官网](https://litchi-download.litchiuniverse.com/zh/)与[安装页](https://litchi-download.litchiuniverse.com/zh/macos/)已独立核验，下载与校验链接均指向同一公开 v0.5.4。
>
> **当前 main 开发版（2027-01-02，未发布安装包）**：桌面启动即显示采集面板，新增批量采集、资源库筛选、原链复制、标签/备注/采集看板、抖音原视频跳转入口、可选本机历史与 JSON/CSV 导出；macOS 包内新增独立 `Contents/MacOS/litchi-mcp` 与随包 Skill。上述改动已在本机 0.5.4 未签名开发版验证并安装，**不在当前公开 v0.5.4 DMG 中**。

> ⚠️ 仅用于合法、获授权的内容与技术研究。请遵守目标平台服务条款、robots 协议与著作权法律；**不绕过 DRM、付费墙、验证码、风控或访问控制**；不内置账号、Cookie 或任何密钥。自动化验证只使用本机回环合成媒体与 fixtures，不下载第三方媒体。

## 为什么值得看 / 能力概览

- **一套核心，薄适配器**：CLI、stdio MCP（11 个固定工具）、仅回环 REST + OpenAPI（11 条路由）调用同一套 Python 核心操作与共享 JSON 契约。
- **默认收紧**：REST 默认关闭且只监听 `127.0.0.1`；MCP/REST 的 URL 解析、格式与下载入口默认禁用（`network_disabled`），需操作者显式 `--allow-network` 才为受信本机/桌面流程开启；MCP `push_to_aihot` 强制仅 dry-run；MCP 不暴露任何 Cookie 参数。
- **Agent 视频采集（开发版）**：macOS 包内提供独立 stdio 进程 `Contents/MacOS/litchi-mcp` 与 `Contents/Resources/skills/litchi-download`，无需启动桌面窗口。`resolve_url` 支持 `includeMediaUrls`、`statistics`（views/likes/comments/shares/favorites）与 `structuredContent`；`health.mcp.networkEnabled` 如实反映是否显式开启 `--allow-network`。抖音公开短链元数据实测返回 3 个候选格式（2 个无水印端点候选、1 个带水印），播放量返回 0 不代表实际播放量；仅有限样本，不承诺普适。
- **匿名公开分享页前置（仅公开分享视频）**：抖音短链/分享页先尝试匿名公开分享页 `_ROUTER_DATA` → `play_addr.uri` → 公开 `aweme.snssdk.com/aweme/v1/play/` 候选（0 Cookie、0 签名、仅 Python 标准库，不引入第三方代码；上游 `moehans-official/DouyinSolver` 实测 404 未引入）。SSR 直出 `playwm`/带水印候选显式标 `watermark=true`，默认下载只尝试无端点水印标记候选（`public-play-1080p` → `720p`），不会把带水印候选标成无水印；失败/限流/结构变化回退既有显式本机 Cookie 提示。可用 `LITCHI_DOUYIN_PUBLIC_SSR=0` 禁用；仅对 1 条公开样本真实实测，不承诺普适或永久可用。
- **显式本机 Cookie（仅用户主动授权）**：桌面「Cookie 来源」可显式选择本机浏览器（Chrome/Safari/Edge/Firefox 等 yt-dlp 支持项）或由用户主动选择 cookie 文件，仅在用户点击解析/下载时于本机交给 yt-dlp；不自动读取默认浏览器，不读取/打印/保存/上传/写入 Cookie，不写入任务 payload/manifest/日志。CLI/API 使用显式 `--cookies-from-browser` / `--cookies-file` 或 `cookiesFromBrowser` / `cookiesFile` 字段；权限/Keychain 失败与 Fresh cookies 均返回可操作中文错误（如 `cookies_required` / `cookies_permission_denied`），不伪装成功。
- **本机采集受控且有边界**：Go 采集服务默认禁用，只在用户显式 `--enable` + 显式回环 `http://` 上游 + 会话令牌时启动；数据面是固定上游受限反向代理并要求令牌与 Host/Origin 校验。**不安装 CA、不做 TLS 拦截/解密、不修改系统代理、不采集第三方流量**。
- **桌面采集器（开发版）**：Tauri 2 + Rust/WASM，启动即显示资源库、采集看板、来源详情与下载三个标签页；批量粘贴分享文案/链接（按序去重，最多 30 个来源，停止后保留失败和未处理项），筛选并复制媒体原链（含无水印候选筛选），按来源保存最多 8 个标签与 1000 字备注，在看板按标签分列、无标签归入「未归类」，抖音来源可在资源行、看板卡片或来源详情一键在默认浏览器打开原视频页面；可选本机明文历史默认关闭，JSON/CSV 导出按资源行去重并包含标签与备注。已发布安装包不含这些开发版改动。
- **如实标注边界**：不提供也不承诺“全平台覆盖”“原画 / 无损”“无水印 / 去水印”或任何受保护内容绕过。

## 快速开始

前置：Python ≥ 3.11（本项目用 uv 管理 CPython 3.12）与 uv；ffmpeg / ffprobe（用于音视频合并与合成测试媒体）；Go ≥ 1.22（仅可选构建采集服务）。测试与示例只使用本机回环 fixtures 与自制合成媒体，不访问第三方站点。以下各段命令均从仓库根目录开始。

### 安装（最短路径）

```bash
cd core
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python 'yt-dlp==2026.12.12'

PYTHONPATH=src .venv/bin/python -m litchi_download version   # 0.5.4
PYTHONPATH=src .venv/bin/python -m litchi_download health
PYTHONPATH=src .venv/bin/python -m litchi_download platforms --json   # 离线读取登记与探测快照
```

### 自制媒体 quickstart（仅本机合成媒体）

在仓库根目录执行，用 ffmpeg 生成 1 秒合成视频并通过 `127.0.0.1` 回环 HTTP 提供，再用 CLI 解析并下载；不访问任何第三方站点。

```bash
DEMO="$(mktemp -d)"
mkdir -p "$DEMO/out"
ffmpeg -hide_banner -loglevel error -y \
  -f lavfi -i "testsrc=size=320x240:rate=15:duration=1" \
  -f lavfi -i "sine=frequency=440:duration=1" \
  -c:v libx264 -pix_fmt yuv420p -c:a aac -shortest "$DEMO/clip.mp4"
python3 -m http.server 18765 --bind 127.0.0.1 --directory "$DEMO" >/dev/null 2>&1 &
SERVER_PID=$!
sleep 0.5
cd core
PYTHONPATH=src .venv/bin/python -m litchi_download resolve http://127.0.0.1:18765/clip.mp4
PYTHONPATH=src .venv/bin/python -m litchi_download download http://127.0.0.1:18765/clip.mp4 --output "$DEMO/out"
cd ..
kill "$SERVER_PID"
ls "$DEMO/out"   # 媒体文件 + manifest.json（含 SHA-256 校验值）
```

若 `18765` 端口被占用，替换为其他本机端口即可。

### 本机回归

```bash
cd capture
test -z "$(gofmt -l .)" && go vet ./... && go test -count=1 ./... && go build -o bin/litchi-capture ./cmd/litchi-capture

cd ../core
LITCHI_CAPTURE_BIN="$PWD/../capture/bin/litchi-capture" PYTHONPATH=src .venv/bin/python -m unittest discover -s tests   # 103 个本机回环/防御性回归用例
```

桌面端的隔离工具链安装、无头构建/测试与手动运行步骤见 [`desktop/README.md`](desktop/README.md)。

## 架构

```text
┌──────────────────────────────────────────────────────────────┐
│ 桌面 UI：Tauri 2 壳 + Rust/WASM 页面（desktop/）            │
│ 启动即显示采集面板；9 个类型化 IPC → 回环核心 / 原视频 / 本机导出 │
│ 令牌留在宿主；采集器支持标签/备注/看板、原链复制与导出     │
└──────────────────────────────┬───────────────────────────────┘
                               │ 本地回环 HTTP/JSON
┌──────────────────────────────▼───────────────────────────────┐
│ 薄适配器：CLI │ stdio MCP（11 工具；安装版 litchi-mcp + Skill）│
│           仅回环 REST + OpenAPI（11 路由）                  │
│           AIHOT 推送客户端（默认 dry-run，MCP 仅 dry-run）    │
└──────────────────────────────┬───────────────────────────────┘
                               │ 同一套核心操作与 JSON 契约
┌──────────────────────────────▼───────────────────────────────┐
│ Python 统一核心（core/）                                     │
│ 解析/格式/元数据统计/下载/任务/取消/平台矩阵/采集控制/AIHOT/健康 │
│ 外部依赖：yt-dlp==2026.12.12（不复制源码）                   │
│ 按用户隔离状态目录（0700/0600、原子写入、队列独占锁）        │
└──────────────────────────────┬───────────────────────────────┘
                               │ 仅用户显式开启 + 显式回环 HTTP 上游
┌──────────────────────────────▼───────────────────────────────┐
│ Go 回环采集服务（capture/，默认禁用）                        │
│ 仅绑定 127.0.0.1；数据面固定上游受限反向代理 + 会话令牌      │
│ 不装 CA、不拦截/解密 TLS、不改系统代理、不采集第三方流量     │
└──────────────────────────────────────────────────────────────┘
```

数据流原则：所有入口复用同一套核心操作，不复制业务逻辑；桌面端只调用固定回环核心；采集只在用户显式授权且配置的回环上游范围内运行；AIHOT 只做独立可选推送客户端，不改 AIHOT。详见 [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)。

## Agent 接入与桌面端

### Agent 接入（CLI / MCP / REST / AIHOT）

- **CLI**：`PYTHONPATH=core/src core/.venv/bin/python -m litchi_download <command>`；命令与示例见 [`docs/agent-integration.md`](docs/agent-integration.md)。
- **stdio MCP**：安装版直接运行 `/Applications/litchi-download.app/Contents/MacOS/litchi-mcp --allow-network`（受信环境显式开启 URL 工具，不传则默认禁网）；源码运行 `python -m litchi_download mcp --output-dir <绝对路径>`。由 MCP 客户端显式拉起，不监听网络，固定 11 个工具且输入 schema 均为 `additionalProperties: false`；`resolve_url(url, includeMediaUrls?)` 默认不返回媒体原链，开启后返回可能带临时凭据的 `formats[].mediaUrl`；返回同时含 `content[0].text` 与 `structuredContent`，`health.mcp.networkEnabled` 反映网络开关。`push_to_aihot` 仅 dry-run，`sniff_start` 无参数且只使用操作者配置的 `LITCHI_CAPTURE_UPSTREAM`。随包 Skill 位于 `/Applications/litchi-download.app/Contents/Resources/skills/litchi-download`，仓库版见 [`skills/litchi-download/SKILL.md`](skills/litchi-download/SKILL.md)；Claude Code / Codex / Cursor 配置见 [`docs/agent-integration.md`](docs/agent-integration.md)。
- **仅回环 REST + OpenAPI**：默认关闭；需 `LITCHI_REST_TOKEN`（≥32 个非空白字符）+ `serve --enable --port <PORT> --output-dir <绝对路径>`；只绑定 `127.0.0.1`，校验 `Host` / `Origin`，全部路由 Bearer 鉴权；`/v1/resolve`、`/v1/formats`、`/v1/downloads` 默认 `403 network_disabled`，仅受信本机/桌面流程显式加 `--allow-network`。`/v1/resolve` 支持显式 `includeMediaUrls`（默认 `false`）与可选 `cookiesFromBrowser` / `cookiesFile`（不默认、不自动探测、不进入 payload/manifest/日志）。OpenAPI 3.1 契约见 [`contracts/openapi.json`](contracts/openapi.json) 与 `GET /openapi.json`。
- **AIHOT 推送**：`aihot push --dry-run --json < items.json` 默认只预览；`--send` 才实推，且目的地与令牌只来自本机环境变量 `LITCHI_AIHOT_BASE_URL` / `LITCHI_AIHOT_INGEST_TOKEN`；MCP `push_to_aihot` 强制 dry-run。详见 [`docs/aihot-push.md`](docs/aihot-push.md)。

### 桌面端（`desktop/`）

- Tauri 2 壳 + Rust/WASM 页面，开发版宿主仅暴露 9 个类型化命令：`core_health` / `resolve_link` / `submit_download` / `cancel_job` / `queue_page` / `pick_cookie_file` / `reveal_download` / `export_resources` / `open_douyin_video`；不启用 shell / fs / http / opener 插件，严格 CSP，`LITCHI_REST_TOKEN` 只在宿主进程内使用。`open_douyin_video(url)` 仅接受 HTTPS 抖音域名白名单（默认端口、无凭据），经 `/usr/bin/open` 在默认浏览器打开原视频页面。
- 只调用固定回环核心（`LITCHI_DESKTOP_CORE_URL`，默认 `http://127.0.0.1:8765`，仅允许 `http://127.0.0.1:<端口>`）；人工启动核心时显式加 `--allow-network` 才可解析/下载 URL。
- 启动即显示采集面板（资源库、采集看板、来源详情与下载）；支持批量采集（最多 30 个来源、按序去重、停止后续）、资源搜索/类型/水印/标签筛选、媒体原链复制（含无水印候选）、标签/备注与看板分组、抖音来源一键打开原视频页面、可选本机历史（默认关闭）和 JSON/CSV 导出（宿主生成文件名，不接收页面路径）。另保留链接解析、显式 Cookie 来源选择（默认匿名）、格式选择、下载进度与取消、中文错误与重试、在访达中显示、空态/错误态、分页 + 虚拟列表。构建、隔离工具链、手动运行与未测项见 [`desktop/README.md`](desktop/README.md)。

## 已验证 / 未验证矩阵

| 模块 | 已验证（本机 / CI） | 未验证 / 边界 |
|---|---|---|
| Python 核心 + CLI | 103 个本机回环/防御性回归用例通过（skipped=8；含失败分类中文映射、任务错误记录、元数据互动统计与抖音公开分享页匿名 SSR 离线 fixture/水印标记/回退/上限/取消清理回归）；干净虚拟环境安装 `yt-dlp==2026.12.12` 后，本机合成媒体 resolve/download 产生含 SHA-256 的 manifest；仅业主提供的 1 条公开视频做过匿名下载实测（1080p / 37,973,645 bytes，临时媒体已删，见 `docs/douyin-public-ssr-2026-12-28.md`） | 未运行其他第三方平台 extractor；抖音图文/图集/实况/直播/付费/私密等未支持；未批量/多作品验证；不承诺普适或永久可用；快手未支持 |
| 适配器（MCP / REST / AIHOT） | MCP 11 工具与 REST 11 路由的回环测试、Bearer 鉴权、Host/Origin 校验、URL 网络默认禁用、MCP AIHOT 强制 dry-run；Python MCP SDK 1.30.0 实测默认禁网、显式 `--allow-network`、`structuredContent` 与 1 条公开抖音短链元数据（3 个候选格式，播放量返回 0 不推断实际播放量）；安装版回环合成视频解析/下载/哈希校验通过；AIHOT 仅用 dry-run 与本机专用测试 HTTP 服务验证 | 真实抖音下载、其他公网/多客户端并发压测与 T3 新会话调用未测；未向真实 AIHOT 发写请求；Windows/Linux 锁语义未测 |
| Go 回环采集 | `gofmt`/`go vet`/`go test`/构建通过；本机回环自制媒体 + 会话令牌 + Host/Origin/限额/停止释放验证 | 仅本机回环明文 `http://`；HTTPS 上游、外部目标、CONNECT、第三方流量、Linux/Windows 运行未测；不装 CA、不做 TLS 拦截/解密 |
| 桌面前端 | 当前开发版：Rust model 11 / host 2 / 回环集成 1 / shell 4 通过；Chrome 冒烟覆盖启动即显示采集面板、批量采集、筛选、标签/备注、看板分组、搜索、重复采集保留标注、抖音原视频入口与错误态、非抖音隐藏、空态与分页；隐藏原生 WKWebView 实测标签/看板、JSON/CSV 写读、历史重载恢复与删除、`open_douyin_video` 校验；独立 arm64 开发版应用包验收 11/11、无残留核心；本机已安装并启动该 0.5.4 未签名开发版；业主实测最新开发版抖音视频通过（2027-01-02，仅有限样本）。公开 v0.5.4 包为较早下载器构建，证据见项目总结 | **系统剪贴板、真实第三方实网批量采集、长时稳定性、真实 rAF 帧时间、4 小时/50,000 事件与空闲内存/CPU、WebKit XPC 内存、服务端完全停滞时的协作取消未测**；未签名/未公证、Gatekeeper 拒绝，未做真实双击安装；未捆绑 ffmpeg；Linux/Windows 桌面运行未验证 |
| 平台登记（15 个） | 只读 yt-dlp `2026.12.12` 支持度登记 + 2026-12-27 合规探测快照（`metadata_found` 6、`metadata_missing` 4、`skipped_robots` 5） | **不等同平台可用或覆盖**；未运行 extractor、未读登录态/Cookie、未绕过任何风控/会员/地区限制；详见 [`docs/platform-coverage.md`](docs/platform-coverage.md) |
| CI / Release | GitHub Actions CI（`test` + `desktop`）在当前 `main` 通过：Go 格式/vet/test/build、ruff、JSON 契约、Python 用例、Rust 格式/model/host/loopback 集成/WASM/壳编译检查；v0.5.4 已作为 GitHub prerelease 公开，附件为 `litchi-download-0.5.4-macos-arm64-unsigned-unnotarized.dmg` 与 `SHA256SUMS.txt` | Release 工作流仅由 `v*` tag 触发；流程包含 gate、CI、arm64 unsigned 构建与隐藏 WebView 验收、独立产物复核和 prerelease 发布；明确标注 unsigned/unnotarized、macOS arm64、系统可能阻止，不提供 Gatekeeper 绕过指引；签名/公证、可见前台长时稳定性与 Windows/Linux 桌面仍未验证 |

## 安全限制

- 不网关化：不安装 CA、不做 TLS 拦截/解密、不修改系统代理、不采集第三方流量；不内置账号/Cookie/密钥；不自动读取默认浏览器 Cookie，仅在用户显式选择本机浏览器或 cookie 文件并主动解析/下载时交给本机 yt-dlp，Cookie 内容不读取/打印/保存/上传/入 manifest/日志。
- 仅回环：MCP 不监听网络；REST 默认关闭且只绑定 `127.0.0.1`；状态目录按用户隔离（`0700`/`0600`），拒绝符号链接、非本人目录与相对路径，原子写入；AIHOT 队列使用独占文件锁拒并发写。
- 最小暴露面：下载输出根目录由服务启动参数/环境变量固定；接口不接受任意命令、任意文件路径或任意采集上游；日志不记录令牌、查询参数、请求头或请求体。
- 原链与导出：媒体原链默认不返回，显式 `includeMediaUrls` 后才返回，可能包含临时授权参数；桌面导出文件与可选本机历史均在本机明文保存原链，默认历史关闭，请勿公开分享。
- 边界提醒：显式开启 `--allow-network` 后，yt-dlp 仍可访问任意 `http`/`https` 目标，该开关面向受信本机/桌面流程而非沙箱；同账号已被入侵的本地进程不在令牌保护模型内。

完整安全模型、漏洞报告入口与已知非保护范围见 [`SECURITY.md`](SECURITY.md)。

## 文档

- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — 架构、合规边界、契约与阶段状态
- [`docs/PROJECT-SUMMARY.md`](docs/PROJECT-SUMMARY.md) — 公开 v0.5.4 发行状态与当前 main 开发版交接
- [`docs/agent-integration.md`](docs/agent-integration.md) — Claude Code / Codex / Cursor 的 MCP 配置、CLI 与 REST 用法
- [`docs/platform-coverage.md`](docs/platform-coverage.md) — 15 平台登记、合规探测证据、抖音边界与未测项
- [`docs/aihot-push.md`](docs/aihot-push.md) — AIHOT 推送环境变量、队列/状态机与限制
- [`docs/RELEASE-CHECKLIST.md`](docs/RELEASE-CHECKLIST.md) — v0.5.0 发布准备历史清单
- [`docs/macos-release-signing.md`](docs/macos-release-signing.md) — unsigned/unnotarized macOS arm64 技术预览预发布流程与配置清单、fail-closed 闸门、CPython 嵌套签名/许可/干净 macOS 评估（未来签名路径因缺凭据 NOT RUN）
- [`docs/DEVELOPMENT-LOG.md`](docs/DEVELOPMENT-LOG.md) — P0–P6、桌面端与安全加固的开发、验证记录
- [`desktop/README.md`](desktop/README.md) — Tauri 2 壳 + Rust/WASM 页面、桥接权限、构建与实测/未测边界
- [`skills/litchi-download/SKILL.md`](skills/litchi-download/SKILL.md) — Agent 使用技能说明
- [`SECURITY.md`](SECURITY.md) — 安全策略、边界与漏洞报告

## 上游与许可

- 本项目：Apache License 2.0，详见 [`LICENSE`](LICENSE) 与 [`NOTICE`](NOTICE)。
- 上游参考：yt-dlp（The Unlicense，仅作为锁定版本 `2026.12.12` 的外部依赖安装调用，未复制源码）；res-downloader（Apache-2.0，仅只读调研，未使用其代码）。
