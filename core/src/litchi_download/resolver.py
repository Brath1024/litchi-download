"""Resolve a public URL to unified metadata via the external yt-dlp dependency."""

from __future__ import annotations

from .douyin import DouyinNormalizeError, prepare_url
from .metadata import normalize_metadata
from .ytdlp_backend import (
    SilentLogger,
    configure_plugin_dirs,
    youtube_dl_class,
    ytdlp_version,
)


class ResolveError(RuntimeError):
    pass


def resolve(url: str) -> dict:
    try:
        normalized_url, _ = prepare_url(url)
    except DouyinNormalizeError as exc:
        raise ResolveError(str(exc)) from exc
    url = normalized_url
    configure_plugin_dirs()
    opts = {
        "skip_download": True,
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "logger": SilentLogger(),
        "socket_timeout": 15,
        "cachedir": False,
    }
    ydl_class = youtube_dl_class()
    with ydl_class(opts) as ydl:
        info = ydl.extract_info(url, download=False)
    if not info:
        raise ResolveError("yt-dlp returned no metadata")
    if info.get("_type") == "playlist":
        info = next((entry for entry in info.get("entries") or [] if entry), None)
        if info is None:
            raise ResolveError("yt-dlp playlist has no entries")
    return normalize_metadata(info, original_url=url, engine_version=ytdlp_version())
