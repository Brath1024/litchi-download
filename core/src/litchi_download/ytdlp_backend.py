"""Thin wrapper around the external yt-dlp dependency (installed, never vendored)."""

from __future__ import annotations

import importlib.metadata
from pathlib import Path


def configure_plugin_dirs() -> None:
    root = Path(__file__).resolve().parents[2] / "plugins"
    if not (root / "litchi_douyin" / "yt_dlp_plugins").is_dir():
        return
    try:
        from yt_dlp.globals import plugin_dirs as ytdlp_plugin_dirs
    except ImportError:
        return
    entry = str(root)
    if entry not in ytdlp_plugin_dirs.value:
        ytdlp_plugin_dirs.value = [*ytdlp_plugin_dirs.value, entry]


def ytdlp_version() -> str:
    try:
        return importlib.metadata.version("yt-dlp")
    except importlib.metadata.PackageNotFoundError:
        return "unavailable"


def youtube_dl_class():
    try:
        from yt_dlp import YoutubeDL
    except ImportError as exc:
        raise RuntimeError(
            "yt-dlp is not installed; install core dependencies first"
        ) from exc
    return YoutubeDL


class SilentLogger:
    """Keep yt-dlp's console output off the CLI's machine-readable stdio."""

    def debug(self, message):
        pass

    def warning(self, message):
        pass

    def error(self, message):
        pass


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
    "operation not permitted",
    "errsec",
    "user interaction is not allowed",
    "not authorized",
    "access denied",
)
_UNAVAILABLE_MARKERS = (
    "cookies database",
    "failed to load cookies",
    "does not look like a netscape",
    "must be netscape",
    "netscape formatted",
    "unable to open database",
    "database is locked",
)


class DiagnosticLogger(SilentLogger):
    """Silent logger that only keeps non-sensitive boolean failure signals."""

    def __init__(self):
        self.permission_denied = False
        self.cookie_unavailable = False

    def _scan(self, message):
        text = str(message).lower()
        if any(marker in text for marker in _PERMISSION_MARKERS):
            self.permission_denied = True
        if any(marker in text for marker in _UNAVAILABLE_MARKERS):
            self.cookie_unavailable = True

    def warning(self, message):
        self._scan(message)

    def error(self, message):
        self._scan(message)


def suppress_cookie_console_output() -> None:
    """Prevent yt-dlp's cookie-file parser from echoing raw malformed lines."""
    try:
        from yt_dlp import cookies as ytdlp_cookies
    except ImportError:
        return
    if not getattr(ytdlp_cookies, "_litchi_cookie_console_suppressed", False):
        ytdlp_cookies.write_string = lambda *args, **kwargs: None
        ytdlp_cookies._litchi_cookie_console_suppressed = True


def prepare_cookie_options(opts: dict, cookie_options: dict) -> None:
    opts.update(cookie_options)
    if "cookiefile" in cookie_options:
        suppress_cookie_console_output()
