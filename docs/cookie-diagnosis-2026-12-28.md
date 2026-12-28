# 抖音短链 Cookie 诊断记录（2026-12-28）

- 目标短链（业主明确提供）：`https://v.douyin.com/huYyB1zSRL8/`
- 原则：不绕过访问控制/风控，不登录账号，不读取、不打印、不保存、不上传 Cookie 内容；仅记录退出码、结构化错误码与交互现象。
- 诊断环境：本机 macOS arm64，仓库 `core/src` + `core/.venv`（`yt-dlp==2026.12.12`）。

## 1. 匿名（未提供任何 Cookie 来源）

命令：`python -m litchi_download resolve 'https://v.douyin.com/huYyB1zSRL8/'`

结果：退出码 `1`，stderr 结构化错误：

```json
{
  "ok": false,
  "error": {
    "code": "cookies_required",
    "message": "该链接需要本机浏览器的新鲜 Cookie 才能解析或下载。请在「Cookie 来源」中显式选择本机浏览器（Chrome/Safari/Edge/Firefox 等），或主动选择一个 cookie 文件后重试；本应用不会自动读取默认浏览器，也不会打印、保存、上传或写入 Cookie。"
  }
}
```

结论：短链规范化成功，yt-dlp 对抖音返回 Fresh cookies 需求；新核心已将其映射为 `cookies_required` 可操作中文提示，而不是泛化的 `download_failed` / `resolve_failed`。

## 2. 显式本机 Safari 授权范围

命令：`python -m litchi_download resolve --cookies-from-browser safari 'https://v.douyin.com/huYyB1zSRL8/'`

结果：在 40 秒限制内以退出码 `1` 结束，stderr 为 `cookies_required`（同上中文提示）。

说明：yt-dlp 从 Safari 本机 Cookie 存储完成读取尝试（未出现权限/钥匙串错误），但未获得该短链可用的新鲜 Cookie；未输出/保存任何 Cookie 内容。

## 3. 显式本机 Chrome 授权范围

命令：`python -m litchi_download resolve --cookies-from-browser chrome 'https://v.douyin.com/huYyB1zSRL8/'`

结果：调用触发 macOS Keychain（`SecurityAgent`）授权交互弹窗；在无人点击/未授权的情况下，命令等待 80 秒后被终止（退出码 `142`，stdout/stderr 均为 0 字节）。

说明：符合 macOS Chrome Safe Storage 钥匙串保护预期；本次未点击、未授权、未绕过 Keychain，也未读取到或打印任何凭据内容。应用中若钥匙串被拒绝/锁定/需要交互失败（yt-dlp 记录 `find-generic-password failed` / `cannot decrypt ... no key found` 等非敏感信号且最终回落到 Fresh cookies 错误），核心按优先级映射为 `cookies_permission_denied` 中文错误并说明授权步骤（解锁「登录」钥匙串、系统弹窗点击「允许/始终允许」、或在「钥匙串访问→登录→Safe Storage 项→访问控制」中允许当前应用后重试），不会伪装成功。

## 4. 结论

- 匿名与显式 Safari 均明确需要可用的新鲜 Cookie；显式 Chrome 需用户本人完成 macOS 钥匙串交互授权后重试。
- 应用不会自动读取默认浏览器，且只在用户主动点击解析/下载时把用户显式选择的来源交给本机 yt-dlp；Cookie 内容不进入日志、输出、任务 payload、manifest 或上传。
- 本记录不包含任何 Cookie 值、cookie 文件路径或凭据内容。
