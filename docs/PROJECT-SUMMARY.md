# 项目总结与交接

核对日期：公开发行核对 2026-12-30；当前 `main` 开发版 2027-01-02。发行源码基线：`bbb7985`（PR #8 合并提交）。本文是当前状态入口；旧日志、候选报告中的“未合并/未打 tag”是当时记录，不代表今天的远端状态。

## 当前 main 开发版（2027-01-02，未发布安装包）

- 桌面启动即显示采集面板：资源库、采集看板、来源详情与下载三个标签页；无数据时显示空态，清空后仍保留面板。
- 批量采集：多行分享文案/链接按序去重，最多 30 个来源；停止后续保留失败和未处理项；支持搜索、类型/水印/标签筛选、媒体原链复制（含无水印候选）、每来源最多 8 个标签（每个 24 字）与 1000 字备注、看板按标签分列并归入「未归类」。
- 本机历史默认关闭；开启后在 WebView localStorage 明文保留最近 30 个来源与标注；JSON/CSV 导出包含 `tags`、`note`，按资源行去重。
- 抖音视频来源在资源库行、采集看板卡片和来源详情提供「原视频」入口，经宿主 `open_douyin_video(url)` 仅接受 HTTPS 抖音域名白名单（默认端口、无凭据），由 `/usr/bin/open` 在默认浏览器打开原视频页面；非抖音来源不显示，失败在界面提示。
- macOS 包内新增独立 `Contents/MacOS/litchi-mcp`（stdio，11 个工具）与 `Contents/Resources/skills/litchi-download`。`resolve_url` 支持 `includeMediaUrls`、`statistics`、`structuredContent`；`health.mcp.networkEnabled` 反映显式 `--allow-network`。默认禁网，媒体原链默认不返回。
- 本轮实测：Python 103 项与 Ruff、Skill 校验、独立应用包 11/11 通过；Python MCP SDK 1.30.0 验证默认禁网/显式联网/11 工具及 1 条公开抖音短链元数据（3 个候选格式，播放量返回 0 不推断实际播放量）；安装版回环合成视频解析/下载/哈希校验通过；Chrome 冒烟覆盖抖音原视频入口/错误态/非抖音隐藏，隐藏原生 WKWebView 标注/看板/JSON/CSV/历史重载与 `open_douyin_video` 校验通过；Rust model 11 / shell 4 项通过。当前本地 `/Applications/litchi-download.app` 为已安装的 0.5.4 未签名开发版，启动后前台可见采集面板。
- 边界：业主已于 2027-01-02 实测最新本地开发版抖音视频通过（仅有限样本，不代表批量或其他作品）；未测真实用户系统剪贴板、真实第三方实网批量采集、长时稳定性或 T3 新会话调用；未发布公开安装包。**下方公开 v0.5.4 发行包为较早下载器构建，不包含上述开发版改动。**

## 先下载、再使用

当前已核实可下载版本是 **[v0.5.4 GitHub prerelease](https://github.com/Brath1024/litchi-download/releases/tag/v0.5.4)**，属于技术预览，非稳定版。

- [下载 DMG](https://github.com/Brath1024/litchi-download/releases/download/v0.5.4/litchi-download-0.5.4-macos-arm64-unsigned-unnotarized.dmg)：`litchi-download-0.5.4-macos-arm64-unsigned-unnotarized.dmg`，**38,854,030 bytes**（发布者公开下载与 GitHub digest 核对一致）。
- [下载 SHA256SUMS.txt](https://github.com/Brath1024/litchi-download/releases/download/v0.5.4/SHA256SUMS.txt)：必须与同一 tag 的 DMG 配对，不能使用开发日志中本地候选的哈希。
- 官网：[中文主页](https://litchi-download.litchiuniverse.com/zh/) / [英文主页](https://litchi-download.litchiuniverse.com/en/)，安装：[中文](https://litchi-download.litchiuniverse.com/zh/macos/) / [英文](https://litchi-download.litchiuniverse.com/en/macos/)。2026-12-30 独立 HTTP 实测四页可访问，下载/Release 链接均指向公开 v0.5.4，页面 SHA-256 与发行附件一致，两种语言安装页清单链接也匹配。根入口跳转中文主页；不要使用可能跳过 prerelease 的 `releases/latest`。
- 系统要求：**macOS 11.0+、Apple Silicon arm64**。没有 Intel / universal、Windows 或 Linux 发行安装包。捆绑 CPython 3.12.16 与 yt-dlp 2026.12.12，**不捆绑 ffmpeg/ffprobe**。
- **未签名、未公证**：没有 Developer ID 签名或公证票券；链接器 ad-hoc 签名不等于可信发行签名。本次 Gatekeeper 评估拒绝该应用（exit 1），系统可能阻止启动。校验通过只证明文件一致，不证明系统会放行；项目不提供关闭 Gatekeeper 或移除 quarantine 的步骤。

在存放这两个下载文件的目录中执行（macOS 自带工具）：

```bash
shasum -a 256 -c SHA256SUMS.txt
hdiutil verify litchi-download-0.5.4-macos-arm64-unsigned-unnotarized.dmg
```

第一条应显示 DMG `OK`，第二条应成功退出；不一致时停止安装，重新从同一 Release 下载。不要将来源不明文件的校验值自行写入校验清单。

安装使用路径：校验 → 打开 DMG → 将应用复制到“应用程序”（已有同名应用时先自行备份）→ 启动 → 粘贴自己拥有或获授权的 HTTP(S) 内容链接 → 解析 → 选择格式 → 下载 → 查看队列与保存位置。以上是操作说明，**真实双击安装与 Gatekeeper 放行未验证**。如系统阻止，等待签名版本，或按[开发说明](../desktop/README.md)从源码构建；不承诺源码构建解决系统信任问题。

默认匿名；确有合法访问权限且需要登录态时，用户可显式选择本机浏览器或自己的 cookie 文件。无需向维护者提供 Cookie。v0.5.4 保留 v0.5.3 的 Cookie 选择和匿名公开分享页候选，并包含下节的访达入口、便捷重试等改进。

## v0.5.4 相对 v0.5.3 的变化

[PR #8](https://github.com/Brath1024/litchi-download/pull/8)已合并；详细变更见[变更日志](../CHANGELOG.md)。v0.5.4 已公开为本机构建技术预览；公开包验证范围见下文，不能与历史候选混用。

| 改进 | 用户可见结果或维护影响 |
|---|---|
| 保存位置与访达入口 | 完成行显示保存目录，可“在访达中显示”；宿主仅允许已完成任务可信输出目录内的目标，拒绝越界、符号链接等不可信路径 |
| 中文错误分类 | Cookie、权限、404、限流、断网、超时、格式和缺 ffmpeg 等失败给出可操作说明；共享核心让 CLI/REST/MCP/桌面使用相同分类 |
| 失败后重试 | 解析失败可直接重试；失败下载沿用 URL/格式并采用当前显式 Cookie 来源，无需重贴链接；取消不自动重试 |
| 进行中反馈 | 显示解析中、等待、下载中；解析按钮防重复提交，未知大小有不确定进度状态 |
| 队列按钮点击稳定性 | 指针按住期间暂缓整行重建，避免取消/重试/访达按钮点击丢失，最长 1 秒恢复重建 |
| 正常退出清理 | `⌘Q` 时显式关闭捆绑核心，修复核心孤儿进程 |
| 打包失败如实传播 | 仅 `hdiutil create` 的瞬时 `Resource busy` 有限重试；其他失败立即退出，重试耗尽保留原失败码；bash 3.2 门禁与 mutation 回归防止假绿 |

## 常见失败怎么处理

| 现象 / 错误 | 处理与边界 |
|---|---|
| 系统阻止应用启动 | 保留系统保护；等待签名发行或评估源码构建。当前包未签名未公证，不能称为已通过 Gatekeeper |
| `cookies_required` | 确认自己有访问权限，再显式选浏览器或 cookie 文件后重试；没有权限时停止。新鲜 Cookie 不保证平台一定允许 |
| `cookies_permission_denied` / `cookies_unavailable` | 检查用户主动选择的浏览器、文件有效性及系统钥匙串授权；拒绝授权时保持失败，不自动读取其他浏览器 |
| 404 / `media_unavailable` | 核对链接是否仍公开有效、是否为支持的视频类型；v0.5.4 可“重试解析” |
| 断网 / 超时 / 限流 / 服务端错误 | 恢复网络，限流时等待，确认源可用后重试；不绕过风控。v0.5.4 支持队列“重试下载” |
| `ffmpeg_unavailable` / 分离音视频无法合并 | 用户自行准备 ffmpeg/ffprobe 并确认应用运行环境可找到，或选单文件格式；包内不含它们，GUI 查找用户工具的完整路径覆盖未验 |
| `unsupported_url` / `unsupported_content` | 检查链接及平台边界；抖音图文、图集、实况、直播、付费、私密内容不在当前承诺范围，快手未支持 |
| 开发树显示“核心未配置” / `network_disabled` | 按 desktop README 启动核心并提供相同令牌；受信本机流程需显式 `--allow-network`。不要将回环 REST 暴露到公网 |

## 架构与开发入口

Python 统一核心封装外部 yt-dlp；CLI、stdio MCP（11 个固定工具，安装包内独立 `litchi-mcp` + Skill）、回环 REST/OpenAPI（11 条路由）是薄适配器。桌面采用 Tauri 2 + Rust/WASM 页面；公开 v0.5.4 为 **7 个类型化 IPC 命令**，当前 `main` 开发版为 **9 个**（新增 `export_resources` 与 `open_douyin_video`，启动即显示采集面板），令牌留在宿主进程。可选 Go 采集只代理用户显式配置的本机回环 HTTP 测试源。AIHOT 是默认 dry-run 的推送客户端。

目录：`core/` 核心与适配器，`contracts/` JSON/OpenAPI 契约，`desktop/` 桌面 workspace 与打包，`capture/` 可选采集，`website/` 静态官网。深入阅读：[架构](ARCHITECTURE.md)、[Agent 集成](agent-integration.md)、[安全边界](../SECURITY.md)、[桌面构建](../desktop/README.md)、[发布检查清单](RELEASE-CHECKLIST.md)。架构文档的阶段描述含历史快照，当前版本状态以本页和远端证据为准。

以下命令从仓库根目录开始，每个代码块独立执行。核心需 Python ≥3.11；这里使用 uv + Python 3.12。可选 Go ≥1.22；合成测试需 ffmpeg/ffprobe。

```bash
cd core
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python 'yt-dlp==2026.12.12'
PYTHONPATH=src .venv/bin/python -m litchi_download version
PYTHONPATH=src .venv/bin/python -m litchi_download health
PYTHONPATH=src .venv/bin/python -m litchi_download platforms --json
```

```bash
cd capture
test -z "$(gofmt -l .)" && go vet ./... && go test -count=1 ./...
go build -o bin/litchi-capture ./cmd/litchi-capture
cd ../core
LITCHI_CAPTURE_BIN="$PWD/../capture/bin/litchi-capture" PYTHONPATH=src .venv/bin/python -m unittest discover -s tests
```

桌面先按 desktop README 准备 Rust stable、`wasm32-unknown-unknown`、匹配锁定版本的 wasm-bindgen CLI 及平台依赖；macOS 可使用项目隔离工具链。下列 UI/二进制构建不等于发行安装包构建。

```bash
cd desktop
source scripts/rust-env.sh
cargo fmt --all -- --check
cargo test -p litchi-desktop-model -p litchi-desktop-host
./scripts/build-ui.sh
cargo build --release --bin litchi-desktop
```

开发树运行需先在独立终端启动核心，再用**同一个**至少 32 字符随机令牌运行桌面，令牌不得入库或发给他人：

```bash
cd core
LITCHI_REST_TOKEN='<本机随机令牌，至少32字符>' PYTHONPATH=src .venv/bin/python -m litchi_download serve --enable --allow-network --port 8765 --output-dir "$PWD/../downloads"
```

```bash
cd desktop
LITCHI_REST_TOKEN='<同一个本机随机令牌>' ./target/release/litchi-desktop
```

仅在 macOS arm64、满足 desktop README 的捆绑运行时与构建依赖后，运行 `bash desktop/scripts/build-macos-installer.sh --unsigned-prerelease` 生成本地未签名候选。默认不带该参数的签名构建需要 Developer ID 和公证配置，缺失时应失败，**实际签名路径未验证**。本次文档整理未重建安装包；核心安装、version/health/platforms 与公开 v0.5.4 校验命令已在前轮实跑；其余入口按源码/CI 核对，完整构建结果见历史证据。

## 授权、隐私与许可

- 只处理自有或明确获授权内容，遵守目标平台条款及 robots；不绕过 DRM、付费墙、验证码、风控和访问控制。不承诺全平台、原画/无损或去水印。
- 不内置账号、Cookie 或密钥，不自动读取默认浏览器。显式 Cookie 由本机 yt-dlp 使用；应用层不打印、保存、上传 Cookie 内容，不写入任务 payload、manifest 或日志；这不代表本机浏览器凭据本身不存在。MCP 不暴露 Cookie 参数。
- REST 默认关闭、只绑定 `127.0.0.1`，校验 Host/Origin 和 Bearer；MCP/REST URL 网络入口默认关闭。启用网络后会请求目标站点，不能称为完全离线，也不把字符串主机过滤冒充可靠出站隔离。
- Go 采集默认关闭，需显式 enable、回环上游、会话令牌；不装 CA、不解密 TLS、不修改系统代理、不采集第三方流量。AIHOT MCP 强制 dry-run，真实发送需操作者显式 CLI/API 授权及本机环境配置。
- 下载文件与 manifest 留在本机输出目录；分享诊断前检查 URL、路径、媒体及 manifest 是否含私人数据。不要提交 Cookie、令牌或媒体原件。
- 项目 [Apache-2.0](../LICENSE)，第三方声明见 [NOTICE](../NOTICE)；捆绑 CPython/yt-dlp/Rust 依赖的许可文本与来源随包提供。ffmpeg 不随包再分发。

## 验证覆盖：不要混用三类证据

| 运行面 | 已有证据与限制 |
|---|---|
| 公开 v0.5.4 发行包 | 发布者从干净标签提交全新构建，匿名下载与本地包逐字节一致；38,854,030 bytes，SHA-256 与同版清单及 GitHub digest 一致。公开包只读挂载、版本/arm64/minos/许可检查通过；隐藏原生 WKWebView 11/11：真实合成回环下载与 manifest 哈希、重试、取消、退出及核心清理通过，隐藏启动 1787.8ms、下载 146ms、取消 149ms，无残留核心。最终公开包未复测可见窗口、真实双击安装或第三方媒体 |
| 本地 v0.5.4 最终候选 | [候选报告与截图](evidence/v0.5.4-candidate/REPORT.md)：隐藏包验收 11/11、原生 WKWebView 3/3；可见首启、404 重试、解析/下载、访达、批量、取消、断网恢复/重试、重复文件、`⌘Q` 清理通过。候选哈希只用于识别该本地包 |
| 同版功能候选实网单样本 | 仅 1 条业主获准抖音公开视频，匿名下载 37,973,645 bytes、1080p H.264 + AAC，QuickTime 播至 181s，音频分析非静音；临时媒体已删。历史最终候选 DMG 未重复该公开媒体下载；新公开包仅验证合成回环媒体，该单样本不能证明新公开包的实网表现或平台普适覆盖 |
| 自动化回归 | 公开 v0.5.4 的 PR #8 记录 Python 102 tests（skipped=8）、Rust model 9 / host 2 / loopback 1 / shell 3、无头 Chrome 点击保持回归及发布门禁通过；main [CI 52550496684](https://github.com/Brath1024/litchi-download/actions/runs/52550496684) success。当前 `main` 开发版复验 Python 103 tests（skipped=8）、Ruff、Skill 校验、Rust shell 4、Chrome 冒烟、隐藏 WKWebView 标注/看板/JSON/CSV/历史与独立应用包 11/11；本轮提交后的 CI 结果待远端运行。Linux CI 是编译与回环验证，不是 GUI 实测 |

平台核对沿用[平台覆盖报告](platform-coverage.md)与[匿名公开分享页记录](douyin-public-ssr-2026-12-28.md)：

| 平台 | 真实覆盖口径 |
|---|---|
| 抖音 | 只有上述单条公开视频匿名解析/下载/音画证据；图文等未支持，不承诺其他作品、时段、地区可用 |
| 优酷、爱奇艺、腾讯视频、TikTok、Vimeo、Twitch | 2026-12-27 静态公开页探测找到元数据；不是 extractor 或媒体下载验证 |
| B 站、西瓜、YouTube | 静态页探测未找到元数据（YouTube 读取触顶）；没有媒体下载验证，不能推断下载一定失败 |
| 小红书、微博、快手、X、Instagram | robots 拒绝，未请求目标页；快手在锁定 yt-dlp 中无 extractor，其余只读上游登记不等于可用性承诺 |
| 操作系统 | macOS arm64 候选有可见/隐藏验收；Linux 仅 CI 编译与回环；Windows/Linux GUI、Intel Mac 未验，无对应发行包 |

已知限制与未验项：未签名未公证、真实双击安装和 Gatekeeper 放行；ffmpeg 未捆绑；真实前台 rAF 帧时间、输入法/无障碍/Dock/菜单、4 小时/50,000 事件、空闲 CPU/内存和 WebKit XPC 总内存未测；服务端完全停滞无数据时的取消仍依赖下一次读取或 15s socket timeout，未实测该边界。短程隐藏视图时延不能外推前台帧率或长时稳定性。

## 公开发行与交接状态

- v0.5.4 于 **2026-12-30T02:44:48Z** 公开为 prerelease，标签解引用提交 **`bbb798548ee83f3eefab9e26003cc58bf20988dc`**。本机构建使用干净检出、仓库打包脚本及锁定依赖，未复用旧候选或 Actions 安装包；构建时拦截属性清理操作，未清除隔离属性、未关闭系统安全机制。
- 公开 DMG SHA-256：`c65be26956dd402848eea5a26bb12a9863753e029cff319cbcddfe885bf2bbcd`。发布者匿名下载附件，与本机构建逐字节比对；同版 SHA256SUMS、GitHub digest、字节数一致。公开来源、附件和清单链接见页首。
- [托管 Release run 52551939373](https://github.com/Brath1024/litchi-download/actions/runs/52551939373) 的 gate、ci/test、ci/desktop、build-macos 成功；容量问题导致 verify-macos-artifact cancelled、release skipped。**公开发行由本机构建与独立公开包复验完成，不宣称托管 Release 工作流成功。**
- [PR #8](https://github.com/Brath1024/litchi-download/pull/8) 已合并；[PR #9 官网改版](https://github.com/Brath1024/litchi-download/pull/9) 已合并为 `fdbcf4ebe4726c606b36b49f6fdde8066d801da3`。发布负责人回报生产部署 `78827f99` 完成；本轮独立获取中英文主页和安装页核验实际线上内容，不以 PR 内容替代线上证据。
- 线上 DMG 链接 HTTP 200；从安装页同 URL 重新下载 SHA256SUMS，与前轮公开清单逐字节一致。复用同 URL 的已验 DMG 再校验，38,854,030 bytes、SHA-256 与新取清单一致；未重复下载或启动完整应用。
- 技术预览、公开发行、官网和文档总结已完成本轮核验，交维护者锁定文档提交合并结案。未签名未公证、Gatekeeper 拒绝、未捆绑 ffmpeg，以及上节未验项保留；不将结案表述为这些限制已解决，也不虚构后续开发计划。
- 发布证据以公开 Release 说明、GitHub 附件元数据与[开发日志本轮摘要](DEVELOPMENT-LOG.md)交叉核对；历史候选报告只证明对应候选。原始发布日志由维护者保留，不披露本机私人路径。
