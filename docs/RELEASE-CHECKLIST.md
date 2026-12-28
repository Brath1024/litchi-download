# 发布准备清单（P6 + 桌面端 + 安全加固修订 + 候选分支技术预览）

- 日期：2026-12-28
- 目标版本：`0.5.0`（`core/pyproject.toml`、`core/src/litchi_download/__init__.py`）
- 状态：**技术预览候选（候选分支 `preview/technical-preview-0.5.0` / 草稿 PR #1，GitHub Actions CI `test` + `desktop` 已通过；桌面端无头验证 + 隐藏窗口原生 WKWebView 真实 IPC 验证/短程采样，item 164 取消响应 10 轮 ≤300ms；安全加固修订已完成；未合并、未打 tag、未发布、未修改仓库设置、未修改 AIHOT、未弹窗）**。
- 假设：P6 仅准备发布文档与工作流文件；桌面端使用项目隔离的官方 Rust 工具链（不改全局、不用 sudo），页面用 Rust/WASM（`wasm-bindgen` + `web-sys`，未引 Leptos/TS），只通过固定回环桥接调用 Python 统一核心；CI 测试不访问任何第三方站点或媒体，但 GitHub Actions 运行时需通过 GitHub 拉取 Actions、通过 PyPI 安装固定版本依赖；Release 工作流不依赖官网 / Gitee 等站点外网。

## 1. 本轮交付物

| 项目 | 状态 | 说明 / 证据 |
|---|---|---|
| 双语 README | 完成 | `README.md`（中文）与 `README.en.md`（English）互链；明确已测 / 未测范围，不宣传全覆盖、原画或无水印；写明仅本机授权 HTTP 采集、不安装 CA |
| CLI / Agent 文档 | 完成核对 | `docs/agent-integration.md`、`skills/litchi-download/SKILL.md` 与 CLI 12 个子命令、MCP 11 个固定工具、默认输出目录 `~/Downloads/litchi-download`、REST 默认关闭 / 仅回环、AIHOT 默认 dry-run 一致；已补充平台覆盖与不支持项声明 |
| SECURITY.md | 新增 | 漏洞报告入口（GitHub 私密漏洞报告）、支持范围、安全边界、脱敏与流水线权限、非保护范围 |
| Apache-2.0 / NOTICE | 核对通过 | `LICENSE` 为标准 Apache License 2.0（200 行）；`NOTICE` 声明本项目 Apache-2.0 及上游 yt-dlp（The Unlicense）/ res-downloader（Apache-2.0）；GitHub API `license.spdx_id=Apache-2.0`；本轮未改 LICENSE / NOTICE |
| CI 工作流 | 新增，已在候选分支 GitHub Actions 通过 | `.github/workflows/ci.yml`：`contents: read`；Go 格式 / vet / test / build；Python 3.12 + 固定 `yt-dlp==2026.12.12` + `ruff==0.17.8`；ruff 检查、JSON 契约校验、60 个本机回环/防御性回归测试；安全加固修订新增 Linux `desktop` job（`cargo fmt --check`、model/host 单测与 loopback_core 集成、WASM 构建、生产壳与隐藏测试宿主编译检查 `--all-targets`）；不访问第三方站点；首跑记录见 §4 / §9（`495d5c8`，run `52209184533`，`test` + `desktop` 均成功） |
| Release 工作流 | 新增（未触发） | `.github/workflows/release.yml`：仅 `v*` tag 触发；先调用 CI 工作流并通过后才发布；`contents: write` 仅限 release job；版本 / tag 一致性校验；已存在 Release 幂等跳过；`--verify-tag`；无站点外网链接；当前无 tag、未触发 |
| 发布清单 | 新增 | 本文件 |
| 桌面端（`desktop/`） | 新增（无头验证 + 隐藏原生 WKWebView 验证通过） | Tauri 2.13.1 壳 + Rust/WASM 页面（`wasm-bindgen 0.2.131` + `web-sys`，不用 TS/React）；共享模型/受限宿主/生产仅 5 个类型化命令桥接；链接解析、格式选择、进度与队列取消、空态/错误、宿主分页 + 16 页缓存 + 虚拟列表；隐藏原生 WKWebView 测试宿主（不 show/focus）验证真实 IPC 与真实 Python 核心 + 合成媒体路径并采样；无 shell/fs/http 插件、仅回环固定核心、令牌宿主内脱敏、`core:default` capability、`withGlobalTauri=false`、严格 CSP；详见 `desktop/README.md` |
| 开发日志 / 架构 / 平台覆盖文档 | 更新 | 追加 P6 与桌面端记录；更新过期“未实现/不进入 P6/桌面 UI 未实现”表述；详见 `docs/DEVELOPMENT-LOG.md` |
| P0–P5 成果 | 保留并提交 | 已随候选分支提交并推送（`c66b8e0`、`495d5c8` 及后续文档提交）；历史未提交阶段记录见 §7 / §8 / §9 |

## 2. 无头实测记录（2026-12-28，本机）

| 检查 | 命令 / 方法 | 结果 |
|---|---|---|
| Python 回归 | `cd core && PATH="$HOME/.local/bin:$PATH" PYTHONPATH=src .venv/bin/python -m unittest discover -s tests` | 安全加固后 `Ran 60 tests in 18.187–19.400s`（3 次重复均 `OK`；原 P6 记录为 `48 tests in 16.883s`，安全加固轮为 56）；输出含 1 条既有 P3 sniff 子进程回收时序 `ResourceWarning: subprocess ... is still running`，不影响通过；全部使用本机回环 fixture / 合成媒体 |
| Go 格式 / vet / test / build | `cd capture && gofmt -l . && go vet ./... && go test -count=1 ./... && go build -o bin/litchi-capture ./cmd/litchi-capture && ./bin/litchi-capture --version` | `gofmt` 无输出；`go vet` 通过；`ok ... 0.326s`；构建成功；版本 `0.3.0` |
| 全新离线安装冒烟 | 临时目录 `uv venv --offline --python 3.12` + `uv pip install --offline 'yt-dlp==2026.12.12'`（从本机 uv 缓存），运行 `litchi_download version/capabilities/aihot push --dry-run` | `version=0.5.0`；`stage=P5-aihot-push`、`http=disabled`、`aihot_push=available/dry-run`；dry-run `status=dry_run`、`batchCount=1`、`requestsAttempted=0`；临时目录已清理 |
| 格式 / 静态检查 | `uvx --offline ruff@0.17.8 check core/src core/tests core/plugins`；`uvx --offline ruff@0.17.8 format --check ...` | `All checks passed!`；`25 files already formatted` |
| JSON 契约与数据 | Python `json.loads` 校验 `contracts/*.json`（4）与 `data/*.json`（2） | 6 个 JSON 全部有效 |
| MCP 工具清单 | 真实 stdio `tools/list` | 11 个工具：`cancel_job/download/health/job_status/list_formats/platform_matrix/push_to_aihot/resolve_url/sniff_list/sniff_start/sniff_stop`；全部 `additionalProperties: false` |
| 工作流静态检查 | Ruby YAML 解析 + 断言 | 两个 YAML 合法；CI 顶层 `contents: read`；Release 顶层 `contents: read`、release job 仅 `contents: write`；release `needs: ci`；`v*` tag 触发；CI 含 `workflow_call`；无 `pull_request_target` / `write-all`；无 `http(s)://` 外链；含 `gh release view` 幂等、`--verify-tag`、版本 tag 匹配检查 |
| 文档声明检查 | 对公开文档 grep `全覆盖|全平台|无水印|去水印|原画|一键下载|万能下载|full coverage|watermark-free` | 仅命中“不提供/不承诺”否定声明本身，无正面过度宣传 |
| 文档本地链接 | 解析 `README.md` / `README.en.md` 相对链接并检查存在性 | 16 条链接全部有效（含本文件） |
| 敏感文件 / 密钥扫描 | 查找 `.env*`、`*cookie*`、`*.pem`、`*.key`、`*.p12`、`id_rsa*`；grep 常见 token / 私钥 / Bearer 模式 | 0 个敏感文件；0 个密钥模式命中 |
| 忽略规则 | `git check-ignore -v` 抽查 `core/.venv`、`capture/bin`、`__pycache__`、`.ruff_cache`、`desktop/.toolchain`、`desktop/target`、`desktop/ui/dist`、`desktop/src-tauri/gen` | 全部由 `.gitignore` / `desktop/.gitignore` 忽略 |
| 许可清单 | 检查项目 LICENSE / NOTICE、yt-dlp 安装元数据 `licenses/LICENSE`、`go list -m all` | 项目 Apache-2.0；yt-dlp `2026.12.12` 安装包含 Unlicense 文本；res-downloader Apache-2.0 仅只读参考、无代码复用；Go 模块无第三方依赖（`go list -m all` 仅本模块）；Python 运行时为标准库 + 固定 `yt-dlp`，ruff 仅 CI/开发工具 |
| 桌面 Rust 工具链 | 初始确认 `rustc`/`cargo` 不存在；从 `static.rust-lang.org` 下载官方 `rustup-init` 并校验 SHA-256；`RUSTUP_HOME`/`CARGO_HOME` 指向 `desktop/.toolchain/`；安装 `wasm32-unknown-unknown`；`wasm-bindgen` CLI 0.2.131 取自官方 GitHub Release | rustc/cargo `1.101.0`；target `aarch64-apple-darwin` + `wasm32-unknown-unknown`；无全局修改、无 sudo |
| 桌面单测与端到端 | `cargo test -p litchi-desktop-model -p litchi-desktop-host`；`cargo test -p litchi-desktop-host --test loopback_core -- --nocapture`（PATH 含 `$HOME/.local/bin`） | model 5 + host 2 通过；`loopback_core` 通过：真实 `python -m litchi_download serve --enable --allow-network --port 0` + ffmpeg 合成 `clip.mp4` 本机回环 fixture（安全加固后桌面合法流程显式开启 URL 网络入口），覆盖健康检查、错误令牌、解析、格式选择、下载 manifest/文件字节、慢源进度、取消/幂等/`not_found`、分页 |
| 桌面 WASM/Tauri 无头构建 | `./scripts/build-ui.sh`；`cargo build -p litchi-desktop-shell`；`cargo build --release --bin litchi-desktop` | `ui/dist/app_bg.wasm` 283 KB、`app.js` 33 KB；debug `litchi-desktop` 31 MB、测试宿主 `webview-headless` 32 MB；release `target/release/litchi-desktop` 6.0 MB（arm64 Mach-O）；`cargo fmt --all -- --check` 通过；未显示可见窗口 |
| 隐藏原生 WKWebView 真实路径（item 164 修复后） | `LITCHI_WEBVIEW_FULL_RUNS=10 node scripts/webview-headless-verify.mjs`（同一隐藏宿主/真实核心/fixture；`startup` 3 次 + `full` 10 次） | 10/10 `ok:true`：WASM 加载 + 真实 IPC 健康；空输入/`ftp://`/404 错误态（`download_failed` → 「解析/下载失败」）；解析 `clip` 格式 `["", "mp4"]`；选 `mp4` 真实下载 10/10（159–306ms，manifest 1 文件）；`slow.mp4` 进度 + 取消终态 10/10、重复取消 10/10 返回 `canceled`；10k 队列顶部 11 行、滚动 15 行 0 占位 |
| item 164 取消响应修复与 10 轮采样 | `core/src/litchi_download/downloader.py` 固定 `buffersize=8192`、`noresizebuffer=True`；测试宿主拆分 IPC/核心真实终态/宿主缓存/DOM | 基线 3 轮：IPC 1.2–1.4ms（返回 `running` 非终态）→核心真实终态 690–701ms→宿主缓存 48–84ms→DOM 71–105ms，总 845–852ms；修复后 10 轮：点击→DOM **101–247ms**（p50 119 / p95 247，样本 [119,125,123,126,118,116,109,247,102,101]），核心终态 17.2–72.6ms，IPC 0.59–1.38ms 均返回 `running`；最慢 247ms 为核心 51.5+宿主缓存 102.7+DOM 92.8ms 尾部叠加；**≤300ms 目标达成（隐藏短程）**；服务端完全停滞取消未测 |
| 隐藏原生 WebView 短程性能采样（修复后 10 轮） | 同上（原始样本在脚本输出；见 `desktop/README.md` 表） | 启动 startup-only 481.8–527.7ms（p50 491.5）；full 轮内 434–777ms；下载 159–306ms（p50 196）；IPC `core_health` 200 次 p50 3/p95 5/max 13ms；进度刷新 124–350ms；分页加载 50 次 7–15ms（p50 9/p95 14）；同步滚动处理 100 次 0–2ms；主进程 RSS ready 98.3–105.9MB、10k 后 112.3–127.4MB（**不含 WebKit XPC**）；**rAF 10 轮 0 帧被隐藏视图挂起，真实帧时间未测，不用 Chrome 替代** |
| 前次并行 Python 波动复查 | 2 次 Python 48 回归与隐藏 WebView 并行（`FULL_RUNS=3/5`）+ 独立回归 | 独立 `48 OK 17.621s`；并行 trial1/trial2 均 `48 OK 18.109s/18.205s` + WebView `ok:true`；**未复现上轮 1 次失败，标为间歇未定位**（当时未保留失败用例名，不做无证据归因） |
| 打包配置与产物核对 | 检查 `src-tauri/tauri.conf.json`、`icons/`、`target/`、Cargo 依赖、签名配置 | `bundle.active=false`、`targets=all`、`icon=[]`；仅 `icons/icon.png`（460B），无 `.icns`/`.ico`；无 `.app`/`.dmg`/`.pkg`/`.msi`/`.deb`；无签名/公证/entitlements/更新配置；无 `tauri-plugin-*`；release 可执行文件 6.0MB；未签名、未打包发布 |
| 桌面无头 Chrome 冒烟（mock IPC） | `node scripts/headless-smoke.mjs`（Chrome headless=new，加载真实 `ui/dist` + 严格 CSP；mock 仅替换 `__TAURI_INTERNALS__.invoke`） | 初始空态、空输入/非法协议/解析失败错误态、解析成功（标题/格式选项：默认 + 137/140）、提交 `format=140`、进度 42%、取消→已取消、失败/已完成（manifest 1 文件）/已取消终态、队列错误与恢复、10k 队列全部通过，无页面错误 |
| 桌面长队列性能证据 | 同上 + `cargo test -p litchi-desktop-model --release perf_ -- --nocapture` | 浏览器 DOM：10k 顶部仅 11 行、spacer `640000px`；滚动至索引 5000 仅 15 行（4996–5010）、无占位、耗时约 11.3ms；点击取消到 mock 行更新约 5ms；release 模型：`virtual_window` p95 42ns（20k 采样）、10k JSON 序列化 4.26ms/反序列化 5.12ms（3.1MB）、100 页填充 3.51ms、10k 滚动窗口访问 1.43ms。**均为 mock/模型/无头数据，非真实 Tauri §5.4 验收指标** |
| Git 工作树 | `git rev-parse HEAD origin/main`、`git diff --check`、`git status` | 该阶段：分支 `main`，HEAD `7fe05c4` = `origin/main`，当时未提交；后续已提交并推送候选分支 `preview/technical-preview-0.5.0`（草稿 PR #1，见 §9）；`git diff --check` 通过；`litchi-aihot git status --short` 0 行 |

## 3. GitHub 目标只读核验（未修改任何设置，未读取 token）

| 项目 | 只读结果 |
|---|---|
| 仓库 | `Brath1024/litchi-download`（`git remote origin` SSH） |
| 可见性 / 状态 | `public`、未归档、默认分支 `main`、`license=Apache-2.0` |
| 当前账号权限 | `admin/maintain/push/triage/pull = true` |
| Actions | `enabled=true`、`allowed_actions=all`、`sha_pinning_required=false` |
| 分支保护 | `GET /branches/main/protection` 返回 404 `Branch not protected` |
| 远端 Release / tag / workflow | 无 Release、无 tag、远端 `.github/workflows` 不存在（404） |
| 本地同步状态 | `main` 与 `origin/main` 同为 `7fe05c4`（仅骨架初始提交） |

## 4. 工作流说明

### CI（`.github/workflows/ci.yml`）

- 触发：`push` 到 `main`、`pull_request`、`workflow_dispatch`、`workflow_call`（供 Release 复用）。
- 权限：顶层 `contents: read`，无其他权限。
- 步骤：checkout（`persist-credentials: false`）→ setup-go（读取 `capture/go.mod` 的 1.22，禁用缓存）→ setup-python 3.12 → 确保 `ffmpeg`/`ffprobe` 可用（缺失时 apt 安装）→ Go `gofmt`/`go vet`/`go test -count=1`/`go build` → 安装固定版本 `yt-dlp==2026.12.12` 与 `ruff==0.17.8` → ruff check/format → 校验 JSON 契约与数据 → 运行 Python 回归（`LITCHI_CAPTURE_BIN` 指向刚构建的 Go 二进制，全部回环 fixture，不访问第三方站点）。
- 首跑记录：`c66b8e0` 的 run `52207452117` 因 Go 1.22.12 与本地 Go 1.27.5 的 `gofmt` 对多行 return 字面量缩进差异在 `test` job 失败；`495d5c8` 改为中间变量后，run `52209184533`（pull_request）的 `test` 与 `desktop` 均成功。Release 工作流尚未触发。

### Release（`.github/workflows/release.yml`）

- 触发：仅推送 `v*` tag；`concurrency` 按 ref 串行且不取消进行中任务。
- 权限：顶层 `contents: read`；`ci` job 复用 `ci.yml` 并保持 `contents: read`；`release` job 仅在 `needs: ci` 通过后运行，单独提升为 `contents: write`。
- 幂等与校验：checkout `fetch-depth: 0` + Python 3.12（读取 `tomllib`）；校验 `core/pyproject.toml` 版本 = `__init__.py` 版本 = tag `v<version>`；确认 tag 存在；若 `gh release view <tag>` 已存在则跳过并成功退出；否则 `gh release create <tag> --verify-tag`。
- 说明：只创建源代码 Release（GitHub 自动源码包），不附带未验证的二进制或安装包，不引用官网 / Gitee 外链，不使用额外 secrets（仅 `github.token`）。当前**尚未触发**（无 `v*` tag）。

## 5. 尚未交付的缺口与建议补齐顺序

| 顺序 | 缺口 | 现状 | 建议补齐路径 |
|---|---|---|---|
| 1 | 抖音图文 / 多图 note 与真实短链在线跳转 | note 仅返回 `unsupported_note`（未探测页面、未调用接口）；短链仅离线 fixtures / robots 门禁；真实媒体 CDN 未提取 | 先确认平台允许匿名自动化的公开来源与 ToS；在合规前提下补齐短链在线只读 `Location` 验证（安全跳转限制保持）；note 仍无合规来源则维持明确拒绝，不做未授权接口；不绕过风控 / 验证码 |
| 2 | 快手与第三方平台真实覆盖 | 快手不支持（无 extractor，仅方案记录）；其余 14 平台仅只读登记 + 2026-12-27 匿名探测快照，未运行 extractor/未下载媒体；5 平台 robots 拒绝 | 快手先评审“自有 / 明确授权源”方案（不引入代理、TLS 截获、CA 或系统代理）；其余平台在 robots/ToS 允许且获授权样本上逐个实测 extractor 与解析/下载，更新 `docs/platform-coverage.md`；不允许的保持如实标注，不宣传全覆盖 |
| 3 | 桌面前台窗口 / 真实帧时间 / 长时稳定性 / 打包 | Tauri 2 壳 + Rust/WASM 页面已实现；隐藏原生 WKWebView 测试宿主验证真实 IPC/加载/解析/格式/下载/取消/错误/10k 虚拟列表并完成短程采样；item 164 取消响应已修复（固定 8KB 读缓冲），10 轮点击→DOM 101–247ms（p50 119 / p95 247 ≤300ms；基线 845–852ms）；model/host/真实核心集成/Chrome 冒烟/格式/Go/Python 回归通过；前次并行 Python 失败 2 次并行复跑未复现（间歇未定位）。**未显示可见窗口**；隐藏视图 rAF 被挂起（真实帧时间未测）；4 小时/50,000 事件、5 分钟空闲内存/CPU、WebKit XPC 内存、服务端完全停滞取消未测；`bundle.active=false`、图标仅 icon.png、无 `.app`/`.dmg`、无签名/公证；仅 release 可执行文件 6.0MB | 经业主批准做一次受控前台可见窗口验收与固定机器长时采样（真实帧时间、空闲 CPU/内存、4h/50k、XPC 内存、停滞服务端取消、高速吞吐影响）；补齐 bundle 图标/配置后按需打包与签名（本轮不做签名发布）；CI 的 Linux 桌面 job 已在候选分支通过（fmt、model/host + loopback 集成、WASM 构建、壳编译检查；macOS 隐藏 WKWebView 与打包不在 CI 内）；当前页面实现为 `wasm-bindgen/web-sys`（非 Leptos CSR），如需要组件生态再评审迁移 |
| 4 | 发布执行与供应链加固 | CI 已在候选分支通过（`495d5c8`，run `52209184533`）；Release 工作流未触发；无 tag / Release / 打包产物；Actions 按主版本标签引用；分支未保护 | 总监 / 业主复核后：将候选分支 / 草稿 PR #1 合入 `main`（或另行决定），打 `v0.5.0` tag 触发 Release 并验证幂等；再按需批准分支保护、Actions 固定到提交 SHA、以及是否打包 Go/Python 产物；在此之前不合并、不发布 |

## 6. 仍需注意 / 未验证

1. CI 工作流已在候选分支 GitHub Actions 实际运行通过（`495d5c8`，run `52209184533`，`test` + `desktop`）；Release 工作流的 YAML 与权限/触发/幂等逻辑仅做静态检查，且尚未触发（无 `v*` tag）。候选分支首跑暴露的 Go 1.22.12 `gofmt` 差异已修复。
2. 测试不访问第三方站点，但工作流本身依赖 GitHub Actions 拉取与 PyPI 固定版本安装（非第三方媒体站点外网）。
3. 既有未验证项保持：真实平台 extractor / 采集、抖音 note / 真实短链 / CDN、快手、真实 AIHOT 写入、Linux/Windows 运行、ffmpeg 4.4 与 ffprobe N-128812 版本差异；AIHOT 队列并发写已用独占锁拒绝（单机 POSIX advisory lock），但多机/NFS/Windows 锁语义与高并发竞争未验证。
4. 桌面端未验证项：隐藏原生 WKWebView 已真实验证 IPC/页面加载/交互并采样，item 164 取消隐藏短程 10 轮 101–247ms ≤300ms；但**未显示可见/前台窗口**（生产 setup 的 show/focus 未目视验证，输入法/无障碍/前台渲染未测）；隐藏视图 rAF 挂起 → 真实帧时间未测，未用 Chrome 替代；4 小时/50,000 事件、空闲 5 分钟内存/CPU、WebKit XPC 内存、服务端完全停滞无数据时的协作取消、固定 8KB 读缓冲对高速大文件吞吐影响未测；`bundle.active=false`、图标不完整、无 `.app`/`.dmg`/签名/公证、Windows/Linux 未验证；无头 Chrome 冒烟仅 mock IPC 辅助回归。
5. 前次 Python 并行波动：上轮“Python 48 + 隐藏 WebView”并行曾 1 次失败（未保留失败用例名）；本轮 2 次并行复跑均 Python 48 OK + WebView ok，独立回归也 OK，**未复现，标为间歇未定位**，后续再出现需保留失败用例名与完整输出。
6. 当前位于候选分支 `preview/technical-preview-0.5.0` / 草稿 PR #1；**未合并、未打 tag、未发布、未修改仓库设置、未修改 AIHOT、未弹窗**，等待总监 / 业主复核。详见 §9。
7. 安全加固修订（2026-12-28 续）：CI 新增桌面 job 已在候选分支 GitHub Actions 实际运行通过（Linux runner）；真实平台仍未验证。详见 §7 与 §9。

## 7. 安全加固修订（2026-12-28 续，交回独立复审）

本轮为防御性加固与回归，不制作利用、不探测外部目标、不访问真实平台；**未提交、未推送、未打 tag、未发布、未改 AIHOT、未弹窗**，既有 P0–P6 未提交成果保留。

### 7.1 改动清单

| 项目 | 改动 | 回归 / 证据 |
|---|---|---|
| MCP AIHOT | `push_to_aihot` 强制仅 dry-run；`dryRun=false` 返回 `aihot_dry_run_only` 且不读环境/不写队列/不联网；显式 CLI `aihot push --send` 人工路径保留 | `test_aihot.py`：MCP `dryRun=false` 被拒且测试 HTTP 服务请求数不增；`dryRun=true` 仍返回 `dry_run`；CLI `--send` 仍成功 |
| Agent 采集上游 | MCP `sniff_start` 无参数（schema 无属性），REST `POST /v1/sniff/start` 仅接受 `{}`；均只读 `LITCHI_CAPTURE_UPSTREAM` 回环 `http://host:port`，未配置返回 `capture_not_configured`；CLI `sniff start --upstream` 保留为人工路径 | `test_adapters.py`：MCP/REST 传 `upstream` 返回 `invalid_arguments`；未配置返回 `capture_not_configured`；配置回环 fixture 后 start/list/stop 通过 |
| Go 数据面 | 数据面要求 `Authorization: Bearer <会话令牌>`（常量时间比较）；校验 `Host` 为回环数据端口或配置上游 authority；`Origin` 缺省或回环数据源；保留 GET-only、固定上游、拒绝 CONNECT/路径穿越/非配置目标、不跟随重定向 | Go `TestServiceCaptureListDownloadStop` 与 `test_sniff.py`：无/错令牌 401、坏 Host 403 `host_not_allowed`、坏 Origin 403 `origin_not_allowed`；合法代理/源站请求与下载流程通过 |
| 状态目录与会话令牌 | 新增 `core/src/litchi_download/state.py`：默认按用户隔离（临时目录 `litchi-download-<uid>`，目录 `0700`、文件 `0600`）；`LITCHI_DOWNLOAD_STATE_DIR` 仅绝对路径，拒绝符号链接/非目录/非当前用户/相对路径；会话与队列文件 `O_NOFOLLOW` 读取、校验所有者与普通文件；`O_CREAT|O_EXCL|O_NOFOLLOW` 临时文件 + fsync + rename 原子写入；会话状态校验回环 `controlUrl`，拒绝令牌外送 | `test_sniff.py` / `test_aihot.py`：符号链接目录、相对路径、普通文件当目录、状态文件符号链接均被拒绝；目录 `0700`、文件 `0600` 断言 |
| AIHOT 队列并发 | 实推全程独占文件锁 `aihot-queue.lock`（POSIX `flock LOCK_EX|LOCK_NB`，Windows 有 `msvcrt` 回退但未测）；并发写返回 `queue_busy` 且不发请求/不改队列；dry-run 不取锁不写状态 | `test_aihot.py::test_queue_lock_rejects_concurrent_writer`：第二个持有者被拒、请求数 0、队列文件未创建 |
| Agent URL 出站边界 | 因 yt-dlp 对 URL/重定向/提取器的出站无法在应用层可靠约束，MCP/REST 的 `resolve_url`/`list_formats`/`download` 默认返回 `network_disabled`；仅 `mcp --allow-network` / `serve --allow-network` 显式开启（受信本机、受限测试与桌面合法流程）；不使用主机名黑名单等简单字符串过滤冒充出站约束；CLI 直接调用保留 | `test_adapters.py`：MCP/REST 默认均 403/错误 `network_disabled` 且 `health`/`capabilities` 标明默认关闭；显式开启后既有回环解析/格式/下载/取消回归通过；桌面 `loopback_core` 以 `--allow-network` 通过 |
| `.gitignore` | 根目录 `bin/` 误忽略 `desktop/src-tauri/src/bin/webview-headless.rs`，收窄为 `capture/bin/` | `git check-ignore` 确认原生测试宿主源码不再被忽略、`capture/bin/litchi-capture` 仍被忽略 |
| manifest 命名冲突 | 采集资源文件名保留 `manifest.json`（大小写不敏感），改回 `<id>.bin`；`build_manifest` 拒绝任何输出文件名为 `manifest.json` | `test_sniff.py::test_manifest_filename_is_reserved`、`test_resolver_downloader.py::test_manifest_rejects_output_named_manifest_json` |
| 过期双语 / 发布状态 | 更新 `README.md` / `README.en.md`、`SECURITY.md`、`docs/ARCHITECTURE.md`、`docs/agent-integration.md`、`docs/aihot-push.md`、`docs/platform-coverage.md`、`skills/litchi-download/SKILL.md`、`desktop/README.md`、`docs/RELEASE-CHECKLIST.md`；`release.yml` 发布说明去掉“无桌面 UI”过期表述 | 文档本地链接复检；测试数/工具能力描述与实际一致（60 个 Python 测试、11 个工具） |
| 可移植路径 | 移除 `desktop/crates/host/tests/loopback_core.rs`、`desktop/scripts/webview-headless-verify.mjs`、`desktop/README.md`、`docs/platform-coverage.md`、`docs/RELEASE-CHECKLIST.md`、`docs/DEVELOPMENT-LOG.md` 中的个人绝对路径硬编码，改用 `$HOME` / PATH | 全仓源码/文档个人绝对路径扫描 0 命中（构建产物除外） |
| 桌面 CI 覆盖 | `ci.yml` 新增 Linux `desktop` job：安装 Tauri 系统依赖与 ffmpeg、安装 `yt-dlp==2026.12.12`、Rust stable + wasm32 + rustfmt、`cargo fmt --check`、model/host 单测与 `loopback_core` 真实核心集成、WASM 构建、`cargo check -p litchi-desktop-shell --all-targets`（含生产壳与隐藏测试宿主） | 已在候选分支 GitHub Actions 实际运行通过（run `52209184533`，`495d5c8`）；macOS 隐藏 WKWebView 与打包不在 CI 内 |

### 7.2 本机实测记录（2026-12-28，仅自有 fixture）

| 检查 | 命令 | 结果 |
|---|---|---|
| Python 回归 | `cd core && PATH="$HOME/.local/bin:$PATH" LITCHI_CAPTURE_BIN="$PWD/../capture/bin/litchi-capture" PYTHONPATH=src .venv/bin/python -m unittest discover -s tests` | `Ran 60 tests in 18.187–19.400s`（3 次重复均 `OK`，详见 §8；§7 当时为 56）；含 1 条既有 sniff 子进程回收时序 ResourceWarning，不影响通过；仅本机回环 fixture / 合成媒体 |
| Go 格式 / vet / test / build | `cd capture && gofmt -l . && go vet ./... && go test -count=1 ./... && go build -o bin/litchi-capture ./cmd/litchi-capture && ./bin/litchi-capture --version` | `gofmt` 无输出；`go vet` 通过；`go test` OK（~0.4s）；构建成功；版本 `0.3.0` |
| 桌面格式 / model / host 集成 | `cd desktop && source scripts/rust-env.sh && cargo fmt --all -- --check && LITCHI_CORE_PYTHON="$PWD/../core/.venv/bin/python" PATH="$HOME/.local/bin:$PATH" cargo test -p litchi-desktop-model -p litchi-desktop-host` | `cargo fmt --check` 通过；model 5 测试通过；`loopback_core` 真实核心 REST（`serve --enable --allow-network --port 0`）+ ffmpeg 合成 `clip.mp4` 通过 |
| 静态 / 契约 / 文档 | `uvx --offline ruff@0.17.8 check core/src core/tests core/plugins` 与 `format --check`；`json.loads` 校验 4 个契约 + 2 个数据 JSON；Ruby YAML 解析两个工作流；文档本地相对链接检查；`node --check` 两个桌面脚本；`git diff --check` | ruff `All checks passed!`、`26 files already formatted`；6 个 JSON 有效；两个 YAML 合法；本地相对链接 0 断链；Node 语法通过；`git diff --check` 通过；个人绝对路径扫描 0 命中（构建产物除外） |
| 桌面编译检查（本机 macOS） | `cd desktop && source scripts/rust-env.sh && cargo build -p litchi-desktop-ui --target wasm32-unknown-unknown --release && cargo check -p litchi-desktop-shell --all-targets` | WASM release 构建通过；生产壳与隐藏测试宿主 `--all-targets` 编译检查通过；Linux CI 依赖未在本机验证 |

### 7.3 风险与尚未验证项

1. **真实平台仍全部未验证**：未运行任何第三方 extractor/采集、未下载第三方媒体；MCP/REST URL 网络默认禁用是为了在无法可靠约束 yt-dlp 出站时的保守默认，不是平台覆盖能力。
2. **CI 桌面 job 已实跑**：Linux runner 上的 `libwebkit2gtk-4.1-dev` 等系统依赖、`loopback_core` 集成、WASM 构建与 `cargo check -p litchi-desktop-shell --all-targets`（含 `webview-headless.rs` 编译）已在候选分支 GitHub Actions 通过（run `52209184533`）；macOS 隐藏 WKWebView 与打包未纳入 CI，Windows 未覆盖。
3. **状态目录与锁边界**：符号链接/相对路径/所有者校验在本机 POSIX 验证；未验证 Windows（`msvcrt` 分支）、Windows ACL/重解析点、NFS/多机锁语义与高并发竞争；目录内有同进程其他用户（已排除非本人）之外的同账号恶意进程仍属同账号信任边界。
4. **Agent 网络开启后的边界**：显式 `--allow-network` 后 yt-dlp 仍可访问任意 http/https 目标（含内网），该开关面向受信本机/桌面流程，不是沙箱；MCP/REST 未做目的地址白名单（按任务要求不以字符串过滤替代）。
5. **Go 数据面 Host 兼容性**：Host 仅允许回环数据端口或配置上游 authority；不兼容要求其它 Host 的代理客户端（例如自定义 `--proxy-header Host`），属于有意收紧；未做真实浏览器/代理客户端矩阵验证。
6. **既有未验证项保持**：可见前台桌面窗口、真实 rAF 帧时间、长时稳定性、打包签名、真实 AIHOT 写入、抖音 note/真实短链/CDN、快手、Linux/Windows 运行与 ffmpeg/ffprobe 版本差异。

### 7.4 交付状态

- 当时未提交、未推送（后续已提交并推送候选分支，见 §9）；当前未合并、未打 tag、未发布、未修改仓库设置、未修改 AIHOT、未弹窗。
- 当时工作流文件仅做静态 YAML 检查；后续候选分支 GitHub Actions 首跑记录见 §4 / §9。所有测试只使用仓库自有回环 fixture / 合成媒体。


## 8. 独立复审两项修复（2026-12-28 续，交回总监）

仅修独立复审提出的两项，未变更任何外部契约（`contracts/*.json` 未改），保留其它改动；未弹窗、未改 AIHOT、未提交、未推送、未打 tag、未发布。

### 8.1 修复内容

| 项目 | 修复 | 回归 |
|---|---|---|
| manifest.json 大小写变体保护 | `manifest.py` 新增 `MANIFEST_FILENAME` 常量；`build_manifest` 对每个输出文件按 `relative.as_posix().casefold() == "manifest.json"` 拒绝（覆盖 `Manifest.json` / `MANIFEST.JSON` / 混合大小写）；`write_manifest` 写前扫描输出目录，若存在非精确名但 casefold 相等的条目（如媒体 `Manifest.json`）则拒绝，避免在大小写不敏感文件系统覆盖媒体；精确 `manifest.json` 仍可正常覆盖自身清单 | 新增不依赖 ffmpeg/ffprobe 的离线 `ManifestGuardTest`（3 个用例）：4 种大小写变体均被 `build_manifest` 拒绝且媒体字节不变；`write_manifest` 拒绝既有 `Manifest.json` 并保持媒体内容；精确 `manifest.json` 正常写入 |
| REST 原始 socket 用例按协议读完整响应 | `test_adapters.py` 新增 `_read_http_response`：循环读到头部结束，解析 `Content-Length` 并读满完整 body（无该头则读到连接关闭），不靠单次 `recv(4096)`；原始 socket Host 用例保留原 403/`host_not_allowed` 断言并新增 HTTP 版本前缀、`Content-Length` 与响应体一致性、JSON 错误码断言，未放宽 | 同文件新增 `RawSocketResponseTest`：本地回环分段响应服务 + 限制单次 recv 13 字节的 `_FragmentedSocket`，断言服务端分 4 段发送、客户端 `recv_calls > 1`、重组结果与完整响应逐字节相等 |

### 8.2 重复验证记录（仅本机回环 fixture）

| 检查 | 次数 | 结果 |
|---|---|---|
| 相关用例：`ManifestGuardTest` + `RawSocketResponseTest` + `RestServerTest.test_openapi_auth_contract_and_boundaries` | 3 次（5 tests/次，共 15 次用例执行） | 3/3 `OK`：1.471s / 1.472s / 1.482s |
| 全量 Python 回归：`unittest discover -s tests` | 3 次（60 tests/次，共 180 次用例执行） | 3/3 `OK`：19.400s / 18.230s / 18.187s；含既有 1 条 sniff ResourceWarning |
| 静态检查 | 1 次 | `ruff check` → `All checks passed!`；`ruff format --check` → `26 files already formatted` |
| 其它 | 1 次 | `go test -count=1 ./...`、桌面 `cargo test -p litchi-desktop-model -p litchi-desktop-host` 仍通过；`git diff --check` 通过 |

### 8.3 风险与未验证

1. 大小写冲突测试在 macOS 默认大小写不敏感卷与 Linux 大小写敏感逻辑上均可运行；未在 Windows 文件系统上实跑，但保护逻辑不依赖文件系统大小写行为（均按 casefold 比较）。
2. `_read_http_response` 按 `Content-Length` 或连接关闭读取；REST 服务器不使用 `Transfer-Encoding: chunked`，未为该测试辅助函数补 chunked 分支。
3. 真实平台、桌面可见窗口/帧时间/长时稳定性、打包签名等既有未验证项保持不变；CI GitHub Actions 首跑已通过（见 §4 / §9），Release 工作流未触发。

## 9. 候选分支推送、CI 首跑与 README 中英打磨（2026-12-28 续）

### 9.1 候选分支与 CI

- 候选分支：`preview/technical-preview-0.5.0`，草稿 PR #1（`Brath1024/litchi-download`，OPEN / draft，**未合并**）。
- `c66b8e0` 首次 CI（run `52207452117`）在 `test` job 的 Go 格式检查失败：Go 1.22.12 与本地 Go 1.27.5 的 `gofmt` 对 `capture/cmd/litchi-capture/main.go` `snapshot()` 多行 return 复合字面量缩进不同。`495d5c8` 改为中间变量赋值后两版本 `gofmt -l` 均无输出，run `52209184533`（pull_request）的 `test` 与 `desktop` 均成功。
- Release 工作流仅由 `v*` tag 触发，当前无 tag、**未触发**；无 GitHub Release、无预编译二进制或桌面安装包；未修改仓库设置。

### 9.2 README 双语打磨与文档同步

- `README.md` / `README.en.md` 重写为一致结构：首屏一句话价值与技术预览定位（0.5.0 仅源码、候选分支/草稿 PR #1、未合并/未发布、真实平台与桌面前台未测）；最短可复制安装；**仅本机合成媒体的 quickstart**（ffmpeg 生成 1 秒视频 + `127.0.0.1` 回环 HTTP 服务 + CLI resolve/download 产出 manifest）；架构图（文本框图）；Agent 接入（CLI / stdio MCP / 回环 REST + OpenAPI / AIHOT）与桌面端说明；已验证/未验证矩阵；安全限制；文档索引与许可。不承诺全平台覆盖、原画/无损、无水印或绕过保护；不放置任何截图或夸大性能。
- 同步关键文档的过时状态：`SECURITY.md`（候选分支/草稿 PR、CI 已运行通过、Release 未触发）、`docs/ARCHITECTURE.md`（阶段与 §7/§9 状态）、`docs/platform-coverage.md`（§7.3 的 CI 状态）、`desktop/README.md`（状态与 Linux 桌面 job 已通过）；本清单状态、工作流记录与 §5 缺口状态已更新；历史阶段记录保留并标注时间点。`docs/DEVELOPMENT-LOG.md` 追加本轮记录。
- 未改动代码、测试、契约、工作流文件、`LICENSE` / `NOTICE`、AIHOT；仅文档变更。

### 9.3 本轮复验（干净环境 + 本机全量回归）

| 检查 | 命令 / 方法 | 结果 |
|---|---|---|
| 干净环境 README 命令 | `mktemp` 临时目录，仅复制 `git ls-files` 列出的工作树文件（无 `.venv`、`capture/bin`、缓存）；自动提取 README 的 3 个 bash 代码块并校验中英命令（忽略注释）一致后按顺序执行 | 安装：CPython 3.12.16 + `yt-dlp==2026.12.12`，`version` 输出 `0.5.0`，`health` 正常，`platforms --json` 15 个；quickstart：合成 `clip.mp4` 经回环 resolve 为 `generic/mp4`，download 成功并产出 `clip [clip].mp4` + `manifest.json`（SHA-256）；回归：`go vet`/`go test`/`go build` 通过（二进制 `0.3.0`），Python `Ran 60 tests in 19.833s`、`OK`；临时目录已清理 |
| Go 全量回归 | `cd capture && test -z "$(gofmt -l .)" && go vet ./... && go test -count=1 ./... && go build -o bin/litchi-capture ./cmd/litchi-capture && ./bin/litchi-capture --version` | gofmt 无输出、vet 通过、`ok ... 0.426s`、构建成功、版本 `0.3.0` |
| Python 全量回归 | `cd core && LITCHI_CAPTURE_BIN="$PWD/../capture/bin/litchi-capture" PYTHONPATH=src .venv/bin/python -m unittest discover -s tests` | `Ran 60 tests in 18.253s`、`OK`（仅本机回环 fixture / 合成媒体；含既有 1 条 sniff 子进程回收时序 `ResourceWarning`，不影响通过） |
| 静态 / 契约 | `uvx --offline ruff@0.17.8 check/format --check`；JSON `json.loads`；Ruby YAML 解析；`git diff --check` | ruff `All checks passed!`、`26 files already formatted`；6 个 JSON、2 个 YAML 有效；`git diff --check` 无输出 |
| 桌面回归（macOS，隔离工具链） | `source scripts/rust-env.sh`（rustc 1.101.0）；`cargo fmt --all -- --check`；`cargo test -p litchi-desktop-model -p litchi-desktop-host`（`LITCHI_CORE_PYTHON=core/.venv/bin/python`）；`cargo build -p litchi-desktop-ui --target wasm32-unknown-unknown --release`；`cargo check -p litchi-desktop-shell --all-targets`；`./scripts/build-ui.sh`；`node scripts/headless-smoke.mjs`；`node scripts/webview-headless-verify.mjs` | fmt 通过；model 5 + host 2 + `loopback_core` 1 通过；WASM release 构建与壳 `--all-targets` 检查通过；`app_bg.wasm` 283K、`app.js` 33K；无头 Chrome 冒烟通过（10k 队列顶部 11 行/滚动 15 行、约 11ms）；隐藏窗口原生 WKWebView 真实 IPC 验证退出码 0（**未显示任何窗口**） |
| 文档链接与仓库扫描 | 检查全部 Markdown 本地相对链接；全仓个人绝对路径扫描；扫描 78 个跟踪文件中的敏感文件名、常见密钥模式与媒体/安装包产物 | 49 条本地链接 0 断链（外部链接 1 条：PR #1）；个人绝对路径 0 命中；78 个跟踪文件 0 命中（仅既有 `desktop/src-tauri/icons/icon.png` 460B）；改动文件均为 Markdown |

### 9.4 边界与交付状态

- 当前仅推送到现有候选分支 `preview/technical-preview-0.5.0`（草稿 PR #1），本次文档提交会由 PR #1 触发 CI 复跑；**未合并、未打 tag、未创建 Release、未修改仓库设置**；未弹窗、未写真实 AIHOT、未探测不允许的第三方站点或下载受保护/版权媒体。
- 真实第三方平台 extractor/采集、抖音图文 note 与真实短链、快手、桌面可见前台窗口/真实帧时间/长时稳定性、打包签名、真实 AIHOT 写入等既有未验证项保持不变；CI 的 `desktop` job 已在 Linux runner 验证编译/测试，但隐藏 WKWebView 与打包不在 CI 内，Windows 未覆盖。

## 10. 技术预览 macOS 安装包候选（2026-12-28，未签名/未发布/待总监合并）

- 工作区：隔离 worktree（分支 `Brath1024/release-installers`，基线 `main`/`origin/main` `84cd5b5` 主分支 CI 全绿；未修改其他 worktree）。工作树外本机构建产物在 gitignored `desktop/dist-macos/` 与 `desktop/.toolchain/`、`desktop/target/`、`desktop/.cache/`、`core/.venv/`。
- 目标：在保持安全发布前提的前提下，落实**可独立安装运行的最小 macOS 安装包候选**——不只是壳，而是捆绑 Python 核心运行时与固定 `yt-dlp==2026.12.12`，首启自动拉起仅回环核心；若缺签名/本机验收/安全发布前提则停在已验证候选，不发布残缺包。

### 10.1 变更清单

| 文件 | 变更 |
|---|---|
| `desktop/src-tauri/src/core_runtime.rs`（新增） | 当 `.app/Contents/MacOS/` 布局内存在捆绑运行时且未显式提供 `LITCHI_REST_TOKEN` 时：从 `/dev/urandom` 生成 64 hex 令牌，启动捆绑 `Resources/python/bin/python3 -B -s -m litchi_download serve --enable --allow-network --port 0`（仅 `127.0.0.1`、随机端口），清理 `LITCHI_AIHOT_*`/`LITCHI_CAPTURE_*`/`PYTHON*`/`VIRTUAL_ENV` 等环境并显式设置 `PYTHONPATH=Resources/core/src:Resources/site-packages`、`PYTHONNOUSERSITE=1`、`PYTHONDONTWRITEBYTECODE=1`、`LITCHI_REST_TOKEN`；15s 超时读取并严格校验 ready JSON（`event=ready`、`service=litchi-rest`、`host=127.0.0.1`、端口非 0）；`CoreSupervisor` 负责退出时 kill/wait；2 个 Rust 单测（布局检测、令牌/ready 校验） |
| `desktop/src-tauri/src/lib.rs` | `AppState` 集成捆绑启动（显式 `LITCHI_REST_TOKEN` 时保留原环境路径与错误语义；开发树无捆绑资源时保持原 `core_not_configured` 行为）；暴露 `supervisor()`/`core_client()`；`run()` 在事件循环返回后关闭捆绑核心 |
| `desktop/src-tauri/src/bin/webview-headless.rs` | 使用共享 `AppState`/`core_client` 与 `supervisor`，退出时清理捆绑核心；原有 `LITCHI_REST_TOKEN` 环境路径保持不变 |
| `desktop/scripts/build-macos-installer.sh`（新增） | 校验四个版本字段一致；构建 WASM 页面与 release `litchi-desktop`/`webview-headless`；组装 `.app`（Info.plist、release 壳、裁剪 CPython 3.12.16、yt-dlp 2026.12.12、core/plugins/contracts、许可证）；复制随包许可证与生成 `Rust-dependencies.txt`；`pkgbuild --install-location /` 生成 `litchi-download-0.5.0-macos-arm64-unsigned-candidate.pkg` 与 `SHA256SUMS.txt` |
| `desktop/scripts/verify-macos-package.mjs`（新增） | 隔离临时目录 `pkgutil --expand-full` 解包；检查 Info.plist/arm64/minos/捆绑布局/签名/Gatekeeper；将隐藏测试宿主复制进临时 `.app/Contents/MacOS` 以同布局自动启动，`PATH=/usr/bin:/bin`、临时 HOME/TMPDIR/输出/状态目录、仅回环合成 fixture，验证首启健康/解析/下载/取消/错误/manifest SHA-256/无残留进程；**从不显示窗口、不安装到 /Applications** |
| `NOTICE` | 增加捆绑组件声明（CPython 3.12.16 PSF-2.0、yt-dlp 2026.12.12 Unlicense、Rust 依赖清单与许可证位置、ffmpeg/ffprobe 未捆绑） |
| `desktop/.gitignore`、`desktop/README.md` | 忽略 `dist-macos/`、`.cache/`；记录候选内容、支持范围、签名/公证状态、验证证据、限制与发布前置条件 |
| `docs/RELEASE-CHECKLIST.md`、`docs/DEVELOPMENT-LOG.md`、`README.md`、`README.en.md` | 发布/开发记录与本轮状态同步（仅文档） |

### 10.2 本机验证证据（2026-12-28，Apple Silicon / macOS 27.3，arm64）

| 检查 | 命令 / 方法 | 结果 |
|---|---|---|
| 安装包构建 | `./desktop/scripts/build-macos-installer.sh` | `dist-macos/litchi-download-0.5.0-macos-arm64-unsigned-candidate.pkg`，27,258,338 bytes（26M），SHA-256 `701d6e9b023385d3c4b81de25e36eca6de1d48b56ea65ea268c05e82e4efd605`；`SHA256SUMS.txt` 一致；`.app` 约 77M |
| 安装包解包 + 隐藏原生 WKWebView 真实运行 | `node desktop/scripts/verify-macos-package.mjs dist-macos/litchi-download-0.5.0-macos-arm64-unsigned-candidate.pkg` | `ok:true`，11 项 checks 全 true；解包临时 app 的 Info.plist `version/build=0.5.0`、`bundle_id=com.brath.litchidownload`、`LSMinimumSystemVersion=11.0`、`arch=arm64`、`minos=11.0`；隐藏启动 exit 0（无窗口/无 show/focus）；UI 显示「核心已连接 · v0.5.0」；解析 `clip.mp4` options `["", "mp4"]`；下载完成「已保存 1 个文件」；manifest `engine=yt-dlp 2026.12.12`、`ffmpeg.available=false`、文件 SHA-256 与合成 clip 一致（4,184 bytes，`d88c185d140fc490ec0c96998be1357634dfc0bed06d8f787919ae496efeef30`）；取消/错误路径通过；退出后无残留进程（`lingering_processes: []`）；启动就绪 966.6ms、合成剪辑下载 169ms、取消点击→DOM 126ms（隐藏短程 n=1，前两次 1309.0/1415.6ms） |
| 捆绑运行时冒烟（裁剪后） | `ditto` 复制 staged python 到临时目录，`env -i HOME=... PATH=/usr/bin:/bin TMPDIR=... python3 -B -s -c 'import sys,json,ssl,sqlite3,urllib.request,http.server; ...'` | `3.12.16` + `OpenSSL 3.5.9` 正常导入；裁剪去掉 Tk/pip/venv/headers/idlelib/ensurepip/libpython dylib 等不影响核心 |
| Rust 格式 / 单测 / 编译检查 | `cargo fmt --all -- --check`；`cargo test --locked -p litchi-desktop-shell --lib`；`cargo test --locked -p litchi-desktop-model -p litchi-desktop-host`（`LITCHI_CORE_PYTHON=core/.venv/bin/python`）；`cargo check --locked -p litchi-desktop-shell --all-targets` | fmt 通过；shell 单测 2/2；model 5 + host 2 + `loopback_core` 1 通过；全目标编译检查通过 |
| 签名 / 公证 / Gatekeeper 状态 | `pkgutil --check-signature`；`codesign --verify --deep --strict`；`codesign -dv --verbose=4`；`spctl --assess --type execute`；`security find-identity -v -p codesigning` | pkg `Status: no signature`；app `Signature=adhoc`、`TeamIdentifier=not set`、`Info.plist=not bound`；codesign verify 退出 1；spctl 退出 1（Gatekeeper 拒绝）；仅有 Apple Development 证书，无 Developer ID Application/Installer，未公证；未弱化 Gatekeeper/未去 quarantine |
| 许可审计与随包许可证 | `cargo tree --locked --offline -p litchi-desktop-shell --target aarch64-apple-darwin --format '{p}|{l}'`；检查 `Resources/licenses/`（含 `Rust-dependencies.txt`、`CPython-3.12.16-LICENSE.txt`、`yt-dlp-2026.12.12-UNLICENSE.txt`、`litchi-download-LICENSE/NOTICE`、`Rust-Cargo.lock.txt` 与 `rust-dependencies/`）；Go `go list -m all` | 清单 221 行（含 3 个本地 workspace crate；218 个外部 crate）：MIT/Apache-2.0/BSD/MPL-2.0/Unicode-3.0/Zlib 等，**无 GPL/AGPL/LGPL**；MPL-2.0 5 个：cssparser/cssparser-macros/dtoa-short/option-ext/selectors；205 个 crate 随包复制许可证文件，13 个归档无许可证文件（alloc-stdlib/block2/dispatch2/objc2/objc2-app-kit/objc2-core-foundation/objc2-encode/objc2-exception-helper/objc2-foundation/objc2-quartz-core/objc2-web-kit/plist/selectors，保留声明许可标识）；CPython/yt-dlp/项目许可证已随包；Go 模块仅本模块无第三方 |
| 包内容与敏感媒体扫描 | `pkgutil --payload-files`；检查临时验证目录；`git status`/`git diff --check` | 包内无 `.env`/密钥/第三方媒体/用户数据（仅标准 Python/yt-dlp/cookie 相关源码名与随包许可证）；验证仅使用临时生成并清理的合成 `clip.mp4`/`slow.mp4`（4184 B），未复制或发布受保护媒体；未读取凭据；未 sudo、未改全局环境、未写入业主 `/Applications`、未弹出任何可见窗口 |

### 10.3 支持范围与已知限制

- 支持：macOS 11.0+ arm64（Apple Silicon）最小安装包候选 `.pkg`（安装路径 `/Applications/litchi-download.app`，payload 结构由 `pkgbuild` 生成）；不含 x86_64/universal/Windows/Linux 安装包。
- 运行依赖：自含 CPython 3.12.16 + yt-dlp 2026.12.12 + 核心源码/契约/插件；**不捆绑 ffmpeg/ffprobe**（单文件直链下载已验证不需要；多流合并需用户自备 ffmpeg 于 PATH；manifest 如实记录 `ffmpeg.available=false`）。
- 未验证：生产 `litchi-desktop` 可见窗口首次启动/真实双击 `.pkg` 安装、Gatekeeper 首次启动交互、可见前台渲染/rAF/长时稳定性；隐藏测试宿主验证了同一 `AppState` 自动启动逻辑、同一 UI/生产 5 命令与真实捆绑核心（不显示窗口）；无 `.icns` 图标；未公证/未 staple；真实第三方平台仍未验证。
- 安全边界：捆绑核心只监听 `127.0.0.1` 随机端口并使用进程内随机令牌；`--allow-network` 仍为桌面受信本机流程入口（边界同 `SECURITY.md`，不是沙箱）；不安装 CA、不做 TLS 拦截、不改系统代理、不内置账号/Cookie/密钥；未复制或发布第三方/受保护媒体。

### 10.4 阻塞与后续步骤（未打 tag、未发布）

1. **签名与公证阻塞**：缺 Developer ID Application + Developer ID Installer 证书与公证凭据；尚未对嵌套 Python 可执行文件/库与 `.app`、`.pkg` 签名、公证、staple。当前包为内部未签名候选，不可发布或标为可用。
2. **合并阻塞**：本轮改动位于隔离分支 `Brath1024/release-installers`，需经 PR 由总监审核合并到 `main`（不擅自改 `main`）；本机基线 `84cd5b5` 主分支 CI 全绿，本分支 PR 的 GitHub Actions 结果以 PR checks 为准。
3. **发布工作流缺口**：`.github/workflows/release.yml` 目前仅创建源码 Release（无安装包构建/上传/校验）；需在签名方案落地后按仓库版本/标签方案补齐 macOS 签名构建、`SHA256SUMS` 上传与发布后公开下载/校验步骤，再推唯一匹配 `v0.5.0` tag。
4. **本机验收补项**：若安全前提允许受控窗口，补一次可见前台首次启动/双击安装验收；在不弹窗约束下保持如实标记未验证。
5. 保持隔离工作区与候选产物（`desktop/dist-macos/`，gitignored）：`litchi-download-0.5.0-macos-arm64-unsigned-candidate.pkg` + `SHA256SUMS.txt`，当前分支**无 tag、无 Release、未发布**。

## 11. 签名/公证与 GitHub Release 附件流程（fail-closed，2026-12-28，未合并/未打 tag/未发 Release）

- 接续 PR #2（分支 `Brath1024/release-installers`），不合并不发版；未改仓库 Secrets/设置、未改系统、未弹可见窗口、未绕 Gatekeeper、未装系统、未改 AIHOT、未打 tag、未创建/上传 Release。
- 精确安全配置清单、CPython 嵌套签名/干净 macOS 兼容/依赖许可评估与无凭据测试证据见 [`docs/macos-release-signing.md`](macos-release-signing.md)。

### 11.1 变更清单

| 文件 | 变更 |
|---|---|
| `desktop/scripts/build-macos-installer.sh` | **改为 fail-closed 签名发布构建**：默认要求精确的 `LITCHI_DEVELOPER_ID_APPLICATION`（`Developer ID Application: ...`）、`LITCHI_DEVELOPER_ID_INSTALLER`（`Developer ID Installer: ...`）在 Keychain 中存在，以及 `LITCHI_NOTARY_KEYCHAIN_PROFILE` 或 `LITCHI_NOTARY_KEY_ID`+`LITCHI_NOTARY_ISSUER_ID`+`LITCHI_NOTARY_KEY_PATH`；缺任一配置在构建/打包前退出且不产生 `.pkg`。成功路径：嵌套 4 个 Mach-O 与主程序/app `codesign --force --options runtime --timestamp` → `codesign --verify --deep --strict` + Authority/TeamIdentifier 断言 → app zip `notarytool submit --wait` 必须 `Accepted` → `stapler staple/validate` app → `spctl --assess --type execute` → `pkgbuild` → `productsign --timestamp` → Developer ID Installer 签名断言 → pkg `notarytool submit --wait` 必须 `Accepted` → `stapler staple/validate` pkg → `spctl --assess --type install` → 输出 `litchi-download-0.5.0-macos-arm64.pkg` + `SHA256SUMS.txt` → `verify-macos-release.sh` 复核失败则删除产物。`--stage-only` 仅用于无凭据测试：只产 staged `.app`、不生成 `.pkg`、不声明签名。修正 pruned 运行时裁剪路径（此前 `libpython3.12.dylib`/Tcl/Tk 未删导致 7 个 Mach-O 与绝对 install name）；不打印密钥/notary 输出正文。 |
| `desktop/scripts/check-macos-bundle.sh`（新增） | 无凭据静态干净 macOS 兼容检查：Info.plist 版本/ID/minos 11.0、必需捆绑文件与许可证、无残留 Tk/libpython/site-packages、所有 Mach-O 必须 thin arm64 + minos ≤11.0 + 依赖仅 `/System/Library`、`/usr/lib`、`/Library/Apple`、`@rpath`、`@executable_path`、`@loader_path`。 |
| `desktop/scripts/verify-macos-release.sh`（新增） | 严格发布产物校验：SHA256SUMS 匹配与 `shasum -c`、`pkgutil --check-signature` 必须为 Apple distribution/Developer ID Installer、`stapler validate` pkg、`spctl --assess --type install`、`pkgutil --expand-full` 临时解包、app `codesign --verify --deep --strict` 与 Developer ID Application/TeamIdentifier 断言、`stapler validate` app、`spctl --assess --type execute`、`check-macos-bundle.sh`；任一失败退出 1。 |
| `desktop/scripts/test-macos-release-gates.sh`（新增） | 无凭据闸门测试：无配置/错误身份类型/缺公证/缺公证密钥文件/身份不在 Keychain 均退出非 0 且 0 个 `.pkg`；签名校验器拒绝未签名/dummy 包；bundle 检查器拒绝不完整 app；shell 语法与工作流依赖静态检查。 |
| `desktop/scripts/verify-macos-package.mjs` | 支持直接输入 staged `.app`（除 `.pkg` 外）用于无凭据隔离隐藏 WebView 验证；默认包名更新为签名发布名。 |
| `desktop/scripts/build-ui.sh`、`desktop/scripts/rust-env.sh` | 允许无项目 `.toolchain` 的 CI runner 使用系统 Rust 工具链与 `$HOME/.cargo/bin/wasm-bindgen`；本地存在隔离工具链时行为不变。 |
| `.github/workflows/release.yml` | **重写为 fail-closed 附件发布流程**：`gate`（版本/tag 一致、tag 提交已合并进 origin/main、已发布 Release 幂等跳过、遗留 draft 失败）→ `ci`（复用 `ci.yml`）→ `build-macos`（arm64 runner，检查 7 个 Secrets 非空与 `uname -m=arm64`，缺失即失败不产安装包；安装固定 `uv==0.13.6`/CPython 3.12/Rust stable/wasm-bindgen=Cargo.lock 版本；临时 Keychain 导入证书与公证 key，`build-macos-installer.sh` + `verify-macos-release.sh`，`if: always()` 删除临时 Keychain/证书/key；上传签名 `.pkg` + `SHA256SUMS.txt`）→ `verify-macos-artifact`（macOS，不读 Secrets；下载 artifact 复核 SHA-256、签名、公证票券、Gatekeeper、bundle 兼容）→ `release`（仅此 job `contents: write`，依赖前四者；校验 SHA-256 → `gh release create --draft --verify-tag` 带附件 → `gh release download` 校验 draft 附件 SHA-256/字节一致 → 才 `--draft=false`；失败删 draft；已发布则跳过）。不再在 tag 触发时先发源码版；Secrets 仅传入 `build-macos` job。 |
| `docs/macos-release-signing.md`（新增）、`desktop/README.md`、`README.md`/`README.en.md` | 记录精确 Secrets/变量/本地环境清单、流程闸门、CPython 嵌套签名/干净 macOS 兼容/依赖许可评估、无凭据测试证据与阻塞。 |

### 11.2 无凭据/静态测试证据（2026-12-28，本机 arm64 macOS 27.3）

| 检查 | 命令 | 结果 |
|---|---|---|
| Fail-closed 闸门测试 | `./desktop/scripts/test-macos-release-gates.sh` | `ALL_RELEASE_GATE_TESTS_OK`：无配置/错误身份类型/缺公证/缺公证 key 文件/身份不在 Keychain 5 个用例均 exit 1 且输出 0 个 `.pkg`；`verify-macos-release.sh` 拒绝旧未签名候选与 dummy 包；`check-macos-bundle.sh` 拒绝不完整 app；脚本 `bash -n` 与工作流依赖静态检查通过 |
| Stage-only 构建与干净 macOS 兼容 | `LITCHI_INSTALLER_OUT=<tmp> ./desktop/scripts/build-macos-installer.sh --stage-only` | `bundle_check_ok ... macho=4 arch=arm64 minos<=11.0 deps=system-only`；staged app 59,150,336 bytes；**0 个 `.pkg`**；4 个 Mach-O = `litchi-desktop`、`python3.12`、`_crypt`、`_dbm`；裁剪后运行时在 `env -i PATH=/usr/bin:/bin` 导入 CPython 3.12.16/OpenSSL 3.5.9/sqlite3/ctypes/yt-dlp 2026.12.12 通过 |
| 无凭据隐藏 WKWebView（pruned staged app） | `node desktop/scripts/verify-macos-package.mjs <staged-app>` | `ok:true` 11/11：首启健康「核心已连接 · v0.5.0」、解析 `clip.mp4` options `["", "mp4"]`、合成媒体下载成功、manifest SHA-256 与 4184 B 合成 clip 一致、`ffmpeg.available=false`、取消→DOM 110ms、启动就绪 1335.7ms、下载 197ms、无残留进程；无窗口、无 `/Applications` 安装 |
| 工作流静态断言 | Ruby YAML 解析 + 断言 | 5 job 顺序/权限正确（顶层 read；gate/ci/build/verify read；仅 release `contents: write`）；release `needs` 含 gate/ci/build-macos/verify-macos-artifact；Secrets 仅 build-macos 引用；全文唯一 `gh release create` 在 release job 且带 `--draft`→`gh release download`→`--draft=false`；gate 含 `merge-base --is-ancestor ... origin/main` 与版本/tag 校验；无 `pull_request_target`/`write-all`；`ci.yml` YAML 有效；`node --check` 通过 |
| 实际签名/公证/发布 | — | **NOT RUN**：本机仅 1 个 Apple Development 证书（无 Developer ID Application/Installer，无公证凭据）；未伪造签名通过；未打 tag、未创建 Release、未上传任何产物、未改仓库 Secrets/设置 |

### 11.3 评估结论

- **CPython 嵌套签名**：裁剪后仅 4 个 arm64 Mach-O，无 entitlements；修正裁剪后无 `libpython3.12.dylib` 绝对 install name/Tk 残留；按嵌套 Mach-O→主程序→`.app` 顺序 hardened runtime + timestamp 签名，app/pkg 分别公证+staple；实际命令因缺凭据未执行，需在配置 Secrets 后由真实 tag 流程验证。
- **依赖许可**：项目 Apache-2.0、CPython PSF-2.0、yt-dlp Unlicense；Rust macOS 218 个外部 crate 无 GPL/AGPL/LGPL，MPL-2.0 5 个；205 个 crate 随包许可证文件，13 个归档无许可证文件（含 MPL-2.0 `selectors`）为公开发布前待复核项；ffmpeg/ffprobe 未捆绑；Go 无第三方；详见 `docs/macos-release-signing.md` §6。
- **干净 macOS 兼容**：静态检查通过（system-only deps、arm64 thin、minos 11.0、无 Homebrew/个人路径）；pruned staged app 隐藏全流程通过；仍未在干净 macOS VM/实机双击安装或可见首次启动验证（无凭据/无弹窗约束）。
- **发布闸门**：已从「tag 触发即发源码 Release」改为「CI→签名构建→独立产物校验→draft 附件校验→公开」；无凭据/校验失败/未合并 main/tag 不匹配/重复 Release/遗留 draft 均 fail-closed。

### 11.4 阻塞与下一步

1. 本机无 Developer ID Application/Installer 与 Apple 公证凭据：实际签名/公证/staple/Gatekeeper 通过路径与签名 `.pkg` 产物尚不存在（`NOT RUN`）；旧未签名候选仅内部验证保留、不可发布。
2. 需业主/管理员按 `docs/macos-release-signing.md` §3 在 GitHub UI 配置 7 个 Secrets（`MACOS_APP_CERT_P12_BASE64`、`MACOS_APP_CERT_PASSWORD`、`MACOS_INSTALLER_CERT_P12_BASE64`、`MACOS_INSTALLER_CERT_PASSWORD`、`MACOS_NOTARY_KEY_P8_BASE64`、`MACOS_NOTARY_KEY_ID`、`MACOS_NOTARY_ISSUER_ID`）与可选 `MACOS_ARM64_RUNNER`（默认 `macos-14`，必须 arm64）；本 worker 未改仓库 Secrets/设置。
3. PR #2 需总监审核合并到 `main`；之后由发布负责人在真实凭据/干净 macOS 验收到位后按唯一匹配 `v0.5.0` tag 触发，并核验公开下载 SHA-256。
4. 公开前处理 13 个 crate 缺失许可证文本复核；可选 `.icns`、干净 macOS 可见安装/首次启动验收。未满足前**不打 tag、不发 Release、不上传未签名包**。

## 12. 按业主最新指令改为 unsigned/unnotarized macOS arm64 技术预览预发布（2026-12-28，未合并/未打 tag/未发布）

- 业主最新指令（覆盖 §11 将 Developer ID/公证作为门槛的设定）：**无需公证，直接打包发布**；停止将 Developer ID/公证作为本次门槛；明确标注 unsigned/unnotarized、macOS arm64、系统可能阻止运行，不提供绕过 Gatekeeper 指引；优先最小调整现有 PR #2、双语说明和预发布流程，防止源码 Release 抢发或重复发布。仅指定仓库，不提前打标签、不弹窗、不写 AIHOT。
- 本机预发布构建与无头验收已完成（见 12.2）；**尚未打 tag、未创建 GitHub prerelease、未上传安装包、未合并 PR #2、未改仓库设置/Secrets 或系统**；需待总监合并后从准确 `main` SHA 核对构建/哈希再打 `v0.5.0`、发布 prerelease、上传 pkg+SHA-256 并核验公开下载。
- 精确配置/流程/评估见 [`docs/macos-release-signing.md`](macos-release-signing.md) 与 `desktop/README.md`。

### 12.1 最小调整清单

| 文件 | 调整 |
|---|---|
| `desktop/scripts/build-macos-installer.sh` | 新增 `--unsigned-prerelease` 模式（无需凭据/Secrets）：构建并输出 `litchi-download-0.5.0-macos-arm64-unsigned-unnotarized.pkg` + `SHA256SUMS.txt`，自动运行 `verify-macos-prerelease.sh`，打印 unsigned/unnotarized、系统可能阻止、无 Gatekeeper 绕过指引的警告；保留默认 fail-closed 签名路径作为未来可选方案与 `--stage-only` 无凭据兼容测试。 |
| `desktop/scripts/verify-macos-prerelease.sh`（新增） | 校验 unsigned 预览包：SHA-256 匹配与 `shasum -c`；`pkgutil --check-signature` 必须 `Status: no signature` 且不得出现 Developer ID Installer；`stapler validate` 必须无票券；展开 `.pkg` 后 app 不得有证书 Authority、须 `Signature=adhoc` 且无 notarization ticket；`check-macos-bundle.sh`（版本/ID/minos 11.0/许可证/4 Mach-O arm64/系统依赖）；`Rust-dependencies.txt` 存在且无 GPL/AGPL/LGPL 标识；任一项不符退出 1。 |
| `.github/workflows/release.yml` | 改为无 Secrets 的 unsigned 预发布流程：`gate`（版本/tag、tag 提交已合并 `origin/main`、已发布 Release 幂等跳过、遗留 draft 失败）→ `ci` → `build-macos`（arm64 runner；安装隔离依赖 + ffmpeg 合成夹具；`--unsigned-prerelease` 构建 → `verify-macos-prerelease.sh` → `node verify-macos-package.mjs <pkg>` 隐藏原生 WKWebView 首启/解析/合成下载/取消验收；上传 `.pkg` + `SHA256SUMS.txt`）→ `verify-macos-artifact`（macOS 独立复核下载 artifact 的 SHA-256、unsigned/unnotarized 标签、解包 bundle 兼容/许可）→ `release`（仅此 job `contents: write`；再次校验 SHA-256 → `gh release create --draft --prerelease --verify-tag` 附 pkg+SHA256SUMS → `gh release download` 校验 draft 附件 SHA-256 与逐字节一致 → `gh release edit --draft=false` 公开为 prerelease；失败删除 draft；已发布则跳过）。不再由 tag 先发源码版；不需任何 GitHub Secrets；保留可选 `MACOS_ARM64_RUNNER`（默认 `macos-14` 必须 arm64）。 |
| `desktop/scripts/test-macos-release-gates.sh` | 增加 unsigned 预览 verifier 拒绝 dummy 包的负向测试，及工作流无 Secrets/`--unsigned-prerelease`/`--prerelease`/唯一 `gh release create` 静态断言。 |
| `desktop/README.md`、`README.md`、`README.en.md`、`docs/macos-release-signing.md`、`docs/DEVELOPMENT-LOG.md` | 双语明确标注 unsigned/unnotarized、macOS arm64、系统可能阻止、无 Gatekeeper 绕过指引；记录产物名/哈希、预览流程与未发布状态；删除已由新 pruned 包取代的本地旧未签名候选文件。未改 `LICENSE`/契约/AIHOT/仓库设置/Secrets。 |

### 12.2 本机无凭据验收证据（2026-12-28，Apple Silicon / macOS 27.3）

| 检查 | 结果 |
|---|---|
| 构建 `./desktop/scripts/build-macos-installer.sh --unsigned-prerelease` | 输出 `desktop/dist-macos/litchi-download-0.5.0-macos-arm64-unsigned-unnotarized.pkg`，**18,146,049 bytes（17M）**，SHA-256 `2ccd9b08d60b44793d184bb0874783ab099941a38c1bdaef65577dbe9a80bf05`；`SHA256SUMS.txt` 一致；`bundle_check_ok macho=4 arch=arm64 minos<=11.0 deps=system-only` |
| 标签/签名校验 | `./desktop/scripts/verify-macos-prerelease.sh <pkg> SHA256SUMS.txt 0.5.0` → `prerelease_verification_ok ... sha256_verified=true signed=false notarized=false stapled=false unsigned_unnotarized_label=true bundle_checked=true license_manifest_checked=true`；`pkgutil --check-signature` = `Status: no signature`；app `Signature=adhoc`、`TeamIdentifier=not set`；Gatekeeper 评估 exit 1（未签名，不绕过） |
| 解包 + 核心首启 + 合成媒体无头验收 | `node desktop/scripts/verify-macos-package.mjs <pkg>` → `ok:true` 11/11：隐藏原生 WKWebView 无可见窗口；健康「核心已连接 · v0.5.0」；解析 `clip.mp4` options `["", "mp4"]`；下载成功并产出「已保存 1 个文件」；manifest `yt-dlp 2026.12.12`、`ffmpeg.available=false`、文件 SHA-256 与临时生成 4,184 B 合成 clip 一致（`d88c185d140fc490ec0c96998be1357634dfc0bed06d8f787919ae496efeef30`）；取消→DOM 124ms、启动就绪 1544.5ms、下载 356ms；`lingering_processes=[]`；仅使用合成媒体，未复制/发布受保护媒体 |
| 裁剪运行时/依赖 | 4 个 Mach-O：`litchi-desktop`、`python3.12`、`_crypt`、`_dbm`；均为 thin arm64、minos 11.0；依赖仅系统/@rpath（`deps=system-only`）；无 Tk/libpython 残留；裁剪运行时 `env -i PATH=/usr/bin:/bin` 冒烟通过（CPython 3.12.16/OpenSSL 3.5.9/sqlite3/ctypes/yt-dlp 2026.12.12） |
| 许可 | 随包项目 LICENSE/NOTICE、CPython PSF-2.0、yt-dlp Unlicense、`Rust-Cargo.lock.txt`、`Rust-dependencies.txt`（218 个外部 crate，无 GPL/AGPL/LGPL，MPL-2.0 5 个）与 205 个 crate 许可证文件；13 个 crate 归档缺许可证文件（含 MPL-2.0 `selectors`）保留为公开前复核项；ffmpeg/ffprobe 未捆绑；Go 仅本模块 |
| 负向/静态 gate 测试 | `./desktop/scripts/test-macos-release-gates.sh` → `ALL_RELEASE_GATE_TESTS_OK`：5 个签名配置缺失/错误用例 exit 1 且 0 个 `.pkg`；签名 verifier 与 unsigned 预览 verifier 均拒绝 dummy 包；bundle checker 拒绝不完整 app；工作流 5 job/权限/needs/无 Secrets/`--unsigned-prerelease`/`--prerelease`/draft→下载校验→undraft/唯一 `gh release create`/gate main 祖先与版本 tag 检查全部通过；`bash -n`、`node --check`、YAML 解析与全部 `run` 块语法检查通过 |
| 旧候选清理 | 上一轮本地未签名候选 `...-unsigned-candidate.pkg`（27M，未发布）已被新 pruned 包取代并从 `desktop/dist-macos/` 删除；未上传过任何旧候选 |

### 12.3 后续（阻塞于总监合并，未执行）

1. 本分支提交 PR #2 并核对 GitHub Actions CI；向协调者报告准确 PR SHA。
2. 待总监审核合并到 `main` 后，从合并后的准确 `main` SHA 复核版本/CI/构建（arm64 runner、`--unsigned-prerelease`、`verify-macos-prerelease.sh`、隐藏 `verify-macos-package.mjs`）与哈希。
3. 按仓库版本方案推送唯一匹配 `v0.5.0` tag，触发 `Release` workflow：构建 unsigned/unnotarized `.pkg`、无头验收、独立 verify job、draft prerelease 附件校验后公开为 GitHub **prerelease**，上传 `litchi-download-0.5.0-macos-arm64-unsigned-unnotarized.pkg` + `SHA256SUMS.txt`。
4. 发布后核验公开下载的 `.pkg` 与 `SHA256SUMS.txt` 的 SHA-256 与 CI/本机一致，并确认 Release 标注 unsigned/unnotarized、macOS arm64、系统可能阻止、无 Gatekeeper 绕过指引；保持不打重复 tag/Release、不改其他仓库/设置/AIHOT。

## 13. 未公证预览再分发许可补齐与重打包（2026-12-28，未合并/未打 tag/未发布）

- 承接协调消息：继续 unsigned/unnotarized 技术预览方案，不要求 signing secrets；在合并前从可信上游补齐 13 个 crate 缺失许可文件（含 MPL-2.0 `selectors`）及对应源码获取指引，确认 CPython/yt-dlp 等再分发义务；不能确认的列为实际阻塞；报告可合并 SHA 与 CI 后停在合并门槛。
- 本轮仅补齐许可/声明/来源指引与重打包验证，未改 `LICENSE`、契约、AIHOT、仓库设置/Secrets/系统；未打 tag、未发 Release、未上传、未合并 PR #2。

### 13.1 变更

| 文件 | 变更 |
|---|---|
| `desktop/packaging/licenses/rust/`（新增 13 个 crate 目录） | 从固定上游 commit 补齐：`alloc-stdlib 0.3.0`（BSD-3-Clause，dropbox/rust-alloc-no-stdlib@0a81fd6… LICENSE）；`block2 0.6.2`、`dispatch2 0.3.1`、`objc2 0.6.5`、`objc2-app-kit/-core-foundation/-encode/-exception-helper/-foundation/-quartz-core/-web-kit`（madsmtm/objc2 各 crate `.cargo_vcs_info.json` 记录 commit 的 LICENSE.md，MIT / Zlib OR Apache-2.0 OR MIT）；`selectors 0.41.0`（MPL-2.0，Servo/stylo 固定 commit 树无独立 LICENSE 文件，取 Mozilla 官方 MPL-2.0 原文）；`plist 1.11.0`（归档实际有英式 `LICENCE`，同时保留上游同文件补充副本，SHA-256 与归档一致）。 |
| `desktop/packaging/licenses/cpython-3.12.16-python-build-standalone-20261026/`（新增 22 文件） | 从 python-build-standalone release `20261026`（tag commit `fa506e0858ac9f2cc5b289c137b888a2aa24d1ee`）取上游 `LICENSE*` 21 文件 + `python-licenses.rst`，覆盖 CPython/OpenSSL 3/SQLite/expat/libffi/lzma/bzip2/zlib/zstd/mpdecimal 等；对应 release 资产 `cpython-3.12.16+20261026-aarch64-apple-darwin-install_only.tar.gz`（25,172,086 bytes，sha256 `fbf4afef53c2a6b72bb741bc06d5671a9dfaf87bd84e5aa73ac9b3d0d589f14e`）。 |
| `desktop/packaging/licenses/PROVENANCE.md`、`SOURCE-OFFERS.md`（新增） | 记录每个补充文件的固定上游 URL、commit、SHA-256（含 yt-dlp Unlicense 文件 hash、CPython 资产 digest）；`SOURCE-OFFERS.md` 列出 5 个 MPL-2.0 crate（cssparser/cssparser-macros/dtoa-short/option-ext/selectors）的 crates.io `.crate` 源码归档 URL、上游固定 commit、Cargo.lock SHA-256 校验和及未修改源码说明。 |
| `desktop/scripts/build-macos-installer.sh` | 许可匹配改为 `LICEN[CS]E*`（捕获 plist `LICENCE`）；复制 `desktop/packaging/licenses/rust/` 补充文本到 `rust-dependencies/<name>-<version>/`、复制 python-build-standalone 20261026 许可目录及两份清单到 `Resources/licenses/`；新增逐外部 crate 非空许可文本断言（缺失即构建失败）。 |
| `desktop/scripts/check-macos-bundle.sh` | 新增要求 `PROVENANCE.md`、`SOURCE-OFFERS.md`、selectors MPL 原文、python-build-standalone 许可目录及 `python-licenses.rst`；逐外部 crate 校验许可文本覆盖；拒绝许可清单出现 GPL/AGPL/LGPL 标识。 |
| `NOTICE`、`desktop/README.md`、`README.md`、`README.en.md`、`docs/macos-release-signing.md` | 更新再分发许可说明：218/218 外部 Rust crate 均有随包许可文本、CPython 22 个上游许可文件、yt-dlp Unlicense/无额外依赖、MPL-2.0 源码获取指引、上游 objc2 LICENSE.md 的 Apple SDK 衍生提示原文保留；更新最终预览包哈希/大小；未改 `LICENSE`。 |

### 13.2 再分发义务确认结论

- **Rust 依赖**：`Rust-dependencies.txt` 221 行含 3 个本地 crate → 218 个外部 macOS crate；均无 GPL/AGPL/LGPL（MPL-2.0 5 个：cssparser/cssparser-macros/dtoa-short/option-ext/selectors）。**218/218 个外部 crate 在 `Resources/licenses/rust-dependencies/<name>-<version>/` 下有非空许可文本**（385 个文件；此前 12 个纯归档缺失已由上游 pinned 文本补齐，`plist` 归档的 `LICENCE` 通过修正大小写匹配纳入并另有补充副本）。MPL-2.0 源码获取指引随包（`SOURCE-OFFERS.md`）。
- **CPython 运行时**：PSF-2.0 原文双份保留；python-build-standalone `20261026` 的 21 个上游许可文件 + `python-licenses.rst` 随包，覆盖静态链接 OpenSSL 3.5.9/SQLite 3.53.1/expat/libffi/lzma/bzip2/mpdecimal 等；来源 release/commit/asset sha256 记录在 `PROVENANCE.md`。
- **yt-dlp 2026.12.12**：`--no-deps` 安装，仅 `yt_dlp` + `.dist-info` 在 `Resources/site-packages`；metadata 声明 `License-Expression: Unlicense` / `License-File: LICENSE`；UNLICENSE 原文随包；metadata 列出的可选 extras（curl-cffi/certifi/mutagen/requests 等）均未安装、未捆绑。
- **其他**：项目 Apache-2.0（LICENSE/NOTICE 随包）；res-downloader 仅只读参考无代码复用；ffmpeg/ffprobe 未捆绑；Go 采集未打入 macOS app 且无第三方模块。
- **保留的上游提示**：objc2 系列上游 `LICENSE.md` 明文声明 MIT / Zlib OR Apache-2.0 OR MIT，并包含其 crate 源自 Apple SDK 的许可不确定性说明；原文原样随包保留（非缺失许可文本，建议法务知悉）。

### 13.3 重新构建与无凭据验收证据（Apple Silicon / macOS 27.3，2026-12-28）

| 检查 | 结果 |
|---|---|
| 重新构建 `./desktop/scripts/build-macos-installer.sh --unsigned-prerelease` | 最终预览包 `desktop/dist-macos/litchi-download-0.5.0-macos-arm64-unsigned-unnotarized.pkg`，**18,229,609 bytes**，SHA-256 `4dec1e7e1cd78314aa802873c18d24500647f6bd2f8b350d793d87cbcb7212ac`；`SHA256SUMS.txt` 一致（§12 中旧哈希 `2ccd9b08…` 已被本次最终构建取代，未发布/未上传任何旧包） |
| 预览包静态校验 | `./desktop/scripts/verify-macos-prerelease.sh <pkg> SHA256SUMS.txt 0.5.0` → `prerelease_verification_ok ... sha256_verified=true signed=false notarized=false stapled=false unsigned_unnotarized_label=true bundle_checked=true license_manifest_checked=true`；`bundle_check_ok macho=4 arch=arm64 minos<=11.0 deps=system-only`（含逐 crate 许可文本覆盖 218/218、无 GPL/AGPL/LGPL） |
| 隐藏原生 WKWebView 无头验收 | `node desktop/scripts/verify-macos-package.mjs <pkg>` → `ok:true` 11/11：解包成功、核心首启健康「核心已连接 · v0.5.0」、解析 `clip.mp4` options `["", "mp4"]`、合成媒体下载成功、manifest SHA-256 与 4,184 B 合成 clip 一致（`d88c185d140fc490ec0c96998be1357634dfc0bed06d8f787919ae496efeef30`）、`ffmpeg.available=false`、取消→DOM 120ms、启动就绪 1273.4ms、下载 196ms、无残留进程；无窗口、无 `/Applications` 安装；仅临时合成媒体 |
| 随包许可覆盖核验 | staged app `rust-dependencies/`：218 个 crate 目录、385 个非空文件、缺失 0；补充 13 个 Rust 文件逐字节与 `desktop/packaging/licenses/rust/` 一致；`LICENSES` 顶层含 `PROVENANCE.md`、`SOURCE-OFFERS.md`、`python-build-standalone-20261026/`（22 文件）及项目/CPython/yt-dlp 文本；`pkgutil` 展开后同样通过 `check-macos-bundle.sh` |
| 闸门/静态测试 | `./desktop/scripts/test-macos-release-gates.sh` → `ALL_RELEASE_GATE_TESTS_OK`（签名 fail-closed 用例 0 `.pkg`、签名/unsigned verifier 拒绝 dummy、bundle checker 拒绝不完整 app、工作流无 Secrets/`--unsigned-prerelease`/`--prerelease`/唯一 `gh release create` 等断言）；`bash -n`、`node --check`、`git diff --check` 通过 |
| 未执行/阻塞 | 未合并 PR #2、未打 tag、未创建/上传 Release、未改仓库设置/Secrets/AIHOT；实际签名/公证路径仍 NOT RUN（本次按指示不作为门槛）；无许可缺失阻塞，保留 objc2 上游 Apple SDK 提示供法务知悉 |

### 13.4 合并门槛与后续

1. 提交并推送 PR #2 分支，核对 GitHub Actions CI，报告可合并 PR SHA（本 worker 不合并 main）。
2. 总监合并到 `main` 后，从合并后准确 `main` SHA 复核 CI/版本/构建/无头验收与哈希（预期重构建哈希与 `4dec1e7e…` 一致；如因构建环境差异需以实际 CI 产物为准），再按仓库版本方案打唯一 `v0.5.0` tag 触发 GitHub prerelease 流程、上传 `.pkg` + `SHA256SUMS.txt` 并核验公开下载 SHA-256。

## 14. v0.5.1 改为 DMG 与本机 /Applications 安装验收（2026-12-28，PR 待合并/未发布）

- 背景：`v0.5.0` 已成功发布为 GitHub prerelease（https://github.com/Brath1024/litchi-download/releases/tag/v0.5.0 ，tag object `d6a5274a4e2d8b1dc14b3e29be4e26b9aacf484f` → commit `3ac96a1d45ad54712ab80fe0c1cb9f48570b2f47`，run `52241683771` attempt 3 success；公开下载 `.pkg` 14,919,198 bytes / SHA-256 `15c1f6397bfa083e1dcc237536a4a5b5929f95f3a76ed2ff65e7a34cada123aa` 与远端 SHA256SUMS 一致）。业主最新要求**改为发布 DMG 安装包**并明确授权发布后将经核验的 DMG 内 `.app` 安装到 `/Applications/litchi-download.app` 供查看；不移动/删除已推 `v0.5.0`、不覆盖旧 Release、不绕过 Gatekeeper、不装全局依赖、不改 AIHOT、不配置签名 secrets、不启动可见窗口。
- 本次走新 PR（分支 `Brath1024/macos-dmg-0.5.1`）由总监合并后再用唯一新版本标签 `v0.5.1` 发布；本机检查 `/Applications/litchi-download.app` 当前 **不存在**（安装时再次检查同名；若同名先记录并询问）。

### 14.1 变更清单

| 文件 | 变更 |
|---|---|
| 版本字段 | 0.5.0 → **0.5.1**：`core/pyproject.toml`、`core/src/litchi_download/__init__.py`、`contracts/openapi.json`、`core/tests/test_adapters.py`/`test_cli.py`、`desktop/Cargo.toml`、`desktop/Cargo.lock`（4 个 workspace crate）、`desktop/src-tauri/tauri.conf.json`、`desktop/crates/host/tests/loopback_core.rs`、`desktop/src-tauri/src/bin/webview-headless.rs`、`desktop/scripts/headless-smoke.mjs`、脚本默认 expected version、`PROVENANCE.md` 标题。 |
| `desktop/scripts/build-macos-installer.sh` | `--unsigned-prerelease` 改为输出 `litchi-download-0.5.1-macos-arm64-unsigned-unnotarized.dmg`（`hdiutil create -volname ... -format UDZO`，DMG 根含 `litchi-download.app`）+ `SHA256SUMS.txt`，自动 `verify-macos-prerelease.sh`；仍不签名/不公证、保留 `--stage-only` 与默认 fail-closed 签名路径。 |
| `desktop/scripts/verify-macos-prerelease.sh` | 支持 `.dmg`（按预期文件名、`shasum -c`、`hdiutil verify`、只读 `-nobrowse` 挂载到临时目录、检查无公证票券、挂载 app `Signature=adhoc` 无 Authority、`check-macos-bundle.sh`、218/218 crate 许可文本覆盖、无 GPL/AGPL/LGPL；结束时卸载清理）并保留 `.pkg` 校验分支；`media=dmg` 输出。 |
| `desktop/scripts/verify-macos-package.mjs` | 支持 `.dmg`（只读 `-nobrowse` 临时挂载后复制 app 到隔离临时目录、退出时 detach）与 `.pkg`/staged `.app`；`LITCHI_EXPECTED_VERSION` 默认 0.5.1；隐藏原生 WKWebView 全流程验证同一代码构建的 `.app`。 |
| `desktop/src-tauri/src/bin/webview-headless.rs` | probe 增加 `detail` 字段用于诊断页面初始化失败（非行为变更）；健康 pill 期望 `核心已连接 · v0.5.1`。 |
| `.github/workflows/release.yml` | 资产/上传/校验/Release 附件改为 `.dmg`；`build-macos` 构建 DMG 后运行 `verify-macos-prerelease.sh` + `verify-macos-package.mjs`；`verify-macos-artifact` 挂载校验 DMG；`release` 发布 `--prerelease` 附 DMG + `SHA256SUMS.txt` 并下载 draft 复核字节/SHA 后公开；runner 默认回退由已不支持的 `macos-14` 改为 `macos-15`，`verify-macos-artifact` 也改用 `${{ vars.MACOS_ARM64_RUNNER || 'macos-15' }}` 避免 macOS-latest 容量排队；仍不需要 Secrets。 |
| 文档/测试 | `README.md`/`README.en.md`、`desktop/README.md`、`docs/macos-release-signing.md`、`SECURITY.md`、`docs/DEVELOPMENT-LOG.md` 同步 v0.5.0 已发布保留与 v0.5.1 DMG 待合并说明；`test-macos-release-gates.sh` 增加工作流 DMG 资产静态断言。未改 `LICENSE`、AIHOT、仓库 Secrets；未移动/删除 v0.5.0 tag/Release。 |

### 14.2 本机无凭据构建/验收证据（Apple Silicon / macOS 27.3，2026-12-28）

| 检查 | 结果 |
|---|---|
| 构建 `./desktop/scripts/build-macos-installer.sh --unsigned-prerelease` | `desktop/dist-macos/litchi-download-0.5.1-macos-arm64-unsigned-unnotarized.dmg`，**37,330,306 bytes（36M）**，SHA-256 `d26984f1070f445152502f91c17a49374eef72b34a76dc0059f93dad553bca01`；`SHA256SUMS.txt` 一致；`bundle_check_ok macho=4 arch=arm64 minos<=11.0 deps=system-only`（版本 0.5.1） |
| DMG 挂载/SHA/标签/许可校验 | `./desktop/scripts/verify-macos-prerelease.sh <dmg> SHA256SUMS.txt 0.5.1` → `prerelease_verification_ok media=dmg ... sha256_verified=true signed=false notarized=false stapled=false unsigned_unnotarized_label=true bundle_checked=true license_manifest_checked=true`；`hdiutil verify` 通过、只读无浏览挂载成功；app `Signature=adhoc`/`TeamIdentifier=not set`/无 Authority/无 stapler 票券；Gatekeeper 评估退出 1（预期，不绕过） |
| 隐藏原生 WKWebView（DMG 内 .app） | `LITCHI_EXPECTED_VERSION=0.5.1 node desktop/scripts/verify-macos-package.mjs <dmg>` → `ok:true` 11/11：只读挂载 + 复制 app 到隔离临时目录；健康「核心已连接 · v0.5.1」、解析 `clip.mp4` options `["", "mp4"]`、合成媒体下载成功、manifest SHA-256 与 4,184 B 合成 clip 一致（`d88c185d140fc490ec0c96998be1357634dfc0bed06d8f787919ae496efeef30`）、`ffmpeg.available=false`、取消→DOM 244ms、启动就绪 1222.3ms、下载 220ms、无残留进程；无窗口、验证阶段无 `/Applications` 安装 |
| 测试/静态 | Python core：60 tests OK（skipped=8）；Rust `litchi-desktop-model` 5 + host 2 + loopback_core 1 通过；`./desktop/scripts/test-macos-release-gates.sh` → `ALL_RELEASE_GATE_TESTS_OK`（含 DMG 工作流静态断言）；`bash -n`、`node --check`、YAML 与全部 workflow run 块语法通过 |
| 未执行/待办 | 未合并本 PR、未打 `v0.5.1` tag、未创建/上传 v0.5.1 Release、尚未安装到 `/Applications/litchi-download.app`；实际签名/公证仍 NOT RUN（不作为门槛）；v0.5.0 tag/Release 未触碰 |

### 14.3 合并后发布与本机安装步骤

1. 总监审核合并 `Brath1024/macos-dmg-0.5.1` PR 到 `main`；从合并后的准确 `main` SHA 核对 CI/版本/构建/无头验收与哈希。
2. 推送唯一匹配 `v0.5.1` tag（已存在 `v0.5.0` 保留不动）；等待 `Release` workflow（gate→ci→build-macos→verify-macos-artifact→release）完成并确认公开 prerelease 含 `.dmg` + `SHA256SUMS.txt`。
3. 无认证公开下载 DMG 与远端 `SHA256SUMS.txt`，核对实际 SHA-256 与远端构建清单一致（不假定与本地字节相同）；对公开下载 DMG 重新运行 `verify-macos-prerelease.sh` / 隐藏验收。
4. 检查 `/Applications/litchi-download.app` 是否已存在：若存在先记录并询问；若不存在，将已核验 DMG 只读挂载后把 `litchi-download.app` 复制到 `/Applications/litchi-download.app`（仅该路径，不改全局依赖、不绕过 Gatekeeper、不启动可见窗口），核对安装后 app 的 `codesign --verify --deep --strict`（预期仅 ad-hoc 完整性信息）、文件清单/SHA 与版本 0.5.1，回报路径与公开下载哈希及未验证项。

## 15. v0.5.1 发布故障证据、本机候选安装/试玩与 CI WebView 诊断修复 PR（2026-12-28）

### 15.1 v0.5.1 远端发布状态（失败，未发布）

- 已推 tag：`v0.5.1`（annotated object `62ff4f5436bc89cdd21dfd8aa872575d04d66e1d` → commit `ccaa9d10a5f3521988a12eb7854d4349487ad381`）；`v0.5.0` tag/Release/公开 pkg 未改动。
- main CI：run `52251382770` success（headSha `ccaa9d1`）。
- 唯一 Release workflow run `52251918142`（https://github.com/Brath1024/litchi-download/actions/runs/52251918142 ）最终 attempt 8 failure：
  - attempts 1/2/4/6/8：`build-macos` 因 GitHub-hosted macOS arm64 runner 容量排队约 15 分钟被 cancelled；
  - attempt 7：`macos-15-xlarge` 账号不支持，立即失败；
  - attempts 3（macos-26）与 5（macos-15）：构建 DMG 且 `verify-macos-prerelease.sh` 通过，但 `node desktop/scripts/verify-macos-package.mjs "$dmg"` 返回 `ok:false` / `hidden_host_ok:false` / `exit_code:1`（约 46–62 秒），旧摘要未输出 `error`/`last_probe`/子进程 stderr；
  - `verify-macos-artifact`、`release` 全部 skipped；**没有 v0.5.1 GitHub prerelease、没有公开 DMG/附件**。
- 仓库变量 `MACOS_ARM64_RUNNER` 当前 `macos-15`（尝试中曾短暂改 macos-26 / macos-15-xlarge 后改回）；未配置签名 secrets、未改 AIHOT。

### 15.2 本机候选安装与试玩（非公开 Release；业主本轮授权）

- 来源：确切 main `ccaa9d1` 本机构建并已验收的 `desktop/dist-macos/litchi-download-0.5.1-macos-arm64-unsigned-unnotarized.dmg`，37,308,568 bytes，SHA-256 `def2f6c1efd6bcbef175d135d405da95e153f912a65edcc78939c4acf623d21f`；`verify-macos-prerelease.sh` 通过（media=dmg、unsigned/unnotarized）。
- 安装前 `/Applications/litchi-download.app` 不存在；只读 `-nobrowse` 挂载 DMG 后用 `ditto` 仅安装包内 `litchi-download.app` 到 `/Applications/litchi-download.app`（57M）。
- 安装后核对：版本 0.5.1、bundle id `com.brath.litchidownload`、`LSMinimumSystemVersion=11.0`、thin arm64、无 `com.apple.quarantine`；源挂载 app 与目标 app 的 2319 个文件 + 2 个 symlink 逐文件 SHA-256 清单完全一致（manifest SHA-256 `ce46dbd0ec78649e97bc5249b35aadb24090141cee51965593e099e13282f030`）；`codesign -dv` 为 `Signature=adhoc`/`TeamIdentifier=not set`/`Info.plist=not bound`，`codesign --verify --deep --strict` 退出 1（未签名边界，未绕过 Gatekeeper）。
- 按业主授权用 `open -a /Applications/litchi-download.app` 正常打开一次（rc=0，无 Gatekeeper 拦截弹窗）；确认 `litchi-download` 进程（pid 12968）、捆绑 Python 核心 `serve` 进程（pid 13110）与 WebKit 网页内容进程运行，`lsappinfo` 显示 `litchi-download`（Version 0.5.1, ARM64）为 **(in front)** 留在前台供业主试玩；未点击界面。
- 明确：这是**本机候选安装**，不是公开 Release；未移动/删除 v0.5.1 tag、未重复重跑失败 release、未跳过 WebView 检查。

### 15.3 CI WebView 诊断与最小修复（PR 分支 `Brath1024/fix-ci-webview`）

- 诊断增强 `desktop/scripts/verify-macos-package.mjs`：摘要新增 `hidden_launch.error`、`last_probe`、`elapsed_ms`、`child_stderr_tail`、`child_stdout_extra_lines`、`attempts`、`attempts_detail`，失败时 CI 日志可直接看到子进程错误/最后 probe/时间。
- 最小根因修复：对隐藏宿主仅增加**一次有界重试**（共最多 2 次，失败后清理残留进程、重建隔离 HOME/TMPDIR/downloads/state 再跑）；仍失败则照旧返回非 0，不跳过 WebView 检查；记录两次尝试详情。
- 同 runner 验证（临时诊断 workflow，最终 PR 中删除该临时 workflow）：
  - run `52291774718` attempt 2：`diag (macos-26)` success，`ok:true`、hidden_host_ok:true、health `核心已连接 · v0.5.1`、startup 5704.7ms / download 361ms / cancel 241ms，attempts=1；
  - run `52297062918` attempt 2：`diag (macos-15)` success（含 release 同样的第二次 `verify-macos-prerelease.sh`），挂载检查前后无残留 litchi DMG 挂载（仅系统 Cryptex），`ok:true`、startup 4195.2ms / download 513ms / cancel 408ms，attempts=1；
  - run `52300852812`（含最终一次重试代码 211c8a1）：`diag (macos-26)` success（startup 4587.7ms / download 354ms / cancel 722ms）与 `diag (macos-15)` success（startup 3551.4ms / download 315ms / cancel 276ms），两者均 `ok:true`、`hidden_host_ok:true`、`error:null`、`attempts:1`。
  - 诊断期间 macos-15/macos-26 仍多次因容量 15 分钟排队取消（属 runner 容量，非代码）。
- 本机复验：`LITCHI_EXPECTED_VERSION=0.5.1 node desktop/scripts/verify-macos-package.mjs <local-dmg>` → `ok:true`、attempts=1；`./desktop/scripts/test-macos-release-gates.sh` → `ALL_RELEASE_GATE_TESTS_OK`；`node --check` 通过。
- 结论：原两次 CI hidden 失败未在本地、诊断 runner（两个 OS 镜像、含第二次 verify）或最终重试代码上复现，按**偶发/瞬态隐藏 WKWebView 失败**处理；已补足可诊断输出与一次有界重试，仍保持失败封闭。未把未复现的根因编造成确定结论；未改/移动 v0.5.1 tag；是否发布同代码 `v0.5.2` 由总监复核合并本 PR 后决定。

### 15.4 证据文件与后续

- 远端失败证据：gitignored `desktop/dist-macos/V0.5.1-RELEASE-FAILURE-EVIDENCE.txt`；本机安装/打开证据见本节与 `lsappinfo`/进程检查记录。
- PR（`Brath1024/fix-ci-webview`）需总监审核合并；合并后若发布同代码 `v0.5.2`，使用唯一匹配 `v0.5.2` tag 触发 release workflow，并在公开 prerelease 后匿名下载核对 SHA-256 再报告；不覆盖 v0.5.0/v0.5.1 tag 与 v0.5.0 Release。
