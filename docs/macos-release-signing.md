# macOS 签名/公证配置与 unsigned 技术预览发布清单（0.5.0）

- 日期：2026-12-28
- **最新业主指令（覆盖前台发布门槛）**：本次 v0.5.0 技术预览**无需公证，直接打包发布**；停止将 Developer ID/公证作为本次门槛。明确标注 **unsigned / unnotarized**、**macOS arm64（Apple Silicon）**、**系统可能阻止运行**，**不提供绕过 Gatekeeper 的指引**。
- 当前状态：**unsigned/unnotarized macOS arm64 预发布包已在本机无凭据验证通过（尚未发布）；未合并 PR #2、未打 tag、未创建 Release、未上传安装包；未改仓库 secrets/设置、系统或 AIHOT。**
- 适用范围：`Brath1024/litchi-download` 技术预览 `0.5.0`，仅 macOS 11.0+ arm64（Apple Silicon）；无 x86_64/universal/Windows/Linux 安装包。

## 1. 本次预发布安全原则（unsigned/unnotarized）

- 产物文件名、Release 标题与正文、双语 README 均明确写 **unsigned / unnotarized**、macOS arm64、系统可能阻止运行；不写任何 Gatekeeper 绕过步骤（不提示 xattr/右键绕过等），不改 Gatekeeper 设置、不 `spctl --master-disable`、不去 quarantine。
- 不要求/不读取/不打印任何签名凭据或公证密钥；`release.yml` 的 unsigned 预发布流程不引用 GitHub Secrets，只需要可选 arm64 runner 变量 `MACOS_ARM64_RUNNER`（默认 `macos-14`，必须 arm64；不满足则失败不构建/不发布）。
- `desktop/scripts/build-macos-installer.sh --unsigned-prerelease` 显式进入无签名预览构建；脚本仍保留默认 fail-closed 签名路径作为未来可选正式发布方案（缺 Developer ID/公证配置即退出、不产 `.pkg`），但**不作为本次门槛**；`--stage-only` 仅用于无凭据兼容性测试（仅 staged `.app`，无 `.pkg`）。
- 任何安装包都必须先在隔离临时路径解包/隐藏原生 WKWebView 无头验证（首启健康、解析、本机合成媒体下载/cancel、无残留进程、许可清单、SHA-256），不安装到 `/Applications`、不弹可见窗口。
- 发布仅在 CI、unsigned 构建、预览标签校验、产物 SHA-256/解包兼容/许可验证全部通过后创建带附件的 **GitHub prerelease**；tag 不再提前发源码版；任一步失败不留下公开 Release（draft 清理）。

## 2. 本次预发布配置（无需 Secrets；不得提前打 tag）

| 项目 | 要求 / 状态 |
|---|---|
| 仓库 | 仅 `Brath1024/litchi-download`；本次未改仓库设置或 Secrets。 |
| 标签 | 唯一匹配 `v0.5.0`；**必须等总监合并 PR #2 到 `main` 后**，从准确合并后的 `main` SHA 核对 CI/构建/哈希再打 tag；tag 提交必须是 `origin/main` 祖先（`gate` 强制校验）。 |
| GitHub Actions 权限 | 工作流顶层 `contents: read`；仅最终 `release` job 为 `contents: write`；不需要任何加密 Secrets。 |
| 可选运行变量 | `MACOS_ARM64_RUNNER`（默认 `macos-14`）必须指向 arm64 macOS runner；`build-macos` 启动时检查 `uname -s == Darwin && uname -m == arm64`，不满足即失败。 |
| 发布形态 | GitHub **prerelease**，附件仅 `litchi-download-0.5.0-macos-arm64-unsigned-unnotarized.pkg` + `SHA256SUMS.txt`；标题/正文/文件名保留 unsigned/unnotarized 标注与系统可能阻止说明。 |
| 重复/抢发保护 | `gate` 检查 `v${version}` 与版本一致、tag 提交已合并 `origin/main`、已存在正式/prerelease Release 则幂等跳过、遗留 draft 则失败要求人工清理；`release` job 再检查已存在则跳过；draft 创建→下载校验附件 SHA-256/字节一致→才公开；失败自动删 draft。 |

本机预发布构建与验证（无需任何凭据）：

```bash
./desktop/scripts/build-macos-installer.sh --unsigned-prerelease
./desktop/scripts/verify-macos-prerelease.sh \
  desktop/dist-macos/litchi-download-0.5.0-macos-arm64-unsigned-unnotarized.pkg \
  desktop/dist-macos/SHA256SUMS.txt 0.5.0
node desktop/scripts/verify-macos-package.mjs \
  desktop/dist-macos/litchi-download-0.5.0-macos-arm64-unsigned-unnotarized.pkg
```

## 3. Release 工作流顺序（`.github/workflows/release.yml`，unsigned prerelease）

1. `gate`（ubuntu，`contents: read`）：版本一致性（`core/pyproject.toml` = `__init__.py` = `v${version}` tag）、校验 tag 提交已合并进 `origin/main`、已发布 Release 幂等跳过、遗留 draft 失败。
2. `ci`：复用 `.github/workflows/ci.yml`（`test` + `desktop`）。
3. `build-macos`（arm64 macOS runner，`contents: read`，无 Secrets）：安装隔离依赖（`uv==0.13.6`、CPython 3.12、Rust stable + wasm32 + rustfmt、与 `Cargo.lock` 一致的官方 `wasm-bindgen`、ffmpeg 合成媒体夹具编码器）→ `build-macos-installer.sh --unsigned-prerelease` → `verify-macos-prerelease.sh`（SHA-256、明确无签名/无公证/无 staple 标签断言、解包 bundle/许可证检查）→ `node verify-macos-package.mjs <pkg>`（隐藏原生 WKWebView：核心首启健康、解析 `clip.mp4`、本机回环合成媒体下载与 manifest SHA-256 一致、取消/错误、无残留进程）→ 上传上述 `.pkg` + `SHA256SUMS.txt` 为 artifact。
4. `verify-macos-artifact`（macOS，不读取 Secrets）：下载 artifact，独立复核 `shasum -a 256 -c` 与 `verify-macos-prerelease.sh`（标签、解包兼容、许可清单）。
5. `release`（ubuntu，仅此 job `contents: write`，依赖 `gate/ci/build-macos/verify-macos-artifact`）：再次校验 SHA-256 → `gh release create --draft --prerelease --verify-tag` 附 `.pkg` + `SHA256SUMS.txt` → `gh release download` 下载 draft 附件复核 SHA-256 与逐字节一致 → `gh release edit --draft=false` 公开；失败删除 draft；随后 `gh release view` 断言 `isDraft=false`、`isPrerelease=true` 且两个附件存在。**不再在 tag 触发时先发源码版。**

## 4. 本次 unsigned 预览产物与无凭据验收证据（2026-12-28，本机 Apple Silicon / macOS 27.3）

| 项目 | 结果 |
|---|---|
| 产物 | `desktop/dist-macos/litchi-download-0.5.0-macos-arm64-unsigned-unnotarized.pkg`，18,146,049 bytes（17M），SHA-256 `2ccd9b08d60b44793d184bb0874783ab099941a38c1bdaef65577dbe9a80bf05`；`SHA256SUMS.txt` 一致 |
| 标签/签名状态 | `pkgutil --check-signature` → `Status: no signature`；app `Signature=adhoc`、`TeamIdentifier=not set`、`Info.plist=not bound`；未公证、未 staple；Gatekeeper 评估退出 1（预期，不绕过）；`verify-macos-prerelease.sh` → `prerelease_verification_ok ... signed=false notarized=false stapled=false unsigned_unnotarized_label=true bundle_checked=true license_manifest_checked=true` |
| 干净 macOS 兼容/裁剪 | `bundle_check_ok ... macho=4 arch=arm64 minos<=11.0 deps=system-only`；4 个 Mach-O = `litchi-desktop`、`python3.12`、`_crypt`、`_dbm`；无 Tk/libpython 残留/绝对 install name；裁剪后运行时 `env -i PATH=/usr/bin:/bin` 可导入 CPython 3.12.16、OpenSSL 3.5.9、sqlite3、ctypes、yt-dlp 2026.12.12 |
| 隐藏原生 WKWebView 验收 | `node verify-macos-package.mjs <pkg>` → `ok:true` 11/11：首启健康「核心已连接 · v0.5.0」、解析 `clip.mp4` options `["", "mp4"]`、合成媒体下载成功、manifest SHA-256 与 4,184 B 合成 clip 一致（`d88c185d140fc490ec0c96998be1357634dfc0bed06d8f787919ae496efeef30`）、`ffmpeg.available=false`（未捆绑、单文件下载不需要）、取消→DOM 124ms、启动就绪 1544.5ms、下载 356ms、无残留进程；无窗口/无 `/Applications` 安装；仅临时合成媒体 |
| 负向/闸门测试 | `./desktop/scripts/test-macos-release-gates.sh` → `ALL_RELEASE_GATE_TESTS_OK`：无配置/错误身份类型/缺公证/key 文件缺失/身份不在 Keychain 的签名路径均 exit 1 且 0 个 `.pkg`；签名 verifier 与 unsigned 预览 verifier 均拒绝 dummy 包；bundle checker 拒绝不完整 app；工作流静态断言（5 job、权限、needs、无 Secrets、唯一 `gh release create` 在 release job、draft→下载校验→undraft、`--prerelease`、无 `pull_request_target`/`write-all`、gate main 祖先/版本/tag 检查）通过；`bash -n` 所有脚本、`node --check`、全部 `run` 块语法检查通过 |
| 许可 | 项目 Apache-2.0、CPython PSF-2.0、yt-dlp Unlicense 随包；Rust macOS 218 个外部 crate 无 GPL/AGPL/LGPL（MPL-2.0 5 个）；205 个 crate 随包许可证文件，13 个归档无许可证文件（`alloc-stdlib`、`block2`、`dispatch2`、`objc2*`、`plist`、`selectors`）为公开前复核项；ffmpeg/ffprobe 未捆绑；Go 无第三方；`verify-macos-prerelease.sh` 检查许可证清单存在且无 GPL/AGPL/LGPL 标识 |

## 5. 评估与已知限制

- **签名/公证 NOT RUN**：本机仅有 Apple Development 证书、无 Developer ID Application/Installer 与公证凭据；本次明确不做签名/公证/staple，不伪造签名通过。未来如改正式签名发布，保留 `build-macos-installer.sh` 默认 fail-closed 签名路径、`verify-macos-release.sh`、`docs` 中可选 Secrets 清单（`MACOS_APP_CERT_P12_BASE64`、`MACOS_APP_CERT_PASSWORD`、`MACOS_INSTALLER_CERT_P12_BASE64`、`MACOS_INSTALLER_CERT_PASSWORD`、`MACOS_NOTARY_KEY_P8_BASE64`、`MACOS_NOTARY_KEY_ID`、`MACOS_NOTARY_ISSUER_ID`）——**本次 prerelease 不需要配置这些 Secrets**。
- **CPython 嵌套签名评估**：裁剪后仅 4 个 arm64 Mach-O、无 entitlements、程序静态链接 libpython、无 Homebrew/个人绝对依赖；未来签名时按嵌套 Mach-O→主程序→app hardened runtime+timestamp 签名并对 app/pkg 分别公证+staple（当前 unsigned 预览不执行）。
- **未验证限制**：未真实双击安装到 `/Applications`、未执行可见前台窗口/生产 `litchi-desktop` 可见首次启动（无弹窗约束）、未验证 Gatekeeper 交互；系统可能阻止 unsigned 包运行，不提供绕过指引；无 `.icns` 图标；无自动更新；真实第三方平台未验证；可见窗口 rAF/长时稳定性等既有边界不变。

## 6. 后续步骤（阻塞于合并，尚未执行）

1. 总监审核并合并 PR #2（`Brath1024/release-installers` → `main`）；本 worker 不合并 main、不提前打 tag。
2. 从合并后的准确 `main` SHA 核对 CI/构建/哈希与 unsigned 包（`build-macos-installer.sh --unsigned-prerelease` + `verify-macos-prerelease.sh` + `verify-macos-package.mjs`）。
3. 由发布负责人推送唯一匹配 `v0.5.0` tag，触发 `release.yml` 构建/校验/创建 **GitHub prerelease** 并上传 `litchi-download-0.5.0-macos-arm64-unsigned-unnotarized.pkg` + `SHA256SUMS.txt`。
4. 发布后核验公开下载的 `.pkg` 与 `SHA256SUMS.txt` 的 SHA-256 与本地/CI 一致，并复核 Release 标注（unsigned/unnotarized、macOS arm64、系统可能阻止）；如有需要再补齐 13 个 crate 许可证文本复核。
