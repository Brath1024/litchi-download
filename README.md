# litchi-download

[English](README.en.md) | 简体中文

**一个面向合法、获授权内容工作流的开源技术参考实现**：用 Python 统一核心封装 yt-dlp（外部依赖，不复制源码），通过 CLI、stdio MCP 与仅回环 REST + OpenAPI 薄适配器对外提供能力，配套 Tauri 2 壳 + Rust/WASM 桌面前端、仅面向**本机显式授权回环 HTTP 测试源**的 Go 采集服务，以及默认 dry-run 的 AIHOT 推送客户端。

> **下载与当前状态**：[公开 v0.5.4 技术预览](https://github.com/Brath1024/litchi-download/releases/tag/v0.5.4)（[DMG](https://github.com/Brath1024/litchi-download/releases/download/v0.5.4/litchi-download-0.5.4-macos-arm64-unsigned-unnotarized.dmg) / [同版校验清单](https://github.com/Brath1024/litchi-download/releases/download/v0.5.4/SHA256SUMS.txt)）。macOS 11+ / Apple Silicon arm64，未获 Developer ID 签名、未公证、Gatekeeper 拒绝，未捆绑 ffmpeg。本包由标签提交 `bbb7985` 的干净检出在本机构建；托管 Release 验证因容量取消，未完成托管发布。公开下载包已通过哈希、镜像/版本/架构/许可检查及隐藏原生 WKWebView 11/11；该公开包未复测可见窗口和双击安装。[中文项目总结与交接](docs/PROJECT-SUMMARY.md)列出大小/哈希、改进、使用与验证边界；[官网](https://litchi-download.litchiuniverse.com/zh/)与[安装页](https://litchi-download.litchiuniverse.com/zh/macos/)已独立核验，下载与校验链接均指向同一公开 v0.5.4。

> ⚠️ 仅用于合法、获授权的内容与技术研究。请遵守目标平台服务条款、robots 协议与著作权法律；**不绕过 DRM、付费墙、验证码、风控或访问控制**；不内置账号、Cookie 或任何密钥。自动化验证只使用本机回环合成媒体与 fixtures，不下载第三方媒体。

## 为什么值得看 / 能力概览

- **一套核心，薄适配器**：CLI、stdio MCP（11 个固定工具）、仅回环 REST + OpenAPI（11 条路由）调用同一套 Python 核心操作与共享 JSON 契约。
- **默认收紧**：REST 默认关闭且只监听 `127.0.0.1`；MCP/REST 的 URL 解析、格式与下载入口默认禁用（`network_disabled`），需操作者显式 `--allow-network` 才为受信本机/桌面流程开启；MCP `push_to_aihot` 强制仅 dry-run；MCP 不暴露任何 Cookie 参数。
- **匿名公开分享页前置（仅公开分享视频）**：抖音短链/分享页先尝试匿名公开分享页 `_ROUTER_DATA` → `play_addr.uri` → 公开 `aweme.snssdk.com/aweme/v1/play/` 候选（0 Cookie、0 签名、仅 Python 标准库，不引入第三方代码；上游 `moehans-official/DouyinSolver` 实测 404 未引入）。SSR 直出 `playwm`/带水印候选显式标 `watermark=true`，默认下载只尝试无端点水印标记候选（`public-play-1080p` → `720p`），不会把带水印候选标成无水印；失败/限流/结构变化回退既有显式本机 Cookie 提示。可用 `LITCHI_DOUYIN_PUBLIC_SSR=0` 禁用；仅对 1 条公开样本真实实测，不承诺普适或永久可用。
- **显式本机 Cookie（仅用户主动授权）**：桌面「Cookie 来源」可显式选择本机浏览器（Chrome/Safari/Edge/Firefox 等 yt-dlp 支持项）或由用户主动选择 cookie 文件，仅在用户点击解析/下载时于本机交给 yt-dlp；不自动读取默认浏览器，不读取/打印/保存/上传/写入 Cookie，不写入任务 payload/manifest/日志。CLI/API 使用显式 `--cookies-from-browser` / `--cookies-file` 或 `cookiesFromBrowser` / `cookiesFile` 字段；权限/Keychain 失败与 Fresh cookies 均返回可操作中文错误（如 `cookies_required` / `cookies_permission_denied`），不伪装成功。
- **本机采集受控且有边界**：Go 采集服务默认禁用，只在用户显式 `--enable` + 显式回环 `http://` 上游 + 会话令牌时启动；数据面是固定上游受限反向代理并要求令牌与 Host/Origin 校验。**不安装 CA、不做 TLS 拦截/解密、不修改系统代理、不采集第三方流量**。
- **桌面端同栈**：Tauri 2 壳 + 用 Rust 编译为 WASM 的页面（不用 TypeScript / React），仅通过 7 个类型化 IPC 命令调用固定回环核心。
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
LITCHI_CAPTURE_BIN="$PWD/../capture/bin/litchi-capture" PYTHONPATH=src .venv/bin/python -m unittest discover -s tests   # 60 个本机回环/防御性回归用例
```

桌面端的隔离工具链安装、无头构建/测试与手动运行步骤见 [`desktop/README.md`](desktop/README.md)。

## 架构

```text
┌──────────────────────────────────────────────────────────────┐
│ 桌面 UI：Tauri 2 壳 + Rust/WASM 页面（desktop/）            │
│ 7 个类型化 IPC 命令 → 固定回环核心（Bearer 令牌只在宿主进程内）│
└──────────────────────────────┬───────────────────────────────┘
                               │ 本地回环 HTTP/JSON
┌──────────────────────────────▼───────────────────────────────┐
│ 薄适配器：CLI │ stdio MCP（11 工具）│ 仅回环 REST + OpenAPI（11 路由）│
│           AIHOT 推送客户端（默认 dry-run，MCP 仅 dry-run）    │
└──────────────────────────────┬───────────────────────────────┘
                               │ 同一套核心操作与 JSON 契约
┌──────────────────────────────▼───────────────────────────────┐
│ Python 统一核心（core/）                                     │
│ 解析/格式/下载/任务/取消/平台矩阵/采集控制/AIHOT 推送/健康   │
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
- **stdio MCP**：`python -m litchi_download mcp --output-dir <绝对路径>`；由 MCP 客户端显式拉起，不监听网络，固定 11 个工具且输入 schema 均为 `additionalProperties: false`；URL 网络工具默认禁用（仅显式 `--allow-network` 开启），`push_to_aihot` 仅 dry-run，`sniff_start` 无参数且只使用操作者配置的 `LITCHI_CAPTURE_UPSTREAM`。Claude Code / Codex / Cursor 配置见 [`docs/agent-integration.md`](docs/agent-integration.md)，Agent 技能说明见 [`skills/litchi-download/SKILL.md`](skills/litchi-download/SKILL.md)。
- **仅回环 REST + OpenAPI**：默认关闭；需 `LITCHI_REST_TOKEN`（≥32 个非空白字符）+ `serve --enable --port <PORT> --output-dir <绝对路径>`；只绑定 `127.0.0.1`，校验 `Host` / `Origin`，全部路由 Bearer 鉴权；`/v1/resolve`、`/v1/formats`、`/v1/downloads` 默认 `403 network_disabled`，仅受信本机/桌面流程显式加 `--allow-network`。可选显式 `cookiesFromBrowser` / `cookiesFile`（不默认、不自动探测、不进入 payload/manifest/日志）。OpenAPI 3.1 契约见 [`contracts/openapi.json`](contracts/openapi.json) 与 `GET /openapi.json`。
- **AIHOT 推送**：`aihot push --dry-run --json < items.json` 默认只预览；`--send` 才实推，且目的地与令牌只来自本机环境变量 `LITCHI_AIHOT_BASE_URL` / `LITCHI_AIHOT_INGEST_TOKEN`；MCP `push_to_aihot` 强制 dry-run。详见 [`docs/aihot-push.md`](docs/aihot-push.md)。

### 桌面端（`desktop/`）

- Tauri 2 壳 + Rust/WASM 页面，生产宿主仅暴露 7 个类型化命令：`core_health` / `resolve_link` / `submit_download` / `cancel_job` / `queue_page` / `pick_cookie_file` / `reveal_download`；不启用 shell / fs / http / opener 插件，严格 CSP，`LITCHI_REST_TOKEN` 只在宿主进程内使用。
- 只调用固定回环核心（`LITCHI_DESKTOP_CORE_URL`，默认 `http://127.0.0.1:8765`，仅允许 `http://127.0.0.1:<端口>`）；人工启动核心时显式加 `--allow-network` 才可解析/下载 URL。
- 已实现链接解析、显式 Cookie 来源选择（本机浏览器或原生文件选择器，默认匿名）、格式选择、解析/下载进行中状态、下载进度与队列取消、失败中文可操作说明、失败任务/解析一键重试、下载完成后「在访达中显示」保存位置、空态/错误态、宿主分页 + 虚拟列表；无头构建/测试、隐藏原生 WKWebView，以及候选 DMG 的可见前台主路径验证通过。构建、隔离工具链、手动运行与未测项见 [`desktop/README.md`](desktop/README.md)。

## 已验证 / 未验证矩阵

| 模块 | 已验证（本机 / CI） | 未验证 / 边界 |
|---|---|---|
| Python 核心 + CLI | 102 个本机回环/防御性回归用例通过（skipped=8；含失败分类中文映射与任务错误记录回归）；含抖音公开分享页匿名 SSR 离线 fixture、水印显式标记/回退/脱敏/上限/取消清理回归；干净虚拟环境安装 `yt-dlp==2026.12.12` 后，本机合成媒体 resolve/download 产生含 SHA-256 的 manifest；仅业主提供的 1 条公开视频做匿名实测（1080p / 37,973,645 bytes，临时媒体已删，见 `docs/douyin-public-ssr-2026-12-28.md`） | 未运行任何第三方平台 extractor（抖音公开分享页除外）；抖音图文/图集/实况/直播/付费/私密等未支持；未批量/多作品验证；不承诺普适或永久可用；快手未支持 |
| 适配器（MCP / REST / AIHOT） | MCP 11 工具与 REST 11 路由的回环测试、Bearer 鉴权、Host/Origin 校验、URL 网络默认禁用、MCP AIHOT 强制 dry-run、AIHOT 仅用 dry-run 与本机专用测试 HTTP 服务验证 | 公网/多客户端并发压测与官方 SDK 互操作未测；未向真实 AIHOT 发写请求；Windows/Linux 锁语义未测 |
| Go 回环采集 | `gofmt`/`go vet`/`go test`/构建通过；本机回环自制媒体 + 会话令牌 + Host/Origin/限额/停止释放验证 | 仅本机回环明文 `http://`；HTTPS 上游、外部目标、CONNECT、第三方流量、Linux/Windows 运行未测；不装 CA、不做 TLS 拦截/解密 |
| 桌面前端 | model 9 / host 2 / 回环集成 1 / shell 3 通过；隐藏窗口原生 WKWebView 0.5.4 历史 3/3（启动 p50 542.7ms、下载 217–376ms、取消 124–235ms），最终候选 DMG 11/11（隐藏启动 1073.28ms、下载 123ms、取消 233ms、失败重试、无残留核心）；最终 DMG 可见前台真实启动验证首启/异常输入/解析/下载/访达定位、批量队列、取消、断网恢复与重试、同 URL 两次下载独立保存、404 解析重试；`⌘Q` 后应用与捆绑核心均退出；同版功能候选的 QuickTime 实播 1 个合成文件和 1 个获准公开样本 | **真实 rAF 帧时间、4 小时/50,000 事件与空闲内存/CPU、WebKit XPC 内存、服务端完全停滞时的协作取消未测**；未签名/未公证、Gatekeeper 拒绝、未发布，未做真实双击安装；未捆绑 ffmpeg；Linux/Windows 桌面运行未验证 |
| 平台登记（15 个） | 只读 yt-dlp `2026.12.12` 支持度登记 + 2026-12-27 合规探测快照（`metadata_found` 6、`metadata_missing` 4、`skipped_robots` 5） | **不等同平台可用或覆盖**；未运行 extractor、未读登录态/Cookie、未绕过任何风控/会员/地区限制；详见 [`docs/platform-coverage.md`](docs/platform-coverage.md) |
| CI / Release | 候选分支 GitHub Actions CI（`test` + `desktop`）已通过：Go 格式/vet/test/build、ruff、JSON 契约、60 个 Python 用例、Rust 格式/model/host/loopback 集成/WASM/壳编译检查；PR #2 新增无凭据闸门/预览校验负向测试、unsigned pruned pkg 构建与隐藏 WebView 11/11 验收、干净 macOS 兼容/许可/哈希校验与工作流静态断言（最新分支 CI 结果见 PR #2 checks） | Release 工作流仅由 `v*` tag 触发且**尚未触发**；已改为 GitHub prerelease 流程：gate（版本/tag、tag 提交已合并 main、重复 Release 幂等跳过、遗留 draft 失败）→ CI → arm64 `build-macos`（无需 Secrets，`--unsigned-prerelease` 构建 + `verify-macos-prerelease.sh` + 隐藏 WKWebView 首启/解析/合成媒体/取消校验，上传 `.pkg`/`SHA256SUMS.txt`）→ `verify-macos-artifact`（独立复核哈希/unsigned 标签/bundle 兼容/许可）→ `release`（draft prerelease→下载校验附件→公开；失败删 draft；防止源码版抢发/重复）；明确标注 unsigned/unnotarized、macOS arm64、系统可能阻止，不提供 Gatekeeper 绕过指引；无 tag、无 Release、无已发布产物；未发布包未上传；macOS 构建/隐藏验收不在 PR CI 内；Windows 未覆盖 |

## 安全限制

- 不网关化：不安装 CA、不做 TLS 拦截/解密、不修改系统代理、不采集第三方流量；不内置账号/Cookie/密钥；不自动读取默认浏览器 Cookie，仅在用户显式选择本机浏览器或 cookie 文件并主动解析/下载时交给本机 yt-dlp，Cookie 内容不读取/打印/保存/上传/入 manifest/日志。
- 仅回环：MCP 不监听网络；REST 默认关闭且只绑定 `127.0.0.1`；状态目录按用户隔离（`0700`/`0600`），拒绝符号链接、非本人目录与相对路径，原子写入；AIHOT 队列使用独占文件锁拒并发写。
- 最小暴露面：下载输出根目录由服务启动参数/环境变量固定；接口不接受任意命令、任意文件路径或任意采集上游；日志不记录令牌、查询参数、请求头或请求体。
- 边界提醒：显式开启 `--allow-network` 后，yt-dlp 仍可访问任意 `http`/`https` 目标，该开关面向受信本机/桌面流程而非沙箱；同账号已被入侵的本地进程不在令牌保护模型内。

完整安全模型、漏洞报告入口与已知非保护范围见 [`SECURITY.md`](SECURITY.md)。

## 文档

- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — 架构、合规边界、契约与阶段状态
- [`docs/agent-integration.md`](docs/agent-integration.md) — Claude Code / Codex / Cursor 的 MCP 配置、CLI 与 REST 用法
- [`docs/platform-coverage.md`](docs/platform-coverage.md) — 15 平台登记、合规探测证据、抖音边界与未测项
- [`docs/aihot-push.md`](docs/aihot-push.md) — AIHOT 推送环境变量、队列/状态机与限制
- [`docs/RELEASE-CHECKLIST.md`](docs/RELEASE-CHECKLIST.md) — 发布清单、缺口与补齐顺序（技术预览，未发布）
- [`docs/macos-release-signing.md`](docs/macos-release-signing.md) — unsigned/unnotarized macOS arm64 技术预览预发布流程与配置清单、fail-closed 闸门、CPython 嵌套签名/许可/干净 macOS 评估（未来签名路径因缺凭据 NOT RUN）
- [`docs/DEVELOPMENT-LOG.md`](docs/DEVELOPMENT-LOG.md) — P0–P6、桌面端与安全加固的开发、验证记录
- [`desktop/README.md`](desktop/README.md) — Tauri 2 壳 + Rust/WASM 页面、桥接权限、构建与实测/未测边界
- [`skills/litchi-download/SKILL.md`](skills/litchi-download/SKILL.md) — Agent 使用技能说明
- [`SECURITY.md`](SECURITY.md) — 安全策略、边界与漏洞报告

## 上游与许可

- 本项目：Apache License 2.0，详见 [`LICENSE`](LICENSE) 与 [`NOTICE`](NOTICE)。
- 上游参考：yt-dlp（The Unlicense，仅作为锁定版本 `2026.12.12` 的外部依赖安装调用，未复制源码）；res-downloader（Apache-2.0，仅只读调研，未使用其代码）。
