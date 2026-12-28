"""Compliance-first metadata probe: robots.txt gate, then one anonymous GET."""

from __future__ import annotations

import argparse
import http.client
import json
import sys
import time
import urllib.error
import urllib.request
import urllib.robotparser
from datetime import UTC, datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse

from .platforms import _REGISTRY, _load

USER_AGENT = "litchi-download-probe/0.1"
MAX_BYTES = 512 * 1024
TIMEOUT_SECONDS = 15
_META_KEYS = {
    "og:title",
    "og:description",
    "og:image",
    "og:video",
    "description",
    "twitter:title",
}
_BLOCK_MARKERS = (
    "captcha",
    "验证码",
    "安全验证",
    "verify you are human",
    "just a moment",
    "access denied",
)


class _MetaParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.title = ""
        self.meta: dict[str, str] = {}
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        attributes = {key.lower(): (value or "") for key, value in attrs}
        if tag == "title":
            self._in_title = True
        elif tag == "meta":
            key = (attributes.get("property") or attributes.get("name") or "").lower()
            if key and attributes.get("content"):
                self.meta[key] = attributes["content"].strip()
        elif (
            tag == "script"
            and attributes.get("type", "").lower() == "application/ld+json"
        ):
            self.meta["json-ld"] = str(int(self.meta.get("json-ld", "0")) + 1)

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False

    def handle_data(self, data):
        if self._in_title:
            self.title += data


def _fetch(url: str) -> dict:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        },
        method="GET",
    )
    started = time.monotonic()
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            body = response.read(MAX_BYTES)
            return {
                "status": response.status,
                "finalUrl": response.geturl(),
                "contentType": response.headers.get("Content-Type"),
                "body": body,
                "elapsedMs": round((time.monotonic() - started) * 1000),
            }
    except urllib.error.HTTPError as exc:
        body = b""
        try:
            body = exc.read(MAX_BYTES)
        except (OSError, ValueError, http.client.HTTPException):
            body = b""
        return {
            "status": exc.code,
            "finalUrl": exc.geturl(),
            "contentType": exc.headers.get("Content-Type") if exc.headers else None,
            "body": body,
            "elapsedMs": round((time.monotonic() - started) * 1000),
        }
    except (OSError, ValueError, http.client.HTTPException) as exc:
        return {
            "status": None,
            "finalUrl": url,
            "contentType": None,
            "body": b"",
            "elapsedMs": round((time.monotonic() - started) * 1000),
            "error": f"{type(exc).__name__}: {exc}",
        }


def check_robots(url: str) -> dict:
    parsed = urlparse(url)
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    fetched = _fetch(robots_url)
    status = fetched["status"]
    if status == 200:
        parser = urllib.robotparser.RobotFileParser()
        parser.parse(fetched["body"].decode("utf-8", "replace").splitlines())
        allowed = parser.can_fetch(USER_AGENT, url)
        delay = parser.crawl_delay(USER_AGENT)
        return {
            "url": robots_url,
            "status": status,
            "allowed": bool(allowed),
            "crawlDelaySeconds": delay,
            "reason": "robots.txt allows probe User-Agent"
            if allowed
            else "robots.txt disallows this URL",
        }
    if status == 404:
        return {
            "url": robots_url,
            "status": 404,
            "allowed": True,
            "crawlDelaySeconds": None,
            "reason": "robots.txt not found (allowed by RFC 9309)",
        }
    if status in (401, 403):
        return {
            "url": robots_url,
            "status": status,
            "allowed": False,
            "crawlDelaySeconds": None,
            "reason": f"robots.txt HTTP {status} treated as disallow",
        }
    reason = fetched.get("error") or f"HTTP {status}"
    return {
        "url": robots_url,
        "status": status,
        "allowed": False,
        "crawlDelaySeconds": None,
        "reason": f"robots.txt unavailable: {reason}",
    }


def probe_url(url: str) -> dict:
    robots = check_robots(url)
    result = {"url": url, "robots": robots}
    if not robots["allowed"]:
        outcome = (
            "skipped_robots_unreachable"
            if robots["reason"].startswith("robots.txt unavailable")
            else "skipped_robots"
        )
        return result | {"outcome": outcome, "reason": robots["reason"]}

    delay = robots.get("crawlDelaySeconds")
    if delay:
        time.sleep(min(float(delay), 5))
    fetched = _fetch(url)
    status = fetched["status"]
    if status is None:
        return result | {"outcome": "error", "reason": fetched["error"]}

    text = fetched["body"].decode("utf-8", "replace")
    parser = _MetaParser()
    parser.feed(text)
    title = " ".join(parser.title.split())
    metadata = {
        key: " ".join(parser.meta[key].split())[:300]
        for key in parser.meta
        if key in _META_KEYS or key == "json-ld"
    }
    final_url = fetched["finalUrl"] or url
    final = urlparse(final_url)
    haystack = f"{title} {metadata.get('og:title', '')} {metadata.get('description', '')}".lower()
    blocked_signals = [marker for marker in _BLOCK_MARKERS if marker in haystack]
    login_redirect = (
        any(token in final.path.lower() for token in ("login", "signin", "passport"))
        or "passport." in final.netloc.lower()
    )
    result |= {
        "httpStatus": status,
        "finalUrl": final_url,
        "contentType": fetched["contentType"],
        "bytesRead": len(fetched["body"]),
        "truncated": len(fetched["body"]) >= MAX_BYTES,
        "elapsedMs": fetched["elapsedMs"],
        "pageTitle": title[:160],
        "staticMetadata": metadata,
        "blockedSignals": blocked_signals,
    }
    if status in (401, 403, 429) or blocked_signals or login_redirect:
        detail = f"HTTP {status}"
        if blocked_signals:
            detail += f"; signals={','.join(blocked_signals)}"
        if login_redirect:
            detail += "; login redirect"
        return result | {"outcome": "blocked", "reason": detail}
    if status >= 400:
        return result | {"outcome": "http_error", "reason": f"HTTP {status}"}
    if title or metadata.get("og:title") or metadata.get("description"):
        return result | {
            "outcome": "metadata_found",
            "reason": "anonymous GET returned static page metadata",
        }
    return result | {
        "outcome": "metadata_missing",
        "reason": "HTTP 200 but no static title/OpenGraph metadata",
    }


def run_probe(registry: dict | None = None) -> dict:
    registry = registry or _load(_REGISTRY)
    results = {}
    for item in registry["platforms"]:
        results[item["id"]] = probe_url(item["probeUrl"])
        time.sleep(0.5)
    return {
        "schemaVersion": "1.0",
        "probedAt": datetime.now(UTC).isoformat(timespec="seconds"),
        "userAgent": USER_AGENT,
        "method": (
            "Per platform: fetch robots.txt and require allow for the probe User-Agent; "
            "then one anonymous HTTPS GET of the recorded public URL (no cookies, no login, "
            "no auth, no JavaScript, 512 KiB cap, 15 s timeout). Media is never downloaded."
        ),
        "results": results,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="litchi-download-probe")
    parser.add_argument("--output", help="write JSON here (default: print to stdout)")
    args = parser.parse_args(argv)
    payload = run_probe()
    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        path = Path(args.output)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        print(f"wrote {path}")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
