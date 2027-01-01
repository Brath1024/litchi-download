"""Anonymous public-share Douyin SSR adapter (no cookies, no signatures).

Limits:
- Only public share video pages (`v.douyin.com` short links, iesdouyin share
  pages, or canonical `/video/<id>` URLs).
- Uses the public SSR page and the public `aweme.snssdk.com/aweme/v1/play/`
  endpoint; never logs in, never reads local cookies, never solves captchas,
  and never calls private/paid APIs.
- Watermarked `playwm` candidates are classified explicitly as watermarked and
  are never presented as watermark-free. Default downloads only try the
  no-watermark `play` endpoint; explicit `public-playwm-*` selection uses the
  watermarked candidate and records `watermark=True`.
- The adapter can be disabled with `LITCHI_DOUYIN_PUBLIC_SSR=0`; failures fall
  through to the existing yt-dlp path and the explicit local cookie prompt.
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit

ENGINE_NAME = "litchi-douyin-public"
ADAPTER_VERSION = "1.0"
ENABLE_ENV = "LITCHI_DOUYIN_PUBLIC_SSR"
MOBILE_USER_AGENT = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
)
SHARE_BASE_URL = "https://www.iesdouyin.com/share/video/{video_id}/"
PLAY_BASE_URL = "https://aweme.snssdk.com/aweme/v1/play/"
MAX_HTML_BYTES = 2 * 1024 * 1024
MAX_MEDIA_BYTES = 1024 * 1024 * 1024
MAX_REDIRECTS = 4
TIMEOUT_SECONDS = 20
DEFAULT_FORMAT_SELECTOR = "bestvideo*+bestaudio/best"
PUBLIC_FORMAT_IDS = (
    "public-play-1080p",
    "public-play-720p",
    "public-playwm-720p",
)
_DISABLED_VALUES = frozenset({"0", "false", "no", "off", "disabled"})
_SHARE_ALLOWED_HOSTS = frozenset(
    {
        "www.iesdouyin.com",
        "iesdouyin.com",
        "www.douyin.com",
        "douyin.com",
        "m.douyin.com",
    }
)
_MEDIA_HOST_SUFFIXES = (
    "douyinvod.com",
    "snssdk.com",
    "douyin.com",
    "amemv.com",
    "bytecdn.cn",
    "ibytedtos.com",
)
_VIDEO_PATH_RE = re.compile(r"^/video/(?P<id>[0-9]{5,25})/?$")
_ROUTER_MARKER_RE = re.compile(r"window\._ROUTER_DATA\s*=\s*")
_URI_RE = re.compile(r"^[A-Za-z0-9_-]{4,128}$")
_SAFE_FILENAME_RE = re.compile(r'[\\/:*?"<>|\x00-\x1f]+')
_RATIO_DIMENSIONS = {"1080p": (1920, 1080), "720p": (1280, 720)}


class DouyinPublicError(RuntimeError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def is_enabled() -> bool:
    raw = os.environ.get(ENABLE_ENV)
    if raw is None:
        return True
    return raw.strip().lower() not in _DISABLED_VALUES


def video_id_from_canonical_url(url: str) -> str | None:
    parts = urlsplit(url)
    if parts.scheme != "https":
        return None
    if (parts.hostname or "").lower() not in {"www.douyin.com", "douyin.com"}:
        return None
    match = _VIDEO_PATH_RE.match(parts.path)
    return match.group("id") if match else None


def selector_supported(selector: str) -> bool:
    return selector in (DEFAULT_FORMAT_SELECTOR, *PUBLIC_FORMAT_IDS)


def _media_host_allowed(host: str) -> bool:
    return host in _MEDIA_HOST_SUFFIXES or any(
        host.endswith("." + suffix) for suffix in _MEDIA_HOST_SUFFIXES
    )


def _validate_public_url(url: str, allowed_host) -> None:
    parts = urlsplit(url)
    if parts.scheme != "https":
        raise DouyinPublicError(
            "douyin_public_disallowed_url", "公开候选地址必须使用 https"
        )
    if parts.username or parts.password:
        raise DouyinPublicError(
            "douyin_public_disallowed_url", "公开候选地址不得包含凭据"
        )
    try:
        port = parts.port
    except ValueError as exc:
        raise DouyinPublicError(
            "douyin_public_disallowed_url", "公开候选地址端口无效"
        ) from exc
    if port not in (None, 443):
        raise DouyinPublicError(
            "douyin_public_disallowed_url", "公开候选地址端口不受支持"
        )
    host = (parts.hostname or "").lower()
    if not host or not allowed_host(host):
        raise DouyinPublicError(
            "douyin_public_disallowed_url", "公开候选地址主机不在允许范围"
        )


class _BoundedRedirect(urllib.request.HTTPRedirectHandler):
    def __init__(self, allowed_host, max_redirects: int = MAX_REDIRECTS):
        self.allowed_host = allowed_host
        self.max_redirects = max_redirects
        self.count = 0

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        self.count += 1
        if self.count > self.max_redirects:
            raise DouyinPublicError(
                "douyin_public_too_many_redirects", "公开候选重定向次数超过上限"
            )
        target = urljoin(req.full_url, newurl)
        _validate_public_url(target, self.allowed_host)
        return super().redirect_request(req, fp, code, msg, headers, target)


def _mobile_headers(accept: str) -> dict[str, str]:
    # Deliberately no Cookie/Authorization headers: anonymous public requests only.
    return {
        "User-Agent": MOBILE_USER_AGENT,
        "Accept": accept,
        "Accept-Language": "zh-CN,zh;q=0.9",
    }


def _default_fetch_share_html(share_url: str) -> str:
    _validate_public_url(share_url, lambda host: host in _SHARE_ALLOWED_HOSTS)
    opener = urllib.request.build_opener(
        _BoundedRedirect(lambda host: host in _SHARE_ALLOWED_HOSTS)
    )
    request = urllib.request.Request(
        share_url, headers=_mobile_headers("text/html,*/*;q=0.8"), method="GET"
    )
    try:
        with opener.open(request, timeout=TIMEOUT_SECONDS) as response:
            status = getattr(response, "status", 200)
            if status != 200:
                raise DouyinPublicError(
                    "douyin_public_fetch_failed",
                    f"公开分享页请求失败（HTTP {status}）",
                )
            content_type = (response.headers.get("Content-Type") or "").lower()
            if content_type and "text/html" not in content_type:
                raise DouyinPublicError(
                    "douyin_public_invalid_response",
                    "公开分享页返回了非 HTML 响应",
                )
            body = response.read(MAX_HTML_BYTES + 1)
            if len(body) > MAX_HTML_BYTES:
                raise DouyinPublicError(
                    "douyin_public_too_large", "公开分享页响应超过大小上限"
                )
    except DouyinPublicError:
        raise
    except urllib.error.HTTPError as exc:
        raise DouyinPublicError(
            "douyin_public_fetch_failed", f"公开分享页请求失败（HTTP {exc.code}）"
        ) from None
    except (OSError, ValueError):
        raise DouyinPublicError(
            "douyin_public_fetch_failed", "公开分享页请求失败（网络或限流）"
        ) from None
    return body.decode("utf-8", "replace")


def classify_candidate_url(url: str) -> dict:
    """Classify a candidate URL as watermarked or not from explicit URL markers."""
    parts = urlsplit(url)
    query = parse_qs(parts.query)
    query_lower = parts.query.lower()
    path_lower = parts.path.lower()
    ratio_values = query.get("ratio") or ["720p"]
    ratio = ratio_values[0].lower() if ratio_values else "720p"
    watermark = (
        "playwm" in path_lower
        or (query.get("watermark") or [""])[0] == "1"
        or "watermark=1" in query_lower
        or "logo_name" in query_lower
    )
    return {"watermarked": bool(watermark), "ratio": ratio}


def parse_share_html(html: str, video_id: str | None = None) -> dict:
    marker = _ROUTER_MARKER_RE.search(html)
    if not marker:
        raise DouyinPublicError(
            "douyin_public_unavailable",
            "公开分享页未找到 SSR 数据（可能改版、限流或需要验证）",
        )
    try:
        data, _ = json.JSONDecoder().raw_decode(html, marker.end())
    except (json.JSONDecodeError, ValueError):
        raise DouyinPublicError(
            "douyin_public_unavailable", "公开分享页 SSR 数据无法解析"
        ) from None
    loader = data.get("loaderData") if isinstance(data, dict) else None
    if not isinstance(loader, dict):
        raise DouyinPublicError(
            "douyin_public_unavailable", "公开分享页 SSR 缺少 loaderData"
        )
    page = None
    if video_id:
        page = loader.get(f"video_({video_id})/page")
    if not isinstance(page, dict):
        page = next(
            (
                value
                for value in loader.values()
                if isinstance(value, dict)
                and isinstance(value.get("videoInfoRes"), dict)
            ),
            None,
        )
    if not isinstance(page, dict):
        raise DouyinPublicError(
            "douyin_public_unavailable", "公开分享页 SSR 缺少视频信息节点"
        )
    info_res = page.get("videoInfoRes")
    items = info_res.get("item_list") if isinstance(info_res, dict) else None
    if not isinstance(items, list) or not items:
        raise DouyinPublicError(
            "douyin_public_unavailable", "公开分享页未返回公开作品列表"
        )
    item = None
    if video_id:
        item = next(
            (
                entry
                for entry in items
                if isinstance(entry, dict) and str(entry.get("aweme_id")) == video_id
            ),
            None,
        )
    if item is None:
        item = next((entry for entry in items if isinstance(entry, dict)), None)
    if item is None:
        raise DouyinPublicError("douyin_public_unavailable", "公开分享页作品条目无效")
    return parse_video_item(item)


def parse_video_item(item: dict) -> dict:
    video = item.get("video")
    if not isinstance(video, dict):
        raise DouyinPublicError(
            "douyin_public_unsupported",
            "该公开分享不是受支持的视频作品（图文/图集/直播等未支持）",
        )
    play_addr = video.get("play_addr")
    if not isinstance(play_addr, dict):
        raise DouyinPublicError(
            "douyin_public_unsupported", "公开分享页缺少 play_addr 信息"
        )
    raw_urls = [
        value for value in (play_addr.get("url_list") or []) if isinstance(value, str)
    ]
    uri = play_addr.get("uri")
    if not isinstance(uri, str) or not _URI_RE.fullmatch(uri):
        uri = None
        for raw_url in raw_urls:
            query = parse_qs(urlsplit(raw_url).query)
            values = query.get("video_id") or []
            if values and _URI_RE.fullmatch(values[0]):
                uri = values[0]
                break
    if not uri:
        raise DouyinPublicError(
            "douyin_public_unsupported", "公开分享页缺少可用的公开视频标识"
        )

    watermarked_candidates: list[dict] = []
    seen_watermarked: set[str] = set()
    for raw_url in raw_urls:
        parts = urlsplit(raw_url)
        if parts.scheme != "https":
            continue
        if not _media_host_allowed((parts.hostname or "").lower()):
            continue
        classified = classify_candidate_url(raw_url)
        if not classified["watermarked"]:
            continue
        ratio = (
            classified["ratio"] if classified["ratio"] in _RATIO_DIMENSIONS else "720p"
        )
        format_id = f"public-playwm-{ratio}"
        if format_id in seen_watermarked:
            continue
        seen_watermarked.add(format_id)
        watermarked_candidates.append(
            {
                "formatId": format_id,
                "url": raw_url,
                "ratio": ratio,
                "watermark": True,
            }
        )

    no_watermark_candidates = [
        {
            "formatId": "public-play-1080p",
            "url": f"{PLAY_BASE_URL}?{urlencode({'line': '0', 'ratio': '1080p', 'video_id': uri})}",
            "ratio": "1080p",
            "watermark": False,
        },
        {
            "formatId": "public-play-720p",
            "url": f"{PLAY_BASE_URL}?{urlencode({'line': '0', 'ratio': '720p', 'video_id': uri})}",
            "ratio": "720p",
            "watermark": False,
        },
    ]
    formats = []
    for candidate in [*no_watermark_candidates, *watermarked_candidates]:
        width, height = _RATIO_DIMENSIONS.get(
            candidate["ratio"],
            (
                video.get("width") if isinstance(video.get("width"), int) else None,
                video.get("height") if isinstance(video.get("height"), int) else None,
            ),
        )
        formats.append(
            {
                "formatId": candidate["formatId"],
                "url": candidate["url"],
                "ext": "mp4",
                "width": width,
                "height": height,
                "fps": None,
                "vcodec": "h264",
                "acodec": "aac",
                "filesize": None,
                "tbr": None,
                "protocol": "https",
                "watermark": candidate["watermark"],
            }
        )

    author = item.get("author") if isinstance(item.get("author"), dict) else {}
    uploader = (
        author.get("nickname") if isinstance(author.get("nickname"), str) else None
    )
    cover = None
    for key in ("cover", "origin_cover", "dynamic_cover"):
        media = video.get(key)
        if not isinstance(media, dict):
            continue
        urls = [
            value for value in (media.get("url_list") or []) if isinstance(value, str)
        ]
        if urls:
            cover = urls[0]
            break
    duration_ms = video.get("duration")
    duration = (
        float(duration_ms) / 1000.0
        if isinstance(duration_ms, (int, float)) and not isinstance(duration_ms, bool)
        else None
    )
    upload_date = None
    create_time = item.get("create_time")
    if isinstance(create_time, (int, float)) and not isinstance(create_time, bool):
        upload_date = datetime.fromtimestamp(create_time, UTC).strftime("%Y%m%d")
    aweme_id = str(item.get("aweme_id") or "")
    if not aweme_id:
        raise DouyinPublicError("douyin_public_unavailable", "公开分享页缺少作品 ID")
    title = (
        (item.get("desc") or "").strip() if isinstance(item.get("desc"), str) else ""
    )
    stats = item.get("statistics")
    return {
        "id": aweme_id,
        "statistics": stats if isinstance(stats, dict) else {},
        "title": title or f"抖音视频 {aweme_id}",
        "uploader": uploader,
        "duration": duration,
        "uploadDate": upload_date,
        "thumbnail": cover,
        "uri": uri,
        "formats": formats,
        "candidateUrls": {
            candidate["formatId"]: candidate["url"] for candidate in formats
        },
        "watermarkedCandidateAvailable": bool(watermarked_candidates),
    }


def resolve_public_video(
    video_id: str,
    *,
    canonical_url: str,
    fetch_html=None,
    include_media_urls: bool = False,
) -> dict:
    fetch_html = fetch_html or _default_fetch_share_html
    share_url = SHARE_BASE_URL.format(video_id=video_id)
    try:
        html = fetch_html(share_url)
    except DouyinPublicError:
        raise
    except Exception as exc:
        raise DouyinPublicError(
            "douyin_public_fetch_failed", "公开分享页请求失败"
        ) from exc
    parsed = parse_share_html(html, video_id)
    info = {
        "id": parsed["id"],
        "title": parsed["title"],
        "webpage_url": canonical_url,
        "extractor": "DouyinPublicSSR",
        "extractor_key": "DouyinPublicSSR",
        "uploader": parsed["uploader"],
        "duration": parsed["duration"],
        "upload_date": parsed["uploadDate"],
        "view_count": parsed["statistics"].get("play_count"),
        "like_count": parsed["statistics"].get("digg_count"),
        "comment_count": parsed["statistics"].get("comment_count"),
        "repost_count": parsed["statistics"].get("share_count"),
        "collect_count": parsed["statistics"].get("collect_count"),
        "thumbnail": parsed["thumbnail"],
        "is_live": False,
        "formats": [
            {
                "format_id": fmt["formatId"],
                "url": fmt["url"],
                "ext": fmt.get("ext"),
                "width": fmt.get("width"),
                "height": fmt.get("height"),
                "fps": fmt.get("fps"),
                "vcodec": fmt.get("vcodec"),
                "acodec": fmt.get("acodec"),
                "filesize": fmt.get("filesize"),
                "tbr": fmt.get("tbr"),
                "protocol": fmt.get("protocol"),
                "watermark": fmt.get("watermark"),
            }
            for fmt in parsed["formats"]
        ],
        "subtitles": {},
    }
    from .metadata import normalize_metadata

    return normalize_metadata(
        info,
        original_url=canonical_url,
        engine_version=ADAPTER_VERSION,
        engine_name=ENGINE_NAME,
        include_media_urls=include_media_urls,
    )


def _select_candidates(parsed: dict, format_selector: str) -> list[dict] | None:
    by_id = {fmt["formatId"]: fmt for fmt in parsed["formats"]}
    if format_selector == DEFAULT_FORMAT_SELECTOR:
        return [
            by_id[format_id]
            for format_id in ("public-play-1080p", "public-play-720p")
            if format_id in by_id
        ]
    if format_selector in PUBLIC_FORMAT_IDS:
        selected = by_id.get(format_selector)
        return [selected] if selected else []
    return None


def _default_open_media(url: str):
    _validate_public_url(url, _media_host_allowed)
    opener = urllib.request.build_opener(_BoundedRedirect(_media_host_allowed))
    request = urllib.request.Request(
        url, headers=_mobile_headers("video/*,*/*;q=0.5"), method="GET"
    )
    try:
        return opener.open(request, timeout=TIMEOUT_SECONDS)
    except DouyinPublicError:
        raise
    except urllib.error.HTTPError as exc:
        raise DouyinPublicError(
            "douyin_public_media_failed", f"公开媒体请求失败（HTTP {exc.code}）"
        ) from None
    except (OSError, ValueError):
        raise DouyinPublicError(
            "douyin_public_media_failed", "公开媒体请求失败（网络或限流）"
        ) from None


def _safe_output_filename(title: str | None, video_id: str) -> str:
    stem = _SAFE_FILENAME_RE.sub("_", (title or "").strip())[:80].strip(" .")
    if not stem or stem.casefold() == "manifest":
        stem = f"douyin-{video_id}"
    return f"{stem} [{video_id}].mp4"


def _download_candidate(
    candidate: dict,
    out: Path,
    filename: str,
    progress_hook,
    open_media,
) -> dict:
    with open_media(candidate["url"]) as response:
        status = getattr(response, "status", 200)
        if status not in (200, 206):
            raise DouyinPublicError(
                "douyin_public_media_failed",
                f"公开媒体返回异常状态（HTTP {status}）",
            )
        content_type = (response.headers.get("Content-Type") or "").lower()
        if not content_type.startswith("video/"):
            raise DouyinPublicError(
                "douyin_public_invalid_media",
                "公开媒体响应不是 video/* 内容",
            )
        final_url = response.geturl() or candidate["url"]
        final_classified = classify_candidate_url(final_url)
        watermarked = bool(candidate["watermark"])
        if final_classified["watermarked"] and not watermarked:
            raise DouyinPublicError(
                "douyin_public_watermark_candidate",
                "公开候选被重定向到带水印端点，拒绝标记为无水印",
            )
        if final_classified["watermarked"]:
            watermarked = True
        content_length = response.headers.get("Content-Length")
        total = (
            int(content_length)
            if isinstance(content_length, str) and content_length.isdigit()
            else None
        )
        if total is not None and total > MAX_MEDIA_BYTES:
            raise DouyinPublicError("douyin_public_too_large", "公开媒体超过大小上限")
        temp_path = out / (filename + ".part")
        final_path = out / filename
        downloaded = 0
        try:
            with temp_path.open("wb") as handle:
                while True:
                    chunk = response.read(64 * 1024)
                    if not chunk:
                        break
                    downloaded += len(chunk)
                    if downloaded > MAX_MEDIA_BYTES:
                        raise DouyinPublicError(
                            "douyin_public_too_large", "公开媒体超过大小上限"
                        )
                    handle.write(chunk)
                    if progress_hook is not None:
                        progress_hook(
                            {
                                "status": "downloading",
                                "downloaded_bytes": downloaded,
                                "total_bytes": total or downloaded,
                                "filename": str(final_path),
                            }
                        )
            if downloaded == 0:
                raise DouyinPublicError(
                    "douyin_public_invalid_media", "公开媒体响应为空"
                )
            temp_path.replace(final_path)
        except BaseException:
            temp_path.unlink(missing_ok=True)
            raise
    if progress_hook is not None:
        progress_hook({"status": "finished", "filename": str(final_path)})
    return {
        "file": final_path,
        "watermark": watermarked,
        "watermarkDetection": "endpoint-url-metadata",
        "finalUrl": final_url,
    }


def download_public_video(
    video_id: str,
    *,
    canonical_url: str,
    output_dir: str | Path,
    format_selector: str = DEFAULT_FORMAT_SELECTOR,
    progress_hook=None,
    fetch_html=None,
    open_media=None,
) -> dict:
    if not selector_supported(format_selector):
        raise DouyinPublicError(
            "douyin_public_unsupported_selector", "格式选择器不属于公开候选"
        )
    fetch_html = fetch_html or _default_fetch_share_html
    open_media = open_media or _default_open_media
    try:
        html = fetch_html(SHARE_BASE_URL.format(video_id=video_id))
    except DouyinPublicError:
        raise
    except Exception as exc:
        raise DouyinPublicError(
            "douyin_public_fetch_failed", "公开分享页请求失败"
        ) from exc
    parsed = parse_share_html(html, video_id)
    selected = _select_candidates(parsed, format_selector)
    if not selected:
        raise DouyinPublicError(
            "douyin_public_format_unavailable",
            "公开分享页没有匹配的公开视频候选",
        )
    out = Path(output_dir).expanduser().resolve()
    out.mkdir(parents=True, exist_ok=True)
    filename = _safe_output_filename(parsed["title"], parsed["id"])
    last_error = None
    for candidate in selected:
        try:
            downloaded = _download_candidate(
                candidate, out, filename, progress_hook, open_media
            )
        except DouyinPublicError as exc:
            last_error = exc
            continue
        return {
            "file": downloaded["file"],
            "watermark": downloaded["watermark"],
            "watermarkDetection": downloaded["watermarkDetection"],
            "finalUrl": downloaded["finalUrl"],
            "id": parsed["id"],
            "title": parsed["title"],
            "uploader": parsed["uploader"],
            "duration": parsed["duration"],
            "webpageUrl": canonical_url,
            "formatId": candidate["formatId"],
        }
    if last_error is not None:
        raise last_error
    raise DouyinPublicError("douyin_public_unavailable", "公开分享页候选不可用")
