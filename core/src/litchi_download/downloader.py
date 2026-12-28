"""Download media via external yt-dlp, optional ffmpeg merge, and manifest output."""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

from .cookies import cookie_error_from_failure, normalize_cookie_source
from .douyin import DouyinNormalizeError, prepare_url
from .manifest import build_manifest, write_manifest
from .platforms import platform_id_for_url
from .ytdlp_backend import (
    DiagnosticLogger,
    configure_plugin_dirs,
    prepare_cookie_options,
    youtube_dl_class,
    ytdlp_version,
)


class DownloadError(RuntimeError):
    pass


def _ffmpeg_binary(ffmpeg_location: str | None) -> str | None:
    if not ffmpeg_location:
        return shutil.which("ffmpeg")
    path = Path(ffmpeg_location)
    if path.is_dir():
        path = path / "ffmpeg"
    return str(path)


def ffmpeg_info(ffmpeg_location: str | None = None) -> dict:
    binary = _ffmpeg_binary(ffmpeg_location)
    if not binary:
        return {"available": False, "version": None}
    try:
        result = subprocess.run(
            [binary, "-version"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except OSError as exc:
        return {"available": False, "version": None, "error": str(exc)}
    first_line = (result.stdout or result.stderr or "").splitlines()[:1]
    match = re.search(r"ffmpeg version (\S+)", first_line[0] if first_line else "")
    return {
        "available": result.returncode == 0,
        "version": match.group(1) if match else (first_line[0] if first_line else None),
    }


def merge_audio_video(
    video: str | Path,
    audio: str | Path,
    output: str | Path,
    *,
    ffmpeg_location: str | None = None,
) -> Path:
    binary = _ffmpeg_binary(ffmpeg_location)
    if not binary:
        raise DownloadError("ffmpeg not found")
    out = Path(output).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(
        [
            binary,
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(video),
            "-i",
            str(audio),
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c",
            "copy",
            "-shortest",
            str(out),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0 or not out.is_file():
        raise DownloadError(
            f"ffmpeg merge failed: {result.stderr.strip() or result.returncode}"
        )
    return out


def download(
    url: str,
    output_dir: str | Path,
    *,
    format_selector: str = "bestvideo*+bestaudio/best",
    merge_output_format: str = "mp4",
    ffmpeg_location: str | None = None,
    progress_hook=None,
    cookies_from_browser: str | None = None,
    cookies_file: str | None = None,
) -> tuple[dict, Path]:
    cookie_options = normalize_cookie_source(cookies_from_browser, cookies_file)
    try:
        normalized_url, _ = prepare_url(url)
    except DouyinNormalizeError as exc:
        raise DownloadError(str(exc)) from exc
    url = normalized_url
    out = Path(output_dir).expanduser().resolve()
    out.mkdir(parents=True, exist_ok=True)
    configure_plugin_dirs()
    logger = DiagnosticLogger()
    opts = {
        "format": format_selector,
        "outtmpl": {"default": str(out / "%(title).80B [%(id)s].%(ext)s")},
        "merge_output_format": merge_output_format,
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "logger": logger,
        "socket_timeout": 15,
        "cachedir": False,
        # Keep read blocks small and fixed so cooperative cancel checks run frequently.
        "buffersize": 8192,
        "noresizebuffer": True,
    }
    if ffmpeg_location:
        opts["ffmpeg_location"] = ffmpeg_location
    if progress_hook is not None:
        opts["progress_hooks"] = [progress_hook]
    prepare_cookie_options(opts, cookie_options)
    ydl_class = youtube_dl_class()
    try:
        with ydl_class(opts) as ydl:
            if "cookiefile" in cookie_options:
                # Read-only cookie source: never write the user's selected file.
                ydl.save_cookies = lambda: None
            info = ydl.extract_info(url, download=True)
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
        raise DownloadError("yt-dlp returned no info")
    if info.get("_type") == "playlist":
        info = next((entry for entry in info.get("entries") or [] if entry), None)
        if info is None:
            raise DownloadError("yt-dlp playlist has no entries")

    requested = [
        entry
        for entry in (info.get("requested_downloads") or [])
        if isinstance(entry, dict)
    ]
    files = []
    for entry in requested:
        candidate = entry.get("filepath") or entry.get("filename")
        if candidate and Path(candidate).is_file():
            files.append(Path(candidate))
    final_path = info.get("filepath")
    if final_path and Path(final_path).is_file():
        files.append(Path(final_path))
    if not files:
        raise DownloadError("yt-dlp finished but no output files were found")

    webpage_url = info.get("webpage_url") or url
    source = {
        "originalUrl": url,
        "webpageUrl": webpage_url,
        "platform": platform_id_for_url(webpage_url),
        "extractor": info.get("extractor_key") or info.get("extractor"),
        "id": str(info["id"]) if info.get("id") is not None else None,
        "title": info.get("title"),
        "uploader": info.get("uploader") or info.get("channel"),
        "durationSeconds": float(info["duration"])
        if isinstance(info.get("duration"), (int, float))
        else None,
    }
    ffmpeg = ffmpeg_info(ffmpeg_location)
    ffmpeg["mergeRequested"] = any(
        len(entry.get("requested_formats") or []) > 1 for entry in requested
    )
    ffmpeg["mergeOutputFormat"] = merge_output_format
    manifest = build_manifest(
        source=source,
        output_dir=out,
        files=files,
        engine={"name": "yt-dlp", "version": ytdlp_version()},
        ffmpeg=ffmpeg,
    )
    manifest_path = write_manifest(out, manifest)
    return manifest, manifest_path
