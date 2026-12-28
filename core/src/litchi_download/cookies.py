"""Explicit local cookie source validation and safe user-facing error mapping.

Cookie values are never read, printed, persisted, uploaded, or written to task
payloads/manifests. Only the user-selected source (browser name or file path) is
passed to yt-dlp at operation time.
"""

from __future__ import annotations

import os
import stat
from pathlib import Path

SUPPORTED_BROWSERS = (
    "chrome",
    "safari",
    "edge",
    "firefox",
    "chromium",
    "brave",
    "opera",
    "vivaldi",
    "whale",
)
MAX_COOKIE_FILE_PATH = 1024

COOKIE_ERROR_CODES = frozenset(
    {
        "invalid_cookie_source",
        "cookies_required",
        "cookies_permission_denied",
        "cookies_unavailable",
    }
)

COOKIES_REQUIRED_MESSAGE = (
    "该链接需要本机浏览器的新鲜 Cookie 才能解析或下载。请在「Cookie 来源」中显式选择"
    "本机浏览器（Chrome/Safari/Edge/Firefox 等），或主动选择一个 cookie 文件后重试；"
    "本应用不会自动读取默认浏览器，也不会打印、保存、上传或写入 Cookie。"
)
COOKIES_PERMISSION_DENIED_MESSAGE = (
    "无法读取所选来源的本机 Cookie：系统拒绝了权限访问，或 macOS 钥匙串需要交互授权。"
    "请先解锁「登录」钥匙串，在系统授权弹窗出现时点击「允许」或「始终允许」；若此前已拒绝，"
    "请打开「钥匙串访问」→「登录」→ 找到所选浏览器的 Safe Storage 项 →「访问控制」中允许"
    "当前应用后重试。本应用未取得 Cookie，解析/下载未完成。"
)
COOKIES_UNAVAILABLE_MESSAGE = (
    "未找到所选来源的本机 Cookie：所选浏览器没有可用的 Cookie 数据库，或 cookie 文件不存在、"
    "不可读或格式不受支持（需 Netscape cookies.txt 格式）。请确认浏览器已安装并使用过，"
    "或重新选择一个有效的 cookie 文件后重试；本应用未读取或保存 Cookie 内容。"
)
INVALID_BROWSER_MESSAGE = (
    "不支持的本机浏览器选项。仅支持：chrome、safari、edge、firefox、chromium、brave、"
    "opera、vivaldi、whale。"
)
BOTH_SOURCES_MESSAGE = (
    "Cookie 来源只能选择一种：本机浏览器或 cookie 文件，不能同时指定。"
)
INVALID_FILE_MESSAGE = "所选 cookie 文件不可用：需要由你主动选择一个可读取的普通文件（不是目录或特殊文件）。"

_PERMISSION_MARKERS = (
    "find-generic-password failed",
    "cannot decrypt",
    "could not decrypt",
    "failed to decrypt",
    "no key found",
    "failed to read from keyring",
    "keychain",
    "keyring",
    "safe storage",
    "permission denied",
    "permissionerror",
    "operation not permitted",
    "errsec",
    "user interaction is not allowed",
    "not authorized",
    "access denied",
)
_UNAVAILABLE_MARKERS = (
    "cookies database",
    "custom safari cookies database",
    "failed to load cookies",
    "does not look like a netscape",
    "must be netscape",
    "netscape formatted",
    "unable to open database",
    "database is locked",
    "could not find local state",
)


class CookieSourceError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


class CookieError(RuntimeError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def normalize_cookie_source(
    cookies_from_browser: str | None = None,
    cookies_file: str | None = None,
) -> dict:
    """Validate an explicit source without reading any cookie data."""
    browser = None
    file_value = None
    if cookies_from_browser is not None:
        if not isinstance(cookies_from_browser, str):
            raise CookieSourceError("invalid_cookie_source", INVALID_BROWSER_MESSAGE)
        browser = cookies_from_browser.strip().lower()
        if not browser:
            raise CookieSourceError("invalid_cookie_source", INVALID_BROWSER_MESSAGE)
    if cookies_file is not None:
        if not isinstance(cookies_file, str):
            raise CookieSourceError("invalid_cookie_source", INVALID_FILE_MESSAGE)
        raw = cookies_file.strip()
        if (
            not raw
            or len(raw) > MAX_COOKIE_FILE_PATH
            or "\x00" in raw
            or any(ord(char) < 0x20 or ord(char) == 0x7F for char in raw)
        ):
            raise CookieSourceError("invalid_cookie_source", INVALID_FILE_MESSAGE)
        path = Path(raw).expanduser()
        if not path.is_absolute():
            raise CookieSourceError("invalid_cookie_source", INVALID_FILE_MESSAGE)
        try:
            info = os.stat(path)
        except OSError as exc:
            raise CookieSourceError(
                "invalid_cookie_source", INVALID_FILE_MESSAGE
            ) from exc
        if not stat.S_ISREG(info.st_mode) or not os.access(path, os.R_OK):
            raise CookieSourceError("invalid_cookie_source", INVALID_FILE_MESSAGE)
        file_value = str(path)
    if browser and file_value:
        raise CookieSourceError("invalid_cookie_source", BOTH_SOURCES_MESSAGE)
    if browser:
        if browser not in SUPPORTED_BROWSERS:
            raise CookieSourceError("invalid_cookie_source", INVALID_BROWSER_MESSAGE)
        return {"cookiesfrombrowser": (browser,)}
    if file_value:
        return {"cookiefile": file_value}
    return {}


def _exception_chain_text(exc: BaseException) -> str:
    parts: list[str] = []
    seen: set[int] = set()
    current: BaseException | None = exc
    for _ in range(16):
        if current is None or id(current) in seen:
            break
        seen.add(id(current))
        parts.append(type(current).__name__)
        parts.append(str(current))
        current = current.__cause__ or current.__context__
    return " | ".join(parts)


def cookie_error_from_failure(
    exc: BaseException,
    *,
    cookie_source_selected: bool = False,
    permission_signal: bool = False,
    unavailable_signal: bool = False,
) -> CookieError | None:
    """Map cookie-related failures to actionable Chinese errors without raw secrets."""
    text = _exception_chain_text(exc).lower()
    if cookie_source_selected and (
        permission_signal or any(marker in text for marker in _PERMISSION_MARKERS)
    ):
        return CookieError(
            "cookies_permission_denied", COOKIES_PERMISSION_DENIED_MESSAGE
        )
    if cookie_source_selected and (
        unavailable_signal or any(marker in text for marker in _UNAVAILABLE_MARKERS)
    ):
        return CookieError("cookies_unavailable", COOKIES_UNAVAILABLE_MESSAGE)
    if "fresh cookies" in text or "fresh cookie" in text:
        return CookieError("cookies_required", COOKIES_REQUIRED_MESSAGE)
    return None
