"""Normalize yt-dlp info dicts into the unified metadata contract."""

from __future__ import annotations

from datetime import UTC, datetime
from urllib.parse import urlsplit

from .platforms import platform_id_for_url

SCHEMA_VERSION = "1.0"


def _int_or_none(value) -> int | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return int(value)


def _float_or_none(value) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _media_url(value: object) -> str | None:
    if not isinstance(value, str) or any(ord(char) <= 32 for char in value):
        return None
    try:
        parts = urlsplit(value)
        if (
            parts.scheme in {"http", "https"}
            and parts.hostname
            and parts.username is None
            and "\\" not in parts.netloc
        ):
            return value
    except ValueError:
        return None
    return None


def normalize_format(fmt: dict, *, include_media_urls: bool = False) -> dict:
    vcodec = fmt.get("vcodec")
    acodec = fmt.get("acodec")
    watermark = fmt.get("watermark")
    if not isinstance(watermark, bool):
        watermark = None
    return {
        "formatId": str(fmt["format_id"]) if fmt.get("format_id") is not None else "",
        "ext": fmt.get("ext"),
        "width": _int_or_none(fmt.get("width")),
        "height": _int_or_none(fmt.get("height")),
        "fps": _float_or_none(fmt.get("fps")),
        "videoCodec": vcodec,
        "audioCodec": acodec,
        "hasVideo": bool(vcodec and vcodec != "none"),
        "hasAudio": bool(acodec and acodec != "none"),
        "filesizeBytes": _int_or_none(
            fmt.get("filesize") or fmt.get("filesize_approx")
        ),
        "bitrateKbps": _float_or_none(fmt.get("tbr")),
        "protocol": fmt.get("protocol"),
        "watermark": watermark,
        "mediaUrl": _media_url(fmt.get("url")) if include_media_urls else None,
    }


def normalize_metadata(
    info: dict,
    *,
    original_url: str,
    engine_version: str,
    engine_name: str = "yt-dlp",
    fetched_at: str | None = None,
    include_media_urls: bool = False,
) -> dict:
    webpage_url = info.get("webpage_url") or original_url
    formats = [
        normalize_format(fmt, include_media_urls=include_media_urls)
        for fmt in (info.get("formats") or [])
        if isinstance(fmt, dict)
    ]
    subtitle_pairs = {
        (language, sub.get("ext") or "")
        for language, subs in (info.get("subtitles") or {}).items()
        for sub in subs
        if isinstance(sub, dict)
    }
    return {
        "schemaVersion": SCHEMA_VERSION,
        "platform": platform_id_for_url(webpage_url, info.get("extractor_key")),
        "extractor": info.get("extractor_key") or info.get("extractor"),
        "id": str(info["id"]) if info.get("id") is not None else None,
        "title": info.get("title"),
        "url": webpage_url,
        "originalUrl": original_url,
        "uploader": info.get("uploader") or info.get("channel"),
        "durationSeconds": _float_or_none(info.get("duration")),
        "uploadDate": info.get("upload_date"),
        "statistics": {
            key: value if type(value) is int and value >= 0 else None
            for key, value in (
                ("views", info.get("view_count")),
                ("likes", info.get("like_count")),
                ("comments", info.get("comment_count")),
                ("shares", info.get("repost_count")),
                ("favorites", info.get("collect_count")),
            )
        },
        "thumbnailUrl": info.get("thumbnail"),
        "isLive": bool(info.get("is_live")),
        "formats": formats,
        "subtitles": [
            {"language": language, "ext": ext}
            for language, ext in sorted(subtitle_pairs)
        ],
        "fetchedAt": fetched_at or datetime.now(UTC).isoformat(timespec="seconds"),
        "engine": {"name": engine_name, "version": engine_version},
    }
