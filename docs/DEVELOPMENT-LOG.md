# litchi-download 开发日志

## 2026-12-27 · P0（定位/合规边界、架构选型、最小骨架）

### 1. 输入与只读核对

- 工作区规范：`$HOME/projects/AGENTS.md`、强制技能 `$HOME/.workbuddy/skills/karpathy-guidelines/SKILL.md`、Ponytail full `$HOME/.codex/skills/ponytail/SKILL.md`。
- 目标仓库：`$HOME/projects/litchi_projects/litchi-download`，改动前 `git status` 干净（分支 `main`，HEAD `7fe05c4`）。
- 已读目标文件：`README.md`、`LICENSE`、`NOTICE`、`.gitignore`、`docs/调研-上游对比与平台覆盖-2026-12-27.md`（文件名以实际编码显示）。
- 只读上游：
  - `$HOME/projects/orca_projects/x-repos/yt-dlp`：`LICENSE`（The Unlicense）、`yt_dlp/version.py`（`2026.12.12`，commit `0a046790f7f0bbf3b8e8e5d518ed3e1d4f7beb2e`）。
  - `$HOME/projects/orca_projects/x-repos/res-downloader`：`LICENSE`（Apache License 2.0）、`go.mod`（`go 1.22.0`）。
  - `$HOME/projects/litchi_projects/litchi-aihot/docs/sources.md`「外部推送接口」：只读参考，未改 AIHOT（核对时 AIHOT `git status --short` 干净）。
  - `$HOME/projects/litchi_projects/b-shell-suite/b-shell/.github/workflows/github-release.yml`：只读参考发布工作流模式，未复制、未新增 workflow。

### 2. 实际环境版本（本机实测）

| 工具 | 路径 | 版本 | 备注 |
|---|---|---|---|
| Python（系统） | `/usr/bin/python3` | 3.9.6 | 低于核心要求的 ≥ 3.11 |
| uv | `$HOME/.local/bin/uv` | 0.13.6（aarch64-apple-darwin） | 离线可用；已装 CPython 3.12.16 |
| Python（uv 管理） | `$HOME/.local/bin/python3.12` | 3.12.16 | P0 用它跑测试与 CLI |
| ffmpeg | `$HOME/.local/bin/ffmpeg` | 4.4 | 与 ffprobe 版本不一致 |
| ffprobe | `$HOME/.local/bin/ffprobe` | N-128812-ga337e8ddaa0-tessus | 未来音视频合并需复测兼容性 |
| Go | `$HOME/software/go/bin/go` | go1.27.5 darwin/arm64 | 构建并运行了采集服务占位程序 |
| Rust | — | **未安装**（`rustc`、`cargo` 不存在；无 `~/.cargo`、`~/.rustup`） | UI 仅完成选型，未生成/未编译 Cargo 工程 |
| Node / npm | `$HOME/.nvm/versions/node/v24.9.0/bin/node` | Node v24.9.0 / npm 11.21.1 | P0 未使用 |
| git | `/usr/bin/git` | 2.54.0（Apple Git-157） | |

### 3. 许可核验

- 本项目：`LICENSE` 为 Apache License 2.0，`NOTICE` 声明版权与上游（yt-dlp Unlicense、res-downloader Apache-2.0）。
- yt-dlp：本机只读 `LICENSE` 确认为 The Unlicense（公有领域）。
- res-downloader：本机只读 `LICENSE` 确认为 Apache License 2.0。
- 本次未复制任何上游代码；许可证与上游声明保持原样，未改动 `LICENSE` / `NOTICE`。

### 4. 本次变更

新增：

- `docs/ARCHITECTURE.md`：三层架构（Python 统一核心/CLI/MCP/HTTP、Go 独立授权本地采集服务、Rust UI 选型与性能指标）、合规边界、统一契约、发布约束。
- `docs/DEVELOPMENT-LOG.md`：本文件。
- `core/`：Python 最小骨架（`pyproject.toml`、`src/litchi_download/{__init__,__main__,cli}.py`、`tests/test_cli.py`），仅暴露只读 `version` / `capabilities`，无网络、无下载、无推送。
- `capture/`：Go 最小占位服务（`go.mod`、`cmd/litchi-capture/main.go`），只打印禁用状态，不监听端口、不导入网络库、不实现嗅探。
- `desktop/README.md`：记录 Rust UI 目录用途与 P0 不生成 Cargo 工程的原因。
- `contracts/task.schema.json`：三端共享任务数据结构（仅契约，无执行器）。

未修改既有 `README.md`、`LICENSE`、`NOTICE`、`.gitignore` 与调研文档；未改 AIHOT；未安装 CA、未弹窗、未联网下载、未推送、未创建 Release。

### 5. 验收检查结果

- Python（在 `core/` 下）：
  - `PYTHONPATH=src uv run --offline --python 3.12 python -m unittest discover -s tests -v` → `Ran 2 tests ... OK`。
  - `PYTHONPATH=src uv run --offline --python 3.12 python -m litchi_download capabilities` → 输出 `network/media_download/aihot_push=disabled`、`authorized_local_capture=disabled`。
  - 实际使用 CPython 3.12.16（`uv run --offline` 未联网）。
- Go（在 `capture/` 下）：
  - `go vet ./...` 通过；`go build -o /tmp/litchi-capture-p0 ./cmd/litchi-capture` 通过；运行输出 `authorizedCapture: "disabled"`、`networkListeners: 0`；`--version` 输出 `0.0.1`；临时二进制已删除。
- 契约：`contracts/task.schema.json` 经 `python3 json.load` 校验通过。
- Git：`git status --short` 仅显示新增的 `capture/`、`contracts/`、`core/`、`desktop/`、`docs/ARCHITECTURE.md`、`docs/DEVELOPMENT-LOG.md`；原有跟踪文件 `git diff --stat` 为空，`git diff --check` 通过；AIHOT 工作树 `git status --short` 为 0 行。

### 6. 未验证项

1. **Rust / 桌面 UI**：本机无 `rustc`/`cargo`，未安装工具链、未创建 Cargo 工程、未编译，§5.4 性能指标全部未测量。
2. **MCP / HTTP 适配器**：仅在架构中规划，未实现、未调用测试。
3. **Go 采集服务**：仅为静态占位，未实现授权流程、无端口监听、未做任何嗅探验证；不得在未授权场景启用。
4. **上游能力声明**：调研文档中的平台覆盖（yt-dlp / res-downloader）为只读结论，本次未运行上游、未下载媒体、未使用账号或 Cookie、未实测平台 extractor 现状。
5. **ffmpeg / ffprobe**：两者版本不一致（4.4 vs N-128812），未测试音视频合并兼容性。
6. **AIHOT 推送**：未实现客户端、未发请求、未验证令牌/限流/信源行为；未改 AIHOT。
7. **发布工作流**：仅只读参考 b-shell，未新增 workflow，未验证任何打包/发布链路。

### 7. 下一步（待 P0 验收通过后进入 P1）

1. 验收 P0 文档、骨架与合规边界；验收前不进入 P1。
2. 安装并核验 Rust 工具链（需单独确认），落地 Tauri 2 + Rust + 单一 TS 前端最小壳并建立 §5.4 性能基线。
3. 在 Python 核心补齐 CLI/MCP/HTTP 统一适配器与契约测试（无账号、无 Cookie、无外部下载）。
4. Go 采集服务的授权模型单独评审后再决定是否实现；AIHOT 推送与发布 workflow 均作为独立、显式开启的后续项。

## 2026-12-27 · P1（yt-dlp 封装、统一 metadata/manifest、平台合规探测）

### 1. 输入与只读核对

- 工作区规范：`$HOME/projects/AGENTS.md`、强制技能 `$HOME/.workbuddy/skills/karpathy-guidelines/SKILL.md`、Ponytail full `$HOME/.codex/skills/ponytail/SKILL.md`（均已读；遵循最小充分解、外科手术式改动、假设显式化、单次验证）。
- P0 已由业主验收。P0 未跟踪文件保留，仅按任务修订 `docs/ARCHITECTURE.md`、`desktop/README.md` 与 `docs/DEVELOPMENT-LOG.md`；未改 `capture/`、`contracts/task.schema.json`、`README.md`、`LICENSE`、`NOTICE`、`.gitignore` 与 `docs/调研-上游对比与平台覆盖-2026-12-27.md`。
- 改动前 `git status --short` 仅显示 P0 新增未跟踪目录/文件（分支 `main`，HEAD `7fe05c4`）；AIHOT `git status --short` 0 行（未改）。
- yt-dlp 仅作为外部依赖安装：`core/pyproject.toml` 锁定 `yt-dlp==2026.12.12`，用 `uv pip install --python core/.venv/bin/python 'yt-dlp==2026.12.12'` 装入 `core/.venv`，**未复制或内嵌任何 yt-dlp 源码**；调研只读基线仍为 yt-dlp 2026.12.12 / res-downloader。

### 2. 架构与文档修订（业主验收后口径）

- **保留 Tauri 2 壳**；`desktop` 页面明确改为 **Rust 编写并编译为 WASM（首选 Leptos CSR；Yew / Dioxus 备选），不使用 TypeScript / React**；P1 **不实现 UI**、不生成 Cargo 工程（本机 `rustc`/`cargo` 仍不存在）。
- `docs/ARCHITECTURE.md`：更新阶段、合规边界、数据流、核心模块、统一契约与 CLI 输出约定（成功直接输出契约对象；失败 stderr 输出 `{"ok": false, "error": {"code","message"}}`）、仓库骨架、许可清洁室与未验证项；明确 P1 验收后停止、不进 P2。
- `desktop/README.md`：同步上述 Rust/WASM 口径与 P1 不实现 UI 的原因。

### 3. 本次变更（P1 交付）

- `core/src/litchi_download/ytdlp_backend.py`：yt-dlp 延迟导入、版本查询、静默 logger 的薄封装。
- `core/src/litchi_download/resolver.py` + `metadata.py`：`resolve(url)` 调用 yt-dlp 只解析不下载，输出 `contracts/metadata.schema.json` 统一 metadata（按域名映射平台、formats、字幕、引擎版本等）。
- `core/src/litchi_download/downloader.py` + `manifest.py`：`download(url, output_dir)` 调用 yt-dlp 下载并写 `manifest.json`（每文件 `path/kind/sizeBytes/sha256`，含 yt-dlp 与 ffmpeg 版本、合并参数）；提供 `merge_audio_video()`（ffmpeg 合成封装）与 `ffmpeg_info()`。
- `core/src/litchi_download/platforms.py` + `data/platforms.json` + `data/platform_probes.json`：15 个平台登记（yt-dlp 支持度/域名/探测 URL）与探测证据；`platforms --json` 合并输出，`platforms` 输出简洁文本表。
- `core/src/litchi_download/probe.py`：可复现合规探测（robots.txt 门禁 → 遵守 crawl-delay → 单次匿名 GET；无 Cookie/登录/JS/CA/代理；512 KiB 上限、15 秒超时；不下载媒体）；`python -m litchi_download.probe --output ...` 可重跑。
- `core/src/litchi_download/cli.py`：`version`（0.1.0）、`capabilities`（P1 状态）、`platforms [--json]`、`resolve URL`、`download URL --output DIR [--format ...] [--merge-output-format ...] [--ffmpeg-location ...]`；`__init__.py`、`pyproject.toml` 升级到 0.1.0 并声明 yt-dlp 依赖。
- 新增契约：`contracts/metadata.schema.json`、`contracts/manifest.schema.json`；`contracts/task.schema.json` 保持原样。
- 新增文档：`docs/platform-coverage.md`（上游 15 平台能力矩阵、探测方法、15 条真实公开 URL 探测结果、未测项与复现命令）。
- 测试：`core/tests/test_cli.py`、`test_metadata.py`、`test_probe.py`、`test_resolver_downloader.py`（共 12 个用例）；合成媒体由 ffmpeg lavfi 现场生成，不下载第三方版权媒体。

### 4. 合规元数据探测结果（2026-12-27T11:22:13+00:00 UTC 快照）

- 方法：对每个平台先抓 `robots.txt`，用 UA `litchi-download-probe/0.1` 判定；拒绝/不可达则**不请求页面**；允许则遵守 crawl-delay 只发一次匿名 HTTPS GET（无 Cookie、无登录态、无 JS、无 CA、无代理，不下载媒体）。
- 结果汇总（15 个平台）：`metadata_found` 6（youku、iqiyi、tencent、tiktok、vimeo、twitch）；`metadata_missing` 4（bilibili、xigua、douyin、youtube——youtube 读取触顶 512 KiB 截断，上限内未见 `<title>`）；`skipped_robots` 5（xiaohongshu、weibo、kuaishou、x、instagram）；`blocked`/`http_error`/`error`/`untested` 均为 0。
- 证据文件：`core/src/litchi_download/data/platform_probes.json`；逐平台 URL/robots/HTTP/限制说明见 `docs/platform-coverage.md`。
- 未对第三方平台运行 yt-dlp extractor、未下载任何第三方媒体、未使用登录态或 Cookie。

### 5. 验收检查结果（本机实测，可复现）

- 工具版本：CPython 3.12.16（uv 管理）、yt-dlp 2026.12.12（`core/.venv`）、ffmpeg 4.4（`$HOME/.local/bin/ffmpeg`）、ffprobe N-128812-ga337e8ddaa0-tessus、ruff 0.17.8（uvx）；Rust 仍未安装。
- 单元/集成测试（在 `core/` 下）：
  - `PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -v` → `Ran 12 tests in 2.791s ... OK`。
  - 覆盖：CLI version/capabilities/platforms/错误信封；metadata 规范化与 schema 字段比对；本地 127.0.0.1 HTTP 合成媒体 `resolve`/`download` 与 manifest SHA-256；ffmpeg 合成音视频合并并用 ffprobe 断言同时含 video+audio 流；本地 probe 测试断言 robots 拒绝时**只请求 robots.txt、不请求页面**。
- CLI：
  - `PYTHONPATH=src .venv/bin/python -m litchi_download version` → `0.1.0`。
  - `... capabilities` → `stage=P1-ytdlp-wrapper`、`api_extractor=available`、`media_download=available`、`dependencies.yt-dlp=2026.12.12`、`authorized_local_capture=disabled`、`aihot_push=disabled`、`network=public-api-only`。
  - `... platforms --json` → 15 个平台，`probedAt=2026-12-27T11:22:13+00:00`。
  - 端到端合成 fixture（127.0.0.1 本地 HTTP 提供 ffmpeg lavfi 生成的 17627 B `clip.mp4`）：`resolve` 退出 0，输出 metadata（platform=generic、extractor=Generic、engine=yt-dlp 2026.12.12）；`download --output <tmp>/out` 退出 0，写 `manifest.json`，files=[`clip [clip].mp4`, 17627 B, sha256 `a0f18b9f37815c8dfe377aaec2a43b05ddef2799438b1c2d8782b8e66b2680a1`]（与源文件一致），`ffmpeg.available=true, version=4.4`；临时目录已删除。
  - 错误信封：`... resolve 'not a url'` → 退出码 1，stderr 为纯 JSON `{"ok": false, "error": {"code": "resolve_failed", ...}}`（已去 ANSI）。
- 格式/静态检查：
  - `uvx ruff check core/src core/tests` → `All checks passed!`。
  - `uvx ruff format --check core/src core/tests` → `14 files already formatted`。
  - 5 个 JSON（3 个 contracts + 2 个 data）经 `json.load` 校验通过。
- diff / 仓库核验：
  - `git diff --stat` 为空、`git diff --check` 通过（已跟踪文件未改）。
  - `git status --short --untracked-files=all` 仅 P0/P1 新增文件（见 §3 清单），无临时媒体/下载文件；`__pycache__` 与 `core/.venv/` 被 `.gitignore` 忽略；`core/src/litchi_download/data/` 两个 JSON 均在库内清单中。
  - AIHOT `git status --short` 为 0 行；未装 CA、未弹窗、未推送、未打 tag/Release、未新增 workflow。

### 6. 未验证项 / 限制

1. 15 个平台均未运行 yt-dlp extractor 实测；快手无 extractor，抖音仅 `/video/<id>`；抖音短链/图文 note 未解决。
2. 被 robots.txt 拒绝而跳过页面探测的 5 个平台：小红书、微博、快手、X、Instagram；西瓜、优酷、爱奇艺、腾讯、抖音仅探测公开首页（未校验稳定公开内容 URL）；bilibili/xigua/douyin 匿名页为 `metadata_missing`（未做 JS/风控处理），YouTube 因 512 KiB 读取上限截断记为 `metadata_missing`（不代表页面无元数据）。
3. 未使用登录态/Cookie/VIP；登录、会员、地区限制与验证码场景未测、未绕过。
4. UI 仍零实现：Rust 工具链缺失，Tauri 2 最小壳、Rust/WASM 页面与 `docs/ARCHITECTURE.md` §5.4 性能指标留待后续阶段。
5. MCP/HTTP 适配器未实现；Go 采集服务仍为 P0 静态占位，P1 未改动、未监听。
6. ffmpeg 4.4 与 ffprobe N-128812 版本不一致；仅用合成 1 秒测试源验证了基本下载与音视频合并（`-c copy` + ffprobe 双流检查），未验证真实站点格式、长时媒体或复杂编码合并兼容性。
7. AIHOT 推送与发布 workflow 未实现、未触发。

### 7. 下一步

- 等待 P1 验收；**验收后停止，不进入 P2**，不推送、不发布。

## 2026-12-27 · P2（抖音分享文本/短链公开规范化、插件提取器、图文边界与快手方案记录）

### 1. 输入与只读核对

- 工作区规范：`$HOME/projects/AGENTS.md`、强制技能 `$HOME/.workbuddy/skills/karpathy-guidelines/SKILL.md`、Ponytail full `$HOME/.codex/skills/ponytail/SKILL.md`、项目资料 `litchi_projects/docs/litchi-download/团队开发提示词-2026-12-27.md`（均已读；遵循最小充分解、外科手术式改动、假设显式化、单次验证）。
- P1 已由业主验收；改动前 `git status --short` 仅显示 P0/P1 新增未跟踪目录/文件（分支 `main`，HEAD `7fe05c4`）；本次未改动 `capture/`、`contracts/`、`desktop/README.md`、`README.md`、`LICENSE`、`NOTICE`、`.gitignore`、`docs/调研-上游对比与平台覆盖-2026-12-27.md`。
- 只读核对 yt-dlp 2026.12.12：`yt_dlp/extractor/tiktok.py` 中 `DouyinIE`（`_VALID_URL` 仅匹配 `(?:(?:www\.)?douyin\.com/video/(?P<id>[0-9]+))`；内部 web detail 接口需要新鲜 Cookie）、`yt_dlp/plugins.py` 与 README「PLUGINS」确认 `yt_dlp_plugins/extractor/*.py` 插件机制；未复制上游源码。
- 合规前提：不调用未授权接口、不使用账号/Cookie、不绕过风控/验证码/DRM/付费墙、不下载受保护媒体、不实现代理/TLS 截获/CA、不弹窗、不改 AIHOT、不推送或发布。

### 2. 本次变更

- 新增 `core/src/litchi_download/douyin.py`：
  - `extract_douyin_url(text)` 从分享文本提取首个允许域名下的 URL；`normalize_douyin_url(text, fetch=...)` 输出 `schemaVersion / extractedUrl / finalUrl / isShortLink / kind / id / canonicalUrl / hops / hopCount / httpStatus / status / reason`。
  - 安全约束：仅 `https`；域名白名单 `v.douyin.com / www.douyin.com / douyin.com / m.douyin.com / www.iesdouyin.com / iesdouyin.com`；禁止 URL 凭据与非默认端口；最多 4 跳；循环跳转拒绝；非法跳转目标在请求前拒绝；短链逐跳匿名 GET 仅读取 `Location`，不读响应体、不执行 JS。
  - 规范视频 URL 输出 `https://www.douyin.com/video/<id>`；`/note/` 返回 `status=unsupported_note` 边界；无法识别返回 `unresolved`。
  - `prepare_url(text)` 供 `resolve`/`download` 管线前置规范化：视频转规范 URL；note 在发起网络请求前抛错拒绝；非抖音输入原样透传。
- 新增 yt-dlp 插件提取器 `core/plugins/litchi_douyin/yt_dlp_plugins/extractor/litchi_douyin.py`（`LitchiDouyinShareIE`，`IE_NAME=douyin:share`）：匹配 `v.douyin.com/<code>` 与 `(www.)(ies)douyin.com/share/video/<id>`，调用规范化后 `url_result(..., ie="Douyin")` 委派上游 `DouyinIE`；不匹配普通 `/video/<id>`，不复制/不覆盖上游。
- `core/src/litchi_download/ytdlp_backend.py`：新增 `configure_plugin_dirs()` 将仓库内插件目录登记到 yt-dlp 全局插件路径（仅在插件目录存在时）。
- `core/src/litchi_download/resolver.py`、`downloader.py`：接入 `prepare_url` 与 `configure_plugin_dirs`；失败分别转 `ResolveError` / `DownloadError`。
- `core/src/litchi_download/cli.py`：新增 `normalize INPUT` 子命令；`capabilities` 更新 `stage=P2-domestic-gaps`、`normalizers.douyin_share=available`；版本升至 `0.2.0`（同步 `__init__.py`、`pyproject.toml`）。
- `core/src/litchi_download/data/platforms.json`：更新抖音/快手说明（未改探测证据 `platform_probes.json` 与契约 schema）。
- 新增 `core/tests/test_douyin.py`（17 个用例，测试总数 29）；更新 `core/tests/test_cli.py` 版本与 P2 capabilities 断言。
- 更新 `docs/platform-coverage.md`（P2 覆盖矩阵：URL/日期/证据/失败原因/未测项 + 快手后续方案 + 未测项汇总）、`docs/ARCHITECTURE.md`（P2 修订）、本文件。

### 3. 合规公开元数据探测证据（P2，2026-12-27 UTC）

- 抖音规范视频页（样例 URL 来自 yt-dlp `DouyinIE._TESTS` 只读样例，仅作公开内容页地址）：
  - URL：`https://www.douyin.com/video/6961737553342991651`
  - 探测时间：`2026-12-27T11:42:26+00:00`
  - robots：`https://www.douyin.com/robots.txt` HTTP 200，对探测 UA `litchi-download-probe/0.2` 允许
  - 过程：遵守 robots 门禁后单次匿名 HTTPS GET（无 Cookie/登录态/JS/CA/代理，上限 512 KiB，不下载媒体）
  - 结果：HTTP 200，`finalUrl` 未跳转，`contentType=text/html`，`bytesRead=72914`，未截断，`blockedSignals=[]`，`outcome=metadata_missing`（静态 HTML 无 `<title>` / OpenGraph）；未执行 JS、未绕过反爬。
- 抖音短链域名 robots 门禁：`check_robots("https://v.douyin.com/AbCd123/")` → `https://v.douyin.com/robots.txt` HTTP 200，允许探测 UA；未请求短链页面（无真实公开短链样本）。
- 未运行 yt-dlp `DouyinIE` 提取（其内部接口需要新鲜 Cookie，不在 P2 调用）、未提取媒体 CDN 直链、未下载任何第三方媒体、未探测/调用抖音图文 note 接口。

### 4. 验收检查结果（本机实测，可复现）

- 单元/集成测试（`core/` 下）：`PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -v` → `Ran 29 tests ... OK`（其中 `test_douyin.py` 覆盖：分享文本/分享视频页/短链离线 fixture、`modal_id`、4 跳成功/第 5 跳拒绝、循环拒绝、非法域名/协议/凭据/端口/后缀拒绝且不请求恶意目标、无抖音 URL 拒绝、note 边界、管线 `prepare_url`、CLI `normalize`/note 拒绝、插件加载与提取委派、`DouyinIE.suitable(canonical)` 视频直链识别）。
- CLI：
  - `PYTHONPATH=src .venv/bin/python -m litchi_download version` → `0.2.0`。
  - `... capabilities` → `stage=P2-domestic-gaps`、`normalizers.douyin_share=available`、`authorized_local_capture=disabled`、`aihot_push=disabled`。
  - `... normalize '<含 iesdouyin 分享视频页的分享文本>'` → 退出 0，JSON `status=normalized`、`canonicalUrl=https://www.douyin.com/video/6961737553342991651`。
  - `... normalize 'https://www.douyin.com/note/6961737553342991651'` → 退出 0，JSON `status=unsupported_note`、`reason` 说明无合规公开来源。
- 插件加载核对：`configure_plugin_dirs()` 后 `YoutubeDL(...)._ies` 含 `LitchiDouyinShare`（`IE_NAME=douyin:share`），对短链/分享视频页 `suitable=True`，对规范 `/video/<id>` 与 `/note/<id>` `suitable=False`；单测中提取返回 `url=canonicalUrl, ie_key=Douyin`。
- 静态/lint：`uvx ruff check core/src core/tests core/plugins` → `All checks passed!`；`uvx ruff format --check core/src core/tests core/plugins` → `17 files already formatted`。
- JSON：3 个 `contracts/*.json` 与 2 个 `core/src/litchi_download/data/*.json` 经 `json.load` 校验通过。
- diff/仓库：`git diff --stat` 与 `git diff --check` 均无输出（已跟踪文件未改）；`git status --short --untracked-files=all` 仅 P0/P1/P2 新增未跟踪文件，无临时媒体/下载文件；AIHOT `git status --short` 0 行；未安装 CA、未弹窗、未推送、未打 tag/Release、未新增 workflow。

### 5. 未验证项 / 失败原因 / 未测项

1. **真实抖音短链在线跳转未测**：无稳定公开短链样本；离线 fixture 覆盖 302→`iesdouyin` 分享视频页、`modal_id`、跳转次数与安全拒绝；只做了 `v.douyin.com/robots.txt` 门禁检查。
2. **视频媒体 CDN 直链未提取/未验证**：规范视频页 URL 已通过上游 `DouyinIE.suitable` 识别验证与公开页匿名探测；媒体直链需要平台未公开接口/风控 Cookie 或受保护媒体，按合规边界不做；`DouyinIE` 本身也未运行。
3. **抖音公开图文/多图 note 未实现**：未找到平台明确允许匿名自动化的公开接口，按任务边界仅记录 `unsupported_note` 与「仅用户提供材料」说明，不调用未授权接口；真实 note 页面未探测。
4. **快手未实现**：仅记录后续自有或明确授权流量方案（`docs/platform-coverage.md` §6.3），本阶段不实现代理、不截获第三方 TLS、不安装 CA。
5. 既有 P1 未验证项保持不变：Rust/UI 未实现与性能未测、MCP/HTTP 未实现、Go 采集占位、其他平台 extractor 未实测、ffmpeg/ffprobe 版本不一致、AIHOT 推送与发布未实现。

### 6. 下一步

- 等待 P2 验收；**验收后停止，不进入 P3**，不推送、不发布。

## 2026-12-28 · P3（headless Go 回环采集服务、Python CLI sniff 与资源下载/manifest）

### 1. 输入与只读核对

- 工作区规范：`$HOME/projects/AGENTS.md`、强制技能 `$HOME/.workbuddy/skills/karpathy-guidelines/SKILL.md`、Ponytail full `$HOME/.codex/skills/ponytail/SKILL.md`（均已读；最小充分解、外科手术式改动、假设显式化、单次验证）。
- 任务口径：只做 P3，交回验收即停，不进 P4；仅支持用户主动开启、显式配置的本机自有 HTTP 测试源；控制与数据端口仅回环；固定配置上游的受限反向代理；不做通用转发/外部目标/CONNECT/HTTPS 解密/CA/系统代理修改；按 Content-Type 分类、限制请求范围/并发/资源占用、不记录敏感头与查询参数；验证停止后资源释放；只用自制媒体以 curl 与测试做无头端到端。
- 改动前 `git status --short` 仅显示 P0–P2 新增未跟踪目录/文件（分支 `main`，HEAD `7fe05c4`）；本次保留 P0–P2 全部既有成果，未提交、未推送、未打 tag/Release、未新增 workflow、未改 AIHOT（`litchi-aihot` `git status --short` 0 行）、未弹窗、未连接任何平台账号/Cookie、未下载第三方媒体。
- 工具链：Go 1.27.5（`$HOME/software/go/bin/go`，`capture/go.mod` 声明 `go 1.22`）、CPython 3.12.16（`core/.venv`）、ffmpeg 4.4（`$HOME/.local/bin/ffmpeg`）、ruff 0.17.8（uvx）。Rust 仍未安装。

### 2. 本次变更

- 重写 `capture/cmd/litchi-capture/main.go`（Go 标准库、独立 headless 进程，版本 `0.3.0`，阶段 `P3-loopback-capture`）：
  - 默认禁用：缺少 `--enable`、上游非显式回环 `http://` 源、令牌缺失/短于 32 字符或限额越界时退出码 2、stderr JSON 错误信封。
  - 控制/数据监听均只绑定 `127.0.0.1`（端口默认 `0` 随机）；就绪后 stdout 输出单行 JSON（端口、pid、规范化上游、临时抓取目录，不含令牌）。
  - 控制面 Bearer 令牌（`LITCHI_CAPTURE_TOKEN`，常量时间比较）保护 `/health`、`/api/resources`、`/api/resources/{id}`、`/api/resources/{id}/content`、`POST /api/shutdown`。
  - 数据面固定上游受限反向代理：仅 `GET`；拒绝非配置上游绝对 URI、CONNECT、其它方法、`.`/`..` 段、反斜杠、NUL、超长路径/查询（2048/1024 字节）；不转发客户端头（固定 `User-Agent: litchi-capture/0.3.0`）；上游 HTTP 客户端禁用环境代理、禁用自动解压、不跟随重定向；仅 `http://` 回环上游。
  - Content-Type 分类：`video/*`→`video`、`audio/*`→`audio`、`image/*`→`image`、HLS m3u8→`playlist`、其余→`other`；仅捕获 2xx 且非 `other`；资源记录只存 `id/path（不含查询）/kind/contentType/sizeBytes/sha256/capturedAt`；响应附加 `X-Litchi-Capture` 与 `X-Litchi-Resource-Id`；非媒体/非 2xx 透传但不记录。
  - 限额：单资源默认 8 MiB（上限 64 MiB）、总字节默认 32 MiB（上限 256 MiB）、资源数默认 64（上限 1024）、并发默认 4（上限 16）、上游超时默认 10s（上限 60s）；超限 413/429/503 不落盘；并发满 503。
  - 优雅停止：关闭控制/数据监听、关闭空闲连接、删除临时抓取目录；不安装 CA、不修改系统代理、不做 HTTPS 解密、无 CONNECT。
- 新增 `capture/cmd/litchi-capture/main_test.go`：Content-Type 分类、上游/配置校验与默认禁用、代理捕获/列表/内容下载/停止释放、鉴权 401、外部目标 403、CONNECT/路径穿越/POST 拒绝、查询参数不泄露、限额 413/429、并发 503。
- 新增 `core/src/litchi_download/sniff.py`：`start`（校验回环 `http://` 上游并显式要求端口、无凭据/路径/查询；令牌随机生成经环境变量传入 Go 进程，不进入命令行与输出；状态文件权限 `0600`、目录 `0700`；已有活动会话拒绝）、`list_resources`、`stop`（POST `/api/shutdown`，等待并验证控制/数据端口均已关闭、抓取目录已删除、状态文件已清理，失败时保留状态以便重试）、`download_resource`（校验大小与 SHA-256，安全文件名，写 manifest：`engine.name=litchi-capture`、`source.platform=local-capture`、无需 ffmpeg 合并）。
- `core/src/litchi_download/cli.py`：新增 `sniff start --upstream URL [--capture-binary PATH]`、`sniff list`、`sniff stop`、`sniff download ID --output DIR`；版本升至 `0.3.0`（同步 `__init__.py`、`pyproject.toml`）；`capabilities` 更新为 `stage=P3-loopback-capture`、`engines.authorized_local_capture=available-loopback-only`、`capture.mode=fixed-loopback-upstream`、`capture.default=disabled`、`capture.tls_interception/ca_install=not-implemented`、`capture.system_proxy=unchanged`。
- `contracts/manifest.schema.json`：`engine.name` 从 `const: yt-dlp` 扩展为 `enum: ["yt-dlp", "litchi-capture"]`，补充描述；其余契约未改。
- 新增 `core/tests/test_sniff.py`（4 个用例：端到端 start→代理捕获→list→download/manifest→stop 与端口/目录/状态释放、控制面与数据面负向拒绝、不安全上游配置拒绝、无会话/precondition 错误与非法 ID）。
- 更新 `docs/ARCHITECTURE.md`（P3 修订）、`docs/platform-coverage.md`（§7 P3 本机回环验证矩阵，明确不等同平台覆盖）、本文件。

### 3. 安全边界（P3 首版）

- 仅支持**用户主动开启、显式配置的本机自有 HTTP 测试源**：`--enable` + `--upstream http://<loopback>:<port>` + 会话令牌；默认禁用。
- 控制端口与数据端口都只监听 `127.0.0.1`；数据面只访问固定上游，拒绝外部目标/CONNECT/路径穿越/非 GET；不跟随重定向。
- **不需要 CA，也不需要 USB**：本方案是明文 HTTP 的回环受限反向代理，由用户用 `curl -x http://127.0.0.1:<dataPort>`（或直接访问数据端口）主动请求；不做 TLS 终止/解密，不安装 CA 证书，不修改系统代理，不拦截任何第三方流量，也不依赖 USB 设备或手机。
- 不保存/打印 Cookie、Authorization、查询参数；资源记录不含查询串；服务不逐请求写日志；CLI 输出不含会话令牌；状态文件 `0600`。
- 资源占用与作业并发有硬上限；抓取内容只存临时目录，停止即删除；控制 API 仅回环并需令牌。

### 4. 验收检查结果（本机实测，可复现）

- Go 格式/静态检查：`gofmt -l .` 无输出；`go vet ./...` 通过；`go test -count=1 ./...` → `ok github.com/Brath1024/litchi-download/capture/cmd/litchi-capture 0.377s`；`go build -o bin/litchi-capture ./cmd/litchi-capture` 通过；`./bin/litchi-capture --version` → `0.3.0`；不带 `--enable` 运行退出码 2，stderr 输出 `{"error":{"code":"invalid_config","message":"capture disabled: pass --enable with an explicit loopback --upstream"},"ok":false}`。构建产物位于被 `.gitignore` 忽略的 `capture/bin/`，未进入版本库清单。
- Python 测试（`core/` 下）：`PYTHONPATH=src .venv/bin/python -W error::ResourceWarning -m unittest discover -s tests` → `Ran 33 tests in 2.304s`、`OK`（原有 29 + 新增 4 个 sniff 用例；无 ResourceWarning）。
- CLI：`PYTHONPATH=src .venv/bin/python -m litchi_download version` → `0.3.0`；`capabilities` 输出如上（`stage=P3-loopback-capture`、`authorized_local_capture=available-loopback-only`、`tls_interception=not-implemented`、`ca_install=not-implemented`、`aihot_push=disabled`）。
- 无头 curl 端到端（自制 ffmpeg `testsrc=size=160x120:rate=10:duration=1` 合成 `clip.mp4` 5387 B + 自制 `page.html`，本机回环 `python -m http.server` 上游，临时状态目录，全部无窗口）：
  - `sniff start --upstream http://127.0.0.1:<up> --capture-binary capture/bin/litchi-capture` → `status=running`、`controlHost/dataHost=127.0.0.1`、控制端口 `50691`、数据端口 `50692`、`proxyUrl=http://127.0.0.1:50692`、`storeDir=.../T/litchi-capture-*`，输出无令牌。
  - `curl -x http://127.0.0.1:50692 "http://127.0.0.1:<up>/clip.mp4?token=curlsecret&x=1"` → `HTTP/1.1 200 OK`、`Content-Type: video/mp4`、`X-Litchi-Capture: captured`、`X-Litchi-Resource-Id: e2cb4ef99624b751`；源文件与经代理响应 SHA-256 均为 `7eff19de39983303de8df721234f188ae0d66f8e0cb673337a8fb9e25fdceb5b`。
  - `curl -x ... /page.html` → `X-Litchi-Capture: ignored`；`curl -x ... http://example.com/escape.mp4` → `http_status=403`。
  - `sniff list` → 资源 1 条，`stats={"captured":1,"ignored":1,"rejected":0,"totalBytes":5387}`；输出不含 `curlsecret`（查询参数不泄露）。
  - `sniff download e2cb4ef99624b751 --output <out>` → `status=succeeded`、`source.originalUrl=http://127.0.0.1:<up>/clip.mp4`（无查询）、`source.platform=local-capture`、`engine={name:litchi-capture, version:0.3.0}`、`files=[{path:clip.mp4, kind:media, sizeBytes:5387, sha256:7eff19de…eb5b}]`；`manifest.json` 存在且与输出一致；下载文件 SHA-256 与源一致。
  - `sniff stop` → `status=stopped`、`portsReleased={control:true,data:true}`、`storeRemoved=true`、`stateRemoved=true`；随后独立探测控制端口开放=False、数据端口开放=False、抓取目录存在=False、状态文件存在=False；`sniff list` 退出码 1、错误信封 `code=sniff_failed`（`no active sniff session`）；临时工作目录已清理。
- 负向测试：`test_sniff.py` 覆盖无令牌/错误令牌 401、外部目标 403 `target_not_allowed`、CONNECT 405、路径穿越 403、POST 405、`https://`/非回环/凭据/路径/查询/缺端口上游拒绝且不创建状态、无会话 `list/stop/download` 报错、非法资源 ID 拒绝；Go 单测覆盖 Content-Type 分类、超限 413/429、并发 503、配置默认禁用与限额越界。
- 格式/静态：`uvx ruff check core/src core/tests core/plugins` → `All checks passed!`；`uvx ruff format --check core/src core/tests core/plugins` → `19 files already formatted`；3 个 `contracts/*.json` 与 2 个 `core/src/litchi_download/data/*.json` 经 `json.load` 校验通过。
- Git/仓库：`git diff --stat` 与 `git diff --check` 无输出（已跟踪文件未改，P0–P2 未跟踪成果原样保留）；`git status --short --untracked-files=all` 仅 P0/P1/P2/P3 新增文件（无临时媒体/下载文件/状态文件/构建二进制；`capture/bin/` 被忽略）；AIHOT `git status --short` 0 行；未安装 CA、未改系统代理、未弹窗、未推送、未打 tag/Release、未新增 workflow。

### 5. 未验证项 / 限制

1. 仅验证本机回环、明文 HTTP、显式配置的自有测试源与自制合成媒体；**本地验证不等同平台覆盖**，未对任何第三方平台运行嗅探/采集，未连接平台账号或 Cookie。
2. 不实现也不验证：HTTPS 上游、外部目标、CONNECT 隧道、HTTPS 解密、CA 生成/安装、系统代理修改、系统/浏览器级嗅探、登录态或受保护媒体采集。
3. 抖音图文 note、真实抖音短链在线跳转、抖音媒体 CDN 直链、快手采集保持 P2 状态：未实现或未验证（见 `docs/platform-coverage.md` §6.4、§7.3）。
4. Go 服务仅在 macOS arm64 本机验证，未在 Linux/Windows 验证；未做长时压力/内存剖析、未实现大文件流式落盘或断点续传；抓取资源仅存会话临时目录并在停止时删除，不持久化；异常 kill -9 后的状态文件残留未做自动清理测试。
5. 既有未实现项保持不变：Rust/UI 未实现（本机无 Rust 工具链）、MCP/HTTP 适配器未实现、AIHOT 推送与发布流程未实现。

### 6. 下一步

- 等待 P3 验收；**验收后停止，不进入 P4**，不推送、不发布。

## 2026-12-28 · P4（stdio MCP、CLI、仅回环 REST + OpenAPI、客户端配置说明与 SKILL 文档）

### 1. 输入与只读核对

- 工作区规范：`$HOME/projects/AGENTS.md`、强制技能 `$HOME/.workbuddy/skills/karpathy-guidelines/SKILL.md`、Ponytail full `$HOME/.codex/skills/ponytail/SKILL.md`（均已读；最小充分解、外科手术式改动、假设显式化、单次验证）。
- 任务口径：仅做 P4，交回自主验收即停，不进 P5；提供 stdio MCP、CLI 与仅回环 REST + OpenAPI，复用现有核心实现；AIHOT 推送留 P5，不伪装已实现；网络入口默认关闭、显式启动、校验来源/鉴权；不接受任意命令/任意文件路径/任意采集上游；保留 P3 仅本机显式授权源边界。
- 改动前 `git status --short` 仅显示 P0–P3 新增未跟踪目录/文件（分支 `main`，HEAD `7fe05c4`）；保留全部未提交成果，未提交、未推送、未打 tag/Release、未新增 workflow、未改 AIHOT（`litchi-aihot` `git status --short` 0 行）、未安装 CA、未弹窗、未连接任何平台账号/Cookie、未下载第三方媒体。
- 工具链：CPython 3.12.16（`core/.venv`，uv 管理）、yt-dlp 2026.12.12、ffmpeg 4.4（`$HOME/.local/bin/ffmpeg`）、Go 1.27.5、ruff 0.17.8（uvx）。本机未安装 `mcp` 第三方包，stdio MCP 按 MCP JSON-RPC 基础协议用标准库实现。

### 2. 本次变更

- 新增 `core/src/litchi_download/operations.py`：统一核心操作与输入边界，供 CLI/MCP/REST 共用：
  - `resolve_url`、`list_formats`、`platform_matrix`、`sniff_start`、`sniff_list`、`sniff_stop`、`health`、`capabilities`、`error_payload`。
  - `JobManager`：`submit_download`/`job_status`/`cancel_job`；下载作业在进程内线程运行并写入服务端输出根目录下独立 `<jobId>` 子目录；作业结构遵循 `contracts/task.schema.json`（`kind=download`），成功时 `payload.manifest` 为 `contracts/manifest.schema.json`；取消通过 yt-dlp progress hook 协作式中止，终止态幂等返回。
  - URL 仅 `http/https`、拒绝凭据/控制字符、≤2048 字符；format 选择器白名单字符集 `[A-Za-z0-9_.+-/*[]=<>:,~ ]{1,120}`；job ID `[A-Za-z0-9_-]{1,64}`；错误消息去 ANSI、截断 500 字符。
  - `core/src/litchi_download/downloader.py`：仅新增可选 `progress_hook` 参数传入 yt-dlp `progress_hooks`（其余行为不变）。
- 新增 `core/src/litchi_download/mcp_server.py`：stdio MCP JSON-RPC 适配器（每行一条 JSON，`initialize` / `notifications/initialized` / `ping` / `tools/list` / `tools/call`；stdout 仅协议消息，无网络监听、无参数/令牌日志）。固定 10 个工具：`resolve_url`、`list_formats`、`download`、`job_status`、`cancel_job`、`platform_matrix`、`sniff_start`、`sniff_list`、`sniff_stop`、`health`；所有输入 schema `additionalProperties: false`，工具错误返回 `isError: true` 的 `{"ok": false, "error": {"code","message"}}` 文本，协议错误返回 JSON-RPC 标准码（-32601/-32700/-32602）。`--output-dir`/`LITCHI_DOWNLOAD_OUTPUT_DIR` 决定输出根目录，接口不接收路径/命令/采集二进制。
- 新增 `core/src/litchi_download/rest_server.py`：仅回环 REST 适配器（stdlib `ThreadingHTTPServer`）：
  - 默认关闭；`serve --enable --port PORT [--output-dir DIR]` + `LITCHI_REST_TOKEN`（≥32 个非空白字符）才启动，否则退出码 2、stderr JSON 错误信封；只绑定 `127.0.0.1`；就绪行 stdout 不含令牌。
  - 所有路由要求 `Authorization: Bearer`（`hmac.compare_digest`）；`Host` 必须为 `127.0.0.1:<port>`、带 `Origin` 必须同源回环，否则 403；POST 仅接受 `application/json`、请求体上限 64 KiB；仅 GET/POST 路由，其余方法 405。
  - 路由：`GET /health`、`GET /openapi.json`、`GET /v1/platforms`、`POST /v1/resolve`、`POST /v1/formats`、`POST /v1/downloads`（202）、`GET /v1/jobs/{jobId}`、`POST /v1/jobs/{jobId}/cancel`、`POST /v1/sniff/start`、`GET /v1/sniff`、`POST /v1/sniff/stop`。
  - 无 CORS 头、无查询日志；日志只写 `litchi-rest: <METHOD> <path-without-query> <status>`，不写请求头/请求体/令牌/查询参数；未预期异常返回 500 `internal_error` 不暴露细节。
- `core/src/litchi_download/cli.py`：`capabilities`/`platforms`/`resolve`/`sniff start|list|stop` 改为复用 `operations`；新增 `health`、`formats URL`、`mcp [--output-dir DIR]`、`serve --enable --port PORT [--output-dir DIR]`；版本升至 `0.4.0`（同步 `__init__.py`、`pyproject.toml`），`capabilities` 更新为 `stage=P4-adapters`、`adapters={cli:available,mcp:stdio,http:loopback-only}`、`mcp.default=explicit-launch`、`http.default=disabled`、`http.openapi=contracts/openapi.json`，`aihot_push` 保持 `disabled`。
- 契约：`contracts/task.schema.json` 的 `kind` 新增 `download`；新增 `contracts/openapi.json`（OpenAPI 3.1.0，覆盖全部 11 条路由、`bearerAuth` 与请求/响应 schema，由 `GET /openapi.json` 原样提供）。
- 新增测试 `core/tests/test_adapters.py`（6 个用例）；更新 `core/tests/test_cli.py` 版本与 P4 capabilities 断言。
- 新增文档：`docs/agent-integration.md`（Claude Code `.mcp.json`/`claude mcp add`、Codex `config.toml`、Cursor `.cursor/mcp.json` 配置；CLI 与 REST 用法、端点表、OpenAPI 与安全边界）、`skills/litchi-download/SKILL.md`；更新 `docs/ARCHITECTURE.md` 与本文件；AIHOT 推送明确留待 P5、未实现；既有跟踪文件（`README.md` 等）未改动。

### 3. 验收检查结果（本机实测，可复现，全部无头）

- Python 测试（`core/` 下）：`PYTHONPATH=src .venv/bin/python -W error::ResourceWarning -m unittest discover -s tests` → `Ran 39 tests in 6.440s`、`OK`（原有 33 + 新增 6，无 ResourceWarning）。覆盖：
  - **MCP 真实 stdio 子进程**：`python -m litchi_download mcp --output-dir <tmp>` 发送 `initialize`（protocolVersion 2025-06-18，serverInfo `litchi-download` 0.4.0）→ `notifications/initialized`（无响应）→ `ping` → `tools/list`（恰好 10 个工具、均 `additionalProperties:false`、无 outputDir/captureBinary 等路径字段）→ `tools/call health`、`resolve_url`（回环合成 `clip.mp4`，metadata 字段与 `contracts/metadata.schema.json` 完全一致，platform=generic、engine=yt-dlp）、`list_formats`、`platform_matrix`（15 平台）、`download`→`job_status` 轮询至 succeeded 且 `payload.manifest` 与 `contracts/task.schema.json`/manifest 文件一致；未知工具 `unknown_tool`、额外参数 `outputDir` 拒绝 `invalid_arguments`、`job_status ../../etc/passwd` 拒绝 `invalid_job_id`、`resolve_url file:///etc/passwd` 拒绝 `invalid_url`、format `best; rm -rf /` 拒绝 `invalid_format`、`sniff_start http://example.com:8080` 拒绝 `sniff_failed`；未知方法 -32601、坏 JSON -32700 且进程仍可 ping；含 `?token=mcpsecret` 的解析请求后进程 stderr 不含 `mcpsecret`。
  - **MCP 取消作业**：对回环慢速合成流 `slow.mp4`（40×8 KiB，每块 0.1s）提交 `download`，作业进入 running 后 `cancel_job` → 终态 `canceled` 且无 manifest；重复取消仍为 `canceled`；不存在 jobId 返回 `not_found`。
  - **REST 契约与边界**：进程内 `build_server(0, token, out_root, log_stream=buf)`，`/openapi.json` 与 `contracts/openapi.json` 一致、`openapi=3.1.0`、路径集合恰为 11 条、每个 operation 均声明 `bearerAuth`；无/错令牌 401 且不回显令牌；`/health`（`adapters.http=loopback-only`、`aihot_push=disabled`）、`/v1/platforms` 15 平台、`/v1/resolve` metadata 字段与契约一致、`/v1/formats`、`/v1/downloads` 202 → `/v1/jobs/{id}` 轮询成功且 manifest 契约字段一致、输出目录位于服务端输出根目录内；额外 `outputDir` → 400 `invalid_arguments`、`file:///etc/passwd` 与带凭据 URL → 400 `invalid_url`、恶意 format → 400 `invalid_format`、`/v1/jobs/..%2Fetc%2Fpasswd` → 400 `invalid_job_id`、`sniff_start http://example.com:8080` → 400 `sniff_failed`、缺字段 → 400 `invalid_arguments`、`Origin: http://evil.example` → 403 `origin_not_allowed`、原始 socket `Host: evil.example` → 403 `host_not_allowed`、`Content-Type: text/plain` → 415、坏 JSON/非对象 JSON → 400 `invalid_json`、70 KiB 请求体 → 413 `request_too_large`、PUT → 405、未知路由 → 404；日志缓冲含 `GET /v1/platforms 200` 等去查询路径行，不含令牌、`querysecret`、`Authorization`/`Bearer` 与 `?`。
  - **REST 取消作业**：慢速流作业 running 后 `POST /v1/jobs/{id}/cancel` → 终态 `canceled` 无 manifest；重复取消幂等；未知作业 404 `not_found`。
  - **REST sniff_start/list/stop**：对回环 fixture 上游 `POST /v1/sniff/start` → running 会话且输出无 token；`GET /v1/sniff` 返回 resources；`POST /v1/sniff/stop` → `stopped`、`portsReleased` 全 true、`storeRemoved=true`、`stateRemoved=true`（使用已构建 `capture/bin/litchi-capture`，跳过条件为二进制缺失）。
  - **CLI 与显式启动守卫**：`version`=0.4.0、`health` 返回 P4 能力、`formats <回环 URL>` 返回 formats；`serve --port 0` 缺 `--enable` → 退出码 2 `invalid_config`；`serve --enable --port 0` 无 token 或 token 过短 → 退出码 2 且提示 `LITCHI_REST_TOKEN`；`build_server` 拒绝越界端口与短 token；`validate_url`/`validate_format`/`validate_job_id` 拒绝 `ftp://`、换行注入、`../escape`。
- **真实 REST 子进程快速验证**（`core/.venv/bin/python -m litchi_download serve --enable --port 0 --output-dir <tmp>`，令牌经 `LITCHI_REST_TOKEN` 传入）：
  - stdout 就绪行 `{"event":"ready","service":"litchi-rest","host":"127.0.0.1","port":61747,"openapi":"/openapi.json"}`（无令牌）；`GET /health` → 200 `ok` `{cli:available,mcp:stdio,http:loopback-only}`；`GET /openapi.json` → 200 `3.1.0`、11 paths；`GET /v1/platforms?token=e2esecret&x=1` → 200、15 平台；无令牌 `GET /health` → 401 `unauthorized`；SIGTERM 后进程退出码 0，stderr 仅 4 行 `litchi-rest: GET <path> <status>`（均不含查询串/令牌/请求头），`log-redacted=True`。
- 静态/格式/契约检查：`uvx ruff check core/src core/tests core/plugins` → `All checks passed!`；`uvx ruff format --check core/src core/tests core/plugins` → `23 files already formatted`；`contracts/` 4 个 JSON 与 2 个 data JSON 经 `json.load` 校验通过。
- Go 回归（`capture/` 下，未改 Go 代码）：`go vet ./...` 通过；`go test -count=1 ./...` → `ok github.com/Brath1024/litchi-download/capture/cmd/litchi-capture 1.222s`。
- Git/仓库：`git diff --stat` 与 `git diff --check` 无输出（已跟踪文件未改，P0–P3 未跟踪成果保留）；`git status --short --untracked-files=all` 仅新增/既有未跟踪文件，无临时媒体/下载文件/状态文件/构建二进制；AIHOT `git status --short` 0 行；未安装 CA、未改系统代理、未弹窗、未推送、未打 tag/Release、未新增 workflow。

### 4. 未验证项 / 限制

1. **AIHOT 推送未实现**（按任务留 P5）：无推送客户端、无工具/路由、无网络请求；`aihot_push=disabled`，未改 `litchi-aihot`。
2. **客户端真实加载未验证**：Claude Code / Codex / Cursor 的配置片段与 SKILL 文档已提供并核对语法/字段，但本机未启动这些客户端实际加载 MCP（未弹窗、无头约束）；stdio MCP 以真实子进程 JSON-RPC 握手与工具调用验证，未安装/未测试官方 MCP SDK 互操作。
3. **作业取消语义**：排队作业可立即取消；运行中作业通过 yt-dlp progress hook 协作式中止（已用回环慢速合成流验证），若上游在发起首个 progress 回调前长时间阻塞（如 DNS/连接卡住），取消要等该阶段结束或被 socket 超时（15s）打断；未做强制进程终止。作业注册表仅在服务器进程内存中，重启后不保留历史。
4. **REST 仅本机回环验证**：仅 macOS arm64 本机 127.0.0.1 测得；未验证外部网络/公网绑定（设计上只绑定 127.0.0.1）、未做并发压力/长时稳定性测试；`/openapi.json` 本身也要求 Bearer 鉴权。
5. **fixture 限制**：所有 resolve/download/取消/sniff 验证只使用 ffmpeg 合成的回环 `clip.mp4`/`slow.mp4` 与 `capture/bin/litchi-capture`，未下载任何第三方媒体、未连接平台账号/Cookie；P1–P3 既有未验证项（Rust UI 与性能、真实平台 extractor/采集、抖音 note/短链、快手、ffmpeg 版本差异）保持不变。
6. **发布与 UI**：未新增 workflow、未打包、未推送；桌面 UI 仍为零实现。

### 5. 下一步

- 等待 P4 自主验收；**验收后停止，不进入 P5**，不推送、不发布。

## 2026-12-28 · P5（AIHOT 推送客户端：CLI/MCP/Python API、dry-run、限流重试与本地持久队列）

### 1. 输入与只读核对

- 工作区规范：`$HOME/projects/AGENTS.md`、强制技能 `$HOME/.workbuddy/skills/karpathy-guidelines/SKILL.md`、Ponytail full `$HOME/.codex/skills/ponytail/SKILL.md`（均已读；最小充分解、外科手术式改动、假设显式化、单次验证）。
- 任务口径：仅做 P5，交回总监即停，不进 P6；复用 P4 核心与工具注册；固定 `sourceId/sourceName=litchi-download`、映射 `title/url/publishedAt/author`、批 ≤50、默认 ≤10 请求/分钟（重试计入）、有界处理忙/暂时失败、明确部分成功与未知提交、本地受限持久队列且不盲目重放未知结果、令牌只走本机环境变量且不进参数/队列/日志/响应/重定向、Agent 不得自选目的地、默认不实推。
- 改动前 `git status --short` 仅显示 P0–P4 新增未跟踪目录/文件（分支 `main`，HEAD `7fe05c4`）；全部既有成果保留，未提交、未推送、未打 tag/Release、未新增 workflow。
- 只读核对 AIHOT：`litchi-aihot/docs/sources.md`「外部推送接口」、`apps/api/src/routes/ingest.ts`（Bearer 鉴权、`INGEST_RATE_LIMIT` 默认 10 次/分钟返回 429 + `Retry-After: 60`、`409 source paused`、413 >50 条）、`packages/backend/src/ingest/items.ts`（`sourceId` 不存在自动建 `external/isolated` 信源，返回 `{"ok":true,"created":N}`）。AIHOT `git status --short` 0 行；未读取/打印真实 token，未改 AIHOT 代码/`.env`/信源/数据库。

### 2. 本次变更

- 新增 `core/src/litchi_download/aihot.py`：
  - `push(items, dry_run=True)`（默认 dry-run）：严格只接受 `title`/`url` 必填与可选 `publishedAt`/`author`（其余字段拒绝）；固定 `sourceId=sourceName=litchi-download`；每批自动拆分 ≤50 条、单次 ≤500 条；dry-run 不读环境、不写队列、不联网，只输出去掉多余字段后的 payload 与分批。
  - 实推配置只来自本机环境：`LITCHI_AIHOT_BASE_URL`（origin，仅 http/https、无凭据/路径/查询/片段）、`LITCHI_AIHOT_INGEST_TOKEN`（≥16 非空白字符；不进入 CLI/MCP/Python API 参数、队列、日志或响应）；禁止重定向（自定义 `_NoRedirect` + 禁用环境代理），3xx 直接拒绝，`Authorization` 不发给跳转目标。
  - 限流/重试：60 秒滑动窗口持久化在本地队列，默认 10 次/分钟（`LITCHI_AIHOT_RATE_LIMIT` 可调 1–60），每次发送尝试与重试都计入；429 读取 `Retry-After`，等待 ≤5 秒且未超重试上限才退避，否则批次留 `pending` 并返回 `retryAfterSeconds`；5xx 有界退避重试；连接拒绝/DNS/TLS 握手失败确定未发出时按 `LITCHI_AIHOT_MAX_RETRIES` 有界重试后留 `pending`；超时/连接中断/重试耗尽 5xx/畸形 200 标记 `unknown`（明确未知提交状态），后续 push 不自动重放；401/403/409 留 `pending` 并停止本轮；400/413/422 标记 `failed`；结果返回顶层 `status`（`dry_run/succeeded/partial/unknown/rate_limited/pending/failed`）、`batches[]`、`summary`、`queue`、`unknown[]`。
  - 本地持久队列：固定于 `LITCHI_DOWNLOAD_STATE_DIR`（默认系统临时目录 `litchi-download-<uid>`，目录 `0700`）下 `aihot-queue.json`（`0600`，原子写入）；只存映射后的 items、状态、尝试次数、最近错误码与请求时间戳，不存 token/base URL；上限 100 批/1000 条，损坏/超限报 `queue_corrupt`/`queue_full`。
- `core/src/litchi_download/operations.py`：新增 `aihot_push(items, dry_run=True)` 核心操作；`error_payload` 透传 `AihotError.code`；`capabilities` 更新 `stage=P5-aihot-push`、`aihot_push={status:available, default_mode:dry-run, endpoint:/api/ingest/items, source_id/source_name:litchi-download, max_batch_size:50, rate_limit_per_minute:10, base_url_env/token_env, queue:local-state-dir}`。
- `core/src/litchi_download/cli.py`：新增 `aihot push [--dry-run] [--json] [--send]`，从 stdin 读取 JSON（数组或 `{"items":[...]}`，上限 1,000,000 字符）；不带 `--send`（或带 `--dry-run`）默认 dry-run；`--dry-run` 与 `--send` 同用报 `invalid_arguments`；`--send` 结果 `succeeded` 才退出码 0，`partial/unknown/rate_limited/pending/failed` 仍输出结果 JSON 并退出码 1；错误走 stderr JSON 信封。
- `core/src/litchi_download/mcp_server.py`：工具数由 10 增至 11，新增 `push_to_aihot`（参数仅 `items` 与默认 `true` 的 `dryRun`，schema `additionalProperties:false`，无目的地/token/队列路径字段）；参数校验扩展为递归校验 object/array/boolean/string 及长度/数量边界，既有工具行为不变。
- Python API：`litchi_download.aihot.push(items, dry_run=True)` 与 `litchi_download.operations.aihot_push(items, dry_run=True)`。
- 版本升至 `0.5.0`（`__init__.py`、`pyproject.toml`、`contracts/openapi.json` info.version）；OpenAPI 路径未变（P5 不为 REST 增加推送路由）。
- 测试：新增 `core/tests/test_aihot.py`（9 个用例，测试总数 48）；更新 `test_cli.py` 与 `test_adapters.py` 的版本/stage/工具列表/`aihot_push` 能力断言。
- 文档：新增 `docs/aihot-push.md`（环境变量、固定映射、队列与状态机、`external` 默认不公开/`editorial` 须管理员在 AIHOT 后台设置、本地验证命令与限制）；更新 `docs/agent-integration.md`、`skills/litchi-download/SKILL.md`、`docs/ARCHITECTURE.md` 与本文件。

### 3. 验收检查结果（本机实测，可复现，全部无头）

- 全套回归（`core/` 下）：`PYTHONPATH=src .venv/bin/python -m unittest discover -s tests` → `Ran 48 tests in 16.180s`、`OK`（原有 39 + 新增 9）。输出有一行既有 P3 `sniff` REST 用例的 `ResourceWarning: subprocess ... is still running`（`capture` 子进程回收时序，与本阶段改动无关、不影响结果；本阶段未改 Go/sniff 代码）。
- AIHOT 专项（`core/` 下）：`PYTHONPATH=src .venv/bin/python -m unittest tests.test_aihot -v` → `Ran 9 tests in 9.672s`、`OK`。覆盖：
  - dry-run：51+1 条拆为 50+2；payload 仅 `sourceId/sourceName/items`，item 仅 `title/url/publishedAt/author`；不读 base/token 环境、不写队列、不发请求；多余字段/缺 url/非 http(s)/超 500 条/非布尔 dry_run 拒绝对应错误码。
  - 实推成功：本地测试 HTTP 服务（`127.0.0.1` 随机端口 + 合成假 token）收到 1 次 `POST /api/ingest/items`，`Authorization: Bearer <fake>`、`Content-Type: application/json`、固定 body；结果 `succeeded`、`created=3`；队列清空、目录 `0700`/文件 `0600`、队列与结果不含 token/base URL；默认调用（不带 dry_run）仍为 dry-run。
  - 限流与部分成功：120 条 3 批，第 1 批成功、第 2 批 429 `Retry-After: 60` → `partial`、`created=50`、`requestsAttempted=2`、队列留 2 批 70 条、`retryAfterSeconds=60`；下一次 push 命中持久 60 秒限流，0 次新请求、`rate_limited`、队列 3 批。另有 429→500→200：3 次请求全部计入（重试计入限流窗口）后成功。
  - 未知提交不重放：500×3（1 次+2 重试）→ `unknown`、队列 unknown=1；再推新 1 条仅发新批次（总请求 4，旧批次未重发）→ `partial`；畸形 200 → `unknown` 且仅 1 次尝试；超时（1 秒超时/服务端延迟 1.4 秒）→ `unknown`；连接拒绝（未发出）→ `pending/transient_error` 不误标未知。
  - 重定向与鉴权/暂停/拒绝：302 指向第二台本地测试服务 → `redirect_not_allowed`、批次留 `pending`、跳转目标收到 0 次请求（token 未随重定向泄露）；401→`unauthorized` 留 pending；409→`source_paused` 留 pending；400→`failed` 移出队列；缺 base/带路径 base/短 token/限流 0 均 `invalid_config` 且错误不回显 token；损坏队列 `queue_corrupt`。
  - CLI/MCP/Python API：`operations.aihot_push` dry-run；CLI `aihot push --dry-run --json`（无 base/token 环境）退出 0 并输出合法 payload；`aihot push --send --json` 对本地测试服务成功且 stdout 不含 token；`--dry-run --send` 退出 1 `invalid_arguments`；坏 JSON 退出 1 `invalid_items`；真实 stdio MCP 子进程调用 `push_to_aihot` dry-run 成功、带 `sourceId` 额外参数被 `invalid_arguments` 拒绝、`dryRun=false` 对本地测试服务成功，stdout/stderr 均不含 token。
- CLI dry-run 证据（`core/` 下，显式 `env -u LITCHI_AIHOT_INGEST_TOKEN -u LITCHI_AIHOT_BASE_URL` 保证不读真实环境）：
  - 输入 `[{"title":"示例","url":"https://example.com/a","publishedAt":"2026-12-28T08:00:00+08:00","author":"demo"}]` → 退出 0，输出摘要 `{"status":"dry_run","dryRun":true,"sourceId":"litchi-download","sourceName":"litchi-download","batchCount":1,"itemCount":1,"payloadKeys":["items","sourceId","sourceName"],"itemKeys":["author","publishedAt","title","url"],"summary":{"totalItems":1,"batchCount":1,"requestsAttempted":0,"created":0}}`。
  - `version` → `0.5.0`；`capabilities` → `stage=P5-aihot-push`、`aihot_push.status=available`、`default_mode=dry-run`、`endpoint=/api/ingest/items`、`source_id/source_name=litchi-download`、`max_batch_size=50`、`rate_limit_per_minute=10`、`base_url_env=LITCHI_AIHOT_BASE_URL`、`token_env=LITCHI_AIHOT_INGEST_TOKEN`、`queue=local-state-dir`。
- 静态/格式/契约：`uvx ruff check core/src core/tests core/plugins` → `All checks passed!`；`uvx ruff format --check core/src core/tests core/plugins` → `25 files already formatted`；`contracts/` 4 个 JSON 与 `core/src/litchi_download/data/` 2 个 JSON 经 `json.load` 校验通过。
- Go 回归（`capture/` 下，未改 Go 代码）：`go vet ./...` 通过；`go test -count=1 ./...` → `ok github.com/Brath1024/litchi-download/capture/cmd/litchi-capture 0.577s`。
- Git/仓库：改动前 `git status --short` 仅 P0–P4 未跟踪文件；改动后 `git status --short` 仅新增 `docs/aihot-push.md` 与既有未跟踪 P0–P5 文件；`git diff --stat` 与 `git diff --check` 均无输出（已跟踪文件未改，P0–P4 未提交成果保留）；AIHOT `git status --short` 0 行；未读取/打印真实 token、未安装 CA、未改系统代理、未弹窗、未向真实 AIHOT 发写请求、未推送、未打 tag/Release、未新增 workflow、未进 P6。

### 4. 未验证项 / 限制

1. **未对真实 AIHOT 发写请求**：所有实推/重试/限流/重定向验证仅使用 `core/tests/test_aihot.py` 的本机专用测试 HTTP 服务与合成假 token；未读取真实 `INGEST_TOKEN`，未改 AIHOT `.env`/代码/信源/数据库，未验证真实 AIHOT 的 `external` 自动建信源与后台 `editorial` 展示流程（只按 `docs/sources.md` 与只读源码记录）。真实部署需在 AIHOT 后台由管理员确认信源参与方式。
2. **多进程并发**：本地队列按单进程串行使用设计，未做跨进程锁；多个 CLI/MCP 进程同时共用同一 `LITCHI_DOWNLOAD_STATE_DIR` 并发 push 未验证（可能互相覆盖队列文件）。
3. **外部网络/网关差异**：禁用环境代理与重定向；只在本机回环测试 HTTP 服务验证 429/5xx/超时/连接拒绝/畸形响应；未在公网 HTTPS、反向代理、自定义网关错误页上验证。
4. **REST 无推送路由**：P5 任务要求的 CLI/MCP/Python API 已交付；REST/OpenAPI 未新增 AIHOT 推送路由，保持 P4 的 11 条路径。
5. 既有未实现项保持不变：Rust 桌面 UI/性能指标、真实平台 extractor 与采集、抖音 note/短链在线跳转、快手、ffmpeg 版本差异等。

### 5. 下一步

- 交回总监验收 P5；**P5 验收后停止，不进入 P6**，不推送、不发布。

## 2026-12-28 · P6（发布准备：双语 README、SECURITY、CI/Release 工作流、发布清单与无头核对）

### 1. 输入与只读核对

- 工作区规范：`$HOME/projects/AGENTS.md`、强制技能 `$HOME/.workbuddy/skills/karpathy-guidelines/SKILL.md`、Ponytail full `$HOME/.codex/skills/ponytail/SKILL.md`（均已读；最小充分解、外科手术式改动、假设显式化、单次验证）。仓库内与上级目录无其他 `AGENTS.md`。
- 任务口径：仅 P6 发布准备；保留 P0–P5 全部改动；核对双语 README、CLI/Agent 文档、SECURITY.md、Apache-2.0/NOTICE；如实标注平台实测与未测，不宣传全覆盖 / 原画 / 无水印；注明仅本机授权 HTTP 采集、不安装 CA；CI 测试不依赖站点外网；Release 参考 b-shell 本地只读工作流做 tag 幂等、CI 通过后才发布、权限最小化；无头实测安装 / 回归 / 工作流静态检查 / 敏感文件 / 许可清单；只读核验 GitHub 目标与可见性 / 权限（不读取 token）。本轮**不提交、不推送、不打 tag、不发布、不改仓库设置、不改 AIHOT、不弹窗**，先交回总监复核。
- 改动前 `git status --short` 仅 P0–P5 未跟踪目录/文件（分支 `main`，HEAD `7fe05c4` = `origin/main`）；`litchi-aihot git status --short` 0 行。
- 只读参考：`$HOME/projects/litchi_projects/b-shell-suite/b-shell/.github/workflows/github-release.yml`（tag 存在才发布、已存在跳过、`--verify-tag` 模式；未复制，不引用其官网 / Gitee 外链）。
- 只读 GitHub 核验：`Brath1024/litchi-download` 为 `public`、默认分支 `main`、未归档、`license=Apache-2.0`、当前账号具备 admin/push 等权限；Actions `enabled=true`、`allowed_actions=all`、`sha_pinning_required=false`；分支保护返回 404（未保护）；远端无 Release、无 tag、无 `.github/workflows`。未修改任何仓库设置、未读取 token。

### 2. 本次变更

- `README.md` 重写为诚实范围的中文 README 并链接 `README.en.md`；`README.en.md` 新增对应英文版：能力与实测边界表、当前状态（发布准备未发布）、快速开始（uv 离线/在线安装命令、Go 构建、测试）、入口与边界、文档索引、上游与许可；明确不承诺“全平台覆盖 / 原画 / 无水印 / 去水印”，注明本机授权回环 HTTP 采集默认禁用、不安装 CA / 不做 TLS 截获 / 不改系统代理。
- `SECURITY.md` 新增（双语）：GitHub 私密漏洞报告入口、支持范围（仅 `main` 源码 0.5.0）、安全模型（仅回环入口、采集服务默认禁用与受限反向代理、文件/参数边界、AIHOT 默认 dry-run、日志脱敏、仓库与 CI 权限）、非保护范围（第三方账号/风控、本地同账号进程、未实现桌面 UI 与签名安装包、Actions 尚未固定 SHA）。
- `.github/workflows/ci.yml` 新增：`push main` / `pull_request` / `workflow_dispatch` / `workflow_call`；顶层 `contents: read`；Go 1.22（取自 `capture/go.mod`，禁用缓存）`gofmt`/`go vet`/`go test -count=1`/`go build -o bin/litchi-capture`；Python 3.12、确保 ffmpeg/ffprobe（缺失时 apt 安装）、安装固定 `yt-dlp==2026.12.12` 与 `ruff==0.17.8`、ruff check/format、校验 6 个 JSON、运行 48 个本机回环 Python 测试（`LITCHI_CAPTURE_BIN` 指向构建产物）；不访问第三方站点或媒体。
- `.github/workflows/release.yml` 新增：仅 `v*` tag 触发、按 ref 串行 `concurrency`；顶层 `contents: read`；`ci` job 调用 `ci.yml`（保持只读）；`release` job `needs: ci` 且仅该 job `contents: write`；校验 `pyproject.toml` 版本 = `__init__.py` 版本 = tag `v<version>`、确认 tag 存在、已存在 Release 通过 `gh release view` 幂等跳过、否则 `gh release create --verify-tag`；仅源代码 Release 与固定说明，无外链、无额外 secrets。
- `docs/RELEASE-CHECKLIST.md` 新增：交付物核对表、无头实测记录、GitHub 只读核验、工作流说明、缺口与建议补齐顺序（抖音 note/真实短链 → 快手与第三方真实覆盖 → Rust/WASM UI 与真实性能 → 发布执行与供应链加固）、未验证项、待批准动作。
- `docs/ARCHITECTURE.md` 更新为 P6 修订（阶段、仓库骨架、构建与发布、未验证项与停止点）；`docs/platform-coverage.md` §7.3 修正过期“MCP/HTTP/AIHOT/发布未实现”表述；`docs/agent-integration.md` 与 `skills/litchi-download/SKILL.md` 补充平台覆盖与不支持项声明；本文件追加 P6。
- 未修改 `LICENSE` / `NOTICE`（核对为标准 Apache-2.0 与准确上游声明）；未改 P0–P5 代码与测试；未改 AIHOT；未安装 CA；未弹窗；未推送/提交/tag/Release。

### 3. 验收检查结果（本机无头，可复现）

- Python 回归（`core/`）：`PATH="$HOME/.local/bin:$PATH" PYTHONPATH=src .venv/bin/python -m unittest discover -s tests` → `Ran 48 tests in 16.883s`、`OK`；有 1 条既有 P3 sniff 子进程回收时序 `ResourceWarning: subprocess 55534 is still running`（不影响结果，P6 未改 Go/sniff）。全部使用本机回环 fixture / 合成媒体。
- Go：`gofmt -l .` 无输出；`go vet ./...` 通过；`go test -count=1 ./...` → `ok github.com/Brath1024/litchi-download/capture/cmd/litchi-capture 0.326s`；`go build -o bin/litchi-capture ./cmd/litchi-capture` 通过；`./bin/litchi-capture --version` → `0.3.0`。
- 全新离线安装冒烟：临时目录 `uv venv --offline --python 3.12` + `uv pip install --offline 'yt-dlp==2026.12.12'`（本机 uv 缓存），`litchi_download version` → `0.5.0`；`health/capabilities` → `stage=P5-aihot-push`、`http=disabled`、`aihot_push=available/dry-run`；`aihot push --dry-run` → `status=dry_run`、`batchCount=1`、`requestsAttempted=0`；临时目录已清理；未联网。
- 静态/格式：`uvx --offline ruff@0.17.8 check core/src core/tests core/plugins` → `All checks passed!`；`format --check` → `25 files already formatted`；6 个 JSON（4 contracts + 2 data）经 `json.load` 通过。
- MCP：真实 stdio `tools/list` → 恰 11 个工具（`cancel_job/download/health/job_status/list_formats/platform_matrix/push_to_aihot/resolve_url/sniff_list/sniff_start/sniff_stop`），全部 `additionalProperties: false`；`docs/agent-integration.md` 与 `SKILL.md` 覆盖全部工具/操作。
- 工作流静态检查：Ruby YAML 解析两份工作流通过；断言 CI 顶层 `contents: read`、Release 顶层 `contents: read` 且 release job 仅 `contents: write`、release `needs: ci`、CI 有 `workflow_call`、Release 仅 `v*` tag、无 `pull_request_target`/`write-all`、无 `http(s)://` 外链、含 `gh release view` 幂等、`--verify-tag`、版本 tag 匹配检查。
- 文档检查：公开文档 “全覆盖 / 全平台 / 无水印 / 去水印 / 原画 / 一键下载 / 万能下载 / full coverage / watermark-free” 仅命中“不提供 / 不承诺”否定句；`README.md` / `README.en.md` 各 16 条本地链接全部存在。
- 敏感文件 / 许可：无 `.env*` / Cookie / `*.pem` / `*.key` / 私钥文件；token / 私钥 grep 0 命中；`.venv`、`capture/bin`、`__pycache__`、`.ruff_cache` 均被 `.gitignore` 忽略；`LICENSE` 标准 Apache-2.0（200 行），`NOTICE` 列出 yt-dlp（Unlicense）与 res-downloader（Apache-2.0）；yt-dlp 安装包含 Unlicense 文本；Go 模块无第三方依赖；GitHub API `license.spdx_id=Apache-2.0`。
- Git：`git diff --check` 通过；已跟踪文件仅 `README.md` 修改；新增 `.github/`、`README.en.md`、`SECURITY.md`、`docs/RELEASE-CHECKLIST.md`，其余 P0–P5 未跟踪成果保留；未提交、未推送、未打 tag、未发布；AIHOT `git status --short` 0 行。

### 4. 未验证项 / 后续

1. CI 与 Release 工作流未在 GitHub Actions 实际运行（仅静态检查）；首跑可能需微调 runner 环境/耗时；Actions 仍按主版本标签引用，未固定到提交 SHA。
2. 缺口与建议顺序见 `docs/RELEASE-CHECKLIST.md` §5：抖音图文 note / 真实短链 → 快手与第三方真实覆盖 → Rust/WASM UI 与真实性能 → 发布执行与供应链加固。
3. 既有未验证项保持不变：真实平台 extractor/采集、真实抖音短链/CDN、快手、Rust UI 与性能、真实 AIHOT 写入、多进程共用队列、Linux/Windows、ffmpeg/ffprobe 版本差异。
4. **交回总监复核；P6 停在准备阶段**，未提交、未推送、未打 tag、未发布、未改仓库设置、未改 AIHOT、未弹窗。

## 2026-12-28 · 桌面端（Tauri 2 壳 + Rust/WASM 页面，无头验证）

### 1. 输入与只读核对

- 工作区规范：`$HOME/projects/AGENTS.md`、强制技能 `$HOME/.workbuddy/skills/karpathy-guidelines/SKILL.md`、Ponytail full `$HOME/.codex/skills/ponytail/SKILL.md`（均已读；最小充分解、外科手术式改动、假设显式化、单次验证）。另读 `docs/ARCHITECTURE.md`、`docs/DEVELOPMENT-LOG.md`、`docs/RELEASE-CHECKLIST.md`、`desktop/README.md`、`README.md`、`SECURITY.md`、`contracts/*.json`、核心 `operations.py` / `rest_server.py` / `downloader.py` / `metadata.py` 与既有回环测试。
- 改动前 `git status --short` 保留既有 P6 未提交成果（分支 `main`，HEAD `7fe05c4`，已跟踪仅 `README.md` 被 P6 修改）；本次未清理/回退任何既有改动，未改 `core/`、`capture/`、`contracts/`、`.github/` 与 P0–P5 代码/测试，未改 AIHOT、未提交、未推送、未打 tag/Release。
- 工具链先确认：初始 `rustc`、`cargo`、`rustup` 均不存在（`~/.cargo`、`~/.rustup` 不存在）。仅从可信官方来源 `static.rust-lang.org` 下载 `rustup-init` 并用官方 `.sha256` 校验（`OK`），以 `RUSTUP_HOME`/`CARGO_HOME` 指向 `desktop/.toolchain/` 隔离安装（`--no-modify-path --profile minimal --default-toolchain stable --target wasm32-unknown-unknown`），未修改全局环境、未用 sudo；`wasm-bindgen` CLI `0.2.131` 取自官方 GitHub Release 并放入隔离 `CARGO_HOME/bin`。实测：`rustc/cargo 1.101.0`（stable-aarch64-apple-darwin），已安装 target `aarch64-apple-darwin`、`wasm32-unknown-unknown`。`.toolchain/`、`target/`、`ui/dist/`、`src-tauri/gen/` 均由 `desktop/.gitignore` 忽略。
- 假设：架构文档首选 Leptos CSR；本次改用 `wasm-bindgen` + `web-sys` 直接操作 DOM（依赖最小、构建可控），仍满足「Tauri 2 壳、页面 Rust→WASM、不用 TypeScript/React」。

### 2. 本次变更

- `desktop/Cargo.toml`、`desktop/Cargo.lock`：workspace（`crates/model`、`crates/host`、`ui`、`src-tauri`）；Tauri 2.13.1、wasm-bindgen 0.2.131、ureq 2.12.1（无 TLS 特性，仅回环 HTTP）。
- `desktop/crates/model/src/lib.rs`：与 `contracts/*.json` 对齐的 `Metadata` / `Task` / `JobPage` / `HealthSummary` 类型、URL / format / job ID 校验（与核心规则一致）、`VirtualWindow`（64px 行高、420px 视口、4 行 overscan）、`QueueCache`（默认 100/页、最多 16 页，修订变更即失效）、10k 规模可复现基准测试。
- `desktop/crates/host/src/lib.rs`：`CoreConfig`（仅 `http://127.0.0.1:<显式端口>`，默认 `http://127.0.0.1:8765`；`LITCHI_REST_TOKEN` ≥32 非空白字符，Debug 脱敏；拒绝路径/查询/凭据/非回环/控制字符）、`CoreClient`（`/health`、`/v1/resolve`、`/v1/downloads`、`/v1/jobs/{id}`、`/v1/jobs/{id}/cancel`；`redirects(0)`；错误信封映射且不回显令牌）、`QueueStore`（最新在前、修订号、分页 1..=200、活动作业 ID）与 `poll_active`。
- `desktop/crates/host/tests/loopback_core.rs`：启动真实 `python -m litchi_download serve --enable --port 0` 与 Rust 本机回环 fixture（ffmpeg 合成 `clip.mp4` / 慢速 `slow.mp4`），端到端验证健康检查、错误令牌 `unauthorized`、解析、格式选择、下载成功 manifest 与文件字节一致、慢源运行态、取消/幂等/`not_found`、队列分页。
- `desktop/ui/src/lib.rs` + `ui/web/{index.html,styles.css,boot.js}`：Rust/WASM 页面（唯一外部 JS 为 wasm-bindgen 产物与加载 `boot.js`，无 TS）；通过 `__TAURI_INTERNALS__.invoke` 调用 5 个类型化命令；实现链接解析、格式下拉（默认最佳 + 去重 formatId 标签）、下载提交、进度条/百分比/状态徽章、取消（含取消中）、空态/错误态（空输入/非法协议/解析失败/提交失败/队列错误/核心未配置/失败任务原因）、宿主分页 + 16 页缓存 + 视口虚拟列表（滚动只请求可见页）；仅使用 `textContent`/DOM API，无 `innerHTML` 注入。
- `desktop/src-tauri/`：`tauri.conf.json`（`withGlobalTauri=false`、严格 CSP、`frontendDist=../ui/dist`、bundle 未启用）、`capabilities/default.json`（仅 `main` + `core:default`）、`src/lib.rs`（仅 `core_health` / `resolve_link` / `submit_download` / `cancel_job` / `queue_page` 5 个命令；`AppState` 持有配置结果与 `QueueStore`；setup 中 100ms 轮询活动作业）、`src/main.rs`、`build.rs`、`icons/icon.png`（本地生成 128×128 PNG）。未引入 shell/fs/http/opener 插件。
- `desktop/scripts/{rust-env.sh,build-ui.sh,headless-smoke.mjs}`：隔离工具链环境、WASM+wasm-bindgen 构建、无头 Chrome（Node 内置模块 + CDP）冒烟脚本；`desktop/README.md` 重写为当前实现、权限边界、构建/实测证据与未测项。
- 文档同步：`docs/ARCHITECTURE.md`、`docs/RELEASE-CHECKLIST.md`、`desktop/README.md`、`README.md` / `README.en.md`、`SECURITY.md` 更新为「桌面壳+页面已实现并无头验证，真实窗口/完整性能未测」；本文件追加本节。

### 3. 验收检查结果（本机无头，可复现；均未启动可见窗口）

- 模型 / 宿主单测：`source scripts/rust-env.sh && cargo test -p litchi-desktop-model -p litchi-desktop-host` → model `5 passed`、host `2 passed`；覆盖校验边界、虚拟窗口、分页缓存淘汰、配置仅回环与令牌脱敏、队列排序/分页/活动过滤。
- 真实核心端到端：`PATH="$HOME/.local/bin:$PATH" cargo test -p litchi-desktop-host --test loopback_core -- --nocapture` → `1 passed`（本地实测约 0.54s）：真实 Python 核心 REST + ffmpeg 合成 `clip.mp4` fixture；错误令牌返回 `unauthorized` 且不回显令牌；下载 manifest 文件字节与合成源完全一致；慢源取消终态 `canceled`、重复取消幂等、未知任务 `not_found`；队列分页 `total=2`、`invalid_page` 拒绝非法 limit。
- 性能证据（模型，`cargo test -p litchi-desktop-model --release perf_ -- --nocapture`）：`virtual_window` p50 0ns / p95 42ns / p99 42ns（20,000 次采样）；10k 任务 JSON 序列化 4.26ms / 反序列化 5.12ms（3,107,781 字节）；100 页填充 3.51ms；10k 次滚动窗口访问 155,457 行命中耗时 1.43ms。
- WASM 构建：`./scripts/build-ui.sh` → `cargo build -p litchi-desktop-ui --target wasm32-unknown-unknown --release` 通过；`ui/dist/app_bg.wasm` 283 KB、`app.js` 33 KB、静态 HTML/CSS/boot.js。
- Tauri 2 壳无头构建：`cargo build -p litchi-desktop-shell` 通过；`desktop/target/debug/litchi-desktop` 为 arm64 Mach-O 可执行文件（31 MB）。**未运行该二进制、未打开任何窗口。**
- 无头 Chrome 冒烟（真实 `ui/dist` + 严格 CSP；Chrome `--headless=new`；mock 仅替换 `__TAURI_INTERNALS__.invoke`）：`node scripts/headless-smoke.mjs` → `ok: true`；初始健康 `核心已连接 · v0.5.0` 与空态；空输入/非法协议/解析失败错误态；解析显示 `Synthetic Clip` 与默认 + 137/140 格式；选择 `140` 提交参数 `{url, format:"140"}`；进度 42% 与「下载中」；取消后「已取消」且取消按钮消失；失败任务显示 `boom failure`、成功任务显示「已保存 1 个文件 · /tmp/litchi/job-00090」；队列刷新错误显示与恢复；页面无错误。10k 队列：顶部仅 11 个 `.queue-row`、spacer 高 `640000px`；滚动到索引 5000 后仅 15 行（索引 4996–5010）、0 占位，约 11.3ms 完成新页渲染；mock 下点击取消到状态更新约 5ms。
- 边界静态核对：`desktop/Cargo.toml` 无 shell/fs/http/opener 插件；Tauri 命令仅 5 个；`capabilities/default.json` 仅 `main` + `core:default`；CSP 无远端 URL；页面 JS 无 `fetch`/`XMLHttpRequest`；核心 URL 校验单测拒绝 `https`/`localhost`/路径/查询/凭据/0 端口；`git check-ignore -v` 确认 `.toolchain/`、`target/`、`ui/dist/`、`src-tauri/gen/` 均被忽略。
- 回归与 Git：本次未改 `core/`、`capture/`，仍复跑既有回归确认无影响：Python `Ran 48 tests in 17.184s`、`OK`；Go `ok github.com/Brath1024/litchi-download/capture/cmd/litchi-capture 1.718s`。`git diff --check` 通过；已跟踪文件仍仅 `README.md` 修改（另加桌面端状态更新），其余为既有未跟踪 + `desktop/` 新增；未提交、未推送、未打 tag、未发布；`litchi-aihot` 未改（核对其 `git status --short` 0 行）。

### 4. 未验证项 / 限制

1. **真实 Tauri 窗口 / WebView 未运行**（遵守不弹任何可见窗口）：`__TAURI_INTERNALS__.invoke` 实际 IPC 往返、WebView 加载 WASM、键盘/输入法/无障碍、平台 WebView 渲染差异、实际滚动帧时间均未测。
2. **`docs/ARCHITECTURE.md` §5.4 完整性能指标全部未测**：冷启动 ≤1.5s、真实 10k 队列加载内存 ≤50MB、10k 行滚动 P95 帧时间/掉帧、真实进度事件到 UI ≤200ms、空闲内存/CPU（5 分钟）、4 小时/50,000 次事件内存增长、真实取消反馈 ≤300ms。现有数字仅来自模型基准与无头 Chrome mock 桥接（取消 4ms、滚动约 11.9ms 不代表真实应用验收）。
3. **真实核心 + 浏览器内完整时延未测**：浏览器冒烟用 mock IPC；真实 Python 核心由 Rust 宿主端到端测试覆盖（合成媒体回环 fixture），两者未合并为真实 Tauri 窗口运行。
4. 未打包/未签名/未公证/未验证 Windows/Linux；未把桌面构建加入 GitHub Actions（工作流未改）。
5. 既有未验证项保持：真实第三方 extractor/采集、抖音 note/真实短链/CDN、快手、真实 AIHOT 写入、多进程共用 AIHOT 队列、ffmpeg/ffprobe 版本差异。

### 5. 下一步

- 交回总监复核桌面端实现、无头证据与未测边界；**未提交、未推送、未打 tag、未发布、未改 AIHOT、未弹窗**。
- 如需验收真实窗口/WebView 与 §5.4 性能，需业主单独批准一次受控窗口运行与固定机器测量；再按需批准桌面打包/签名与 CI 桌面构建。

## 2026-12-28 · 桌面端续：隐藏原生 WKWebView 真实验证、短程性能采样与打包配置核对

### 1. 输入与只读核对

- 改动前 `git status --short` 保留全部既有未提交成果（已跟踪仅 `README.md` 修改，其余 P0–P6/桌面端未跟踪目录保留）；分支 `main`，HEAD `7fe05c4`。工作区规范（`AGENTS.md`、karpathy-guidelines、Ponytail full）继续生效；最小充分解、外科手术式改动、假设显式化。
- 范围：只做本项续作——不显示窗口的原生 WebView 测试宿主验证真实 Tauri IPC / Rust/WASM 加载与解析/格式/下载/取消/错误路径；补可复现短程性能采样；检查打包配置与产物；跑受影响回归/格式/diff；更新开发/发布记录。不新增功能范围、不改核心/采集/契约/AIHOT、不提交/推送/打 tag/发布、不弹可见窗口、不做签名。
- 只读参考：`docs/ARCHITECTURE.md` §5.4、`desktop/README.md`、Tauri 2.13.1 / wry 0.58.2 源码（`WindowConfig`、`BackgroundThrottlingPolicy`、`WebviewWindow::eval_with_callback`、`ActivationPolicy`、`run_return`）、既有测试/脚本。

### 2. 本次变更

- `desktop/src-tauri/src/lib.rs`：5 个生产命令移入 `pub mod commands`（宏命名空间隔离，仍仅 5 个）；`AppState` 增加 `queue_store()`；新增 `pub fn spawn_poller`；`run(context: tauri::Context<tauri::Wry>)` 接收入口传入的 context（避免测试宿主与库重复嵌入 plist 符号）；setup 中调用 `window.show()`/`set_focus()` 使正常启动仍显示窗口。
- `desktop/src-tauri/src/main.rs`：改为传入 `tauri::generate_context!()`。
- `desktop/src-tauri/tauri.conf.json`：窗口 `visible:false`、`focus:false`（保证测试宿主与创建早期不闪窗；生产 setup 显式 show/focus）；其余 CSP/capability/withGlobalTauri=false 不变。
- `desktop/src-tauri/Cargo.toml`：增加 `serde_json`；`tokio` 增加 `sync` feature（测试宿主 `eval_with_callback` 回传通道）。
- `desktop/src-tauri/src/bin/webview-headless.rs`（新增测试宿主）：与生产相同 Tauri context/capability/CSP/5 个生产命令 + 仅此二进制注册的 `headless_seed_queue`（10k 队列性能用）；窗口保持隐藏、事件循环前 `set_activation_policy(Accessory)`、从不 show/focus；`WebviewWindow::eval_with_callback` 同步驱动真实页面，`MutationObserver` 记录 DOM 状态变化，启动 watchdog 90s；`LITCHI_HEADLESS_MODE=startup|full`，全流程打印 `LITCHI_WEBVIEW_RESULT <json>`。
- `desktop/scripts/webview-headless-verify.mjs`（新增）：生成 ffmpeg 合成 `clip.mp4`，起本机回环 fixture（clip/slow/404）与真实 Python 核心 REST（随机令牌、端口 0），`startup` 3 次 + `full` 3 次（可 `LITCHI_WEBVIEW_FULL_RUNS` 调整），汇总启动/内存/IPC/进度/取消/分页/同步渲染/rAF 样本；失败清理子进程与临时目录。
- `desktop/ui/src/lib.rs`：① 错误标签 `download_failed` 改为中性的「解析/下载失败」（真实核心解析 404 会以 `download_failed` 返回）；② `poll_queue` 增加 `queue_fetch_pending`：在途抓取期间收到滚动/轮询请求时，在完成后立即按最新 `scroll_top` 重取可见页，避免等待下一轮空闲轮询。
- 工具链：在隔离 `desktop/.toolchain` 内 `rustup component add rustfmt`（rustfmt 1.12.0，官方组件，不改全局）；`cargo fmt --all` 后 `cargo fmt --all -- --check` 通过。
- `desktop/README.md` 重写更新为隐藏原生 WebView 方法/实测证据/打包检查/限制；其余文档同步见 §4。

### 3. 验收检查结果（本机无头、隐藏窗口，无可见窗口）

- 格式/构建：`cargo fmt --all -- --check` 通过；`cargo build -p litchi-desktop-shell`（debug，含 `litchi-desktop` 与 `webview-headless`）通过；`cargo build --release --bin litchi-desktop` 通过（`target/release/litchi-desktop` 6.0 MB arm64 Mach-O；1m18s）；WASM `ui/dist/app_bg.wasm` 283 KB。
- 桌面单测/集成：`cargo test -p litchi-desktop-model -p litchi-desktop-host` → model `5 passed`、host 单测 `2 passed`、集成 `loopback_core 1 passed`（0.67s/0.95s 两次均通过）；`loopback_core` 单独复跑 1 passed（0.67s）。
- 隐藏原生 WKWebView 真实路径：`node scripts/webview-headless-verify.mjs` → `rc=0`，3 次 full 全部通过（每轮 ~4.7–5.4s）：
  - 加载/健康：`href=tauri://localhost/`、`readyState=complete`、`hasTauri=true`，健康 pill「核心已连接 · v0.5.0」经真实 IPC 获取。
  - 错误路径：空输入 `invalid_url`；`ftp://` `invalid_url`；真实核心 404 解析 → `解析/下载失败（download_failed）：ERROR: [generic] missing: … HTTP Error 404`，meta 卡片隐藏、解析按钮恢复。
  - 解析/格式/下载：真实解析 `clip.mp4` → 标题 `clip`、选项 `[""(默认), "mp4"]`；选 `mp4` 提交 → 真实下载成功，行「已完成」「已保存 1 个文件 · …/downloads/<jobId>」，无取消按钮；3 次完成耗时 279/173/185 ms。
  - 进度/取消：真实 `slow.mp4` 进入「下载中」并出现多次进度刷新；取消后 DOM 终态「已取消」、取消按钮消失、既有成功行仍「已完成」。
  - 10k 队列：seed 后总数 10002；顶部仅 11 个 `.queue-row`、spacer `640128px`；5 个滚动目标均仅 15 行（496–510 / 2496–2510 / 4996–5010 / 7496–7510 / 9796–9810）、0 占位。
- 短程性能采样（最终三轮；与脚本输出一致）：
  - 启动到健康可交互：startup-only `[1516.3, 582.0, 495.9] ms`（p50 582.0 / max 1516.3；多次运行首样本在 0.47–1.78s 波动）；进程 wall `[2509, 913, 831] ms`；full 轮内启动 `[446.6, 486.7, 477.5] ms`。
  - 下载完成：`[279, 173, 185] ms`（p50 185）。
  - 真实 IPC `core_health` 往返 60 次：min 2 / p50 3 / p95 4 / max 5 ms。
  - 进度刷新 DOM 间隔 9 个：`[344,128,385, 349,129,390, 350,131,381] ms`（p50 349 / p95 390）。
  - 取消点击 → DOM「已取消」3 次：`[856, 881, 900] ms`（p50 881 / max 900）——**高于 §5.4 ≤300ms 目标**，隐藏短程实测，不宣称达标。
  - 分页加载 15 次：min 8 / p50 12 / p95 25 / max 53 ms；已加载页同步滚动处理+DOM 重建 30 次：min 0 / p50 1 / p95 2 / max 2 ms（仅同步处理耗时，**不是帧时间**）。
  - 真实 rAF 帧时间：**未测**——3 轮 `paging_raf_frames=[0,0,0]`、`raf_probe.timedOut=true`，隐藏/未显示 WKWebView 的 rAF 被 WebKit 挂起；**未用 Chrome 或任何替代值冒充**。
  - 主进程 RSS（`ps rss`，仅 Tauri 应用进程，不含 WebKit XPC）：ready `[100352,100016,100512] KB`；10k 后 `[122384,122512,122352] KB`；结束 `[99552,122832,122656] KB`。隐藏 `setTimeout(0)` 探针 0–1ms。
- 打包配置/产物核对：`bundle.active=false`、`targets=all`、`icon=[]`；仅运行时 `src-tauri/icons/icon.png`（460B），无 `.icns`/`.ico`/多尺寸；`find target` 无 `.app`/`.dmg`/`.pkg`/`.msi`/`.deb`；无签名/公证/entitlements/更新配置；无 `tauri-plugin-*`（shell/fs/http/opener）；release 可执行文件 6.0MB；未签名、未打包发布。
- 其它回归：无头 Chrome `node scripts/headless-smoke.mjs` → `ok:true`（10k 顶部 11 行、滚动 15 行、约 11ms；mock IPC 仅作辅助回归，不替代原生 WebView）；Go `go test -count=1 ./...` → `ok ... 0.409s`；Python：首次与隐藏 WebView 并行跑时出现 1 个失败（未保存失败名，未改 core，疑并行端口/时序干扰），随后独立复跑 `Ran 48 tests in 16.161s / OK`（含既有 sniff ResourceWarning）；`git diff --check` 通过；未发现残留 `litchi_download serve`/`webview-headless` 进程；`litchi-aihot git status --short` 0 行；未提交、未推送、未打 tag、未发布。

### 4. 未验证项 / 平台限制

1. **可见/前台窗口未运行**：全程只运行隐藏原生 WKWebView 测试宿主（无 show/focus）；生产 `run()` 的 `show()/set_focus()` 路径未目视验证，前台渲染、输入法、无障碍、Dock/菜单、真实前台帧率未测。
2. **隐藏 WKWebView rAF 被挂起**：3 轮 0 帧，真实帧时间无法通过无头方式获得；已提供分页加载耗时与同步滚动处理耗时（0–2ms），但不等同帧时间；未用 Chrome 结果替代。
3. **取消时延未达目标**：隐藏短程 856–900ms > §5.4 ≤300ms，原因可能含核心协作取消等待、宿主 100ms 轮询与页面 120ms 刷新叠加；需前台复测与评估优化，不作为通过。
4. **长时运行未测**：4 小时/50,000 次事件内存增长、空闲 5 分钟内存/CPU（≤2%）、长时间隐藏后 WebKit 挂起/恢复、真实 10k 队列加载内存增量验收（≤50MB）均未验证；RSS 仅主进程，WebKit WebContent XPC 未计入。
5. **打包/平台未完成**：bundle 未启用、图标不完整、无 `.app`/`.dmg`/安装包、未签名/公证、未接入 CI 桌面构建；Windows/Linux 未验证。
6. 既有未验证项保持：真实第三方 extractor/采集、抖音 note/真实短链/CDN、快手、真实 AIHOT 写入、多进程共用 AIHOT 队列、ffmpeg/ffprobe 版本差异。

### 5. 下一步

- 交回总监复核隐藏原生 WebView 证据、短程采样、打包配置核对与未测边界；**未提交、未推送、未打 tag、未发布、未改 AIHOT、未弹窗**。
- 如需验收前台可见窗口/真实帧时间/长时稳定性与打包签名，需业主另行批准受控可见窗口运行、固定机器长时采样与打包/签名；取消 856–900ms 需在批准后做前台复测与优化评估。

## 2026-12-28 · item 164：取消响应性能跟进（拆分定位、最小修复、10 轮复测）

### 1. 输入与基线

- 开工前 `git status --short` 保留全部既有未提交成果；未改 AIHOT、未弹可见窗口、未提交/推送/打 tag/发布。只跟进 item 164，不放宽 `docs/ARCHITECTURE.md` §5.4 的取消 ≤300ms 目标，不把取消请求已接受当终态。
- 测量方法（隐藏原生 WKWebView 测试宿主，真实 Python 核心 + ffmpeg 自有合成 `slow.mp4`，端口随机，不显示窗口）：测试宿主新增同名测试包装命令调用与生产相同的 `commands::cancel_job_impl` 记录 IPC 起止与返回状态；Rust 侧直接每 ~2–5ms 轮询核心 `GET /v1/jobs/{id}` 记录核心真实 `canceled` 终态，另每 2ms 轮询宿主 `QueueStore` 缓存记录宿主终态；页面 `MutationObserver` 记录「已取消」徽章 DOM 出现时刻（不用页面定时器轮询）；所有时刻相对点击 eval 中点并记录 `click_eval_return_ms` 误差说明。
- **修复前基线（3 轮）**：点击→`cancel_job` IPC 返回 **1.2–1.4ms**（duration 0.60–0.73ms），10/10 前基线返回状态均为 `running`（请求已接受、非终态）；点击→**核心真实 `canceled` 终态 690.3–700.8ms**；核心终态→宿主缓存 47.6–84.4ms；宿主缓存→DOM 70.8–105.0ms；点击→DOM **845–852ms**（另单轮 871ms 一致）。核心延迟占总时延约 82%。

### 2. 根因与最小修复

- 根因：核心 `JobManager._run` 的协作取消只在 yt-dlp `progress_hook` 检查 `cancel`；`downloader.py` 未固定 yt-dlp HTTP 读缓冲，`yt_dlp/downloader/http.py` 默认 `buffersize=1024` 且 `best_block_size` 根据吞吐自适应放大块大小，突发/受限流下读块变大，progress hook 要等大块填满才触发，导致核心真实取消终态延迟约 0.7s；桌面宿主/页面轮询只占约 0.12–0.19s。
- 最小修复（仅 1 处核心配置，不改取消语义/状态机）：`core/src/litchi_download/downloader.py` 在 yt-dlp opts 增加 `"buffersize": 8192`、`"noresizebuffer": True`（固定 8KB 小读块，让协作取消检查更频繁；注释说明原因）。生产 Rust 侧仅把 `cancel_job` 实现抽为 `commands::cancel_job_impl` 供测试宿主包装计时，逻辑不变；测试宿主脚本加拆分字段与重复取消检查，Node 采样脚本汇总分段统计并把 `full` 轮次上限从 5 提到 20。

### 3. 修复后 10 轮实测（`LITCHI_WEBVIEW_FULL_RUNS=10 node scripts/webview-headless-verify.mjs`，`ok:true`）

- 取消点击→DOM「已取消」：**n=10，样本 [119, 125, 123, 126, 118, 116, 109, 247, 102, 101] ms**，min 101 / p50 119 / p95 247 / max 247，**全部 ≤300ms**。
- 分段：`cancel_job` IPC duration 0.59–1.38ms（p50 1.10），10/10 返回 `running`；核心真实终态 17.2–72.6ms（p50 43.5 / p95 72.6）；核心终态→宿主缓存 0.0–102.7ms（p50 22.3 / p95 102.7）；宿主缓存→DOM 42.8–92.8ms（p50 58.1 / p95 92.8）。最慢样本 247ms = 核心 51.5 + 宿主缓存 102.7 + DOM 92.8ms 尾部叠加，仍 ≤300ms；每轮 DOM「已取消」均未早于核心真实终态（测试含 10ms 容差校验）。
- 回归（同一 10 轮真实隐藏 WebView）：解析/格式（`clip` → `["", "mp4"]`）/真实下载成功 manifest 1 文件 10/10（159–306ms，p50 196）；404 解析失败错误态 10/10（`download_failed` → 「解析/下载失败」）；取消终态与重复取消 10/10（终态再调 `cancel_job` 返回 `canceled`）；10k 队列虚拟列表/分页 10/10；IPC `core_health` 200 次 p50 3 / p95 5 / max 13ms；分页加载 50 次 7–15ms；同步滚动处理 100 次 0–2ms；主进程 RSS ready 98.3–105.9MB、10k 后 112.3–127.4MB（不含 WebKit XPC）；rAF 10 轮 0 帧，真实帧时间仍未测。
- 其它回归：Rust `cargo fmt --all -- --check` 通过；model `5` + host 单测 `2` + `loopback_core` `1` 通过（含重复取消/幂等/`not_found`）；Chrome 冒烟 `ok:true`（10k 顶部 11 行/滚动 15 行）；Go `go test -count=1 ./...` 通过（3.146s）；Python 独立回归 `Ran 48 tests in 17.621s / OK`；Ruff 官方命令（repo 根目录）`uvx --offline ruff@0.17.8 check core/src core/tests core/plugins` → `All checks passed!`，`format --check` → `25 files already formatted`；受影响文件 `downloader.py` check/format 通过。release 可执行文件重建（6.0MB）与 debug 测试宿主重建通过。
- **前次并行测试波动复查**：上轮在“Python 48 回归 + 隐藏 WebView 脚本”并行时曾 1 次失败（当时未保存失败用例名，未改 core）。本轮做 2 次同样并行复跑（trial1 `FULL_RUNS=3`、trial2 `FULL_RUNS=5`）：两次 Python 均 `Ran 48 tests in 18.109s / 18.205s、OK`，隐藏 WebView 均 `ok:true`、取消样本均 ≤300ms（trial1 [148,241,115]；trial2 [105,115,122,246,245]）。**未能复现该失败**；因未保留当时失败用例名，标为**间歇未定位**（可能为并行资源/时序干扰或既有 sniff ResourceWarning 时序），不做无证据归因、未改无关测试。

### 4. 未验证 / 剩余边界

1. 取消修复只验证了“自有合成慢源（每 100ms 8KB、持续有数据）”；若服务端完全停止发送数据，协作取消仍需等下一次读返回或 `socket_timeout`（15s），该停滞场景未测、不保证 ≤300ms；固定 8KB 读缓冲对高速大文件吞吐的影响未做大文件基准。
2. 隐藏短程样本（n=10）不代表前台可见窗口、长时运行或真实平台网络；前台可见窗口/输入法/无障碍、真实 rAF 帧时间（隐藏视图 0 帧）、4 小时/50,000 事件与 5 分钟空闲内存/CPU、WebKit XPC 内存仍未测；打包 `bundle.active=false`、无安装包/签名/公证未变。
3. 前次并行 Python 失败间歇未定位；本轮 2 次并行 + 独立回归均通过，后续如再出现需保留完整失败用例与输出。

### 5. 下一步

- 交回总监复核 item 164 取消修复、10 轮样本与剩余边界；**未提交、未推送、未打 tag、未发布、未改 AIHOT、未弹窗**。前台可见窗口/真实帧时间/长时稳定性与打包签名仍单列未验证，需另行批准。


## 2026-12-28 · 安全加固修订（防御性修复、回归、交回独立复审）

### 1. 输入与约束

- 已读适用工作区规范、Ponytail full、项目文档与核心代码；开工前保留全部既有未提交成果（未清理、未回退）；只做防御性修复与自有 fixture 回归，不制作利用、不探测外部目标、不访问真实平台。
- 硬约束保持：真实平台未验证、不弹窗、不改 AIHOT、不提交、不推送、不打 tag、不发布、不改仓库设置。P5 历史记录“MCP `dryRun=false` 对本地测试服务成功”已由本轮**强制仅 dry-run** 取代；MCP/REST URL 网络默认禁用是保守默认，不是平台覆盖能力。

### 2. 改动摘要

- **MCP AIHOT**：`mcp_server.py` 中 `push_to_aihot` 仅允许 `dryRun=true`（默认 true），`dryRun=false` 返回 `aihot_dry_run_only` 且不读环境/不写队列/不联网；显式 CLI `aihot push --send` 人工路径与 Python API 保留。
- **Agent 采集上游**：MCP `sniff_start` schema 改为无属性，REST `POST /v1/sniff/start` 仅接受 `{}`；两者调用新增 `operations.sniff_start_configured()`，只读 `LITCHI_CAPTURE_UPSTREAM`（显式回环 `http://host:port`），未配置返回 `capture_not_configured`；CLI `sniff start --upstream` 保留为人工路径。
- **Go 数据面**：`capture/cmd/litchi-capture/main.go` 数据面要求 `Authorization: Bearer <会话令牌>`（常量时间比较，缺失/错误 401），校验 Host 为回环数据端口或已配置上游 authority（否则 403 `host_not_allowed`），Origin 缺省或回环数据源（否则 403 `origin_not_allowed`）；保留 GET-only、固定上游、拒绝外部目标/CONNECT/路径穿越与非配置目标。Host/Origin 校验放在方法/目标检查后仍覆盖所有 GET 请求；无认证的 CONNECT 先返回 401。
- **状态目录 / 会话令牌 / 队列**：新增 `core/src/litchi_download/state.py`：默认临时目录按用户隔离 `litchi-download-<uid>`（目录 `0700`、文件 `0600`）；`LITCHI_DOWNLOAD_STATE_DIR` 仅绝对路径，拒绝符号链接、非目录、非当前用户所有；读取使用 `O_NOFOLLOW` 并校验普通文件与所有者；写入使用 `O_CREAT|O_EXCL|O_NOFOLLOW` 临时文件 + fsync + `os.replace` 原子替换；`sniff._load_state` 校验令牌长度与 `controlUrl == http://127.0.0.1:<controlPort>`，拒绝外送令牌；`aihot` 实推全程持有 `aihot-queue.lock` 独占锁（POSIX `flock LOCK_EX|LOCK_NB`，Windows `msvcrt` 回退未测），并发返回 `queue_busy` 且不发请求/不改队列；dry-run 不取锁不写状态。
- **Agent URL 出站边界**：yt-dlp 对 URL/重定向/提取器的出站无法在应用层可靠约束，MCP/REST 的 `resolve_url`/`list_formats`/`download` 默认返回 `network_disabled`（REST 403）；仅 `mcp --allow-network` / `serve --allow-network` 由操作者显式为受信本机、受限测试与桌面合法流程开启；未使用主机名黑/白名单等简单字符串过滤冒充出站约束。CLI 直接调用与 Python API 保留；`capabilities` 标明默认关闭与 `--allow-network` 开关。桌面 `loopback_core` 集成测试与 `webview-headless-verify.mjs`、`desktop/README.md` 手动命令显式加 `--allow-network`。
- **gitignore**：根 `.gitignore` 的 `bin/` 误忽略原生测试宿源码 `desktop/src-tauri/src/bin/webview-headless.rs`，收窄为 `capture/bin/`；`git status` 已能看到该原生测试源码，`capture/bin/litchi-capture` 仍被忽略。
- **manifest 命名冲突**：`sniff._safe_filename` 保留 `manifest.json`（大小写不敏感）并改用 `<id>.bin`；`download_resource` 二次拒绝；`manifest.build_manifest` 拒绝任何输出文件名为 `manifest.json`，避免采集下载覆盖清单。
- **过期双语 / 发布状态 / 可移植路径**：更新 `README.md`、`README.en.md`、`SECURITY.md`、`docs/ARCHITECTURE.md`、`docs/agent-integration.md`、`docs/aihot-push.md`、`docs/platform-coverage.md`、`docs/RELEASE-CHECKLIST.md`、`skills/litchi-download/SKILL.md`、`desktop/README.md`；修复 SKILL/平台覆盖“桌面 UI 未实现”、技能/文档中旧 dry-run 与采集上游描述、release.yml 旧“无桌面 UI”发布说明；移除源码/脚本/文档中的个人绝对路径（`loopback_core.rs` 的 `$HOME/.local/bin` 回退、`webview-headless-verify.mjs` 的 `os.homedir()`、文档 `$HOME`），个人绝对路径扫描 0 命中（构建产物除外）。
- **桌面 CI 覆盖**：`.github/workflows/ci.yml` 新增 Linux `desktop` job：Tauri 系统依赖 + ffmpeg、固定 `yt-dlp==2026.12.12`、Rust stable + wasm32 + rustfmt、`cargo fmt --check`、model/host 单测与 `loopback_core` 真实核心集成、WASM 构建、`cargo check -p litchi-desktop-shell --all-targets`（含生产壳与隐藏测试宿主）。`release.yml` 发布说明同步安全边界；两个工作流仅静态 YAML 检查，未在 GitHub Actions 运行。

### 3. 本轮实测（仅自有回环 fixture / 合成媒体）

- **Python**：`cd core && PATH="$HOME/.local/bin:$PATH" LITCHI_CAPTURE_BIN="$PWD/../capture/bin/litchi-capture" PYTHONPATH=src .venv/bin/python -m unittest discover -s tests` → `Ran 56 tests in 18.470s`、`OK`（原 48 + 新增 8：MCP/REST 网络默认禁用、MCP/REST 配置上游采集、MCP AIHOT 强制 dry-run、AIHOT 队列锁、状态目录/状态文件符号链接与相对路径拒绝、manifest 命名保留与 build_manifest 冲突、REST 未配置采集拒绝等）。输出含 1 条既有 P3 sniff 子进程回收时序 `ResourceWarning`，不影响通过。
- **Go**：`cd capture && gofmt -l . && go vet ./... && go test -count=1 ./... && go build -o bin/litchi-capture ./cmd/litchi-capture && ./bin/litchi-capture --version` → gofmt/vet 通过、`ok ... 0.375s`、构建成功、版本 `0.3.0`；Go 单测覆盖数据面无/错令牌 401、坏 Host 403、坏 Origin 403、有效代理与直连仍通过、CONNECT/穿越/非 GET 拒绝。
- **桌面**：`cargo fmt --all -- --check` 通过；`cargo test -p litchi-desktop-model -p litchi-desktop-host`（`LITCHI_CORE_PYTHON=core/.venv/bin/python`，`PATH="$HOME/.local/bin:$PATH"`）→ model 5 + `loopback_core` 1 通过（真实 `serve --enable --allow-network --port 0` + ffmpeg 合成 `clip.mp4`）；`cargo build -p litchi-desktop-ui --target wasm32-unknown-unknown --release` 通过；`cargo check -p litchi-desktop-shell --all-targets` 通过（生产壳与隐藏测试宿主）。
- **静态 / 契约 / 文档**：`uvx --offline ruff@0.17.8 check core/src core/tests core/plugins` → `All checks passed!`；`format --check` → `26 files already formatted`；6 个 JSON 有效；两个 YAML 合法；本地相对链接 0 断链；`node --check` 两个桌面脚本通过；`git diff --check` 通过。
- **工作树**：`git status` 仅 `.gitignore` 与 `README.md` 为已跟踪修改，其余 P0–P6/桌面/本轮的未跟踪成果保留；`desktop/src-tauri/src/bin/webview-headless.rs` 不再被忽略；`litchi-aihot git status --short` 0 行；未提交、未推送、未打 tag、未发布、未弹窗。

### 4. 风险与尚未验证项

1. 真实第三方平台 extractor/采集仍全部未验证；`--allow-network` 一旦显式开启，yt-dlp 仍可访问任意 http/https 目标（含内网），该开关面向受信本机/桌面流程，不是沙箱；未做目的地址白名单（按要求不以简单字符串过滤替代）。
2. 新增 CI `desktop` job 尚未在 GitHub Actions 运行；Linux Tauri 系统依赖（`libwebkit2gtk-4.1-dev` 等）与 `webview-headless.rs` 在 Linux 上的 `--all-targets` 编译只做过静态 YAML/本机 macOS 检查，需首跑确认。
3. 状态目录/锁只在 macOS POSIX 回环验证：Windows `msvcrt` 分支、Windows ACL/重解析点、NFS/多机锁语义与高并发竞争未验证；同账号已被入侵进程仍超出保护范围。
4. Go 数据面 Host 仅允许回环数据端口或配置上游 authority，不兼容自定义 `Host` 的代理客户端；未做真实浏览器/代理客户端矩阵验证；`CONNECT` 在无认证时返回 401（先认证后方法/目标检查）。
5. 既有未验证项保持：可见前台桌面窗口、真实 rAF 帧时间、4 小时/50,000 事件与空闲内存/CPU、WebKit XPC 内存、服务端完全停滞取消、打包签名、真实 AIHOT 写入、抖音 note/真实短链/CDN、快手、Linux/Windows 运行与 ffmpeg/ffprobe 版本差异。

### 5. 下一步

- 交回独立复审（不提交、不推送、不打 tag、不发布、不改 AIHOT、未弹窗）；复审通过并经总监/业主批准后再执行提交/推送/CI 首跑/发布流程。


## 2026-12-28 · 独立复审两项修复（manifest 大小写变体 + REST 原始 socket 完整响应）

### 1. 范围与约束

- 只处理独立复审提出的两项；开工前核对 `git status` 与规范，保留全部既有未提交改动；未改外部契约（`contracts/*.json` 未动）、未弹窗、未改 AIHOT、未提交、未推送、未打 tag、未发布、未改仓库设置。
- 假设：`manifest.json` 命名冲突需同时保护清单构建（`build_manifest`）与写入（`write_manifest`）两条路径，才能在大小写不敏感文件系统上避免覆盖媒体；精确的 `manifest.json` 仍允许覆盖自身旧清单。

### 2. 改动

- **manifest 大小写变体**：`core/src/litchi_download/manifest.py` 新增 `MANIFEST_FILENAME = "manifest.json"`；`build_manifest` 用 `relative.as_posix().casefold() == MANIFEST_FILENAME` 拒绝根目录任何大小写变体（`Manifest.json` / `MANIFEST.JSON` / 混合大小写）；`write_manifest` 写前遍历输出目录，发现名称不等于精确 `manifest.json` 但 `casefold()` 相等的既有条目时抛 `ValueError`，不覆盖媒体；外部契约与清单字段不变。
- **离线大小写冲突回归**：`core/tests/test_resolver_downloader.py` 新增不依赖 ffmpeg/ffprobe 的 `ManifestGuardTest`（3 个用例）：4 种大小写变体均被 `build_manifest` 拒绝且原媒体字节不变；`write_manifest` 拒绝既有 `Manifest.json` 且内容保持；精确 `manifest.json` 正常写入并可解析。
- **REST 原始 socket 完整响应**：`core/tests/test_adapters.py` 新增 `_read_http_response`（按 HTTP 头 + `Content-Length` 读满完整响应，无长度头时读到连接关闭，不依赖单次 `recv`）；`test_openapi_auth_contract_and_boundaries` 的原始 socket Host 403 用例改用该读取函数，保留原有 403 与 `host_not_allowed` 断言，并新增状态行 HTTP 前缀、`Content-Length` 与 body 长度一致、响应 JSON 错误码断言（未放宽）。
- **分段响应验证**：同文件新增 `RawSocketResponseTest`：本地回环 `_SegmentedResponseServer` 分 4 段发送响应（段间 sleep），`_FragmentedSocket` 将单次 recv 限制为 13 字节；断言服务端 4 段全部发送、客户端 `recv_calls > 1`、重组响应逐字节等于完整响应，并验证 403 与 `host_not_allowed`。

### 3. 重复验证（2026-12-28，仅自有回环 fixture）

- 相关用例 3 次重复：`python -m unittest -v tests.test_resolver_downloader.ManifestGuardTest tests.test_adapters.RawSocketResponseTest tests.test_adapters.RestServerTest.test_openapi_auth_contract_and_boundaries` → 每次 5 tests，3/3 `OK`，耗时 1.471s / 1.472s / 1.482s（累计 15 次用例执行）。
- 全量 Python 回归 3 次重复：`python -m unittest discover -s tests` → 每次 60 tests，3/3 `OK`，耗时 19.400s / 18.230s / 18.187s（累计 180 次用例执行）；输出含既有 1 条 P3 sniff `ResourceWarning`，不影响通过。测试总数由 56 增至 60。
- 静态检查：`ruff check core/src core/tests core/plugins` → `All checks passed!`；`ruff format --check ...` → `26 files already formatted`。
- 其它回归：`go test -count=1 ./...` 通过；桌面 `cargo test -p litchi-desktop-model -p litchi-desktop-host` 通过；`git diff --check` 通过；`contracts/*.json` 未改。

### 4. 未验证 / 风险

1. 大小写冲突保护用 `casefold()` 实现，不依赖文件系统大小写语义；实际只在 macOS 本机卷与 Linux 逻辑上验证，未在 Windows 文件系统实跑。
2. `_read_http_response` 支持 `Content-Length` 与连接关闭两种读取路径，未补 `Transfer-Encoding: chunked` 解析（REST 服务不使用 chunked）；分段响应验证用回环分段发送 + 限制 recv 大小实现，未覆盖真实网络丢包/重传。
3. 既有未验证项保持不变：真实第三方平台、CI 桌面 job 未在 GitHub 运行、桌面可见窗口/帧时间/长时稳定性、打包签名等。

### 5. 下一步

- 交回总监复核；未提交、未推送、未打 tag、未发布、未改 AIHOT、未弹窗。


## 2026-12-28 · 候选分支推送、CI 首跑修复与 README 中英打磨（技术预览）

### 1. 范围与约束

- 在既有候选分支 `preview/technical-preview-0.5.0` / 草稿 PR #1（`Brath1024/litchi-download`）上接续；核对上层 `AGENTS.md`、Ponytail full 与本仓库文档；只打磨双语 README、同步过时状态文档并复验，不改代码/测试/契约/工作流/AIHOT/`LICENSE`；不合并、不打 tag、不发布；不弹窗；不写真实 AIHOT；不探测不允许的第三方站点或下载受保护/版权媒体。
- 本轮开工前工作树干净（HEAD `495d5c8`），草稿 PR #1 的既有 CI（run `52209184533`）`test` + `desktop` 均成功。

### 2. 候选分支与 CI 首跑记录

- `c66b8e0` 首次 CI（run `52207452117`）在 `test` job 的 Go 格式检查失败：Go 1.22.12 与本地 Go 1.27.5 的 `gofmt` 对 `capture/cmd/litchi-capture/main.go` `snapshot()` 多行 return 复合字面量缩进不同。
- `495d5c8` 将 `stats{...}` / `limits{...}` 先赋给中间变量再返回，两版本 `gofmt -l` 均无输出；run `52209184533` 的 `test`（Go `0.3.0`、ruff、6 JSON、60 Python tests）与 `desktop`（fmt、model/host + `loopback_core`、WASM 构建、壳与隐藏测试宿主 `--all-targets`）均成功。
- Release 工作流仅 `v*` tag 触发，当前无 tag、未触发；无 GitHub Release、无预编译二进制或桌面安装包。

### 3. README 中英打磨与文档同步

- `README.md` / `README.en.md` 重写为结构一致的双语版本：首屏一句话价值与技术预览定位（0.5.0 仅源码、候选分支/草稿 PR #1、未合并/未发布、真实平台与桌面前台未测）；最短可复制安装；仅本机合成媒体的 quickstart（ffmpeg 生成 1 秒视频 + `127.0.0.1` 回环 HTTP 服务 + CLI resolve/download 产出含 SHA-256 的 manifest）；文本架构图；Agent 接入（CLI / stdio MCP / 仅回环 REST + OpenAPI / AIHOT）与桌面端说明；已验证/未验证矩阵；安全限制；文档索引与许可。不承诺全平台覆盖/原画/无水印，不放置截图，不夸大性能。
- 同步过时状态：`SECURITY.md`、`docs/ARCHITECTURE.md`、`docs/platform-coverage.md`、`desktop/README.md`、`docs/RELEASE-CHECKLIST.md`（含新增 §9）；历史阶段记录保留原样并标注后续进展；追加本记录。

### 4. 本轮复验

- **干净环境 README 命令**：`mktemp` 临时目录仅复制 `git ls-files` 列表中的工作树文件；自动提取 README 的 3 个 bash 代码块，校验中英命令一致（仅注释本地化不同）后按顺序执行：`uv venv --python 3.12` + `yt-dlp==2026.12.12` 安装成功；`version=0.5.0`、`health` 正常、`platforms --json` 15 个；合成 `clip.mp4` 回环 resolve 为 `generic/mp4`、download 成功产出 `clip [clip].mp4` + `manifest.json`；Go `vet`/`test`/`build`（`0.3.0`）通过；Python `Ran 60 tests in 19.833s`、`OK`；临时目录已清理。
- **仓库内全量回归**：Go `gofmt`/`go vet`/`go test -count=1`（`0.426s`）/`go build`（`0.3.0`）；Python `LITCHI_CAPTURE_BIN=... unittest discover -s tests` → `Ran 60 tests in 18.253s`、`OK`（既有 1 条 sniff `ResourceWarning`，不影响通过）；ruff check/format（`26 files already formatted`）；6 JSON、2 YAML 有效；`git diff --check` 无输出。
- **桌面回归（macOS 隔离工具链 rustc 1.101.0）**：`cargo fmt --all -- --check` 通过；`cargo test -p litchi-desktop-model -p litchi-desktop-host` → model 5 + host 2 + `loopback_core` 1 通过；`cargo build -p litchi-desktop-ui --target wasm32-unknown-unknown --release` 与 `cargo check -p litchi-desktop-shell --all-targets` 通过；`./scripts/build-ui.sh`（`app_bg.wasm` 283K、`app.js` 33K）；`node scripts/headless-smoke.mjs` 通过（10k 队列顶部 11 行/滚动 15 行、约 11ms）；`node scripts/webview-headless-verify.mjs` 退出码 0、**未显示任何窗口**。
- **链接与仓库扫描**：全部 Markdown 本地相对链接 49 条 0 断链（1 条外部 PR #1 链接）；个人绝对路径 0 命中；78 个跟踪文件扫描敏感文件名、常见密钥模式、媒体/安装包产物 0 命中（仅既有 `desktop/src-tauri/icons/icon.png` 460B）；改动均为 Markdown 文档。

### 5. 边界与下一步

- 本次文档提交仅推送至现有候选分支 `preview/technical-preview-0.5.0`（草稿 PR #1），新 SHA 的 GitHub Actions CI 结果以 PR #1 checks 为准；**未合并、未打 tag、未创建 Release、未修改仓库设置**；未弹窗、未写真实 AIHOT、未探测不允许的第三方站点或下载受保护/版权媒体。
- 真实第三方平台 extractor/采集、抖音图文 note 与真实短链、快手、桌面可见前台窗口/真实帧时间/长时稳定性、打包签名、真实 AIHOT 写入等既有未验证项保持不变。

## 2026-12-28 · 技术预览 macOS 最小安装包候选（未签名、未公证、未发布、交总监合并）

### 1. 范围与基线

- 基线：`main`/`origin/main` `84cd5b5`（PR #1 合并，主分支 CI 全绿）；隔离分支 `Brath1024/release-installers`，不修改 `main` 或其他 worktree；不读取凭据、不 sudo、不改全局环境、不写入业主 `/Applications`、不显示任何可见窗口；仅用隔离临时路径与自制合成媒体验证，不复制/发布受保护媒体。
- 目标：把 Tauri 壳做成**可独立安装运行**的最小 macOS arm64 `.pkg` 候选：捆绑 CPython 运行时 + `yt-dlp==2026.12.12` + Python 核心源码/插件/契约，首启自动拉起仅回环核心；若缺签名、公证、本机验收或合并前提则停在已验证候选，不发布残缺安装包。

### 2. 实现

- 新增 `desktop/src-tauri/src/core_runtime.rs`：仅在未显式设置 `LITCHI_REST_TOKEN` 且可执行文件位于 `<App>.app/Contents/MacOS/`、存在完整捆绑布局时启动捆绑核心：从 `/dev/urandom` 生成 64 hex 令牌，清理敏感/干扰环境变量后以 `-B -s -m litchi_download serve --enable --allow-network --port 0` 启动（仅 `127.0.0.1` 随机端口，令牌只经子进程环境），15s 内校验 ready JSON 的 `event/service/host/port`；`CoreSupervisor` 在退出时 kill/wait。显式环境路径（手动运行/既有测试）行为不变。
- `desktop/src-tauri/src/lib.rs` 与 `src/bin/webview-headless.rs` 集成共享 `AppState`/`CoreSupervisor`/`core_client`，隐藏测试宿主退出时清理核心；新增 2 个 `core_runtime` 单元测试。
- 新增 `desktop/scripts/build-macos-installer.sh`：校验 4 处版本一致（`core/pyproject.toml`、`core/src/litchi_download/__init__.py`、`desktop/src-tauri/tauri.conf.json`、`desktop/Cargo.toml`）；构建 WASM + release 二进制；装配 `.app`（Info.plist、壳、裁剪的 uv CPython 3.12.16 arm64、yt-dlp 2026.12.12、核心/插件/契约、许可证与随包 Rust 依赖许可证）；`pkgbuild` 生成未签名候选 `.pkg` 与 `SHA256SUMS.txt`。
- 新增 `desktop/scripts/verify-macos-package.mjs`：`pkgutil --expand-full` 解包到临时目录（不安装）；检查版本/架构/布局/签名/Gatekeeper；把 release 隐藏测试宿主复制到临时 `.app/Contents/MacOS` 以同布局自动启动（无 show/focus、ActivationPolicy=Accessory），最小环境 `PATH=/usr/bin:/bin`，仅回环合成 `clip.mp4`/`slow.mp4`；验证健康/解析/下载/取消/错误/manifest SHA-256/进程清理。
- `NOTICE` 增加捆绑组件与许可声明；`desktop/.gitignore` 忽略 `dist-macos/`、`.cache/`；`desktop/README.md`、`docs/RELEASE-CHECKLIST.md`（§10）、`README.md`/`README.en.md` 同步状态、证据、限制与阻塞。未修改 `LICENSE`、契约、AIHOT、仓库设置；未改 `.github/workflows/release.yml`（当前仅源码 Release，安装包发布需签名/合并后补齐）。

### 3. 验证记录（本机 Apple Silicon / macOS 27.3，仅合成媒体）

- 构建：`./desktop/scripts/build-macos-installer.sh` → `desktop/dist-macos/litchi-download-0.5.0-macos-arm64-unsigned-candidate.pkg`，27,258,338 bytes，SHA-256 `701d6e9b023385d3c4b81de25e36eca6de1d48b56ea65ea268c05e82e4efd605`；`.app` 约 77M；`SHA256SUMS.txt` 一致。
- 解包 + 隐藏 WKWebView：`node desktop/scripts/verify-macos-package.mjs ...pkg` → `ok:true`（11/11 checks）：版本 0.5.0、`com.brath.litchidownload`、`LSMinimumSystemVersion=11.0`、arm64/minos 11.0；隐藏宿主 exit 0，UI 健康「核心已连接 · v0.5.0」；解析 options `["", "mp4"]`；下载「已保存 1 个文件」；manifest `yt-dlp 2026.12.12`、`ffmpeg.available=false`、文件 SHA-256 与合成 clip 一致（4,184 B，`d88c185d140fc490ec0c96998be1357634dfc0bed06d8f787919ae496efeef30`）；取消点击→DOM 126ms、启动就绪 966.6ms、下载 169ms（前两次启动 1309.0/1415.6ms）；`lingering_processes: []`。
- 裁剪运行时冒烟：`env -i HOME=... PATH=/usr/bin:/bin TMPDIR=... python3 -B -s -c 'import sys,json,ssl,sqlite3,urllib.request,http.server'` → `3.12.16` + `OpenSSL 3.5.9` 正常。
- Rust：`cargo fmt --all -- --check` 通过；`cargo test --locked -p litchi-desktop-shell --lib`（2 passed）；`cargo test --locked -p litchi-desktop-model -p litchi-desktop-host`（model 5 + host 2 + `loopback_core` 1 通过，`LITCHI_CORE_PYTHON=core/.venv/bin/python`）；`cargo check --locked -p litchi-desktop-shell --all-targets` 通过。
- 签名/公证：`pkgutil --check-signature` → `Status: no signature`；`codesign -dv` → `Signature=adhoc`、`TeamIdentifier=not set`、`Info.plist=not bound`；`codesign --verify --deep --strict` 与 `spctl --assess --type execute` 均退出 1（Gatekeeper 拒绝）；`security find-identity` 仅 1 个 Apple Development 证书，无 Developer ID Application/Installer，未公证；未弱化 Gatekeeper/未去 quarantine。
- 许可：捆绑 CPython PSF-2.0、yt-dlp Unlicense、项目 Apache-2.0；Rust macOS 依赖 218 个外部 crate（`Rust-dependencies.txt` 221 行含 3 个本地 crate）：无 GPL/AGPL/LGPL，MPL-2.0 5 个（cssparser/cssparser-macros/dtoa-short/option-ext/selectors）；205 个 crate 随包许可证文件、13 个归档无许可证文件但保留声明许可；`ffmpeg`/`ffprobe` 未捆绑（多流合并需用户 PATH 自备，单文件下载不需要）；Go 模块仍仅本模块。
- 边界：未运行生产 `litchi-desktop` 可见窗口首次启动、未真实双击安装 `.pkg` 到 `/Applications`、未验证 Gatekeeper 交互/公证 staple/可见 rAF/长时稳定性；隐藏宿主验证了同一 `AppState` 自动启动逻辑、同一 UI 与 5 个生产命令；无 `.icns`；真实第三方平台仍未验证。

### 4. 交付状态与阻塞

- 停在本机已验证的未签名候选：`.github/workflows/release.yml` 未触发；**未打 tag、未创建 Release、未上传安装包、未修改仓库设置、未改 main**；候选 `.pkg` 仅位于 gitignored `desktop/dist-macos/`。
- 阻塞：① 缺 Developer ID Application/Installer 证书与公证凭据（签名、公证、嵌套 Python 签名、staple 未做）；② 改动需经 PR 由总监合并到 `main`；③ 发布工作流需在签名方案落地后补齐 macOS 签名构建、`SHA256SUMS` 上传与公开下载校验；④ 可见前台首次启动/双击安装验收因无弹窗约束未做。满足前不发布、不打 tag。

## 2026-12-28 · PR #2：fail-closed 签名/公证与 Release 附件流程（不合并不发版）

### 1. 范围与约束

- 接续 PR #2 / 分支 `Brath1024/release-installers`；不合并、不打 tag、不发 Release、不改仓库 Secrets/设置、不改系统/AIHOT、不在聊天传凭据、不读取或打印私钥/密码/公证 key 内容、不弹可见窗口、不绕 Gatekeeper、不装系统；仅做静态与无凭据分支隔离测试，不伪造签名通过。
- 目标：在缺 Developer ID Application/Installer 与 Apple 公证配置时 fail-closed 不产生安装包；正式 Release 必须等待 CI、签名、公证、staple、产物与 SHA-256 验证，不再由 tag 触发先发源码版；评估 CPython 嵌套签名、依赖许可与干净 macOS 兼容，留精确安全配置清单。

### 2. 实现

- `desktop/scripts/build-macos-installer.sh` 改为签名发布构建（fail-closed）：要求精确 Developer ID Application/Installer 身份（Keychain 中存在）与公证配置（profile 或 API key 文件），缺任一在构建前退出且不生成 `.pkg`；校验通过后对 4 个嵌套/主 Mach-O 与 `.app` hardened runtime + timestamp 签名、`codesign --verify --deep --strict`、app zip 公证→`Accepted`→staple/validate→`spctl`；`pkgbuild`→`productsign --timestamp`→Developer ID Installer 断言→pkg 公证→`Accepted`→staple/validate→`spctl`；写出 `litchi-download-0.5.0-macos-arm64.pkg` + `SHA256SUMS.txt` 并由 `verify-macos-release.sh` 复核（失败删除产物）。`--stage-only` 仅产 staged `.app`，不产生 `.pkg`/不声明签名。修正运行时裁剪：`libpython3.12.dylib`/Tcl/Tk/多余 site-packages 正确移除，Mach-O 由 7 降为 4。
- 新增 `desktop/scripts/check-macos-bundle.sh`（Info.plist/布局/许可证/Mach-O thin arm64+minos≤11.0+仅系统或 @rpath 依赖）、`desktop/scripts/verify-macos-release.sh`（SHA-256、Developer ID Installer/Application、app+pkg staple、Gatekeeper execute/install、解包 bundle 检查）、`desktop/scripts/test-macos-release-gates.sh`（无凭据 fail-closed/负向/静态断言测试）；`verify-macos-package.mjs` 支持直接输入 staged `.app` 并默认签名发布名；`build-ui.sh`/`rust-env.sh` 兼容无项目 `.toolchain` 的 CI runner。
- 重写 `.github/workflows/release.yml`：`gate`（版本/tag、tag 提交已合并 `origin/main`、已有正式 Release 幂等跳过、遗留 draft 失败）→ `ci`→ `build-macos`（arm64 runner 检查、7 个 Secrets 非空 fail-closed、隔离安装 uv/CPython/Rust/官方 wasm-bindgen、临时 Keychain 导入并在 always 清理、build+verify、上传签名 `.pkg`+`SHA256SUMS.txt`）→ `verify-macos-artifact`（macOS，不读 Secrets，下载 artifact 重新校验 SHA-256/签名/票券/Gatekeeper/bundle）→ `release`（仅该 job `contents: write`；校验后 `gh release create --draft --verify-tag` 带附件→`gh release download` 校验 draft 附件 SHA-256/字节一致→`--draft=false`；失败删 draft；不再提前发源码版）。Secrets 仅传给 `build-macos` job。
- 新增 `docs/macos-release-signing.md`（精确 Secrets/变量/本地环境清单、流程、评估、无凭据测试证据）；更新 `desktop/README.md`、`docs/RELEASE-CHECKLIST.md` §11、`README.md`/`README.en.md` 状态矩阵；未改 `LICENSE`/契约/AIHOT/仓库设置/Secrets。

### 3. 无凭据/静态验证

- `./desktop/scripts/test-macos-release-gates.sh` → `ALL_RELEASE_GATE_TESTS_OK`：无配置/错误身份类型/缺公证/缺公证 key 文件/身份不在 Keychain 均 exit 1 且 0 个 `.pkg`；签名校验器拒绝旧未签名候选与 dummy 包；bundle 检查器拒绝不完整 app；shell 语法与工作流依赖检查通过。
- `LITCHI_INSTALLER_OUT=<tmp> ./desktop/scripts/build-macos-installer.sh --stage-only` → `bundle_check_ok ... macho=4 arch=arm64 minos<=11.0 deps=system-only`；staged app 59,150,336 bytes；0 个 `.pkg`；裁剪运行时 `env -i PATH=/usr/bin:/bin` 冒烟通过（CPython 3.12.16 / OpenSSL 3.5.9 / sqlite3 / ctypes / yt-dlp 2026.12.12）。
- `node desktop/scripts/verify-macos-package.mjs <staged-app>` → `ok:true` 11/11：健康「核心已连接 · v0.5.0」、解析 clip options `["", "mp4"]`、合成媒体下载 manifest SHA-256 与 4,184 B clip 一致、ffmpeg.available=false、取消→DOM 110ms、启动 1335.7ms、下载 197ms、无残留进程；无窗口/无 `/Applications` 安装。
- Ruby YAML 静态断言：5 job 顺序/权限正确，`release` needs 含 gate/ci/build-macos/verify-macos-artifact，Secrets 仅 build-macos，唯一 `gh release create` 在 release job 且 draft→下载校验→undraft，gate 含 main 祖先与版本/tag 检查，无 `pull_request_target`/`write-all`；`ci.yml` YAML 仍有效；`bash -n`、`node --check` 通过。
- **NOT RUN**：实际 `codesign`/`productsign`/`notarytool`/`stapler`/`spctl` 接受路径、签名 `.pkg` 产物、干净 macOS 实机双击安装与可见首次启动（本机仅 Apple Development 证书，无 Developer ID/公证凭据）；未伪造签名通过。

### 4. 评估与阻塞

- CPython 嵌套签名：4 个 arm64 Mach-O 无 entitlements；程序静态链接 libpython；移除未使用 libpython/Tk 后依赖仅系统/@rpath；签名顺序与公证/staple 流程已固化但实际执行待凭据。
- 依赖许可：项目 Apache-2.0、CPython PSF-2.0、yt-dlp Unlicense；Rust macOS 218 外部 crate 无 GPL/AGPL/LGPL（MPL-2.0 5 个）；205 个 crate 随包许可证文件，13 个归档无许可证文件（含 MPL-2.0 `selectors`）为公开前待复核项；ffmpeg 未捆绑；Go 无第三方。
- 阻塞：缺 7 个 GitHub Secrets/Developer ID 证书与公证凭据；需业主/管理员在 GitHub UI 配置，PR #2 需总监合并，之后才可按唯一 `v0.5.0` tag 触发并由真实流程验证签名/公证/发布；当前无 tag、无 Release、无安装包上传、main 未改。

## 2026-12-28 · 按业主最新指令切换为 unsigned/unnotarized macOS arm64 技术预览预发布（PR #2）

### 1. 范围与约束

- 业主最新指令：无需公证，直接打包发布；停止将 Developer ID/公证作为本次门槛；明确标注 unsigned/unnotarized、macOS arm64、系统可能阻止运行，**不提供绕过 Gatekeeper 指引**；最小调整 PR #2、双语说明与预发布流程，防止源码 Release 抢发/重复发布；仅指定仓库，不提前打 tag、不弹窗、不写 AIHOT、不改仓库设置/Secrets/系统，待总监合并后从准确 `main` SHA 核验构建再打 `v0.5.0`、发布 GitHub prerelease、上传 pkg+SHA-256 并核验公开下载。

### 2. 调整

- `desktop/scripts/build-macos-installer.sh` 新增 `--unsigned-prerelease`（无需凭据）输出 `litchi-download-0.5.0-macos-arm64-unsigned-unnotarized.pkg` + `SHA256SUMS.txt`，自动执行 `verify-macos-prerelease.sh` 并打印 unsigned/unnotarized 与系统可能阻止/无绕过指引警告；保留默认 fail-closed 签名路径（未来可选）与 `--stage-only`。
- 新增 `desktop/scripts/verify-macos-prerelease.sh`：校验 SHA-256、包 `Status: no signature` 且无 Developer ID Installer、无 stapler 票券、解包 app 无证书 Authority 且 `Signature=adhoc`/无票券、`check-macos-bundle.sh`、证书/许可清单（无 GPL/AGPL/LGPL 标识）；不把 unsigned 包误报为已签名。
- `.github/workflows/release.yml` 改为无 Secrets 的 unsigned 预发布流程：`gate`（版本/tag、tag 提交已合并 origin/main、重复 Release 幂等跳过、遗留 draft 失败）→ `ci` → `build-macos`（arm64 runner；隔离依赖 + ffmpeg 合成夹具；`--unsigned-prerelease` 构建 + `verify-macos-prerelease.sh` + `node verify-macos-package.mjs <pkg>` 隐藏原生 WKWebView 验收；上传 pkg+SHA256SUMS）→ `verify-macos-artifact`（macOS 独立复核下载 artifact SHA-256/unsigned 标签/bundle/许可）→ `release`（仅此 job `contents: write`；校验后 `gh release create --draft --prerelease --verify-tag` 附附件→`gh release download` 校验 draft 附件 SHA-256/字节一致→`--draft=false` 公开；失败删 draft；已发布跳过）。不提前发源码版，不要求任何 Secrets，保留可选 `MACOS_ARM64_RUNNER`（默认 `macos-14` 必须 arm64）。
- `desktop/scripts/test-macos-release-gates.sh` 增加 unsigned 预览 verifier 拒绝 dummy 包测试与工作流无 Secrets/unsigned 标志/唯一 `gh release create` 静态断言；`desktop/README.md`、`README.md`/`README.en.md`、`docs/macos-release-signing.md`、`docs/RELEASE-CHECKLIST.md` §12 同步双语 unsigned/unnotarized 标注、产物名/哈希、流程与未发布状态；删除被新 pruned 包取代的本地旧未签名候选文件（未上传过）。

### 3. 本机无凭据验收

- `./desktop/scripts/build-macos-installer.sh --unsigned-prerelease` → `litchi-download-0.5.0-macos-arm64-unsigned-unnotarized.pkg`，18,146,049 bytes，SHA-256 `2ccd9b08d60b44793d184bb0874783ab099941a38c1bdaef65577dbe9a80bf05`；`SHA256SUMS.txt` 一致；`bundle_check_ok macho=4 arch=arm64 minos<=11.0 deps=system-only`。
- `verify-macos-prerelease.sh` → `prerelease_verification_ok ... sha256_verified=true signed=false notarized=false stapled=false unsigned_unnotarized_label=true bundle_checked=true license_manifest_checked=true`；pkg `Status: no signature`，app `Signature=adhoc`/`TeamIdentifier=not set`，Gatekeeper exit 1（预期，不绕过）。
- 隐藏原生 WKWebView `verify-macos-package.mjs <pkg>` → `ok:true` 11/11：首启健康「核心已连接 · v0.5.0」、解析 `clip.mp4` options `["", "mp4"]`、合成媒体下载成功、manifest SHA-256 与 4,184 B 合成 clip 一致、`ffmpeg.available=false`、取消→DOM 124ms、启动 1544.5ms、下载 356ms、无残留进程；仅临时合成媒体、无窗口、无 `/Applications` 安装。
- `test-macos-release-gates.sh` → `ALL_RELEASE_GATE_TESTS_OK`（含 unsigned verifier 负向测试与工作流静态断言）；`bash -n`/`node --check`/YAML 与全部 workflow `run` 块语法通过。
- 许可复核仍记录 13 个 crate 归档缺许可证文本（含 MPL-2.0 `selectors`）为公开前复核项；CPython PSF-2.0、yt-dlp Unlicense、项目 Apache-2.0 与 Rust 依赖清单/205 个 crate 许可证文件随包；ffmpeg 未捆绑。

### 4. 待办（阻塞于合并，未执行）

- 提交并推送 PR #2 分支、核对 GitHub Actions CI、报告准确 PR SHA；**未合并 PR #2、未打 tag、未创建 Release/prerelease、未上传安装包**。
- 待总监合并到 `main` 后，从准确合并 `main` SHA 核验版本/CI/构建与哈希，再推送唯一匹配 `v0.5.0` tag 触发 unsigned 预发布流程；发布后核验公开下载 `.pkg` 与 `SHA256SUMS.txt` 的 SHA-256，并确认 Release/README 明确标注 unsigned/unnotarized、macOS arm64、系统可能阻止、无 Gatekeeper 绕过指引。

## 2026-12-28 · 未公证预览再分发许可补齐与重打包（PR #2，停在合并门槛）

### 1. 范围

- 按协调消息继续 unsigned/unnotarized 技术预览方案，不要求 signing secrets；合并前从可信上游补齐 13 个 crate 缺失许可文件（含 MPL-2.0 `selectors`）及源码获取指引，确认 CPython/yt-dlp 再分发义务；不能确认项列阻塞；报告可合并 SHA/CI 后停在合并门槛。未打 tag、未发 Release、未上传、未合并/改 main、未改仓库设置/Secrets/AIHOT/系统。

### 2. 许可补齐

- 新增 `desktop/packaging/licenses/rust/`（13 个 crate）：从各 crate `.cargo_vcs_info.json` 记录的固定上游 commit 取 `alloc-stdlib 0.3.0`（BSD-3-Clause）、`block2 0.6.2`/`dispatch2 0.3.1`/`objc2 0.6.5`/`objc2-app-kit`/`objc2-core-foundation`/`objc2-encode`/`objc2-exception-helper`/`objc2-foundation`/`objc2-quartz-core`/`objc2-web-kit` 的 `LICENSE.md`（MIT / Zlib OR Apache-2.0 OR MIT）、Mozilla 官方 MPL-2.0 原文给 `selectors 0.41.0`（Servo/stylo 固定 commit 树无独立 LICENSE 文件）、`plist 1.11.0` 归档英式 `LICENCE`（MIT，构建已改为 `LICEN[CS]E*` 匹配并保留上游同文件副本）。
- 新增 `desktop/packaging/licenses/cpython-3.12.16-python-build-standalone-20261026/`（22 文件）：python-build-standalone release `20261026`（commit `fa506e…`）上游 `LICENSE*` 21 文件 + `python-licenses.rst`；对应资产 `cpython-3.12.16+20261026-aarch64-apple-darwin-install_only.tar.gz` 25,172,086 bytes，sha256 `fbf4afef…`；CPython PSF-2.0 原文件保留。
- 新增 `desktop/packaging/licenses/PROVENANCE.md`（全部固定上游 URL/commit/SHA-256、CPython asset digest、yt-dlp Unlicense metadata 确认）与 `SOURCE-OFFERS.md`（5 个 MPL-2.0 crate 的 crates.io `.crate` 源码归档 URL、固定上游 commit、Cargo.lock SHA-256 校验和、未修改源码说明）。
- 确认 yt-dlp 2026.12.12：`--no-deps` 安装 only `yt_dlp`+dist-info，METADATA `License-Expression: Unlicense`/`License-File: LICENSE`，UNLICENSE 原文随包，extras 均未安装/捆绑。
- `desktop/scripts/build-macos-installer.sh` 复制补充许可/清单并强制每个外部 crate 有非空许可文本；`desktop/scripts/check-macos-bundle.sh` 新增清单/CPython 许可/逐 crate 覆盖/无 GPL 检查；`NOTICE`、双语 README、`desktop/README.md`、`docs/macos-release-signing.md`、`docs/RELEASE-CHECKLIST.md` §13 同步。

### 3. 重打包与无凭据验收

- `./desktop/scripts/build-macos-installer.sh --unsigned-prerelease` → `litchi-download-0.5.0-macos-arm64-unsigned-unnotarized.pkg`，**18,229,609 bytes**，SHA-256 `4dec1e7e1cd78314aa802873c18d24500647f6bd2f8b350d793d87cbcb7212ac`（取代 §12 的 2ccd9b08…，未上传旧包）。
- `verify-macos-prerelease.sh` 通过（SHA-256、unsigned/unnotarized 标签、无票券/无证书、bundle 检查）；`bundle_check_ok macho=4 arch=arm64 minos<=11.0 deps=system-only`；license coverage 218/218 crate、385 文件、缺失 0；补充 13 个 Rust 文件与仓库字节一致；PBS 22 文件随包。
- 隐藏原生 WKWebView `verify-macos-package.mjs <pkg>` → `ok:true` 11/11：首启健康、解析、合成下载 manifest SHA-256 与 4,184 B clip 一致、取消→DOM 120ms、启动 1273.4ms、下载 196ms、无残留进程；仅临时合成媒体、无窗口、无 `/Applications` 安装；`test-macos-release-gates.sh` → `ALL_RELEASE_GATE_TESTS_OK`。

### 4. 结论与剩余

- 218/218 外部 Rust crate 许可文本、CPython 22 个上游许可文件、yt-dlp Unlicense、MPL-2.0 源码获取指引均已随包；无许可缺失阻塞。objc2 上游 `LICENSE.md` 原文含 Apple SDK 衍生作品许可不确定性提示，原样保留并建议法务知悉。
- 待提交/推送 PR #2 并核对 CI，报告可合并 SHA；**未合并、未打 tag、未创建/上传 Release、未改 main/设置/Secrets/AIHOT**；待总监合并后从准确 main SHA 核验构建与哈希，再打唯一 `v0.5.0` tag 发 GitHub prerelease、上传 pkg+SHA-256 并核验公开下载。

## 2026-12-28 · v0.5.1 改为 DMG 发布与本机安装验收准备（PR，待合并；v0.5.0 保留）

### 1. 背景与约束

- `v0.5.0` 已作为 GitHub prerelease 发布成功（run `52241683771` attempt 3 success；tag `v0.5.0` 指向 `3ac96a1…`；公开 pkg SHA-256 `15c1f639…` 经下载核对）。
- 协调消息（业主最新要求）：改为发布 **DMG** 并明确授权将经核验 DMG 内 `.app` 安装到本机 `/Applications/litchi-download.app` 供查看；不启动可见窗口、不绕过 Gatekeeper、不装全局依赖、不改 AIHOT、不配置签名 secrets；若改代码走 PR 由总监合并后再用唯一新版本标签 `v0.5.1` 发布，**不移动/删除已推 v0.5.0、不覆盖旧 Release**。当前 `/Applications/litchi-download.app` 不存在（安装前再检查，若同名先记录询问）。

### 2. 变更

- 版本 0.5.0 → **0.5.1**（core pyproject/__init__/openapi/tests、desktop workspace/Cargo.lock/tauri.conf、Rust/Python/JS 测试期望、脚本默认 expected version、PROVENANCE 标题）。
- `build-macos-installer.sh --unsigned-prerelease` 输出 `litchi-download-0.5.1-macos-arm64-unsigned-unnotarized.dmg`（`hdiutil create -format UDZO`，根含 app）+ `SHA256SUMS.txt`，自动预览校验；`verify-macos-prerelease.sh` 支持 DMG（`hdiutil verify`、只读 `-nobrowse` 临时挂载、无签名/无公证/无 staple 标签、app `Signature=adhoc` 无 Authority、bundle/218 crate 许可覆盖/无 GPL、自动卸载）；`verify-macos-package.mjs` 支持 DMG 只读挂载并把 app 复制到隔离临时目录跑隐藏原生 WKWebView（`LITCHI_EXPECTED_VERSION` 默认 0.5.1）；`webview-headless` probe 增加 `detail` 方便诊断。
- `release.yml` 资产改为 `.dmg`（构建校验→独立 verify 挂载复核→draft prerelease 附件字节/SHA 校验后公开）；runner 默认回退从失效的 `macos-14` 改为 `macos-15`，verify job 也改用同一 arm64 变量/回退避免 macOS-latest 容量排队；无需 Secrets。
- 双语 README、desktop/README、docs/macos-release-signing、SECURITY、checklist §14 同步 v0.5.0 已发布保留与 v0.5.1 DMG 待合并；测试脚本增加 DMG 静态断言。

### 3. 本机无凭据验证

- `./desktop/scripts/build-macos-installer.sh --unsigned-prerelease` → `litchi-download-0.5.1-macos-arm64-unsigned-unnotarized.dmg`，**37,330,306 bytes**，SHA-256 `d26984f1070f445152502f91c17a49374eef72b34a76dc0059f93dad553bca01`；`bundle_check_ok macho=4 arch=arm64 minos<=11.0 deps=system-only`；`verify-macos-prerelease.sh` → `prerelease_verification_ok media=dmg ... signed=false notarized=false stapled=false unsigned_unnotarized_label=true bundle_checked=true license_manifest_checked=true`。
- `LITCHI_EXPECTED_VERSION=0.5.1 node desktop/scripts/verify-macos-package.mjs <dmg>` → `ok:true` 11/11：只读挂载 DMG、app 复制到临时目录、健康「核心已连接 · v0.5.1」、解析 `clip.mp4`、合成下载 manifest SHA-256 与 4,184 B clip 一致、`ffmpeg.available=false`、取消→DOM 244ms、启动 1222.3ms、下载 220ms、无残留进程；无窗口、无 `/Applications` 安装。
- Python core 60 tests OK（skipped=8）；Rust model 5 / host 2 / loopback_core 1 通过；`test-macos-release-gates.sh` → `ALL_RELEASE_GATE_TESTS_OK`；`bash -n`/`node --check`/YAML 与 workflow run 块语法通过。

### 4. 待办

- 推送新分支 `Brath1024/macos-dmg-0.5.1` 并开 PR，核对 CI 后报告可合并 SHA；等待总监合并（不自行合并 main、不提前打 tag）。
- 合并后从准确 main SHA 核验，推唯一 `v0.5.1` tag，让 release workflow 发布 prerelease（DMG + SHA256SUMS），实际公开下载核验 SHA-256；随后将经核验 DMG 内 `.app` 安装到 `/Applications/litchi-download.app`（先检查同名，若存在先询问）并核对 codesign 完整性/文件/SHA；回报路径、Release 链接、公开哈希与未验证项。

## 15. v0.5.2 品牌图标刷新（2026-12-28，PR 待合并/未发布）

- 背景：业主对 128×128 红方底白圆旧图标（近似日本国旗）强烈不满；另经核查，0.5.1 及更早的打包脚本手写 `Info.plist` 未包含 `CFBundleIconFile`、`Resources` 无 `.icns`，安装后的应用实际显示通用图标；`tauri.conf.json` 的 `bundle.icon` 为空，Tauri 默认窗口图标只回退到旧的 `icons/icon.png`。
- 设计：`desktop/src-tauri/icons/icon.svg` 手工矢量（1024×1024，主体 832×832 圆角 188，留 96px 边距）：黑曜石渐变圆角方块 + 4 片非对称交错荔枝鳞斑弧（珊瑚洋红→暖橙，无中心圆点）+ 2 条由右上斜向左下汇聚的青绿下载流线（暗色刻线分隔）；源码无位图/外链资源。
- 生成：新增 `desktop/scripts/generate-icons.sh`（Chrome headless 透明光栅化 → Pillow LANCZOS 多尺寸 → `iconutil -c icns`；断言透明四角、不透明中心、尺寸与 RGBA），产出 `icon.icns`、`icon.png`(1024)、16/32/64/128/128@2x/256/512 PNG，替换旧 `icons/icon.png`。
- 配置/打包：`tauri.conf.json` 升至 0.5.2 并设置 `bundle.icon`（`icons/32x32.png` 为 Tauri 默认窗口图标来源）；`build-macos-installer.sh` 复制 `icon.icns` 到 `Contents/Resources/` 并写 `CFBundleIconFile=icon.icns`；`check-macos-bundle.sh` 增加图标断言；`index.html` 新增 SVG favicon，`build-ui.sh` 将 `icon.svg` 复制为 `favicon.svg`。
- 版本：0.5.1 → 0.5.2（`core/pyproject.toml`、`core/src/litchi_download/__init__.py`、`contracts/openapi.json`、核心测试、`desktop/Cargo.toml`、`desktop/Cargo.lock` 4 个 workspace crate、`tauri.conf.json`、host/headless 测试期望、脚本默认版本、`PROVENANCE.md` 标题）。
- 本机离线构建/验证：`UV_OFFLINE=1 CARGO_NET_OFFLINE=true ./desktop/scripts/build-macos-installer.sh --unsigned-prerelease` 产出 `litchi-download-0.5.2-macos-arm64-unsigned-unnotarized.dmg`（34 MB，SHA-256 `283c411ba130c9227219fbc77b69a6c17fefea6c28f9b9a9f0572ac11cf82baa`），`verify-macos-prerelease.sh` 与 `check-macos-bundle.sh` 通过；隐藏 WKWebView `verify-macos-package.mjs` `ok:true` 11/11（健康「核心已连接 · v0.5.2」、合成下载 SHA-256 一致、无残留进程）；Python 60 tests（skipped=8）、Rust model 5 + host 2 + loopback 1、`test-macos-release-gates.sh`、无头 Chrome 冒烟通过；release 二进制确认嵌入新 `32x32.png` 原始 RGBA。
- 预览：`desktop/dist-macos/icon-previews/` 保存 `icon-1024.png`、`icon-1024-on-light.png`、`icon-sizes-and-dock.png`（16–256 光/暗底 + Dock 模拟）与真实启动 `dock-real-macos.png`；人工查看确认无白底、中心无红点、16/32 可辨、非旗帜相似构图。
- 本机候选安装（**本地非 Release**）：旧 0.5.1 备份至 `/tmp/litchi-download-backup.8AoDD6/litchi-download-0.5.1.app`，优雅终止遗留旧核心进程 pid 13110；从已校验 DMG 只读挂载 `ditto` 安装到 `/Applications/litchi-download.app`（2320 文件 SHA 清单与 DMG 内应用逐字节一致；版本 0.5.2，`CFBundleIconFile=icon.icns`，无 quarantine 属性）；`lsregister -f -R -trusted` 定向刷新图标缓存后 `open -a` 正常打开，`lsappinfo` 显示 `(in front)`、Version 0.5.2，主进程与捆绑 Python 核心存活，真实 Dock 截图确认新图标。未改 Gatekeeper、未影响其他应用、未打 tag/未发布 Release/未合并 PR。

## 16. v0.5.3 显式本机 Cookie 支持与抖音 Fresh cookies 诊断（2026-12-28，PR 待合并/未发布）

### 1. 背景与基础

- 业主实际本机 0.5.2 对 `https://v.douyin.com/huYyB1zSRL8/` 仍报 yt-dlp `Fresh cookies (not necessarily logged in) are needed`。
- 本分支基于新图标 PR #4 提交 `0c740b7` 堆叠，保留 0.5.2 黑曜石荔枝图标（`CFBundleIconFile=icon.icns`、`Resources/icon.icns` SHA-256 `d6c04297af9ce59a2ddb8ddd91bcd998b8d15ed638b2e1606b168419f44f89d3` 与旧版一致）。
- 仅在本目标仓独立工作区操作；未改 AIHOT、未绕 Gatekeeper、未合并/打 tag/发布。

### 2. 实现

- 新增 `core/src/litchi_download/cookies.py`：显式来源白名单（`chrome/safari/edge/firefox/chromium/brave/opera/vivaldi/whale`）与 cookie 文件校验（绝对路径、普通可读文件、无控制字符、≤1024；仅 `stat`/`os.access`，不 `open`/不读内容）；浏览器与文件互斥；默认匿名、绝不自动读取默认浏览器。
- `resolver.py` / `downloader.py`：仅显式传入时把 `cookiesfrombrowser=("chrome",)` 或 `cookiefile=<path>` 交给 yt-dlp；显式文件时禁用 `save_cookies` 防回写；`ytdlp_backend.py` 新增 `DiagnosticLogger`（只保留非敏感布尔权限/不可用信号）与 `suppress_cookie_console_output()` 抑制 yt-dlp Cookie 解析告警原始行回显；Cookie 内容不进入日志/输出/manifest/payload/上传。
- 错误映射：优先 Keychain/权限拒绝 → `cookies_permission_denied`（中文说明解锁/允许/钥匙串访问控制授权）；浏览器数据库/文件错误 → `cookies_unavailable`；Fresh cookies → `cookies_required`（中文可操作提示）；非法/双来源 → `invalid_cookie_source`。CLI `resolve`/`formats`/`download` 增加显式 `--cookies-from-browser` / `--cookies-file` 并保留 Cookie 错误码（不泛化 `download_failed`/`resolve_failed`）。
- REST/OpenAPI：`/v1/resolve`、`/v1/formats`、`/v1/downloads` 增加显式 `cookiesFromBrowser` / `cookiesFile` 字段（不默认、不记录 body/path；任务 payload 不含 Cookie 来源/路径）；网络仍显式 `--allow-network`。MCP 工具 schema 不暴露任何 Cookie 字段/路径/默认读取，传入即 `invalid_arguments`。
- 桌面：新增生产命令 `pick_cookie_file`（仅 macOS 用户点击时调用系统文件选择器返回路径，取消返回 `null`；非 macOS 返回中文错误），`resolve_link` / `submit_download` 增加可选显式 Cookie 参数；UI 新增默认匿名「Cookie 来源」下拉（9 个 yt-dlp 支持浏览器）+「选择 cookie 文件…」+ basename 显示/清除；浏览器与文件互斥，仅在点击解析/下载时传核心；中文错误标签覆盖 `cookies_required` / `cookies_permission_denied` / `cookies_unavailable` / `invalid_cookie_source`。
- 版本 0.5.2 → 0.5.3（core pyproject/`__init__`、OpenAPI、核心测试、desktop workspace/Cargo.lock/tauri.conf、Rust/JS 测试期望、脚本默认版本、PROVENANCE 标题）；README/README.en/SECURITY/desktop/README/agent-integration/SKILL/CHANGELOG/诊断报告同步。

### 3. 真实短链诊断（仅结构化结果；不含任何 Cookie 内容/路径）

详见 `docs/cookie-diagnosis-2026-12-28.md`：
- 匿名：`resolve 'https://v.douyin.com/huYyB1zSRL8/'` → 退出码 1，`cookies_required` 中文可操作提示。
- 显式 Safari：`--cookies-from-browser safari` → 40s 内退出码 1，`cookies_required`（无可用新鲜 Cookie；未输出 Cookie）。
- 显式 Chrome：`--cookies-from-browser chrome` → 触发 macOS Keychain `SecurityAgent` 授权交互，未点击/未授权情况下 80s 被终止（exit 142，stdout/stderr 0 字节）；未绕过/未读取/未打印凭据内容。拒绝/锁定/交互失败在应用内映射为 `cookies_permission_denied` 中文授权指引。

### 4. 离线回归与验证

- Python：`unittest discover` **78 tests OK（skipped=8，capture 二进制未构建）**，新增显式校验/错误映射/默认匿名/不写回/脱敏/告警不回显/REST 转发与网络闸门/MCP 拒绝/CLI 错误码/真实 yt-dlp 只读 cookie 文件；`ruff==0.17.8 check` 与 `ruff format --check` 通过（28 files）。
- Rust：`cargo fmt --all -- --check`；model 6（含 Cookie 校验）+ host 2 + `loopback_core` 1（含真实核心显式 cookie 文件 resolve 且文件字节不变）通过；WASM UI 构建通过；生产壳与隐藏宿主 `cargo check --all-targets` 通过。
- 前端：无头 Chrome 冒烟通过（默认匿名、9 个浏览器选项、`cookies_required` 中文错误、仅用户点击后传 `cookiesFromBrowser`/`cookiesFile`、文件显示 basename 不渲染完整路径、浏览器选择清空文件、下载转发 Cookie 来源）；`node --check`、全部 `desktop/scripts/*.sh bash -n`、`test-macos-release-gates.sh` → `ALL_RELEASE_GATE_TESTS_OK`。

### 5. 本机构建与替换安装（本地候选，非 Release）

- 离线构建 `UV_OFFLINE=1 CARGO_NET_OFFLINE=true ./desktop/scripts/build-macos-installer.sh --unsigned-prerelease` → `desktop/dist-macos/litchi-download-0.5.3-macos-arm64-unsigned-unnotarized.dmg`（**37,348,915 bytes**，SHA-256 `6b0b4f2914eb7e7edde80aa30c4ac5cfa059e5e00bd82de2c993c69af113f1f8`）；`bundle_check_ok macho=4 arch=arm64 minos<=11.0 deps=system-only`；`verify-macos-prerelease.sh` → `prerelease_verification_ok ... sha256_verified=true signed=false notarized=false stapled=false unsigned_unnotarized_label=true bundle_checked=true license_manifest_checked=true`。
- `LITCHI_EXPECTED_VERSION=0.5.3 node desktop/scripts/verify-macos-package.mjs <dmg>` → `ok:true`，11 项 checks 全 true（隐藏原生 WKWebView 首启/健康「核心已连接 · v0.5.3」/解析/合成下载 manifest SHA-256/取消/错误/无残留进程；startup_ms=1498.6、download_ms=317、cancel_dom_ms=246；无窗口、无 `/Applications` 安装）。
- 旧 0.5.2 备份：`/Users/apple/Library/Application Support/litchi-download/backups/0.5.2/litchi-download.app`（59M，Version 0.5.2，icon.icns 哈希与现版一致）；优雅终止旧主进程 71424 / 核心 71426。
- 从已校验 DMG 只读挂载 `ditto` 替换 `/Applications/litchi-download.app`：**2322 文件 + 2 符号链接 SHA 清单与 DMG 内应用完全一致**；Version 0.5.3、`CFBundleIconFile=icon.icns`、arm64、无 quarantine；`lsregister -f -R -trusted` 后 `open -a` 正常打开，`lsappinfo` 显示 `(in front)`、Version 0.5.3、pid 49342，捆绑 Python 核心 pid 49376 存活；图标文件哈希与旧版一致，保留 0.5.2 已安装图标。

### 6. 待办

- 推送本分支并创建独立 PR 交总监；**未自行合并、未打 tag、未发布 Release**。
- 待业主在应用内显式选择浏览器/授权 macOS 钥匙串，或主动选择自己的 Netscape cookie 文件后继续试用抖音下载；本机未读取/保存/上传任何 Cookie。

## 17. v0.5.3 追加：抖音匿名公开分享页 SSR 前置候选（2026-12-28，同一 PR 追加提交，未合并/未发布）

### 1. 调研与选择

- 调研报告：`/Users/apple/projects/litchi_projects/docs/抖音无水印获取调研/2026-12-28-GitHub候选对比与匿名公开探测.md`。
- 优先候选 `moehans-official/DouyinSolver`：2026-12-28 认证 GitHub API、用户 API 与网页均 **404**，无法核对 MIT 许可/维护/依赖/是否真无 Cookie，**不引入**；其他候选均需 Cookie/签名逆向/游客身份池/重部署或 GPL-3.0，同样不引入。
- 实现等价最小适配器：`core/src/litchi_download/douyin_public.py`，仅 Python 标准库（`urllib`/`json`/`re`），无第三方依赖/源码拷贝：匿名短链/分享页 → `https://www.iesdouyin.com/share/video/<id>/` SSR `_ROUTER_DATA` → `video.play_addr.uri` → `https://aweme.snssdk.com/aweme/v1/play/?line=0&ratio=1080p|720p&video_id=<uri>`；0 Cookie、0 签名、请求头无 Cookie/Authorization；失败/限流/结构变化回退既有 yt-dlp/显式本机 Cookie 提示。

### 2. 水印显式区分与可禁用边界

- metadata format 新增 `watermark: bool|null`（`contracts/metadata.schema.json`），manifest `source.watermark`（`contracts/manifest.schema.json`），engine 新增 `litchi-douyin-public`；桌面格式标签对 true/false 显式显示「带水印」/「无水印候选」。
- SSR `playwm`/`watermark=1`/`logo_name` 候选标 `watermark=true`，formatId `public-playwm-720p`，默认下载只尝试 `public-play-1080p` → `public-play-720p`；只有用户显式选择 `public-playwm-*` 才下载并标 `watermark=true`；若默认候选最终 URL 被重定向到含水印标记端点则拒绝并回退，绝不误标。
- 传输边界：HTTPS 主机白名单（`aweme.snssdk.com`/`*.snssdk.com`/`*.douyinvod.com`/`*.douyin.com`/`*.amemv.com`/`*.bytecdn.cn`/`*.ibytedtos.com`）、≤4 跳、20s 超时、HTML ≤2 MiB、媒体 ≤1 GiB、`Content-Type: video/*` 校验、`.part` 清理、进度回调接入取消；`LITCHI_DOUYIN_PUBLIC_SSR=0` 可禁用，`capabilities.douyin_public_ssr` 暴露状态；MCP 仍无 Cookie 参数、网络仍显式允许。

### 3. 业主短链真实匿名实测（2026-12-28 20:54 CST）

详见 `docs/douyin-public-ssr-2026-12-28.md`（已同步长期目录 `/Users/apple/Library/Application Support/litchi-download/reports/douyin-public-ssr-2026-12-28.md`）：
- 匿名 resolve `https://v.douyin.com/huYyB1zSRL8/`：退出 0，`engine=litchi-douyin-public`、`extractor=DouyinPublicSSR`、id `7723604881277629297`、标题/作者 `林远Ai`、时长 369.662s；formats `public-play-1080p`(false)/`public-play-720p`(false)/`public-playwm-720p`(true)。
- 匿名临时 download 默认 1080p：约 3s 完成；`source.watermark=false`、engine `litchi-douyin-public v1.0`；文件 37,973,645 bytes、SHA-256 `ccaf21dca0bc4db83230a83c62c60ecbcf76c64ad882b528092d0a6ea8d7dc36`；ffprobe `h264 1920×1080 25fps` + `aac`，时长 369.660998s；抽取 3s/180s 帧裁左上角 640×260 做 macOS Vision OCR，未见“抖音/抖音号/林远Ai”水印（与调研报告目视/大小一致）；临时媒体已删除、未入库。
- `LITCHI_DOUYIN_PUBLIC_SSR=0` 解析同一短链：退出 1，`cookies_required` 中文提示；回退成立。

### 4. 离线回归、重建与替换安装

- 新增 `core/tests/test_douyin_public.py` 19 例；全量 Python **97 tests OK（skipped=8）**；`ruff==0.17.8 check`/`format --check` 通过（30 files）；`cargo fmt --check`；Rust model 7（新增水印标签测试）+ host 2 + loopback 1；WASM UI 重建；无头 Chrome 冒烟通过（新增 `watermark=false` 标签断言）；`node --check`、全部 `desktop/scripts/*.sh bash -n`、`test-macos-release-gates.sh` → `ALL_RELEASE_GATE_TESTS_OK`。
- 重建离线 DMG：`litchi-download-0.5.3-macos-arm64-unsigned-unnotarized.dmg`（**36,974,705 bytes**，SHA-256 `b9ba581291200ad6a0130cad57f7abcd16b0eb81fe667281ceb85358591ee4b6`）；`verify-macos-prerelease.sh` 与 `bundle_check_ok` 通过；`verify-macos-package.mjs` → `ok:true` 11/11（隐藏原生 WKWebView；startup_ms=911.85、download_ms=186、cancel_dom_ms=103、`核心已连接 · v0.5.3`、无残留进程）。
- 优雅终止上一版 0.5.3 候选进程 pid 49342/49376；从新 DMG 只读挂载 `ditto` 替换 `/Applications/litchi-download.app`：**2324 文件 + 2 符号链接 SHA 清单与 DMG 内应用完全一致**；Version 0.5.3、arm64、无 quarantine、`icon.icns` 哈希 `d6c04297…` 与旧版一致（保留图标）；`lsregister -f -R -trusted` 后 `open -a` 成功，`lsappinfo` 显示 `(in front)`、Version 0.5.3、pid 52728，捆绑 Python 核心 pid 52767 存活；安装包内 `Contents/Resources/core/src/litchi_download/douyin_public.py` 存在且捆绑 Python 导入 `0.5.3 litchi-douyin-public True`，用安装包内 Python 对业主短链 `resolve` 返回 `DouyinPublicSSR` 三个格式（对应旧版 0.5.2 备份仍在 `backups/0.5.2/`）。
- 长期候选副本更新为 `/Users/apple/Library/Application Support/litchi-download/candidates/0.5.3/litchi-download-0.5.3-macos-arm64-unsigned-unnotarized.dmg`（SHA-256 同上），报告副本在长期 reports 目录；临时媒体未入库；未改 AIHOT、未绕 Gatekeeper、未合并/打 tag/发布。
## 2026-12-28 · v0.5.1 发布失败证据、本机候选试玩与 CI 隐藏 WebView 诊断修复 PR

### 1. 远端发布与失败证据

- 按授权推送 `v0.5.1`（tag object `62ff4f54…` → main `ccaa9d1`）；main CI run `52251382770` success；Release run `52251918142` 最终 attempt 8 failure，无 v0.5.1 Release/公开 DMG。
- 失败分布：attempts 1/2/4/6/8 为 macOS arm64 runner 容量排队 15 分钟被取消；attempt 7 `macos-15-xlarge` 不支持；attempts 3/5 构建与 `verify-macos-prerelease.sh` 通过，但 CI `verify-macos-package.mjs` 返回 `ok:false`/`hidden_host_ok:false`/exit 1（旧摘要未含 error/last_probe/stderr）。未移动/删除 v0.5.0 tag/Release；未配置签名 secrets/AIHOT。

### 2. 本机候选安装与真实打开（业主本轮授权）

- 使用确切 main `ccaa9d1` 本地 DMG（SHA-256 `def2f6c1efd6bcbef175d135d405da95e153f912a65edcc78939c4acf623d21f`），只读挂载并确认无同名后安装到 `/Applications/litchi-download.app`；版本 0.5.1/arm64/无 quarantine；源与安装 app 的 2319 文件 + 2 symlink 清单逐文件一致（manifest `ce46dbd0…`）；ad-hoc 未签名（codesign verify exit 1，未绕 Gatekeeper）。
- `open -a /Applications/litchi-download.app` rc=0 无拦截；确认 litchi-download pid 12968、捆绑 Python 核心 pid 13110、WebKit 内容进程运行，`lsappinfo` 显示 `litchi-download`（Version 0.5.1, ARM64）front；未点击界面。这是本机候选，不是公开 Release。

### 3. CI WebView 诊断与最小修复（PR `Brath1024/fix-ci-webview`）

- 修改 `desktop/scripts/verify-macos-package.mjs`：输出 hidden host 的 `error`/`last_probe`/`elapsed_ms`/`child_stderr_tail`/`child_stdout_extra_lines` 与 `attempts`/`attempts_detail`；对隐藏宿主失败增加一次有界重试（清理残留进程、重建隔离 HOME/TMPDIR/downloads/state 再跑），第二次仍失败即继续 fail-closed，不跳过 WebView 检查。
- 临时诊断 workflow（最终从 PR 删除）在同 runner 验证：run `52291774718` attempt2 `macos-26` success；run `52297062918` attempt2 `macos-15` success（含第二次 `verify-macos-prerelease.sh`，挂载前后无残留 litchi DMG）；run `52300852812`（最终重试代码 211c8a1）`macos-26` 与 `macos-15` 均 success，`ok:true`/`hidden_host_ok:true`/`error:null`/`attempts:1`（startup 4.59s/3.55s，download 354ms/315ms，cancel 722ms/276ms）。原两次失败未复现，按偶发/瞬态失败处理，未编造确定根因。
- 本机 verifier ok:true attempts=1；`test-macos-release-gates.sh` 通过；`node --check` 通过。未移动 `v0.5.1` tag、未重跑失败 Release；是否用同代码新 tag `v0.5.2` 由总监复核合并 PR 后决定。


## 18. v0.5.4 分支准备：普通用户路径补齐（2026-12-29，未合并/未构建 DMG/未发布）

### 1. 隐藏验收走查发现的卡点（修复前原文）

- 隐藏原生 WKWebView 基线走查（`LITCHI_WEBVIEW_FULL_RUNS=1 node scripts/webview-headless-verify.mjs`）通过，但普通用户路径存在卡点：解析 404 只显示 `解析/下载失败（download_failed）：ERROR: [generic] missing: Unable to download webpage: HTTP Error 404: Not Found (caused by <HTTPError 404: Not Found>)`；空输入显示「链接无效（invalid_url）：url must be 1..2048 characters」中英混杂；下载成功后只显示路径、没有在访达中显示的入口；失败任务没有重试按钮；解析过程中空态仍显示「粘贴一个公开或本机授权的链接开始解析。」且按钮未变化；队列进行中状态仅有百分比。
- 真实抖音短链匿名基线：`resolve 'https://v.douyin.com/huYyB1zSRL8/'` 成功（DouyinPublicSSR，id 7723604881277629297）；`download` 匿名 1080p 成功 37,973,645 bytes（临时媒体删除）。`LITCHI_DOUYIN_PUBLIC_SSR=0` 等既有回退未改动。

### 2. 修复项

- 核心 `operations.py`：新增 `classify_media_failure` / `error_payload(... cookie_source_selected=)` 统一把 yt-dlp/抖音/ffmpeg 失败映射为中文可操作错误码；`ResolveError`/`DownloadError` 保留 `DouyinNormalizeError.code`；CLI/REST/JobManager 统一输出 `<code>: <中文说明>`；`invalid_url`/`invalid_format`/`invalid_job_id`/`network_disabled` 也改为中文。
- 桌面宿主：`QueueStore::task()`；`reveal_target_from_queue` + `commands::reveal_download`；`model::reveal_target` 只接受成功任务，优先 manifest 内实际存在的文件（相对路径必须为纯 Normal 组件并在 outputDir 内），否则输出目录；隐藏测试宿主包装 `reveal_download` 记录路径但不调用访达。
- 前端：`resolve-progress`、`resolve-retry-btn`；保存位置行新增「在访达中显示」，失败行新增「重试下载（沿用原 URL/格式，当前显式 Cookie 来源）」，解析失败错误框旁「重试解析」；运行中未知大小进度条不确定动画、等待/下载中文状态；错误前置中文标签/说明，不再把 `download_failed` 或英文原文作为主提示。
- 发布：`hdiutil-retry.sh` 有限重试（仅 Resource busy，默认 3 次/2s，仍失败返回原状态）；`build-macos-installer.sh --unsigned-prerelease` 接入；`test-macos-release-gates.sh` 增加假 hdiutil 回归。

### 3. 回归结果

- Python：`PYTHONPATH=src .venv/bin/python -m unittest discover -s tests` → **102 tests OK（skipped=8）**；`ruff==0.17.8 check` / `format --check` 通过；真实短链匿名 download 复测成功（37,973,645 bytes，SHA-256 `ccaf21dca0bc4db83230a83c62c60ecbcf76c64ad882b528092d0a6ea8d7dc36`），媒体与临时状态已删除。
- Rust：`cargo fmt --all -- --check` 通过；`cargo test -p litchi-desktop-model -p litchi-desktop-host` 通过（model 9，含 reveal_target 边界负向回归；host/loopback 通过）；`cargo test -p litchi-desktop-shell --lib` 通过（含 `reveal_open_args` 始终 `-R` 回归）。
- 隐藏原生 WKWebView：`LITCHI_WEBVIEW_FULL_RUNS=3 node scripts/webview-headless-verify.mjs` → `ok:true` 3/3；覆盖解析中状态、中文错误/重试入口、下载、在访达中显示（目标为实际 `clip [clip].mp4` 文件路径）、flaky 404 失败中文提示、重试下载复用原 URL/格式成功、取消（点击→DOM 115–253ms n=3）、10k 队列。
- 无头 Chrome 冒烟：`node scripts/headless-smoke.mjs` 通过（mock 新增 `reveal_download`、失败中文错误、重试按钮、在访达中显示通知）；`test-macos-release-gates.sh` 通过（含 3 个 hdiutil 重试用例）→ `ALL_RELEASE_GATE_TESTS_OK`。
- 文档与版本：CHANGELOG 0.5.4、README/README.en、SECURITY、desktop/README、docs/agent-integration 同步；版本号 0.5.4 仅在分支准备，未打 tag、未发布、未构建/替换 DMG。


### 4. 独立复审 NO-GO 修复（2026-12-29 追加，同一分支/PR #8）

- **hdiutil 退出码**：`desktop/scripts/hdiutil-retry.sh` 在 bash 3.2 中 `if ...; then return 0; fi; status=$?` 使 `$?` 恒为 0，持续 busy/fatal 也被当作成功；现改为 `else status=$?; fi` 并 `return "$status"`。`test-macos-release-gates.sh` 用 `/bin/bash`（断言 3.2.57）子进程跑三组 fake-hdiutil 用例并断言精确退出码：flaky rc=0/尝试 3 次、持续 busy rc=7/尝试 3 次且保留输出、fatal rc=42/尝试 1 次不重试；并静态断言构建脚本不直接调用 `hdiutil create`。
- **reveal_target 信任边界**：payload `output_dir` 为唯一可信根（必须绝对、规范化为目录、非 `.app`）；manifest `output_dir` 必须绝对且规范路径等于 payload 目录；manifest 文件只接受纯 Normal 相对路径，拒绝绝对路径、`..`、符号链接、规范路径逃出目录；缺失有效文件时只回退到 payload 目录。macOS `open` 统一 `open -R <target>`（文件/目录均只在访达中显示，永不 `open` 目录激活 `.app`），shell 单测断言参数始终 `-R`。
- **UI 错误保留**：新增 `queue_action_error` 与轮询 `queue_error` 分离；重试/访达/取消等用户动作错误写入 `queue_action_error`，成功 `queue_page` 只清 `queue_error`，`render_queue_error` 优先显示动作错误。无头 Chrome 冒烟新增负向断言：reveal 失败后等待至少 2 次成功 `queue_page` 错误仍可见，随后清除故障可恢复；重试提交失败后同样等待 2 次成功 `queue_page` 错误仍可见且按钮恢复「重试下载」，随后重试成功；两项均通过。
- **文档同步**：`SECURITY.md` 中英文桌面桥接命令 6 → 7 并列出 `reveal_download`、`docs/ARCHITECTURE.md`/`desktop/README.md`/`docs/agent-integration.md` 同步；边界描述更新为 payload outputDir 单一信任根、拒绝目录外/符号链接/绝对路径、目录禁 `.app`、统一 `open -R`。
- **受影响测试复跑**：`bash desktop/scripts/test-macos-release-gates.sh` → `ALL_RELEASE_GATE_TESTS_OK`；`cargo fmt --all -- --check`；`cargo test -p litchi-desktop-model -p litchi-desktop-host`（model 9 + host/loopback）；`cargo test -p litchi-desktop-shell --lib`（3 passed）；`cargo check -p litchi-desktop-shell --all-targets`；`node scripts/headless-smoke.mjs`（ok:true，含新负向断言）；隐藏原生 WKWebView `LITCHI_WEBVIEW_FULL_RUNS=3 node scripts/webview-headless-verify.mjs` → `ok:true` 3/3（在访达目标 `clip [clip].mp4`；失败后重试成功 3/3；取消 107–249ms n=3）；Python 102 tests OK（skipped=8）+ ruff 通过（未改核心逻辑，仅复跑确认）；未构建 DMG、未打 tag、未发布、未替换 `/Applications`。


### 5. 二次复审 NO-GO 修复：bash 3.2 断言假绿与文档/站点命令清单（2026-12-29 追加，同一分支/PR #8）

- **根因**：`test-macos-release-gates.sh:208-230` 使用裸 `[[ ... ]]` 断言；macOS `/bin/bash` 3.2.57 在 `set -e` 下对裸 `[[ ]]` 失败不中止，注入旧 hdiutil 退出码 bug 后脚本仍继续并打印 `ALL_RELEASE_GATE_TESTS_OK`（假绿）。
- **修复**：在门禁脚本新增显式断言辅助 `assert_equals` / `assert_log_contains`（失败打印 expected/actual 并 `exit 1`），hdiutil 三组用例（flaky rc=0/尝试 3 次且产出 DMG、持续 busy rc=7/尝试 3 次且无 DMG、fatal rc=42/尝试 1 次且无 DMG）全部改为显式断言；`bash -n` 循环、helper 调用静态检查也改为显式失败。全脚本已无裸 `[[ ]]` 断言；其它 release 脚本使用 `[[ ... ]] || fail` 属显式 OR 列表，无同类假绿。
- **Mutation test**：新增 `desktop/scripts/test-macos-release-gates-mutation.sh` 并由门禁脚本调用（`LITCHI_SKIP_GATE_MUTATION=1` 防递归）：复制最小隔离临时副本（desktop/scripts、版本文件与 release workflow），先在 `/bin/bash` 3.2.57 下确认未注入副本通过并输出 `ALL_RELEASE_GATE_TESTS_OK`；再向临时副本 `hdiutil-retry.sh` 注入旧 bug（`if ...; then return 0; fi` 后 `status=$?`），确认门禁退出 1、不输出 `ALL_RELEASE_GATE_TESTS_OK` 且日志命中 `assertion failed: persistent Resource busy exit code`。实测输出：`ok: unmutated isolated copy passes under /bin/bash 3.2.57(1)-release`、`ok: injected hdiutil exit-code bug fails gate (exit=1) without ALL_RELEASE_GATE_TESTS_OK`。
- **文档与网站**：`docs/ARCHITECTURE.md` 生产桥接列表更新为 7 个命令（`core_health` / `resolve_link` / `submit_download` / `cancel_job` / `queue_page` / `pick_cookie_file` / `reveal_download`）及 `reveal_download` 信任边界；`website/src/pages/{home,architecture}.{zh,en}.html` 同步 7 个命令数量和完整列表及对应能力/边界说明；`node scripts/build-site.mjs` 重建 `website/public`（含 `search-index.json`），两次构建全部文件 SHA 一致，`node scripts/check-site.mjs` → `Checked 12 localized pages, 416 internal links, 172 external links, docs chrome, search index, sitemap, robots, _headers. OK (0 warning(s))`。
- **回归**：门禁脚本（含内建 mutation test）在 `/bin/bash` 3.2.57 下全通过并输出 `ALL_RELEASE_GATE_TESTS_OK`；`test-macos-release-gates-mutation.sh` 独立通过；`node --check scripts/build-site.mjs scripts/check-site.mjs`；网站构建确定性校验通过；其余现有回归复跑结果见提交回报；未构建 DMG、未打 tag、未发布、未合并、未替换 `/Applications`。

### 6. 最终候选构建、隔离验收与收口（2026-12-29）

- **基线核对**：PR #8 基线 `7c287791e2a36c3d20f6de3feda792ac7e76c105` 与 `origin/pr-8`、`origin/Brath1024/polish-user-flow-0.5.4` 一致；本轮未改 `website/`，未读取 Cookie/凭据，未替换 `/Applications`，未合并、打 tag 或发布。
- **复现并修复真实点击阻塞**：最终 DMG 可见前台的取消按钮在轮询刷新期间点击无效。根因是队列每 120ms 以 `set_inner_html("")` 重建整行（含取消/重试/访达按钮），`pointerdown` 与 `pointerup` 间原节点被移除，点击不会落到动作按钮。`desktop/ui/src/lib.rs` 新增 `queue_pointer_down_at`，按住期间暂缓整行重建，`pointerup`/`pointercancel` 恢复，最长 1 秒自愈；`desktop/scripts/headless-smoke.mjs` 增加节点保持与恢复重建回归并通过。修复后最终 DMG 可见前台取消进入「已取消」。
- **退出与包验收**：`desktop/src-tauri/src/lib.rs` 在 Tauri `ExitRequested`/`Exit` 显式关闭捆绑核心，最终 DMG 经 `⌘Q` 后应用和核心均退出；`desktop/scripts/verify-macos-package.mjs` 补齐本机 `/flaky-<pid>.mp4` 首次成功、第二次 404 夹具，使包内失败重试可真实通过。
- **最终 DMG**：`desktop/dist-macos/litchi-download-0.5.4-macos-arm64-unsigned-unnotarized.dmg`，**36,831,239 bytes**，SHA-256 `7a4b60648d737780790600903889672d99f182873fe28dfe27de1ccb3196e406`；`SHA256SUMS.txt` 一致；`verify-macos-prerelease.sh` 通过，`signed=false`/`notarized=false`/`stapled=false`，未绕过 Gatekeeper。
- **自动化复验**：`cargo fmt --all -- --check` 通过；model 9 / host 2 / loopback 1 / shell 3 通过；`node scripts/headless-smoke.mjs` → `ok:true`（含 pointer 保持回归）；`bash desktop/scripts/test-macos-release-gates.sh` → `ALL_RELEASE_GATE_TESTS_OK`；`verify-macos-package.mjs` → `ok:true`，11 项 checks 全 true，隐藏启动 1073.28ms、下载 123ms、取消 233ms、无残留进程；同版隐藏原生 WKWebView `LITCHI_WEBVIEW_FULL_RUNS=3` → 3/3，启动 p50 542.7ms、下载 217–376ms、取消 124–235ms。
- **最终 DMG 可见前台隔离验收**（只读挂载后复制到临时目录，未安装到 `/Applications`）：首启显示「核心已连接 · v0.5.4」；404 解析显示中文错误与「重试解析」；解析/下载成功且文件 SHA-256 与合成 fixture 一致；「在访达中显示」经 AX 确认选中实际文件；取消点击进入「已取消」；断网下载失败后恢复服务并「重试下载」成功；同 URL 两次下载到独立目录且哈希一致；批量队列含 2 个慢速下载和已完成行；`⌘Q` 后应用及捆绑核心均退出。证据见 [`docs/evidence/v0.5.4-candidate/REPORT.md`](evidence/v0.5.4-candidate/REPORT.md)。
- **媒体播放（区分合成与实网）**：同版功能候选的 QuickTime 实播通过 1 个合成文件（42,187 bytes，H.264 320×180 + AAC，非静音）和 1 个业主提供并获准公开的样本（`https://v.douyin.com/huYyB1zSRL8/`，37,973,645 bytes，SHA-256 `ccaf21dca0bc4db83230a83c62c60ecbcf76c64ad882b528092d0a6ea8d7dc36`，H.264 1920×1080 + AAC 44.1kHz stereo，369.661s；QuickTime 实播至 181s，前 20s 音频 mean -18.8dB、约 180s mean -28.2dB，非静音，`watermark=false`）；临时公开媒体已删除。最终 DMG 未重复下载公开媒体，未做主观听感评价。
- **剩余边界**：真实前台 rAF 帧时间、4 小时/50,000 事件与空闲内存/CPU、WebKit XPC 内存、服务端完全停滞时的协作取消、Windows/Linux 桌面 GUI、真实双击安装、签名/公证/Gatekeeper 放行、未捆绑 ffmpeg 均未验证；候选未合并、未打 tag、未发布。


## 2026-12-30 · 项目总结与文档交接（公开发行验收待补）

- 范围：从 `origin/main` / `bbb7985` 独立整理 `docs/PROJECT-SUMMARY.md`；中英文 README 添加当前公开下载与总结入口。仅 README/docs，保留历史候选记录，不修改客户端、官网、CI、版本配置或标签。
- 远端核对：PR #8 已 MERGED；PR #9 仍 OPEN；main CI `52550496684` success。v0.5.4 Release `52551939373` 原流水线重试中，核对时 build-macos queued，gate 与 ci/test、ci/desktop success；尚无经核实的公开 v0.5.4 附件，不能宣称发行完成。
- 公开包实测：`gh release download v0.5.3` 下载 DMG 与同 tag `SHA256SUMS.txt`，DMG 为 30,122,473 bytes；`shasum -a 256 -c SHA256SUMS.txt` → `OK`；`hdiutil verify <DMG>` → `VALID`。未重做 GUI 安装、Gatekeeper 放行或媒体下载；未使用本地候选哈希代替公开附件。
- 命令实测：从 `core/` 按总结执行 `uv venv --python 3.12 .venv`、安装 `yt-dlp==2026.12.12`；`version` → `0.5.4`、`health` → `status: ok`、`platforms --json` 成功。桌面和完整构建入口按脚本与 CI 核对，本轮未重新构建；已有候选结果链接原报告，不称为本轮重测。
- 官网 HTTP 实测：根入口跳转 `/zh/`；`/zh/` 展示 v0.5.0/v0.5.1，Release 链接指向 v0.5.0。官网当前版本落后，未把 PR #9 或 v0.5.4 描述为已部署。
- 待发布负责人补验：v0.5.4 公开 Release URL、tag/提交、公开 DMG bytes/SHA-256 与同版清单比对、实际包验收、成功 Actions、官网版本及下载链接。总结先保留准确的 v0.5.3 入口；历史文档中的“未打 tag/未合并”按当时日期理解。
- 文档检查：中英文 README 与总结共 61 个本地 Markdown 文件链接存在；总结 8 个外部入口 HTTP 200；新总结无私人绝对路径或凭据占位；相关 shell 入口 `bash -n` 与 `git diff --check` 通过。


## 2026-12-30 · v0.5.4 公开发行证据补齐

- 接续 PR #10，仍仅更新中英文 README、项目总结与本日志；前节排队/官网状态为前轮快照，本节取代“公开发行验收待补”的当前状态，不改写历史候选数据。
- GitHub Release 核对：v0.5.4 于 2026-12-30T02:44:48Z 公开为 prerelease，tag 对应 bbb798548ee83f3eefab9e26003cc58bf20988dc；DMG 38,854,030 bytes、SHA-256 c65be26956dd402848eea5a26bb12a9863753e029cff319cbcddfe885bf2bbcd，与同版 SHA256SUMS 和 GitHub digest 一致。准确下载链接见项目总结页首。
- 发布者报告核对：干净标签检出在本机重新构建，不使用旧候选或 Actions 包；匿名公开下载与本地包逐字节一致。公开包镜像、版本、arm64、macOS 11.0 最低版本和许可检查通过；隐藏原生 WKWebView 11/11，真实合成回环下载/hash、失败重试、取消、退出及核心清理通过，无残留核心。此为发布者实测，本轮文档工作不冒称重新执行该 GUI 包门禁。
- 托管 Release run 52551939373：gate、ci/test、ci/desktop、build-macos success；容量不足时 verify-macos-artifact cancelled、release skipped。公开发行由本机构建和公开包复验完成，不称托管工作流成功。
- 边界：未获 Developer ID 签名、未公证、Gatekeeper 拒绝（exit 1）、未捆绑 ffmpeg；最终公开包未复测可见窗口、真实双击安装或第三方媒体。原候选可见路径、单条抖音样本不可外推为本公开包实测。
- 官网 PR #9 并行更新，本轮不轮询官网、不宣称已上线；待生产回验后补实际版本及下载/清单链接证据。当前下载仅以 GitHub v0.5.4 发行页为据，不增加后续功能或签名计划。
- 本轮文档独立复核：匿名 curl 下载公开 v0.5.4 DMG 与清单，38,854,030 bytes，`shasum -a 256 -c SHA256SUMS.txt` → `OK`、`hdiutil verify` → `VALID`；61 个本地链接有效，7 个 GitHub 外部目标通过 HTTP 或实际下载复核（短暂 TLS/HTTP 000 后复核成功），未访问官网；`git diff --check` 通过。


## 2026-12-30 · 官网生产回验与最终文档收尾

- PR #9 已合并为 fdbcf4ebe4726c606b36b49f6fdde8066d801da3；部署 78827f99 完成由发布负责人回报，本轮独立 HTTP 获取官网根入口、中英文主页及中英文 macOS 安装页。根入口指向中文主页；四页实际下载/Release 链接均为公开 v0.5.4，页面 SHA-256 与公开包一致，两种语言安装页均提供同版 SHA256SUMS 链接。
- 线上链接复验：DMG HTTP 200；重新获取安装页链接的 SHA256SUMS，与前轮公开下载清单 cmp 一致；复用同 URL 同哈希 DMG 再跑 shasum 校验 OK，38,854,030 bytes。未重复下载完整包、未启动应用或重测 GUI。
- 中英文 README 与项目总结补官网和安装页入口及实际线上证据，清除当前状态中的待发布/待部署表述；前轮旧官网快照与排队状态保留为历史，不改写。仅原四份文档，不改官网或客户端、不合并部署；交总监锁定最终提交合并结案，未签名未公证、Gatekeeper 拒绝和既有未验项继续保留。
- 文档复核：61 个本地 Markdown 链接有效，新增四个官网页面已实际 HTTP 获取，下载/清单目标已验证；总结无私人绝对路径，git diff --check 通过。

## 2027-01-01 · 会话采集与原链复制（本地开发版）

- 主目录回到 main，原占用 main 的工作树保留在同一提交；只移除已失效的发行工作树记录。
- 桌面经已鉴权的 `/v1/resolve` 显式请求 `includeMediaUrls`，保留 yt-dlp 与抖音公开解析各格式的 HTTP(S) 原链；默认不返回链接值。会话最多保留 30 个来源，支持切换、清空、单条复制与当前来源媒体链接去重复制。
- Python 103 项通过（出现既有子进程 ResourceWarning）；Rust model/host 与回环集成、WASM 构建、Chrome 冒烟和隐藏 WKWebView 合成媒体原链比对通过。Chrome 使用剪贴板替身验证参数保真、去重与拒绝后手动复制；未测系统剪贴板或真实第三方链接。未替换已安装应用，未发布。

## 2027-01-01 · 批量采集模式（本地开发版）

- 多行分享文案和链接按序去重，最多 30 个来源。停止后不再派发新请求，失败和未处理项保留在输入框。新增跨来源媒体复制和明确无水印候选筛选。
- Rust model 10 项通过；Chrome 验证重复提交、失败重试、派发前停止、慢请求中停止和续采、超限拒绝、跨来源去重及水印过滤。720px 无横向溢出，980px 截图复查。隐藏 WKWebView 真实回环批次（重复链接和 404）成功 1、失败 1，保留失败输入和成功原链。独立 arm64 预览应用包验收 11/11，无残留核心。
- 仅会话内保存，不保证跨重启恢复；剪贴板写入使用测试替身，未实测系统剪贴板、第三方实网批量采集或长时稳定性。未替换已安装应用，未发布。

## 2027-01-01 · 资源库与导出（本地开发版）

- 按格式列出视频、音频、封面和其他资源，搜索与分类、水印状态组合筛选，40 条分页。点击资源切换到对应来源和格式；导出覆盖全部筛选页。历史默认关闭，可选本机明文保存最近 30 个来源，损坏时暂停覆盖。
- Chrome：30 来源 / 60 行分页、筛选、空态、导出失败、格式定位、重载无网络恢复、清除、容量异常和损坏保护通过，720/980px 无横向溢出。Rust shell 4 项通过。原生隐藏 WKWebView 合成媒体实测临时目录 JSON/CSV 写出与读回、隔离历史重载与删除；独立 arm64 应用包验收 11/11，无残留核心。
- 未在真实用户下载目录写文件，未测应用完全退出后重启恢复、真实第三方平台或系统剪贴板。未替换已安装版本，未发布。

## 2027-01-01 · 标签、备注与采集看板（本地开发版）

- 资源库支持按来源链接保存标签与备注（每来源最多 8 个标签、每标签 24 字，备注最多 1000 字），旧历史兼容，重复采集保留标注；新增标签筛选与「采集看板」，按标签分列、无标签归入「未归类」，无媒体直链来源也可标注。
- JSON 导出增加 `tags`、`note`，CSV 增加标签、备注列并保留引号转义与公式前缀防护；多标签来源在看板重复展示，但复制与导出按资源行去重。
- Chrome 冒烟通过（标签限制、保存/取消、筛选、看板分组、备注搜索、重复采集保留、清空、旧历史与无媒体来源；`pageErrors: []`），720/980px 无横向溢出。Rust shell 4 项通过；原生隐藏 WKWebView 标注、看板分组、JSON/CSV 读写、重载恢复与删除历史通过；独立 arm64 应用包验收 11/11，无残留核心。
- 未测真实用户系统剪贴板、真实第三方实网批量采集或长时稳定性；未提交、未发布，版本号仍为 0.5.4。

## 2027-01-01 · 启动即显示采集面板（本地开发版）

- 采集面板不再等待首次采集后出现：启动即显示资源库、采集看板、来源详情与下载三个标签页；无数据时展示空态提示，清空后仍保留面板。来源详情空态下禁用复制并提示先采集。
- Chrome 冒烟通过（初始面板可见、空态文案、清空后仍可见、既有筛选/标注/看板/分页回归；`pageErrors: []`）；`cargo fmt --all -- --check` 与 Rust shell 4 项通过；`headless-smoke` 输出 `ok:true`。
- 最终 DMG：`desktop/dist-macos/collector-panel-dmg/litchi-download-0.5.4-macos-arm64-unsigned-unnotarized.dmg`，SHA-256 `4dda2585384bf7c0e45bf89f692c23e0b4628b29be8668ad875e7ed8f896b823`；`verify-macos-package.mjs` 11/11 通过（含启动即显示采集面板断言、无残留核心）。
- 已备份并替换 `/Applications/litchi-download.app`（备份 `backups/0.5.4-local-20270101T124921Z`），启动后前台显示「资源库 0 / 采集看板 0 / 来源详情与下载」与空态提示；未提交、未发布。

## 2027-01-01 · Agent 视频采集（本地开发版）

- macOS 包内提供 `Contents/MacOS/litchi-mcp` 与 `Contents/Resources/skills/litchi-download`，独立 stdio 进程不依赖桌面窗口。`resolve_url` 可选 `includeMediaUrls`，新增互动统计、结构化结果和网络状态。仅当前 T3 项目配置 `--allow-network`，其他客户端需自行接入。
- Python 103 项、Ruff、Skill 校验和 DMG 11/11 通过。Python MCP SDK 1.30.0 验证默认禁网、显式联网、11 个工具和一条公开抖音短链（3 个媒体候选，播放量返回 0，不推断实际播放量）。安装版回环合成视频解析、下载、任务查询、文件与哈希比对通过。未测本轮抖音实网下载或 T3 新会话调用。
- 已备份并安装本地 0.5.4 未签名开发版，`collector-mcp` DMG SHA-256 `9a4619082ef55b45ef13b519012ef92e3ba05bffca7ac2e5cfd9454c41266d8f`。未发布。

## 2027-01-01 · README、官网同步与 main 提交

- 中英文 README、`SECURITY.md`、`docs/ARCHITECTURE.md`、`docs/PROJECT-SUMMARY.md`、`docs/agent-integration.md` 与 `desktop/README.md` 同步当前 main 开发版：启动即显示采集面板、批量采集、标签/备注/采集看板、原链复制、JSON/CSV 导出、安装包内 `litchi-mcp` 与随包 Skill；明确公开 v0.5.4 DMG 不包含这些改动。
- 官网中英文首页、MCP、架构、平台、macOS、开始页与真实采集面板空态截图已更新；`website/release.json` 保持公开 v0.5.4 不变，未改公开 Release 附件。`scripts/test-site.mjs` 改为按 `release.json`/`screenshot.json` 动态断言截图版本。
- 验证：`node scripts/build-site.mjs`、`check-site.mjs`（12 页、452 内部链接、212 外部链接、0 warning）、`test-site.mjs`、Python 103 项、Ruff check/format、`cargo fmt`、Rust model/host/shell 测试与 `headless-smoke.mjs`（`ok:true`，`pageErrors:[]`）通过。
- 官网已部署 Cloudflare Pages（`938b99bd.litchi-download-docs.pages.dev`）；生产域名 `/zh/`、`/en/`、`/zh/mcp/`、`/en/mcp/`、`/zh/architecture/`、`/en/architecture/`、`/zh/macos/`、`/en/macos/`、`/zh/start/`、`/en/start/`、`/zh/platforms/`、`/en/platforms/` 均 HTTP 200，抽查页面与本地 `website/public` 逐字节一致，下载链接仍指向公开 v0.5.4。
- 当前全部代码与文档提交并推送至 `origin/main`；未打 tag、未发布新 Release、未改动已安装的本地开发版。

## 2027-01-01 · main 最新构建打包与安装（本地开发版）

- 从 `main`（`0eaf68f`）重新构建未签名 DMG：`desktop/dist-macos/collector-final-dmg/litchi-download-0.5.4-macos-arm64-unsigned-unnotarized.dmg`，38,233,188 bytes，SHA-256 `1ba27e1cb9712c8855e6aba7be4ec5dab024650fced6f363472e8e34edab055e`。
- `verify-macos-package.mjs` 11/11 通过，无残留核心进程；已备份旧应用至 `desktop/dist-macos/backups/0.5.4-local-20270101T140501Z/litchi-download.app`，并以 `ditto` 替换 `/Applications/litchi-download.app`，可执行文件与构建产物逐字节一致。
- 已启动应用并前台复核：显示「核心已连接 · v0.5.4」、批量采集输入区、资源库/采集看板/来源详情与下载标签页及空态提示。未签名、未公证，未打 tag、未改动公开 Release。

## 2027-01-02 · 抖音视频实测反馈与官网同步部署

- 业主反馈最新本地开发版抖音视频实测通过（2027-01-02，仅有限样本，不代表批量、其他作品或其他平台）；README 中英文、`docs/PROJECT-SUMMARY.md` 与官网中英文首页/平台页同步更新，移除“真实抖音下载未测”的旧表述，保留未验边界。
- 官网重建与检查：`node scripts/build-site.mjs`、`check-site.mjs`（12 页、452 内部链接、212 外部链接、0 warning）与 `test-site.mjs` 全部通过。
- 官网已部署 Cloudflare Pages（`76779aae.litchi-download-docs.pages.dev`）；生产域名 12 个中英文页面均 HTTP 200，抽查首页/平台/MCP 页与本地 `website/public` 逐字节一致，新实测文案已上线，下载与清单链接仍指向公开 v0.5.4（SHA-256 未变）。
- 当前 main 已提交并推送 `origin/main`；未打 tag、未改动公开 Release。

## 2027-01-02 · 抖音原视频跳转入口（本地开发版）

- 资源库行、采集看板卡片与来源详情对抖音来源新增「原视频」入口：优先使用解析得到的规范作品页链接，经新 IPC `open_douyin_video(url)` 在默认浏览器打开；非抖音来源不显示入口，打开失败在状态区显示中文提示。
- 宿主校验仅接受 HTTPS 抖音域名白名单（`douyin.com` / `www.douyin.com` / `m.douyin.com` / `v.douyin.com` / `www.iesdouyin.com` / `iesdouyin.com`）、默认端口、无凭据，经 `/usr/bin/open` 打开；拒绝任意 URL 与非抖音站点。生产宿主 IPC 由 8 个增至 9 个，README、SECURITY、架构/项目总结/Agent 接入文档与官网同步。
- 验证：Rust model 11 / host 2 + 回环集成 1 / shell 4 通过；Chrome 冒烟通过（资源行/看板/来源详情调用、错误态、非抖音隐藏，`pageErrors: []`）；隐藏原生 WKWebView 通过（`open_douyin_verified: true`）；站点构建、链接检查（0 warning）与反例测试通过。
- 最新未签名 DMG：`desktop/dist-macos/douyin-open-dmg/litchi-download-0.5.4-macos-arm64-unsigned-unnotarized.dmg`，SHA-256 `afcda272fbffe2770ae1e9467dd511761fa6822c23cb2d066538675287b13d0d`；`verify-macos-package.mjs` 11/11 通过，无残留核心。已备份并替换 `/Applications/litchi-download.app`（备份 `desktop/dist-macos/backups/0.5.4-local-20270102T010014Z/litchi-download.app`），可执行文件与构建产物一致并已启动。
- 官网已部署 Cloudflare Pages（`82afd174.litchi-download-docs.pages.dev`）；生产域名 12 个中英文页面 HTTP 200，抽查页面与本地 `website/public` 逐字节一致，下载/校验链接仍指向公开 v0.5.4。未打 tag、未改动公开 Release。
