"""Resolve a public URL to unified metadata via the external yt-dlp dependency."""

from __future__ import annotations

from . import douyin_public
from .cookies import (
    cookie_error_from_failure,
    normalize_cookie_source,
)
from .douyin import DouyinNormalizeError, prepare_url
from .metadata import normalize_metadata
from .ytdlp_backend import (
    DiagnosticLogger,
    configure_plugin_dirs,
    prepare_cookie_options,
    youtube_dl_class,
    ytdlp_version,
)


class ResolveError(RuntimeError):
    def __init__(self, message: str, code: str | None = None):
        super().__init__(message)
        self.code = code


def resolve(
    url: str,
    *,
    cookies_from_browser: str | None = None,
    cookies_file: str | None = None,
    include_media_urls: bool = False,
) -> dict:
    cookie_options = normalize_cookie_source(cookies_from_browser, cookies_file)
    try:
        normalized_url, _ = prepare_url(url)
    except DouyinNormalizeError as exc:
        raise ResolveError(str(exc), code=exc.code) from exc
    url = normalized_url
    if douyin_public.is_enabled():
        video_id = douyin_public.video_id_from_canonical_url(url)
        if video_id:
            try:
                return douyin_public.resolve_public_video(
                    video_id, canonical_url=url, include_media_urls=include_media_urls
                )
            except douyin_public.DouyinPublicError:
                pass
    configure_plugin_dirs()
    logger = DiagnosticLogger()
    opts = {
        "skip_download": True,
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "logger": logger,
        "socket_timeout": 15,
        "cachedir": False,
    }
    prepare_cookie_options(opts, cookie_options)
    ydl_class = youtube_dl_class()
    try:
        with ydl_class(opts) as ydl:
            if "cookiefile" in cookie_options:
                # Read-only cookie source: never write the user's selected file.
                ydl.save_cookies = lambda: None
            info = ydl.extract_info(url, download=False)
    except Exception as exc:
        cookie_error = cookie_error_from_failure(
            exc,
            cookie_source_selected=bool(cookie_options),
            permission_signal=logger.permission_denied,
            unavailable_signal=logger.cookie_unavailable,
        )
        if cookie_error is not None:
            raise cookie_error from None
        raise
    if not info:
        raise ResolveError("yt-dlp returned no metadata")
    if info.get("_type") == "playlist":
        info = next((entry for entry in info.get("entries") or [] if entry), None)
        if info is None:
            raise ResolveError("yt-dlp playlist has no entries")
    return normalize_metadata(
        info,
        original_url=url,
        engine_version=ytdlp_version(),
        include_media_urls=include_media_urls,
    )
