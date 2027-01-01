"""Unified core operations shared by the CLI, stdio MCP, and loopback REST adapters."""

from __future__ import annotations

import copy
import os
import re
import threading
import uuid
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

from . import __version__, aihot, douyin_public
from . import cookies as cookie_support
from . import sniff as sniff_client
from .downloader import download as download_sync
from .platforms import platforms_payload
from .resolver import resolve
from .ytdlp_backend import ytdlp_version

OUTPUT_ROOT_ENV = "LITCHI_DOWNLOAD_OUTPUT_DIR"
CAPTURE_UPSTREAM_ENV = sniff_client.CAPTURE_UPSTREAM_ENV
NETWORK_DISABLED_MESSAGE = (
    "agent network URL access is disabled by default; yt-dlp outbound requests "
    "cannot be reliably constrained. Restart the MCP/REST server with "
    "--allow-network only for trusted local use."
)
DEFAULT_FORMAT = "bestvideo*+bestaudio/best"
MAX_URL_LENGTH = 2048
MAX_FORMAT_LENGTH = 120
JOB_ID_RE = re.compile(r"[A-Za-z0-9_-]{1,64}")
FORMAT_RE = re.compile(r"[A-Za-z0-9_.+\-/*\[\]=<>:,~ ]{1,120}")
ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")
TERMINAL_STATUSES = {"succeeded", "failed", "canceled"}


class OperationError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


class _JobCanceled(Exception):
    pass


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


MEDIA_ERROR_MESSAGES = {
    "cookies_required": cookie_support.COOKIES_REQUIRED_MESSAGE,
    "access_denied": (
        "目标站点拒绝了访问（HTTP 401/403）：所选 Cookie 可能已过期或没有权限查看该内容。"
        "请先在浏览器确认可访问，再重新选择 Cookie 来源后重试。"
    ),
    "media_unavailable": (
        "目标内容不存在、已删除或当前不可访问（HTTP 404）。请检查链接是否仍能在浏览器打开。"
    ),
    "rate_limited": (
        "目标站点限制了请求频率（HTTP 429）。请稍等几分钟后重试，不要连续重复点击。"
    ),
    "server_error": (
        "目标站点暂时不可用（HTTP 5xx）。请稍后点击「重试下载」再次尝试。"
    ),
    "network_error": ("网络连接失败：无法连接到目标站点。请检查网络或代理后重试。"),
    "network_timeout": ("网络请求超时：目标站点响应过慢。请检查网络后重试。"),
    "unsupported_url": (
        "无法识别该链接：当前解析器不支持该站点或链接。请确认粘贴的是公开视频页面链接。"
    ),
    "unsupported_content": (
        "该链接是图文/笔记作品，当前仅支持公开视频作品；请改用视频分享链接。"
    ),
    "format_unavailable": ("所选格式不可用，请重新解析并选择列表中的其他格式。"),
    "ffmpeg_unavailable": (
        "未找到 ffmpeg 或音视频合并失败。请选择单文件（含音频）格式，或安装 ffmpeg 后重试。"
    ),
    "download_failed": (
        "下载失败：未能完成该媒体下载。请检查网络后点击「重试下载」；若站点要求登录，"
        "请在「Cookie 来源」中显式选择本机浏览器或 cookie 文件。"
    ),
    "resolve_failed": (
        "解析失败：未能获取该链接的媒体信息。请确认链接公开可访问后重试；若站点要求登录，"
        "请在「Cookie 来源」中显式选择本机浏览器或 cookie 文件。"
    ),
}

_HTTP_STATUS_RE = re.compile(
    r"(?:http error|status code|http status)[\s:]*([45]\d\d)|"
    r"\b(401|403|404|429|500|502|503|504)\b(?:\s*[: -]|\s+(?:forbidden|unauthorized|not found|too many requests|internal server error|bad gateway|service unavailable|gateway timeout))",
    re.IGNORECASE,
)
_NETWORK_MARKERS = (
    "name or service not known",
    "nodename nor servname",
    "temporary failure in name resolution",
    "failed to resolve",
    "connection refused",
    "connection reset",
    "connection aborted",
    "remote end closed",
    "network is unreachable",
    "no route to host",
    "sslerror",
    "ssl:",
    "certificate verify failed",
    "connectionerror",
    "newconnectionerror",
    "max retries exceeded",
    "proxyerror",
    "failed to establish a new connection",
)
_TIMEOUT_MARKERS = ("timed out", "timeout")
_ACCESS_MARKERS = (
    "private video",
    "sign in",
    "login required",
    "log in to view",
    "members-only",
    "members only",
    "this video is only available",
    "requires authentication",
    "fresh cookies",
)
_NOT_FOUND_MARKERS = (
    "video unavailable",
    "this video is unavailable",
    "has been removed",
    "has been deleted",
    "does not exist",
    "content is not available",
    "not found",
)
_UNSUPPORTED_MARKERS = (
    "unsupported url",
    "no suitable extractor",
    "is not a valid url",
    "not a valid url",
    "no video formats found",
)


def sanitize_message(exc: Exception) -> str:
    text = ANSI_RE.sub("", str(exc)).strip()
    return text[:500] or type(exc).__name__


def _failure_text(exc: BaseException) -> str:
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
    return " | ".join(parts).lower()


def _status_bucket(text: str) -> str | None:
    match = _HTTP_STATUS_RE.search(text)
    if not match:
        return None
    raw = match.group(1) or match.group(2)
    status = int(raw)
    if status in (401, 403):
        return "access"
    if status == 404:
        return "not_found"
    if status == 429:
        return "rate_limited"
    if status >= 500:
        return "server_error"
    return None


def _douyin_failure(exc: BaseException) -> tuple[str, str] | None:
    code = getattr(exc, "code", None)
    if not code:
        return None
    if code == "unsupported_note":
        return "unsupported_content", MEDIA_ERROR_MESSAGES["unsupported_content"]
    if code in {
        "disallowed_scheme",
        "disallowed_host",
        "disallowed_credentials",
        "disallowed_port",
        "invalid_url",
        "invalid_input",
        "no_douyin_url",
    }:
        return (
            "invalid_url",
            "链接格式无效：请粘贴完整的公开视频链接或抖音分享链接（仅支持 https，且不要包含账号密码）。",
        )
    if code in {"http_error", "unresolved"}:
        return "media_unavailable", MEDIA_ERROR_MESSAGES["media_unavailable"]
    if code == "network_error":
        text = _failure_text(exc)
        if any(marker in text for marker in _TIMEOUT_MARKERS):
            return "network_timeout", MEDIA_ERROR_MESSAGES["network_timeout"]
        return "network_error", MEDIA_ERROR_MESSAGES["network_error"]
    return None


def classify_media_failure(
    exc: BaseException,
    *,
    action: str = "download",
    cookie_source_selected: bool = False,
) -> tuple[str, str]:
    text = _failure_text(exc)
    douyin = _douyin_failure(exc)
    if douyin is not None:
        return douyin
    if "ffmpeg" in text and any(
        marker in text
        for marker in ("not found", "not installed", "merge failed", "ffmpeg exited")
    ):
        return "ffmpeg_unavailable", MEDIA_ERROR_MESSAGES["ffmpeg_unavailable"]
    if "requested format" in text or "format is not available" in text:
        return "format_unavailable", MEDIA_ERROR_MESSAGES["format_unavailable"]
    if "unsupported url" in text or any(
        marker in text
        for marker in _UNSUPPORTED_MARKERS
        if marker != "no video formats found"
    ):
        return "unsupported_url", MEDIA_ERROR_MESSAGES["unsupported_url"]
    bucket = _status_bucket(text)
    if bucket == "rate_limited":
        return "rate_limited", MEDIA_ERROR_MESSAGES["rate_limited"]
    if bucket == "server_error":
        return "server_error", MEDIA_ERROR_MESSAGES["server_error"]
    if bucket == "access" or any(marker in text for marker in _ACCESS_MARKERS):
        if cookie_source_selected:
            return "access_denied", MEDIA_ERROR_MESSAGES["access_denied"]
        return "cookies_required", MEDIA_ERROR_MESSAGES["cookies_required"]
    if bucket == "not_found" or any(marker in text for marker in _NOT_FOUND_MARKERS):
        return "media_unavailable", MEDIA_ERROR_MESSAGES["media_unavailable"]
    if any(marker in text for marker in _TIMEOUT_MARKERS):
        return "network_timeout", MEDIA_ERROR_MESSAGES["network_timeout"]
    if any(marker in text for marker in _NETWORK_MARKERS):
        return "network_error", MEDIA_ERROR_MESSAGES["network_error"]
    if "no output files were found" in text:
        return "download_failed", (
            "下载未生成文件：上游未返回可保存的媒体，请点击「重试下载」或更换格式后再试。"
        )
    fallback = "resolve_failed" if action == "resolve" else "download_failed"
    return fallback, MEDIA_ERROR_MESSAGES[fallback]


def error_payload(
    exc: Exception, *, cookie_source_selected: bool = False
) -> tuple[str, str]:
    if isinstance(exc, OperationError):
        localized = {
            "invalid_url": (
                "链接格式无效：请粘贴以 http:// 或 https:// 开头的完整公开链接，"
                "且不要包含账号密码。"
            ),
            "invalid_format": "所选格式无效，请重新解析后选择列表中的格式。",
            "invalid_job_id": "任务编号无效，请刷新下载队列后重试。",
            "network_disabled": (
                "核心服务未开启网络访问：请以 --allow-network 启动本机核心后重试。"
            ),
        }.get(exc.code)
        return exc.code, localized or str(exc)
    if isinstance(exc, (cookie_support.CookieError, cookie_support.CookieSourceError)):
        return exc.code, sanitize_message(exc)
    if isinstance(exc, sniff_client.SniffError):
        return "sniff_failed", sanitize_message(exc)
    if isinstance(exc, aihot.AihotError):
        return exc.code, sanitize_message(exc)
    name = type(exc).__name__
    if name in {"ResolveError", "DownloadError", "DouyinNormalizeError"} or hasattr(
        exc, "code"
    ):
        action = "resolve" if name == "ResolveError" else "download"
        return classify_media_failure(
            exc, action=action, cookie_source_selected=cookie_source_selected
        )
    return "operation_failed", sanitize_message(exc)


def default_output_root() -> Path:
    raw = os.environ.get(OUTPUT_ROOT_ENV)
    if raw:
        return Path(raw).expanduser().resolve()
    return (Path.home() / "Downloads" / "litchi-download").resolve()


def validate_url(url) -> str:
    if not isinstance(url, str):
        raise OperationError("invalid_url", "url must be a string")
    url = url.strip()
    if not url or len(url) > MAX_URL_LENGTH:
        raise OperationError(
            "invalid_url", f"url must be 1..{MAX_URL_LENGTH} characters"
        )
    if any(ord(char) < 0x20 or ord(char) == 0x7F for char in url):
        raise OperationError("invalid_url", "url must not contain control characters")
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError as exc:
        raise OperationError("invalid_url", "url is malformed") from exc
    if parts.scheme.lower() not in {"http", "https"}:
        raise OperationError("invalid_url", "url scheme must be http or https")
    if not parts.hostname:
        raise OperationError("invalid_url", "url must include a host")
    if parts.username or parts.password:
        raise OperationError("invalid_url", "url must not contain credentials")
    if port is not None and not (0 < port < 65536):
        raise OperationError("invalid_url", "url port is out of range")
    return url


def validate_format(selector) -> str:
    if selector is None:
        return DEFAULT_FORMAT
    if not isinstance(selector, str):
        raise OperationError("invalid_format", "format must be a string")
    selector = selector.strip()
    if not FORMAT_RE.fullmatch(selector):
        raise OperationError(
            "invalid_format",
            f"format must be 1..{MAX_FORMAT_LENGTH} characters of [A-Za-z0-9_.+-/*[]=<>:,~ ]",
        )
    return selector


def validate_job_id(job_id) -> str:
    if not isinstance(job_id, str) or not JOB_ID_RE.fullmatch(job_id):
        raise OperationError("invalid_job_id", "job id must match [A-Za-z0-9_-]{1,64}")
    return job_id


def capabilities() -> dict:
    return {
        "name": "litchi-download",
        "version": __version__,
        "stage": "P5-aihot-push",
        "adapters": {
            "cli": "available",
            "mcp": "stdio",
            "http": "loopback-only",
        },
        "engines": {
            "api_extractor": "available",
            "authorized_local_capture": "available-loopback-only",
        },
        "capture": {
            "mode": "fixed-loopback-upstream",
            "default": "disabled",
            "tls_interception": "not-implemented",
            "ca_install": "not-implemented",
            "system_proxy": "unchanged",
        },
        "mcp": {
            "transport": "stdio",
            "default": "explicit-launch",
            "network_urls": "disabled-by-default",
            "aihot_push": "dry-run-only",
        },
        "http": {
            "transport": "loopback",
            "default": "disabled",
            "network_urls": "disabled-by-default",
            "openapi": "contracts/openapi.json",
        },
        "network_entry": {
            "default": "disabled",
            "opt_in": "--allow-network",
            "reason": "yt-dlp outbound destinations cannot be reliably constrained",
        },
        "dependencies": {"yt-dlp": ytdlp_version()},
        "normalizers": {"douyin_share": "available"},
        "cookies": {
            "source": "explicit-only",
            "default": "none",
            "browsers": list(cookie_support.SUPPORTED_BROWSERS),
            "mcp": "unsupported",
            "storage": "never-read-printed-saved-uploaded",
        },
        "douyin_public_ssr": {
            "engine": douyin_public.ENGINE_NAME,
            "version": douyin_public.ADAPTER_VERSION,
            "enabled": douyin_public.is_enabled(),
            "default": "enabled",
            "disable_env": douyin_public.ENABLE_ENV,
            "requires_cookies": False,
            "requires_signatures": False,
            "fallback": "explicit-local-cookie",
            "scope": "public-share-video-only",
            "watermark_policy": "no-watermark-default; playwm candidates explicitly marked",
        },
        "network": "public-api-only+loopback-test-source",
        "media_download": "available",
        "aihot_push": {
            "status": "available",
            "default_mode": "dry-run",
            "endpoint": aihot.ENDPOINT_PATH,
            "source_id": aihot.SOURCE_ID,
            "source_name": aihot.SOURCE_NAME,
            "max_batch_size": aihot.MAX_BATCH_SIZE,
            "rate_limit_per_minute": aihot.DEFAULT_RATE_LIMIT,
            "base_url_env": aihot.BASE_URL_ENV,
            "token_env": aihot.TOKEN_ENV,
            "queue": "local-state-dir",
        },
    }


def health() -> dict:
    return {"status": "ok", **capabilities()}


def resolve_url(
    url: str,
    *,
    include_media_urls: bool = False,
    cookies_from_browser: str | None = None,
    cookies_file: str | None = None,
) -> dict:
    return resolve(
        validate_url(url),
        include_media_urls=include_media_urls,
        cookies_from_browser=cookies_from_browser,
        cookies_file=cookies_file,
    )


def list_formats(
    url: str,
    *,
    cookies_from_browser: str | None = None,
    cookies_file: str | None = None,
) -> dict:
    metadata = resolve_url(
        url,
        cookies_from_browser=cookies_from_browser,
        cookies_file=cookies_file,
    )
    return {
        "schemaVersion": metadata["schemaVersion"],
        "platform": metadata["platform"],
        "extractor": metadata["extractor"],
        "id": metadata["id"],
        "title": metadata["title"],
        "url": metadata["url"],
        "originalUrl": metadata["originalUrl"],
        "durationSeconds": metadata["durationSeconds"],
        "formats": metadata["formats"],
    }


def platform_matrix() -> dict:
    return platforms_payload()


def sniff_start(upstream: str) -> dict:
    if not isinstance(upstream, str):
        raise OperationError("invalid_upstream", "upstream must be a string")
    return sniff_client.start(upstream)


def sniff_start_configured() -> dict:
    raw = os.environ.get(CAPTURE_UPSTREAM_ENV)
    if not raw or not raw.strip():
        raise OperationError(
            "capture_not_configured",
            f"agent capture requires operator-configured {CAPTURE_UPSTREAM_ENV} "
            "(explicit loopback http:// host:port origin)",
        )
    return sniff_client.start(raw.strip())


def sniff_list() -> dict:
    return sniff_client.list_resources()


def sniff_stop() -> dict:
    return sniff_client.stop()


def aihot_push(items, dry_run: bool = True) -> dict:
    return aihot.push(items, dry_run=dry_run)


class JobManager:
    """In-process download jobs with polling and cooperative cancellation."""

    def __init__(
        self, output_root: str | Path | None = None, *, allow_network: bool = False
    ):
        self.output_root = (
            Path(output_root).expanduser().resolve()
            if output_root is not None
            else default_output_root()
        )
        self.allow_network = bool(allow_network)
        self._lock = threading.Lock()
        self._jobs: dict[str, dict] = {}

    def _update(self, job_id: str, **changes) -> None:
        with self._lock:
            job = self._jobs[job_id]["job"]
            job.update(changes)
            job["updatedAt"] = _now()

    def submit_download(
        self,
        url: str,
        format_selector: str | None = None,
        *,
        cookies_from_browser: str | None = None,
        cookies_file: str | None = None,
    ) -> dict:
        if not self.allow_network:
            raise OperationError("network_disabled", NETWORK_DISABLED_MESSAGE)
        url = validate_url(url)
        selector = validate_format(format_selector)
        cookie_support.normalize_cookie_source(cookies_from_browser, cookies_file)
        job_id = str(uuid.uuid4())
        now = _now()
        out_dir = self.output_root / job_id
        job = {
            "id": job_id,
            "kind": "download",
            "status": "queued",
            "progress": 0.0,
            "error": None,
            "createdAt": now,
            "updatedAt": now,
            "payload": {
                "url": url,
                "outputDir": str(out_dir),
                "formatSelector": selector,
            },
        }
        cancel = threading.Event()
        with self._lock:
            self._jobs[job_id] = {"job": job, "cancel": cancel}
        thread = threading.Thread(
            target=self._run,
            args=(
                job_id,
                out_dir,
                url,
                selector,
                cancel,
                cookies_from_browser,
                cookies_file,
            ),
            daemon=True,
        )
        thread.start()
        return self.job_status(job_id)

    def _run(
        self,
        job_id: str,
        out_dir: Path,
        url: str,
        selector: str,
        cancel: threading.Event,
        cookies_from_browser: str | None = None,
        cookies_file: str | None = None,
    ) -> None:
        if cancel.is_set():
            self._update(job_id, status="canceled")
            return
        self._update(job_id, status="running")

        def progress_hook(data: dict) -> None:
            if cancel.is_set():
                raise _JobCanceled()
            progress = None
            if data.get("status") == "downloading":
                total = data.get("total_bytes") or data.get("total_bytes_estimate")
                downloaded = data.get("downloaded_bytes")
                if total and isinstance(downloaded, (int, float)):
                    progress = min(max(downloaded / total, 0.0), 1.0)
            elif data.get("status") == "finished":
                progress = 1.0
            if cancel.is_set():
                raise _JobCanceled()
            if progress is not None:
                self._update(job_id, progress=round(float(progress), 4))

        try:
            manifest, _ = download_sync(
                url,
                out_dir,
                format_selector=selector,
                progress_hook=progress_hook,
                cookies_from_browser=cookies_from_browser,
                cookies_file=cookies_file,
            )
        except _JobCanceled:
            self._update(job_id, status="canceled")
            return
        except Exception as exc:  # noqa: BLE001 - job boundary records sanitized error
            if cancel.is_set():
                self._update(job_id, status="canceled")
            else:
                code, message = error_payload(
                    exc,
                    cookie_source_selected=bool(cookies_from_browser or cookies_file),
                )
                self._update(job_id, status="failed", error=f"{code}: {message}")
            return
        if cancel.is_set():
            self._update(job_id, status="canceled")
            return
        with self._lock:
            job = self._jobs[job_id]["job"]
            job["status"] = "succeeded"
            job["progress"] = 1.0
            job["error"] = None
            job["payload"] = {**job["payload"], "manifest": manifest}
            job["updatedAt"] = _now()

    def job_status(self, job_id: str) -> dict:
        job_id = validate_job_id(job_id)
        with self._lock:
            entry = self._jobs.get(job_id)
            if entry is None:
                raise OperationError("not_found", "job not found")
            return copy.deepcopy(entry["job"])

    def cancel_job(self, job_id: str) -> dict:
        job_id = validate_job_id(job_id)
        with self._lock:
            entry = self._jobs.get(job_id)
            if entry is None:
                raise OperationError("not_found", "job not found")
            job = entry["job"]
            if job["status"] in TERMINAL_STATUSES:
                return copy.deepcopy(job)
            entry["cancel"].set()
            if job["status"] == "queued":
                job["status"] = "canceled"
                job["updatedAt"] = _now()
            return copy.deepcopy(job)
