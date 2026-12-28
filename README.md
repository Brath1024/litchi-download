# litchi-download

[English](README.en.md) | 简体中文

荔枝宇宙开源的下载 / 采集技术参考项目：以 Python 统一核心封装 **yt-dlp**（外部依赖，不复制源码），提供 CLI、stdio MCP、仅回环 REST + OpenAPI 薄适配器、仅面向**本机显式授权回环 HTTP 测试源**的 Go 采集服务，以及 Tauri 2 壳 + Rust/WASM 桌面前端（不用 TypeScript；无头构建/测试与隐藏窗口原生 WKWebView 真实 IPC 验证通过，**可见前台窗口、真实帧时间与长时稳定性未测**）；AIHOT 推送客户端默认 dry-run。res-downloader 仅作只读调研，未使用其代码。

> ⚠️ 仅用于合法、获授权的内容与技术研究。请遵守目标平台服务条款、robots 协议与著作权法律；**不绕过 DRM、付费墙、验证码、风控或访问控制**；不内置账号、Cookie 或任何密钥。自动化验证只使用本机回环合成媒体与 fixtures，不下载第三方媒体。

## 当前状态（安全加固修订，尚未发布）

- 版本：核心包 `0.5.0`（`core/pyproject.toml`），目前仅源代码形态；**尚无 GitHub Release、版本 tag、预编译包或桌面安装包**。
- 已实现：Python 统一核心；CLI / stdio MCP / 仅回环 REST + OpenAPI（11 条路由）；AIHOT 推送客户端（默认 dry-run，MCP 仅 dry-run，实推仅显式 CLI `--send`）；Go 回环采集服务（默认禁用；数据面会话令牌 + Host/Origin 校验；Agent 采集只读操作者配置 `LITCHI_CAPTURE_UPSTREAM`）；Agent URL 网络入口默认禁用（yt-dlp 出站无法可靠约束，MCP/REST 需显式 `--allow-network`，不做简单字符串过滤）；状态目录按用户隔离、拒绝符号链接/非本人目录、原子写入并对 AIHOT 队列加独占锁；Tauri 2 壳 + Rust/WASM 桌面页面（链接解析、格式选择、下载进度与队列取消、空态/错误、宿主分页 + 虚拟列表；无头构建/测试通过，并用隐藏窗口原生 WKWebView 验证真实 IPC 与真实核心合成媒体路径；item 164 取消响应已修复，隐藏短程 10 轮 101–247ms ≤300ms）；CI 与 Release 工作流文件（发布准备，未触发过）。
- 未实现 / 未验证：可见前台桌面窗口、真实 rAF 帧时间、4 小时/50,000 事件与空闲内存/CPU 等长时指标、服务端完全停滞无数据时的协作取消、桌面安装包与签名（`bundle.active=false`，无 `.app`/`.dmg`）；真实第三方平台 extractor / 采集实测；抖音图文 note；真实抖音短链在线跳转；快手提取；发布产物打包。
- 实测仅限本机无头 / 隐藏窗口：合成媒体 + `127.0.0.1` 回环 HTTP fixtures + 本机 Python/Go/Rust 测试。**未对任何第三方平台运行 extractor 或下载媒体**，未连接平台账号 / Cookie，未向真实 AIHOT 写请求；桌面端无头 Chrome 冒烟使用 mock `__TAURI_INTERNALS__.invoke`（辅助回归），隐藏原生 WKWebView 测试宿主使用真实 Tauri IPC 与真实 Python 核心。

## 能力与实测边界

不提供也**不承诺**“全平台覆盖”“原画 / 无损”“无水印”“去水印”，或任何 DRM / 付费墙 / 访问控制绕过。

| 能力 | 现状 | 已实测 / 未测 |
|---|---|---|
| 解析 / 格式 / 下载（yt-dlp 封装） | CLI / Python API 可用；**MCP / REST 默认禁用**（`network_disabled`），仅显式 `--allow-network` 的受信本机/桌面流程开启 | 仅回环合成 `clip.mp4` 与 ffmpeg 合成音视频合并；真实平台 extractor 未测 |
| 平台登记（15 个） | `platforms --json` 登记 + 2026-12-27 合规探测快照 | 只读 yt-dlp `2026.12.12` 源码登记 + robots 门禁单次匿名页探测；`metadata_found` 6、`metadata_missing` 4、`skipped_robots` 5；**不等同平台可用或覆盖** |
| 抖音 | 分享文本 / 规范 `/video/<id>` / 短链安全规范化（仅读取 `Location`）；图文 note 返回 `unsupported_note` | 仅离线 fixtures 与 robots 门禁；真实短链在线跳转、媒体 CDN 直链、`DouyinIE` 提取均未实测 |
| 快手 | 不支持（yt-dlp `2026.12.12` 无 extractor），仅记录后续方案 | 未实现、未测 |
| 其他平台（B 站、小红书、微博、西瓜、优酷、爱奇艺、腾讯、YouTube、TikTok、X、Instagram、Vimeo、Twitch） | 仅登记与探测快照 | 未运行 extractor、未下载媒体、未绕过登录 / 会员 / 风控 / 地区限制 |
| 本机回环采集（Go） | 可选，**默认禁用** | 仅 `--enable` + 显式回环 `http://` 上游 + 会话令牌；控制面与数据面均需会话令牌，数据面校验 Host/Origin；固定上游受限反向代理；Agent 入口不接受上游参数，仅用 `LITCHI_CAPTURE_UPSTREAM`；仅本机回环合成媒体验证；**不安装 CA、不做 TLS 拦截 / 解密、不改系统代理、不采集外部目标或第三方流量** |
| AIHOT 推送 | CLI / Python API **默认 dry-run**；**MCP 强制仅 dry-run**（拒绝 `dryRun=false`） | 仅 dry-run 与本机专用测试 HTTP 服务；未向真实 AIHOT 写请求；实推只保留显式 CLI 人工 `--send` + 本机环境变量 |
| 桌面 UI | Tauri 2 壳 + Rust→WASM 页面，**无头构建/测试与隐藏原生 WKWebView 真实 IPC 验证通过**（未打包/未签名） | 模型/宿主/真实核心集成、WASM/release 构建、无头 Chrome（mock IPC）、隐藏窗口原生 WKWebView 3 轮真实路径 + item 164 修复后 10 轮（解析/格式/下载/取消/错误/重复取消/10k 队列）+ 短程采样（启动 ~0.43–0.78s、IPC p50 3ms、分页 7–15ms、主进程 RSS ~100–127MB、**取消点击→DOM 101–247ms n=10 ≤300ms**）；**可见前台窗口、真实 rAF 帧时间、WebKit XPC 内存、4 小时/50k 事件、停滞服务端取消未测** |

## 快速开始

前置：Python ≥ 3.11（本项目用 uv 管理 CPython 3.12）、uv；Go ≥ 1.22（仅构建采集服务）；ffmpeg / ffprobe（音视频合并与合成测试 fixture，可选）。测试仅使用本机回环 fixtures，不访问第三方站点。

```bash
cd core
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python 'yt-dlp==2026.12.12'

export PYTHONPATH=src
.venv/bin/python -m litchi_download version            # 0.5.0
.venv/bin/python -m litchi_download health
.venv/bin/python -m litchi_download platforms --json   # 离线读取登记与探测快照
.venv/bin/python -m unittest discover -s tests         # 60 个本机回环/防御性回归用例
```

构建 Go 采集服务（可选，产物被 `.gitignore` 忽略）：

```bash
cd capture
go vet ./... && go test -count=1 ./...
go build -o bin/litchi-capture ./cmd/litchi-capture
```

入口与边界：

- **CLI**：`PYTHONPATH=core/src core/.venv/bin/python -m litchi_download <command>`；命令与示例见 [`docs/agent-integration.md`](docs/agent-integration.md)。
- **stdio MCP**：`python -m litchi_download mcp --output-dir <abs-dir>`；由客户端显式拉起，不监听网络，固定 11 个工具，输入 schema 均为 `additionalProperties: false`；URL 网络工具默认禁用（仅显式 `--allow-network` 开启），`push_to_aihot` 仅 dry-run，`sniff_start` 无参数且需 `LITCHI_CAPTURE_UPSTREAM`。
- **仅回环 REST + OpenAPI**：默认关闭；需 `LITCHI_REST_TOKEN`（≥32 个非空白字符）+ `serve --enable --port <PORT> --output-dir <abs-dir>`；只绑定 `127.0.0.1`，校验 `Host` / `Origin`，全部路由 Bearer 鉴权；`/v1/resolve`、`/v1/formats`、`/v1/downloads` 默认 403 `network_disabled`，仅受信本机/桌面流程显式加 `--allow-network`。OpenAPI 3.1 契约见 [`contracts/openapi.json`](contracts/openapi.json) 与 `GET /openapi.json`。
- **回环采集**：`sniff start --upstream http://127.0.0.1:<port>`（仅本机自有 / 明确授权测试源；默认关闭）；Agent 入口（MCP/REST）只能启动操作者通过 `LITCHI_CAPTURE_UPSTREAM` 配置的回环上游，未配置即拒绝；数据面要求 `Authorization: Bearer <会话令牌>` 并校验 Host/Origin；不需要 CA，也不支持 HTTPS 上游。
- **AIHOT 推送**：`aihot push --dry-run --json < items.json` 默认只预览；`--send` 才实推（显式 CLI 人工路径），目的地与令牌只来自 `LITCHI_AIHOT_BASE_URL` / `LITCHI_AIHOT_INGEST_TOKEN`；MCP `push_to_aihot` 强制 dry-run。详见 [`docs/aihot-push.md`](docs/aihot-push.md)。
- **桌面端**：`desktop/` 为 Tauri 2 壳（5 个类型化命令：`core_health`/`resolve_link`/`submit_download`/`cancel_job`/`queue_page`）+ Rust/WASM 页面，仅调用固定回环核心；需 `LITCHI_REST_TOKEN`（≥32 字符），可选 `LITCHI_DESKTOP_CORE_URL`（仅 `http://127.0.0.1:<port>`，默认 `http://127.0.0.1:8765`）；人工启动核心时显式加 `--allow-network` 才可解析/下载 URL。构建/验证命令与未测项见 [`desktop/README.md`](desktop/README.md)。

安全约束：不安装 CA、不修改系统代理、不转发客户端 Cookie / Authorization、不记录查询参数 / 令牌 / 请求体；REST 默认关闭且只监听回环；下载输出目录由服务启动参数固定，不接受任意命令、任意文件路径或任意采集上游；状态目录默认按用户隔离于临时目录（`0700`，文件 `0600`），拒绝符号链接/非本人/相对路径，原子写入并拒绝状态文件符号链接；AIHOT 队列使用独占文件锁拒绝并发写。详见 [`SECURITY.md`](SECURITY.md) 与 [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)。

## 文档

- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — 架构、合规边界、契约与阶段状态
- [`docs/agent-integration.md`](docs/agent-integration.md) — Claude Code / Codex / Cursor 的 MCP 配置、CLI 与 REST 用法
- [`docs/platform-coverage.md`](docs/platform-coverage.md) — 15 平台登记、合规探测证据、抖音边界与未测项
- [`docs/aihot-push.md`](docs/aihot-push.md) — AIHOT 推送环境变量、队列 / 状态机与限制
- [`docs/RELEASE-CHECKLIST.md`](docs/RELEASE-CHECKLIST.md) — 发布清单、缺口与补齐顺序（安全加固修订，未发布）
- [`docs/DEVELOPMENT-LOG.md`](docs/DEVELOPMENT-LOG.md) — P0–P6 与桌面端开发、验证记录
- [`desktop/README.md`](desktop/README.md) — Tauri 2 壳 + Rust/WASM 页面、桥接权限、构建与实测/未测边界
- [`skills/litchi-download/SKILL.md`](skills/litchi-download/SKILL.md) — Agent 使用技能说明
- [`SECURITY.md`](SECURITY.md) — 安全边界与漏洞报告

## 上游与许可

- 本项目：Apache License 2.0，详见 [`LICENSE`](LICENSE) 与 [`NOTICE`](NOTICE)。
- 上游参考：yt-dlp（The Unlicense，仅作为锁定版本 `2026.12.12` 的外部依赖安装调用，未复制源码）；res-downloader（Apache-2.0，仅只读调研，未使用其代码）。
