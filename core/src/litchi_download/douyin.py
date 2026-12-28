"""Public normalization for Douyin share text, short links, and canonical URLs."""

from __future__ import annotations

import re
import urllib.error
import urllib.request
from urllib.parse import parse_qs, urljoin, urlparse

SCHEMA_VERSION = "1.0"
MAX_REDIRECTS = 4
USER_AGENT = "litchi-download-probe/0.2"

ALLOWED_HOSTS = frozenset(
    {
        "v.douyin.com",
        "www.douyin.com",
        "douyin.com",
        "m.douyin.com",
        "www.iesdouyin.com",
        "iesdouyin.com",
    }
)
ALLOWED_SCHEMES = frozenset({"https"})
REDIRECT_STATUSES = frozenset({301, 302, 303, 307, 308})

_URL_RE = re.compile(r"https?://[A-Za-z0-9\-._~:/?#\[\]@!$&'()*+,;=%]+")
_TRAILING = ".,;:!?)]}"
_VIDEO_PATH_RE = re.compile(r"^/(?:share/)?video/(?P<id>[0-9]+)(?:/.*)?$")
_NOTE_PATH_RE = re.compile(r"^/(?:share/)?note/(?P<id>[0-9]+)(?:/.*)?$")


class DouyinNormalizeError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _default_fetch(url: str, timeout: float = 10.0) -> tuple[int, str | None]:
    opener = urllib.request.build_opener(_NoRedirect())
    request = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT, "Accept": "text/html,*/*;q=0.8"},
        method="GET",
    )
    try:
        with opener.open(request, timeout=timeout) as response:
            return response.status, response.headers.get("Location")
    except urllib.error.HTTPError as exc:
        try:
            location = exc.headers.get("Location") if exc.headers else None
            return exc.code, location
        finally:
            exc.close()
    except (OSError, ValueError) as exc:
        raise DouyinNormalizeError(
            "network_error", f"request failed: {type(exc).__name__}: {exc}"
        ) from exc


def _validate_url(
    url: str,
    allowed_hosts: frozenset[str] = ALLOWED_HOSTS,
    allowed_schemes: frozenset[str] = ALLOWED_SCHEMES,
) -> None:
    parsed = urlparse(url)
    scheme = parsed.scheme.lower()
    if scheme not in allowed_schemes:
        raise DouyinNormalizeError(
            "disallowed_scheme", f"URL scheme not allowed: {scheme or '(none)'}"
        )
    host = (parsed.hostname or "").lower()
    if not host or host not in allowed_hosts:
        raise DouyinNormalizeError(
            "disallowed_host", f"URL host not allowed: {host or '(none)'}"
        )
    if parsed.username or parsed.password:
        raise DouyinNormalizeError(
            "disallowed_credentials", "URL credentials are not allowed"
        )
    try:
        port = parsed.port
    except ValueError as exc:
        raise DouyinNormalizeError("invalid_url", "URL port is invalid") from exc
    default_port = 443 if scheme == "https" else 80
    if port is not None and port != default_port:
        raise DouyinNormalizeError("disallowed_port", f"URL port not allowed: {port}")


def extract_douyin_url(text: str, allowed_hosts: frozenset[str] = ALLOWED_HOSTS) -> str:
    if not isinstance(text, str):
        raise DouyinNormalizeError("invalid_input", "input must be text")
    for match in _URL_RE.finditer(text):
        candidate = match.group(0).rstrip(_TRAILING)
        host = (urlparse(candidate).hostname or "").lower()
        if host in allowed_hosts:
            return candidate
    raise DouyinNormalizeError("no_douyin_url", "no allowed Douyin URL found in input")


def _parse_target(url: str) -> tuple[str, str | None]:
    parsed = urlparse(url)
    if match := _VIDEO_PATH_RE.match(parsed.path):
        return "video", match.group("id")
    if match := _NOTE_PATH_RE.match(parsed.path):
        return "note", match.group("id")
    host = (parsed.hostname or "").lower()
    if host in {"www.douyin.com", "douyin.com"}:
        modal_ids = parse_qs(parsed.query).get("modal_id", [])
        if modal_ids and modal_ids[0].isdigit():
            return "video", modal_ids[0]
    return "unknown", None


def normalize_douyin_url(
    text: str,
    *,
    fetch=None,
    max_redirects: int = MAX_REDIRECTS,
    allowed_hosts: frozenset[str] = ALLOWED_HOSTS,
    allowed_schemes: frozenset[str] = ALLOWED_SCHEMES,
) -> dict:
    fetch = fetch or _default_fetch
    extracted = extract_douyin_url(text, allowed_hosts)
    _validate_url(extracted, allowed_hosts, allowed_schemes)
    is_short = (urlparse(extracted).hostname or "").lower() == "v.douyin.com"

    current = extracted
    kind, item_id = _parse_target(current)
    hops: list[dict] = []
    visited = {current}
    http_status = None
    while kind not in ("video", "note"):
        status, location = fetch(current)
        if status in REDIRECT_STATUSES:
            if not location:
                raise DouyinNormalizeError(
                    "missing_location", f"HTTP {status} without Location header"
                )
            if len(hops) >= max_redirects:
                raise DouyinNormalizeError(
                    "too_many_redirects",
                    f"redirect limit ({max_redirects}) exceeded",
                )
            target = urljoin(current, location)
            _validate_url(target, allowed_hosts, allowed_schemes)
            if target in visited:
                raise DouyinNormalizeError(
                    "redirect_loop", f"redirect loop detected: {target}"
                )
            hops.append({"from": current, "status": status, "to": target})
            visited.add(target)
            current = target
            http_status = status
            kind, item_id = _parse_target(current)
            continue
        if 200 <= status < 300:
            http_status = status
            kind, item_id = _parse_target(current)
            break
        raise DouyinNormalizeError("http_error", f"HTTP {status} while resolving URL")

    result = {
        "schemaVersion": SCHEMA_VERSION,
        "extractedUrl": extracted,
        "finalUrl": current,
        "isShortLink": is_short,
        "kind": kind,
        "id": item_id,
        "canonicalUrl": None,
        "hops": hops,
        "hopCount": len(hops),
        "httpStatus": http_status,
    }
    if kind == "video":
        result["canonicalUrl"] = f"https://www.douyin.com/video/{item_id}"
        result["status"] = "normalized"
        result["reason"] = "canonical Douyin video page URL"
    elif kind == "note":
        result["canonicalUrl"] = f"https://www.douyin.com/note/{item_id}"
        result["status"] = "unsupported_note"
        result["reason"] = (
            "Douyin note/image posts have no compliant public source; "
            "user-supplied material required"
        )
    else:
        result["status"] = "unresolved"
        result["reason"] = "final URL is not a recognized Douyin video or note URL"
    return result


def prepare_url(text: str) -> tuple[str, dict | None]:
    """Return the canonical input URL when text contains an allowed Douyin URL."""
    try:
        extracted = extract_douyin_url(text)
    except DouyinNormalizeError:
        return text, None
    normalized = normalize_douyin_url(extracted)
    if normalized["status"] == "normalized":
        return normalized["canonicalUrl"], normalized
    if normalized["status"] == "unsupported_note":
        raise DouyinNormalizeError("unsupported_note", normalized["reason"])
    raise DouyinNormalizeError("unresolved", normalized["reason"])
