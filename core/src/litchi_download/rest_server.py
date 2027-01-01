"""Loopback-only REST + OpenAPI adapter over the unified core operations."""

from __future__ import annotations

import hmac
import json
import os
import re
import signal
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from . import operations

TOKEN_ENV = "LITCHI_REST_TOKEN"
MIN_TOKEN_LENGTH = 32
MAX_BODY_BYTES = 64 * 1024
OPENAPI_FILE = Path(__file__).resolve().parents[3] / "contracts" / "openapi.json"
_JOB_PATH = re.compile(r"^/v1/jobs/([^/]+)$")
_JOB_CANCEL_PATH = re.compile(r"^/v1/jobs/([^/]+)/cancel$")


class RestConfigError(ValueError):
    pass


def validate_token(token) -> str:
    if (
        not isinstance(token, str)
        or len(token) < MIN_TOKEN_LENGTH
        or any(char.isspace() or ord(char) < 0x20 for char in token)
    ):
        raise RestConfigError(
            f"{TOKEN_ENV} must be at least {MIN_TOKEN_LENGTH} non-whitespace characters"
        )
    return token


def _sanitize_log_path(path: str) -> str:
    path = path.split("?", 1)[0].split("#", 1)[0]
    cleaned = "".join(char for char in path if 32 <= ord(char) < 127)
    return cleaned[:200] or "/"


class _Handler(BaseHTTPRequestHandler):
    server_version = "litchi-rest"
    sys_version = ""

    def log_message(self, format, *args):
        pass

    def _send_json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)
        self._log(status)

    def _log(self, status: int) -> None:
        line = f"litchi-rest: {self.command} {_sanitize_log_path(self.path)} {status}\n"
        stream = getattr(self.server, "log_stream", None)
        if stream is None:
            return
        try:
            stream.write(line)
            stream.flush()
        except (OSError, ValueError):
            pass

    def _error(self, status: int, code: str, message: str) -> None:
        self._send_json(
            status, {"ok": False, "error": {"code": code, "message": message}}
        )

    def _authorize(self) -> bool:
        port = self.server.server_address[1]
        expected_host = f"127.0.0.1:{port}"
        host = self.headers.get("Host")
        if not host or host.lower() != expected_host:
            self._error(
                403, "host_not_allowed", "Host header must be the loopback origin"
            )
            return False
        origin = self.headers.get("Origin")
        if origin is not None and origin != f"http://{expected_host}":
            self._error(
                403, "origin_not_allowed", "cross-origin requests are not allowed"
            )
            return False
        auth = self.headers.get("Authorization") or ""
        expected = f"Bearer {self.server.auth_token}"
        try:
            allowed = hmac.compare_digest(auth, expected)
        except TypeError:
            allowed = False
        if not allowed:
            self._error(401, "unauthorized", "missing or invalid bearer token")
            return False
        return True

    def _read_json(self) -> dict | None:
        content_type = (self.headers.get("Content-Type") or "").split(";", 1)[0]
        if content_type.strip().lower() != "application/json":
            self._error(
                415, "unsupported_media_type", "Content-Type must be application/json"
            )
            return None
        raw_length = self.headers.get("Content-Length")
        try:
            length = int(raw_length) if raw_length is not None else -1
        except ValueError:
            length = -1
        if length < 0:
            self._error(400, "invalid_content_length", "Content-Length is required")
            return None
        if length > MAX_BODY_BYTES:
            self._error(413, "request_too_large", "request body is too large")
            return None
        raw = self.rfile.read(length) if length else b""
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._error(400, "invalid_json", "request body must be valid JSON")
            return None
        if not isinstance(payload, dict):
            self._error(400, "invalid_json", "request body must be a JSON object")
            return None
        return payload

    def _require_fields(self, payload: dict, allowed: set[str], required: set[str]):
        extra = set(payload) - allowed
        if extra:
            raise operations.OperationError(
                "invalid_arguments",
                f"unexpected argument(s): {', '.join(sorted(extra))}",
            )
        missing = required - set(payload)
        if missing:
            raise operations.OperationError(
                "invalid_arguments",
                f"missing argument(s): {', '.join(sorted(missing))}",
            )

    def _require_network(self) -> None:
        if not self.server.allow_network:
            raise operations.OperationError(
                "network_disabled", operations.NETWORK_DISABLED_MESSAGE
            )

    def _dispatch(self, method: str, path: str, body: dict | None = None) -> None:
        jobs = self.server.jobs
        if method == "GET":
            if path == "/openapi.json":
                self._send_json(
                    200, json.loads(OPENAPI_FILE.read_text(encoding="utf-8"))
                )
            elif path == "/health":
                self._send_json(200, operations.health())
            elif path == "/v1/platforms":
                self._send_json(200, operations.platform_matrix())
            elif path == "/v1/sniff":
                self._send_json(200, operations.sniff_list())
            else:
                match = _JOB_PATH.fullmatch(path)
                if not match:
                    self._error(404, "not_found", "route not found")
                else:
                    self._send_json(200, jobs.job_status(match.group(1)))
            return
        if method == "POST":
            assert body is not None
            if path == "/v1/resolve":
                self._require_fields(
                    body,
                    {"url", "cookiesFromBrowser", "cookiesFile", "includeMediaUrls"},
                    {"url"},
                )
                self._require_network()
                include_urls = body.get("includeMediaUrls", False)
                if not isinstance(include_urls, bool):
                    raise operations.OperationError(
                        "invalid_arguments", "includeMediaUrls must be boolean"
                    )
                self._send_json(
                    200,
                    operations.resolve_url(
                        body["url"],
                        include_media_urls=include_urls,
                        cookies_from_browser=body.get("cookiesFromBrowser"),
                        cookies_file=body.get("cookiesFile"),
                    ),
                )
            elif path == "/v1/formats":
                self._require_fields(
                    body, {"url", "cookiesFromBrowser", "cookiesFile"}, {"url"}
                )
                self._require_network()
                self._send_json(
                    200,
                    operations.list_formats(
                        body["url"],
                        cookies_from_browser=body.get("cookiesFromBrowser"),
                        cookies_file=body.get("cookiesFile"),
                    ),
                )
            elif path == "/v1/downloads":
                self._require_fields(
                    body,
                    {"url", "format", "cookiesFromBrowser", "cookiesFile"},
                    {"url"},
                )
                self._require_network()
                job = jobs.submit_download(
                    body["url"],
                    body.get("format"),
                    cookies_from_browser=body.get("cookiesFromBrowser"),
                    cookies_file=body.get("cookiesFile"),
                )
                self._send_json(202, job)
            elif path == "/v1/sniff/start":
                self._require_fields(body, set(), set())
                self._send_json(200, operations.sniff_start_configured())
            elif path == "/v1/sniff/stop":
                self._require_fields(body, set(), set())
                self._send_json(200, operations.sniff_stop())
            else:
                match = _JOB_CANCEL_PATH.fullmatch(path)
                if not match:
                    self._error(404, "not_found", "route not found")
                else:
                    self._require_fields(body, set(), set())
                    self._send_json(200, jobs.cancel_job(match.group(1)))
            return
        self._error(405, "method_not_allowed", "method not allowed")

    def _handle(self, method: str) -> None:
        if not self._authorize():
            return
        path = urlsplit(self.path).path
        body = None
        if method == "POST":
            body = self._read_json()
            if body is None:
                return
        try:
            self._dispatch(method, path, body)
        except Exception as exc:  # noqa: BLE001 - REST boundary maps errors to envelopes
            cookie_selected = isinstance(body, dict) and bool(
                body.get("cookiesFromBrowser") or body.get("cookiesFile")
            )
            code, message = operations.error_payload(
                exc, cookie_source_selected=cookie_selected
            )
            if code == "not_found":
                self._error(404, code, message)
            elif code == "network_disabled":
                self._error(403, code, message)
            elif code == "operation_failed":
                self._error(500, "internal_error", "internal error")
            else:
                self._error(400, code, message)

    def do_GET(self):
        self._handle("GET")

    def do_POST(self):
        self._handle("POST")

    def _method_not_allowed(self):
        if not self._authorize():
            return
        self._error(405, "method_not_allowed", "method not allowed")

    do_PUT = _method_not_allowed
    do_PATCH = _method_not_allowed
    do_DELETE = _method_not_allowed
    do_OPTIONS = _method_not_allowed
    do_HEAD = _method_not_allowed
    do_CONNECT = _method_not_allowed


def build_server(
    port: int,
    token: str,
    output_root: str | Path | None = None,
    log_stream=None,
    *,
    allow_network: bool = False,
) -> ThreadingHTTPServer:
    if isinstance(port, bool) or not isinstance(port, int) or not 0 <= port <= 65535:
        raise RestConfigError("port must be an integer in 0..65535")
    token = validate_token(token)
    server = ThreadingHTTPServer(("127.0.0.1", port), _Handler)
    server.daemon_threads = True
    server.allow_network = bool(allow_network)
    server.jobs = operations.JobManager(output_root, allow_network=allow_network)
    server.auth_token = token
    server.log_stream = log_stream if log_stream is not None else sys.stderr
    return server


def _ready_payload(server: ThreadingHTTPServer) -> dict:
    return {
        "event": "ready",
        "service": "litchi-rest",
        "host": "127.0.0.1",
        "port": server.server_address[1],
        "outputDir": str(server.jobs.output_root),
        "allowNetwork": bool(server.allow_network),
        "openapi": "/openapi.json",
    }


def _config_fail(message: str) -> int:
    print(
        json.dumps(
            {"ok": False, "error": {"code": "invalid_config", "message": message}},
            ensure_ascii=False,
        ),
        file=sys.stderr,
    )
    return 2


def run(enabled: bool, port, output_root=None, *, allow_network: bool = False) -> int:
    if not enabled:
        return _config_fail("REST server disabled: pass --enable with --port")
    if port is None:
        return _config_fail("REST server requires an explicit --port")
    try:
        token = validate_token(os.environ.get(TOKEN_ENV, ""))
    except RestConfigError as exc:
        return _config_fail(str(exc))
    try:
        server = build_server(port, token, output_root, allow_network=allow_network)
    except RestConfigError as exc:
        return _config_fail(str(exc))
    except OSError as exc:
        return _config_fail(f"could not bind 127.0.0.1:{port}: {exc}")
    print(
        json.dumps(_ready_payload(server), ensure_ascii=False),
        flush=True,
    )

    def _stop(signum, frame):
        raise KeyboardInterrupt

    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _stop)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(prog="litchi-download-rest")
    parser.add_argument("--enable", action="store_true")
    parser.add_argument("--port", type=int)
    parser.add_argument("--output-dir")
    parser.add_argument("--allow-network", action="store_true")
    args = parser.parse_args(argv)
    return run(
        args.enable, args.port, args.output_dir, allow_network=args.allow_network
    )


if __name__ == "__main__":
    sys.exit(main())
