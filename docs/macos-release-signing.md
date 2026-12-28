# macOS 签名、公证与 GitHub Release 配置清单（0.5.0 技术预览）

- 日期：2026-12-28
- 状态：**流程与 fail-closed 闸门已实现；实际 Developer ID 签名/公证/staple NOT RUN（本机无凭据，未伪造签名通过）；未合并、未打 tag、未创建 Release、未上传安装包；未改仓库 secrets、系统或 AIHOT。**
- 适用范围：`Brath1024/litchi-download` 技术预览 `0.5.0` 的 macOS 11.0+ arm64（Apple Silicon）安装包。

## 1. 安全原则（脚本与工作流共同遵守）

- 凭据只通过本机环境变量、已解锁 Keychain 或 GitHub 加密 Secrets 提供；**不得在聊天、Issue、PR、文档或命令参数中传递私钥/密码/密钥内容**。
- 脚本只校验身份名称与文件可读性，**不读取或打印私钥/证书密码/公证密钥内容、不打印 notarytool 输出正文**；失败只输出状态与固定提示。
- 没有同时配置「Developer ID Application + Developer ID Installer 身份 + Apple 公证配置」时，`desktop/scripts/build-macos-installer.sh` 在任何打包前退出，**不产生 `.pkg`**；`--stage-only` 仅用于无凭据兼容性测试，只产 staged `.app`，不生成安装包、不声明签名。
- 不弱化 Gatekeeper、不移除 quarantine、不 sudo、不写入本机 `/Applications`、不修改系统/仓库设置；CI 仅在一次性 runner 的临时 Keychain 中导入证书并在 `if: always()` 步骤删除。
- 发布只在 CI、签名、公证、staple、产物解包兼容性与 SHA-256 全部通过后创建带附件的正式 Release；任何失败都不会产生「只有源码包」的提前 Release。

## 2. 本机/手动构建环境变量（本地验证或签发机）

| 变量 | 是否必需 | 说明 |
|---|---|---|
| `LITCHI_DEVELOPER_ID_APPLICATION` | 是 | 形如 `Developer ID Application: <Name> (<TEAMID>)`；必须在当前 Keychain 的 `security find-identity -v` 中存在；用于签名嵌套 Mach-O、主程序与 `.app`。 |
| `LITCHI_DEVELOPER_ID_INSTALLER` | 是 | 形如 `Developer ID Installer: <Name> (<TEAMID>)`；用于 `productsign` 签名 `.pkg`。 |
| `LITCHI_NOTARY_KEYCHAIN_PROFILE` | 二选一 | 已用 `xcrun notarytool store-credentials` 存入 Keychain 的 profile 名称（凭据不落仓库）。 |
| `LITCHI_NOTARY_KEY_ID` + `LITCHI_NOTARY_ISSUER_ID` + `LITCHI_NOTARY_KEY_PATH` | 二选一 | App Store Connect API Key（Developer ID 公证权限）的 Key ID、Issuer ID 与 `.p8` 文件路径；脚本仅检查文件可读，由 `notarytool` 读取，不打印内容。 |
| `LITCHI_BUNDLED_PYTHON` / `LITCHI_INSTALLER_OUT` | 否 | 覆盖 CPython 3.12 运行时路径 / 输出目录（默认 `desktop/dist-macos/`，gitignored）。 |

本机命令（凭据就绪后）：

```bash
# 仅检查/构建 staged .app，不产安装包、不签名（无凭据可用）
./desktop/scripts/build-macos-installer.sh --stage-only

# 正式构建：缺任一前置配置即退出，不产生 .pkg
LITCHI_DEVELOPER_ID_APPLICATION='Developer ID Application: ...' \
LITCHI_DEVELOPER_ID_INSTALLER='Developer ID Installer: ...' \
LITCHI_NOTARY_KEYCHAIN_PROFILE='<profile>' \
./desktop/scripts/build-macos-installer.sh
./desktop/scripts/verify-macos-release.sh \
  desktop/dist-macos/litchi-download-0.5.0-macos-arm64.pkg \
  desktop/dist-macos/SHA256SUMS.txt 0.5.0
```

输出（仅在全部步骤成功后出现）：`desktop/dist-macos/litchi-download-0.5.0-macos-arm64.pkg` 与 `SHA256SUMS.txt`。构建顺序：嵌套 Mach-O 签名（`codesign --force --options runtime --timestamp`）→ 主程序与 `.app` 签名 → `codesign --verify --deep --strict` → 压缩 app 提交公证 → `stapler staple/validate` app → `spctl --assess --type execute` → `pkgbuild` 组件包 → `productsign --timestamp` 签名 pkg → `pkgutil --check-signature` 校验 Developer ID Installer → 提交 pkg 公证 → `stapler staple/validate` pkg → `spctl --assess --type install` → 写出 pkg 与 SHA-256 → `verify-macos-release.sh` 复核后保留产物。

## 3. GitHub 仓库安全配置清单（由业主/仓库管理员在 GitHub UI 完成；本次未执行、未修改）

### 3.1 Encrypted Secrets（Settings → Secrets and variables → Actions → Secrets）

| Secret 名称 | 内容（安全存储，勿贴聊天/仓库） |
|---|---|
| `MACOS_APP_CERT_P12_BASE64` | 导出含 Developer ID Application 证书与私钥的 `.p12`（建议含完整证书链）的 base64 单行。 |
| `MACOS_APP_CERT_PASSWORD` | 上述 `.p12` 的导出密码。 |
| `MACOS_INSTALLER_CERT_P12_BASE64` | 导出含 Developer ID Installer 证书与私钥的 `.p12` 的 base64 单行。 |
| `MACOS_INSTALLER_CERT_PASSWORD` | 上述 Installer `.p12` 的导出密码。 |
| `MACOS_NOTARY_KEY_P8_BASE64` | App Store Connect API Key（具备 Developer ID 公证权限）的 `.p8` 文件 base64 单行。 |
| `MACOS_NOTARY_KEY_ID` | 上述 API Key 的 Key ID。 |
| `MACOS_NOTARY_ISSUER_ID` | 上述 API Key 的 Issuer ID。 |

### 3.2 可选仓库变量（Settings → Secrets and variables → Actions → Variables）

| Variable 名称 | 默认 | 说明 |
|---|---|---|
| `MACOS_ARM64_RUNNER` | `macos-14` | 必须指向 **arm64（Apple Silicon）** GitHub-hosted runner 标签；工作流启动时检查 `uname -s == Darwin` 且 `uname -m == arm64`，不满足即失败且不构建/不发布。 |

### 3.3 仓库治理建议（未改动任何设置）

- 限制 `v*` tag 的创建权限给发布负责人；PR 合并到 `main` 后再打唯一匹配版本 tag（`v0.5.0`）。
- 可选：为 `release` 工作流配置受保护 Environment 与 required reviewers；当前工作流不依赖 Environment。
- 不要把上述 Secrets 暴露给 Pull Request 工作流；`release.yml` 仅 `push` `v*` tag 触发，Secrets 只传给 `build-macos` job，`verify-macos-artifact` 与 `release` job 不读取 Secrets。
- 首次配置后先验证签名/公证产物再允许公开发布；当前 `verify-macos-release.sh` 对签名/公证结论采取严格断言，任何一项失败都会停止发布。

## 4. 发布工作流顺序与 fail-closed 行为（`.github/workflows/release.yml`）

1. `gate`（ubuntu，`contents: read`）：版本一致性（`core/pyproject.toml` = `__init__.py` = `v${version}` tag）、校验 tag 提交已合并进 `origin/main`、检查是否已有 Release（已发布则幂等跳过；存在遗留 draft 则失败要求人工清理）。
2. `ci`：复用 `.github/workflows/ci.yml`（`test` + `desktop`）。
3. `build-macos`（arm64 macOS runner，`contents: read`）：先检查 7 个 Secrets 非空且主机为 arm64（缺失立即失败，不输出安装包），再安装隔离依赖（`uv==0.13.6`、CPython 3.12、Rust stable + wasm32 + rustfmt、官方 `wasm-bindgen` 与 `Cargo.lock` 版本一致），导入一次性临时 Keychain/公证密钥，执行 `build-macos-installer.sh`（内部 fail-closed、签名、公证、staple、验证）并由 `verify-macos-release.sh` 独立复核，最后 `if: always()` 删除临时 Keychain 与临时证书/密钥文件，上传签名 `.pkg` + `SHA256SUMS.txt` 为 artifact。
4. `verify-macos-artifact`（macOS，不读取 Secrets）：下载 artifact 后复核 `SHA256SUMS.txt`，重新检查 Developer ID Installer 证书、app Developer ID Application 证书、app/pkg stapler ticket、Gatekeeper execute/install 评估、bundled layout 与纯系统依赖兼容性。
5. `release`（ubuntu，仅此 job `contents: write`，依赖 `gate/ci/build-macos/verify-macos-artifact`）：再次校验 SHA-256 → `gh release create --draft --verify-tag` 连同 `.pkg` 与 `SHA256SUMS.txt` 创建 draft → `gh release download` 下载 draft 附件复核 SHA-256 与逐字节一致 → 才 `gh release edit --draft=false` 公开；任一步失败由 `cleanup` 删除 draft；已存在正式 Release 幂等跳过。**工作流不再在 tag 触发时先创建源码 Release。**

## 5. CPython 嵌套签名与干净 macOS 兼容评估

- 裁剪后的 `.app` 仅有 **4 个 Mach-O**：`Contents/MacOS/litchi-desktop`、`Resources/python/bin/python3.12`、`Resources/python/lib/python3.12/lib-dynload/_crypt.cpython-312-darwin.so`、`_dbm.cpython-312-darwin.so`。均已静态验证为 thin `arm64`、`minos 11.0`、依赖仅为系统路径或 `@rpath`（无 Homebrew、无个人绝对路径）。此前的裁剪路径错误（残留 `libpython3.12.dylib`/Tcl/Tk、`libpython` 带本机绝对 install name）已修正并复验：`bundle_check_ok ... macho=4 arch=arm64 minos<=11.0 deps=system-only`。
- 4 个 Mach-O 均无 entitlements；签名流程对每个嵌套 Mach-O 使用 `codesign --force --options runtime --timestamp --sign <Developer ID Application>`，再签主程序与 `.app`，随后 `codesign --verify --deep --strict` 并断言 `Authority=Developer ID Application:` 与非空 `TeamIdentifier`。Python 可执行文件静态链接 libpython，移除未使用的 `libpython3.12.dylib` 后运行时冒烟通过（CPython 3.12.16、OpenSSL 3.5.9、sqlite3、ctypes、yt-dlp 2026.12.12）。
- 公证/装订流程同时对 `.app`（压缩 zip 提交）与 `.pkg` 分别提交 Apple notary service，并在接受后分别 `stapler staple` + `stapler validate`；`verify-macos-release.sh` 解包 `.pkg` 后再次验证 app 与 pkg 的签名、票券、Gatekeeper 与 bundle 兼容性。`productsign --timestamp` 为 `.pkg` 加可信时间戳。
- **NOT RUN（缺凭据）**：实际 `codesign`、`productsign`、`notarytool submit --wait`、`stapler`、`spctl` 接受路径、干净 macOS 实机/VM 双击安装与首次启动、`.icns` 图标与可见前台窗口。本机仅有 Apple Development 证书，实际签名/公证结论必须等配置 Secrets 后在发布流程中验证；不得把本候选标为已签名或可用。
- 运行时依赖保持自含（捆绑 CPython + yt-dlp + 核心；未捆绑 ffmpeg/ffprobe，单文件直链下载已验证不需要，多流合并需用户 PATH 自备 ffmpeg）；无外部包管理器/开发工具要求；`macOS 11.0+ arm64` 仅此架构。

## 6. 依赖许可评估

| 组件 | 许可 / 状态 |
|---|---|
| 本项目 | Apache-2.0（`LICENSE` / `NOTICE` 随包） |
| CPython 3.12.16 | PSF-2.0（`lib/python3.12/LICENSE.txt` 与 `Resources/licenses/CPython-3.12.16-LICENSE.txt` 随包） |
| yt-dlp 2026.12.12 | The Unlicense（随包 `yt-dlp-2026.12.12-UNLICENSE.txt`；仅外部依赖调用，不复制源码） |
| Rust macOS 依赖 | 218 个外部 crate（`Rust-dependencies.txt` 221 行含 3 个本地 crate）：MIT/Apache-2.0/BSD/MPL-2.0/Unicode-3.0/Zlib 等，**无 GPL/AGPL/LGPL**；MPL-2.0 5 个（`cssparser`、`cssparser-macros`、`dtoa-short`、`option-ext`、`selectors`）；205 个 crate 随包复制了许可证文件，13 个 crate 归档本身未带许可证文件（`alloc-stdlib`、`block2`、`dispatch2`、`objc2`、`objc2-app-kit`、`objc2-core-foundation`、`objc2-encode`、`objc2-exception-helper`、`objc2-foundation`、`objc2-quartz-core`、`objc2-web-kit`、`plist`、`selectors`），已在清单保留声明许可标识。 |
| res-downloader | Apache-2.0，仅只读参考未复用代码 |
| Go 模块 | 仅本模块，无第三方依赖 |
| ffmpeg / ffprobe | 未捆绑；多流合并需用户自备，避免再分发构建许可问题 |

**待法务/发布复核项**：13 个 crate（尤其 MPL-2.0 的 `selectors`）归档未附带许可证文本；公开发布前建议补齐对应标准许可证文本/源码可得性说明（或确认随包声明与 crates.io 来源足够），本候选暂未改动这些 crate 的许可文本。

## 7. 本轮无凭据/静态测试证据（2026-12-28，本机 arm64 macOS 27.3）

| 测试 | 命令 | 结果 |
|---|---|---|
| Fail-closed 闸门测试 | `./desktop/scripts/test-macos-release-gates.sh` | 全部通过：无配置、错误身份类型、缺公证配置、公证密钥文件不存在、身份不在 Keychain 5 个用例均退出 1 且 **0 个 `.pkg` 生成**；`verify-macos-release.sh` 拒绝 dummy/未签名包；`check-macos-bundle.sh` 拒绝不完整 app；shell 语法与工作流依赖静态检查通过 |
| Stage-only 兼容性构建 | `LITCHI_INSTALLER_OUT=<temp> ./desktop/scripts/build-macos-installer.sh --stage-only` | `bundle_check_ok ... macho=4 arch=arm64 minos<=11.0 deps=system-only`；staged app 59,150,336 bytes；**未生成 `.pkg`**；裁剪后运行时 `env -i PATH=/usr/bin:/bin` 冒烟导入 CPython 3.12.16/OpenSSL 3.5.9/sqlite3/ctypes/yt-dlp 2026.12.12 通过 |
| 无凭据隐藏 WebView 验证 | `node desktop/scripts/verify-macos-package.mjs <staged-app>` | `ok:true`，11/11 checks 通过（首启健康、解析 `clip.mp4`、本机合成媒体下载与 manifest SHA-256 一致、取消/错误、无残留进程；无窗口、无 `/Applications` 安装；启动就绪 1335.7ms、下载 197ms、取消→DOM 110ms） |
| 签名发布校验负向测试 | `./desktop/scripts/verify-macos-release.sh <旧未签名候选或 dummy> ...` | 退出 1（拒绝非 Developer ID 签名/无效包），不伪造通过 |
| 工作流静态检查 | Ruby YAML 解析 + 断言（5 个 job、权限、needs、Secrets 仅 build-macos、唯一 `gh release create` 在 release job、draft→下载校验→undraft、gate 检查 main 祖先与版本/tag） | 通过；`bash -n` 所有脚本、`node --check` 验证脚本通过；`ci.yml` YAML 仍有效 |

## 8. 未完成与下一步（阻塞保持）

1. 本机无 Developer ID Application/Installer 与公证凭据：实际签名/公证/staple/干净 macOS 验收 **NOT RUN**；当前无签名 `.pkg` 产物（旧未签名候选 `desktop/dist-macos/litchi-download-0.5.0-macos-arm64-unsigned-candidate.pkg` 仅历史内部验证，禁止发布）。
2. 需由业主/管理员按 §3 配置 GitHub Encrypted Secrets 与（如需）`MACOS_ARM64_RUNNER`；不在聊天传凭据、不修改仓库 Secrets 的约定下由管理员在 GitHub UI 操作。
3. 改动（PR #2 分支）需总监审核合并到 `main`；合并且 Secrets 配置后，才可按仓库标签方案打唯一匹配 `v0.5.0` tag 触发签名/公证/staple/校验/Release 流程；本 worker 未打 tag、未创建 Release、未上传产物、未改仓库设置。
4. 公开前复核：实际签名/公证结果、干净 macOS 双击安装/首次启动、13 个 crate 许可证文本/法务确认；其余真实第三方平台/可见前台窗口/长时稳定性等既有边界不变。
