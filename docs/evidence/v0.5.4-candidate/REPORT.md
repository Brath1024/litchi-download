# v0.5.4 发布候选验收证据

日期：2026-12-29

## 范围与结论

- 基线：PR #8 `Brath1024/polish-user-flow-0.5.4`，`7c287791e2a36c3d20f6de3feda792ac7e76c105`；本轮只补齐发布候选可用性修复、验证与记录。
- 最终候选：`desktop/dist-macos/litchi-download-0.5.4-macos-arm64-unsigned-unnotarized.dmg`
- 大小：**36,831,239 bytes**
- SHA-256：**`7a4b60648d737780790600903889672d99f182873fe28dfe27de1ccb3196e406`**
- 结论（实测）：最终 DMG 在临时目录隔离启动，首启、解析、下载、访达定位、取消、断网恢复与重试、重复文件、批量队列、404 解析重试及 `⌘Q` 清理通过；未合并、未打 tag、未发布、未替换 `/Applications`、未改官网。

## 最终候选与回归

| 检查 | 命令/运行面 | 实测结果 |
|---|---|---|
| 候选哈希 | `shasum -a 256 <DMG>` 与 `SHA256SUMS.txt` | `7a4b6064…e406`，一致 |
| 包门禁 | `verify-macos-package.mjs <DMG>` | `ok:true`，11 项 checks 全 true；隐藏启动 1073.28ms、下载 123ms、取消 233ms；`lingering_processes: []` |
| 隐藏原生 WKWebView | `LITCHI_WEBVIEW_FULL_RUNS=3 node scripts/webview-headless-verify.mjs` | 3/3 `ok:true`；启动 p50 542.7ms；下载 217/219/376ms；取消 124/234/235ms |
| 无头 Chrome | `cd desktop && node scripts/headless-smoke.mjs` | `ok:true`；`pointerHoldPreservedCancel=true`，队列轮询未替换按住的取消按钮 |
| Rust/格式 | `cargo fmt --all -- --check`；model/host/loopback/shell 测试 | 格式通过；model 9 / host 2 / loopback 1 / shell 3 通过 |
| 发布门禁 | `bash desktop/scripts/test-macos-release-gates.sh` | `ALL_RELEASE_GATE_TESTS_OK` |
| 可见前台最终 DMG | 只读挂载复制到 `/tmp` 隔离目录启动 | 首启、解析、下载、访达定位、批量、取消、断网恢复、重试、重复文件、404 解析重试、`⌘Q` 清理通过 |

最终 DMG 未安装到 `/Applications`，未移除 quarantine，未绕过 Gatekeeper；候选明确为 unsigned/unnotarized。`⌘Q` 后应用与捆绑核心均退出。

## 合成与实网媒体

- **合成媒体（实测）**：自动化包验收和最终 DMG 可见主路径使用本机回环生成的 MP4 fixture；1 个合成文件在 QuickTime 实播通过（42,187 bytes，H.264 320×180 + AAC，非静音）。最终 DMG 下载文件的 SHA-256 与 fixture 一致。
- **获准公开样本（实测，1 条）**：仅在业主提供的 `https://v.douyin.com/huYyB1zSRL8/` 上匿名解析/下载，得到 37,973,645 bytes、SHA-256 `ccaf21dca0bc4db83230a83c62c60ecbcf76c64ad882b528092d0a6ea8d7dc36`；H.264 1920×1080 + AAC 44.1kHz stereo，时长 369.661s。同版功能候选的 QuickTime 实播到 181s；前 20s 音频 mean -18.8dB、约 180s mean -28.2dB，均非静音；manifest `engine=litchi-douyin-public`、`watermark=false`。临时媒体已删除，未入库；最终 DMG 未重复下载公开媒体，未做主观听感评价。

## 截图证据

以下为最终 DMG 隔离安装后的可见前台截图（1960×1520），以及同版功能候选的合成媒体播验和公开样本解析截图：

- [`50-final-dmg-first-launch.png`](50-final-dmg-first-launch.png)：首次启动，核心已连接。
- [`57-final-dmg-resolve-404.png`](57-final-dmg-resolve-404.png)：404 中文错误与「重试解析」。
- [`58-final-dmg-resolve-success.png`](58-final-dmg-resolve-success.png)：解析成功。
- [`59-final-dmg-download-complete.png`](59-final-dmg-download-complete.png)：下载完成与「在访达中显示」。
- [`51-final-dmg-canceled.png`](51-final-dmg-canceled.png)：点击取消后显示「已取消」。
- [`52-final-dmg-offline-retry.png`](52-final-dmg-offline-retry.png)：断网失败与「重试下载」。
- [`54-final-dmg-offline-retry-success.png`](54-final-dmg-offline-retry-success.png)：恢复服务后重试成功。
- [`55-final-dmg-duplicate-files.png`](55-final-dmg-duplicate-files.png)：同 URL 两次下载独立保存。
- [`56-final-dmg-batch-queue.png`](56-final-dmg-batch-queue.png)：批量队列与已完成行。
- [`14-synthetic-quicktime-playing.png`](14-synthetic-quicktime-playing.png)：合成文件 QuickTime 播放。
- [`15-public-sample-resolved.png`](15-public-sample-resolved.png)：获准公开样本匿名解析成功（同版功能候选）。

“在访达中显示”另经 AX 确认选中实际下载文件；该操作未保留合格截图。公开样本在 QuickTime 中播放至 181s 及音频非静音的结论来自运行记录与媒体分析；本轮未保留合格的公开样本播放截图，因此不附截图。

## 未验证项

- 真实前台 rAF 帧时间、输入法、无障碍与 Dock/菜单行为。
- 4 小时 / 50,000 事件、空闲内存/CPU、WebKit XPC 内存及长时稳定性。
- 服务端完全停滞无新数据时的协作取消。
- Windows/Linux 桌面 GUI、真实双击安装、签名、公证与 Gatekeeper 放行。
- ffmpeg 未捆绑；未做主观听感评价；公开样本仅 1 条，不代表平台普适或永久可用。
