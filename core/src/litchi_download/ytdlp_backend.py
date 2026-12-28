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
