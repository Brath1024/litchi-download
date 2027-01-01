import http.client
import http.server
import io
import json
import os
import secrets
import select
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from litchi_download import operations, rest_server, sniff
from litchi_download.cli import main

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = REPO_ROOT / "core" / "src"
CONTRACTS = REPO_ROOT / "contracts"
FFMPEG = shutil.which("ffmpeg")
BINARY = Path(
    os.environ.get("LITCHI_CAPTURE_BIN")
    or REPO_ROOT / "capture" / "bin" / "litchi-capture"
)
TOOL_NAMES = {
    "resolve_url",
    "list_formats",
    "download",
    "job_status",
    "cancel_job",
    "platform_matrix",
    "sniff_start",
    "sniff_list",
    "sniff_stop",
    "push_to_aihot",
    "health",
}
OPENAPI_PATHS = {
    "/health",
    "/openapi.json",
    "/v1/platforms",
    "/v1/resolve",
    "/v1/formats",
    "/v1/downloads",
    "/v1/jobs/{jobId}",
    "/v1/jobs/{jobId}/cancel",
    "/v1/sniff/start",
    "/v1/sniff",
    "/v1/sniff/stop",
}


class _FixtureHandler(http.server.BaseHTTPRequestHandler):
    clip_bytes = b""

    def log_message(self, format, *args):
        pass

    def _headers(self, path):
        if path == "/clip.mp4":
            return "video/mp4", len(type(self).clip_bytes)
        if path == "/slow.mp4":
            return "video/mp4", 40 * 8192
        return None

    def do_HEAD(self):
        meta = self._headers(self.path.split("?", 1)[0])
        if meta is None:
            self.send_error(404)
            return
        content_type, length = meta
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(length))
        self.end_headers()

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == "/clip.mp4":
            data = type(self).clip_bytes
            self.send_response(200)
            self.send_header("Content-Type", "video/mp4")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        if path == "/slow.mp4":
            self.send_response(200)
            self.send_header("Content-Type", "video/mp4")
            self.send_header("Content-Length", str(40 * 8192))
            self.end_headers()
            chunk = b"\x00" * 8192
            for _ in range(40):
                try:
                    self.wfile.write(chunk)
                    self.wfile.flush()
                except OSError:
                    return
                time.sleep(0.1)
            return
        self.send_error(404)


def _run(cmd: list[str]) -> None:
    result = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise AssertionError(f"command failed: {' '.join(cmd)}\n{result.stderr}")


class _McpClient:
    def __init__(
        self,
        output_dir: Path,
        state_dir: Path,
        *,
        allow_network: bool = False,
        extra_env: dict | None = None,
    ):
        env = os.environ.copy()
        env["PYTHONPATH"] = str(SRC_DIR) + (
            os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else ""
        )
        env[sniff.STATE_DIR_ENV] = str(state_dir)
        env.pop(sniff.CAPTURE_UPSTREAM_ENV, None)
        if extra_env:
            env.update(extra_env)
        args = [
            sys.executable,
            "-m",
            "litchi_download",
            "mcp",
            "--output-dir",
            str(output_dir),
        ]
        if allow_network:
            args.append("--allow-network")
        self.proc = subprocess.Popen(
            args,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
        )
        self._buffer = b""
        self._stderr: str | None = None

    def send(self, message) -> None:
        line = json.dumps(message, ensure_ascii=False) + "\n"
        self.proc.stdin.write(line.encode("utf-8"))
        self.proc.stdin.flush()

    def _read_line(self, timeout: float = 15.0) -> str:
        fd = self.proc.stdout.fileno()
        deadline = time.monotonic() + timeout
        while b"\n" not in self._buffer:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise AssertionError("timed out waiting for MCP response")
            ready, _, _ = select.select([fd], [], [], remaining)
            if not ready:
                raise AssertionError("timed out waiting for MCP response")
            chunk = os.read(fd, 65536)
            if not chunk:
                raise AssertionError("MCP process closed stdout unexpectedly")
            self._buffer += chunk
        line, self._buffer = self._buffer.split(b"\n", 1)
        return line.decode("utf-8")

    def request(self, message) -> dict:
        self.send(message)
        return json.loads(self._read_line())

    def call(self, request_id: int, name: str, arguments=None) -> dict:
        params = {"name": name}
        if arguments is not None:
            params["arguments"] = arguments
        response = self.request(
            {
                "jsonrpc": "2.0",
                "id": request_id,
                "method": "tools/call",
                "params": params,
            }
        )
        self.assert_result(response)
        return response["result"]

    @staticmethod
    def assert_result(response: dict) -> None:
        if "result" not in response:
            raise AssertionError(f"unexpected MCP response: {response}")

    def tool_json(self, result: dict) -> dict:
        return json.loads(result["content"][0]["text"])

    def close(self) -> str:
        if self._stderr is not None:
            return self._stderr
        if self.proc.stdin and not self.proc.stdin.closed:
            self.proc.stdin.close()
        try:
            self.proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait(timeout=5)
        self._stderr = self.proc.stderr.read().decode("utf-8", "replace")
        for stream in (self.proc.stdout, self.proc.stderr):
            if stream is not None:
                stream.close()
        return self._stderr


def _read_http_response(conn: socket.socket, timeout: float = 3.0) -> bytes:
    conn.settimeout(timeout)
    buffer = bytearray()
    while b"\r\n\r\n" not in buffer:
        chunk = conn.recv(4096)
        if not chunk:
            raise AssertionError("connection closed before HTTP headers completed")
        buffer.extend(chunk)
    header_end = buffer.index(b"\r\n\r\n")
    head = bytes(buffer[:header_end])
    body = bytearray(buffer[header_end + 4 :])
    headers = {}
    for line in head.split(b"\r\n")[1:]:
        if b":" in line:
            key, value = line.split(b":", 1)
            headers[key.strip().lower()] = value.strip()
    if b"content-length" in headers:
        try:
            length = int(headers[b"content-length"])
        except ValueError as exc:
            raise AssertionError("invalid Content-Length") from exc
        while len(body) < length:
            chunk = conn.recv(4096)
            if not chunk:
                raise AssertionError("connection closed before HTTP body completed")
            body.extend(chunk)
        if len(body) != length:
            raise AssertionError("HTTP response body exceeds Content-Length")
    else:
        while True:
            chunk = conn.recv(4096)
            if not chunk:
                break
            body.extend(chunk)
    return head + b"\r\n\r\n" + bytes(body)


class _FragmentedSocket:
    def __init__(self, conn: socket.socket, max_recv: int):
        self._conn = conn
        self._max_recv = max_recv
        self.recv_calls = 0

    def recv(self, size: int) -> bytes:
        self.recv_calls += 1
        return self._conn.recv(min(size, self._max_recv))

    def settimeout(self, timeout: float) -> None:
        self._conn.settimeout(timeout)


class _SegmentedResponseServer:
    def __init__(self, segments: list[bytes]):
        self._segments = segments
        self._listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._listener.bind(("127.0.0.1", 0))
        self._listener.listen(1)
        self.port = self._listener.getsockname()[1]
        self.sent_segments = 0
        self._thread = threading.Thread(target=self._serve, daemon=True)

    def _serve(self) -> None:
        conn, _ = self._listener.accept()
        with conn:
            conn.recv(4096)
            for segment in self._segments:
                conn.sendall(segment)
                self.sent_segments += 1
                time.sleep(0.01)

    def __enter__(self):
        self._thread.start()
        return self

    def __exit__(self, exc_type, exc, tb):
        self._thread.join(timeout=5)
        self._listener.close()


def _wait_job(getter, job_id: str, expected: set[str], timeout: float = 20.0) -> dict:
    deadline = time.monotonic() + timeout
    last = None
    while time.monotonic() < deadline:
        last = getter(job_id)
        if last.get("status") in expected:
            return last
        time.sleep(0.05)
    raise AssertionError(f"job {job_id} did not reach {expected}; last={last}")


class AdapterTestBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="litchi-p4-test-")
        cls.fixture_dir = Path(cls.tmp.name) / "fixtures"
        cls.fixture_dir.mkdir()
        clip = cls.fixture_dir / "clip.mp4"
        _run(
            [
                FFMPEG,
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-f",
                "lavfi",
                "-i",
                "testsrc=size=160x120:rate=10:duration=1",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-an",
                str(clip),
            ]
        )
        _FixtureHandler.clip_bytes = clip.read_bytes()
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _FixtureHandler)
        cls.base_url = f"http://127.0.0.1:{cls.server.server_address[1]}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.metadata_schema = json.loads(
            (CONTRACTS / "metadata.schema.json").read_text(encoding="utf-8")
        )
        cls.manifest_schema = json.loads(
            (CONTRACTS / "manifest.schema.json").read_text(encoding="utf-8")
        )

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.tmp.cleanup()


class RawSocketResponseTest(unittest.TestCase):
    def test_read_http_response_assembles_segmented_response(self):
        body = json.dumps(
            {
                "ok": False,
                "error": {
                    "code": "host_not_allowed",
                    "message": "Host header must be the loopback origin",
                },
            }
        ).encode("utf-8")
        segments = [
            b"HTTP/1.1 403 Forbidden\r\nContent-Type: application/json\r\n",
            f"Content-Length: {len(body)}\r\nConnection: close\r\n\r\n".encode("ascii"),
            body[:20],
            body[20:],
        ]
        expected = b"".join(segments)
        with (
            _SegmentedResponseServer(segments) as server,
            socket.create_connection(("127.0.0.1", server.port), timeout=3) as raw,
        ):
            raw.sendall(b"GET /health HTTP/1.1\r\nHost: x\r\n\r\n")
            fragmented = _FragmentedSocket(raw, max_recv=13)
            reply = _read_http_response(fragmented)
        self.assertEqual(server.sent_segments, len(segments))
        self.assertGreater(fragmented.recv_calls, 1)
        self.assertEqual(reply, expected)
        head, raw_body = reply.split(b"\r\n\r\n", 1)
        self.assertIn(b"403", head.splitlines()[0])
        self.assertEqual(json.loads(raw_body)["error"]["code"], "host_not_allowed")


@unittest.skipUnless(FFMPEG, "ffmpeg is required for synthetic media fixtures")
class McpStdioTest(AdapterTestBase):
    def setUp(self):
        self.case_tmp = tempfile.TemporaryDirectory(prefix="litchi-p4-mcp-")
        self.root = Path(self.case_tmp.name)
        self.out_dir = self.root / "downloads"
        self.state_dir = self.root / "state"
        self.client = _McpClient(self.out_dir, self.state_dir, allow_network=True)

    def tearDown(self):
        self.client.close()
        self.case_tmp.cleanup()

    def test_handshake_tools_schema_and_calls(self):
        client = self.client
        init = client.request(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-06-18",
                    "capabilities": {},
                    "clientInfo": {"name": "p4-test", "version": "1"},
                },
            }
        )
        result = init["result"]
        self.assertEqual(result["protocolVersion"], "2025-06-18")
        self.assertEqual(result["serverInfo"]["name"], "litchi-download")
        self.assertEqual(result["serverInfo"]["version"], "0.5.4")
        self.assertIn("tools", result["capabilities"])

        client.send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        ping = client.request({"jsonrpc": "2.0", "id": 2, "method": "ping"})
        self.assertEqual(ping["id"], 2)
        self.assertEqual(ping["result"], {})

        listed = client.request({"jsonrpc": "2.0", "id": 3, "method": "tools/list"})
        tools = listed["result"]["tools"]
        self.assertEqual({tool["name"] for tool in tools}, TOOL_NAMES)
        for tool in tools:
            schema = tool["inputSchema"]
            self.assertEqual(schema["type"], "object")
            self.assertFalse(schema["additionalProperties"])
            self.assertNotIn("outputDir", schema["properties"])
            self.assertNotIn("output_dir", schema["properties"])
            self.assertNotIn("captureBinary", schema["properties"])

        health = client.call(4, "health", {})
        self.assertFalse(health["isError"])
        health_data = client.tool_json(health)
        self.assertEqual(health_data["status"], "ok")
        self.assertEqual(health_data["adapters"]["mcp"], "stdio")
        self.assertEqual(health_data["aihot_push"]["status"], "available")
        self.assertEqual(health_data["aihot_push"]["default_mode"], "dry-run")

        resolve = client.call(
            5, "resolve_url", {"url": f"{self.base_url}/clip.mp4?token=mcpsecret"}
        )
        self.assertFalse(resolve["isError"])
        metadata = client.tool_json(resolve)
        self.assertEqual(set(metadata), set(self.metadata_schema["properties"]))
        self.assertEqual(metadata["platform"], "generic")
        self.assertEqual(metadata["engine"]["name"], "yt-dlp")
        self.assertTrue(health_data["mcp"]["networkEnabled"])
        self.assertEqual(resolve["structuredContent"], metadata)
        self.assertIsNone(metadata["formats"][0]["mediaUrl"])
        source = f"{self.base_url}/clip.mp4?part=a%2Bb&part=2"
        args = {"url": source, "includeMediaUrls": True}
        collected = client.call(51, "resolve_url", args)
        data = collected["structuredContent"]
        self.assertEqual(data, client.tool_json(collected))
        self.assertEqual(data["formats"][0]["mediaUrl"], source)
        self.assertIsNone(data["statistics"]["likes"])
        invalid = client.call(52, "resolve_url", {**args, "includeMediaUrls": "true"})
        self.assertEqual(
            client.tool_json(invalid)["error"]["code"], "invalid_arguments"
        )

        formats = client.call(6, "list_formats", {"url": f"{self.base_url}/clip.mp4"})
        self.assertFalse(formats["isError"])
        format_data = client.tool_json(formats)
        self.assertGreaterEqual(len(format_data["formats"]), 1)
        self.assertIn("formatId", format_data["formats"][0])

        matrix = client.call(7, "platform_matrix", {})
        self.assertFalse(matrix["isError"])
        self.assertEqual(len(client.tool_json(matrix)["platforms"]), 15)

        submitted = client.call(8, "download", {"url": f"{self.base_url}/clip.mp4"})
        self.assertFalse(submitted["isError"])
        job = client.tool_json(submitted)
        self.assertEqual(job["kind"], "download")
        self.assertTrue(
            job["payload"]["outputDir"].startswith(str(self.out_dir.resolve()))
        )

        def getter(job_id):
            result = client.call(9, "job_status", {"jobId": job_id})
            if result["isError"]:
                raise AssertionError(result)
            return client.tool_json(result)

        done = _wait_job(getter, job["id"], {"succeeded", "failed", "canceled"})
        self.assertEqual(done["status"], "succeeded", done)
        self.assertEqual(
            set(done),
            set(
                json.loads(
                    (CONTRACTS / "task.schema.json").read_text(encoding="utf-8")
                )["properties"]
            ),
        )
        manifest = done["payload"]["manifest"]
        self.assertEqual(manifest["status"], "succeeded")
        self.assertEqual(manifest["engine"]["name"], "yt-dlp")
        self.assertTrue(
            (Path(done["payload"]["outputDir"]) / "manifest.json").is_file()
        )

        unknown = client.call(10, "no_such_tool", {})
        self.assertTrue(unknown["isError"])
        self.assertEqual(client.tool_json(unknown)["error"]["code"], "unknown_tool")

        extra = client.call(
            11,
            "download",
            {"url": f"{self.base_url}/clip.mp4", "outputDir": "/tmp/escape"},
        )
        self.assertTrue(extra["isError"])
        self.assertEqual(client.tool_json(extra)["error"]["code"], "invalid_arguments")

        traversal = client.call(12, "job_status", {"jobId": "../../etc/passwd"})
        self.assertTrue(traversal["isError"])
        self.assertEqual(client.tool_json(traversal)["error"]["code"], "invalid_job_id")

        bad_scheme = client.call(13, "resolve_url", {"url": "file:///etc/passwd"})
        self.assertTrue(bad_scheme["isError"])
        self.assertEqual(client.tool_json(bad_scheme)["error"]["code"], "invalid_url")

        bad_format = client.call(
            14,
            "download",
            {"url": f"{self.base_url}/clip.mp4", "format": "best; rm -rf /"},
        )
        self.assertTrue(bad_format["isError"])
        self.assertEqual(
            client.tool_json(bad_format)["error"]["code"], "invalid_format"
        )

        bad_upstream = client.call(
            15, "sniff_start", {"upstream": "http://example.com:8080"}
        )
        self.assertTrue(bad_upstream["isError"])
        self.assertEqual(
            client.tool_json(bad_upstream)["error"]["code"], "invalid_arguments"
        )
        unconfigured = client.call(18, "sniff_start", {})
        self.assertTrue(unconfigured["isError"])
        self.assertEqual(
            client.tool_json(unconfigured)["error"]["code"],
            "capture_not_configured",
        )

        client.send({"jsonrpc": "2.0", "method": "no/such/method", "id": 16})
        missing = json.loads(client._read_line())
        self.assertEqual(missing["id"], 16)
        self.assertEqual(missing["error"]["code"], -32601)

        client.proc.stdin.write(b"{not json\n")
        client.proc.stdin.flush()
        parse_error = json.loads(client._read_line())
        self.assertEqual(parse_error["error"]["code"], -32700)
        self.assertIsNone(parse_error["id"])

        after = client.request({"jsonrpc": "2.0", "id": 17, "method": "ping"})
        self.assertEqual(after["result"], {})

        stderr = client.close()
        self.assertNotIn("mcpsecret", stderr)

    def test_network_disabled_by_default(self):
        client = _McpClient(self.out_dir, self.state_dir)
        try:
            for tool, arguments in (
                ("resolve_url", {"url": f"{self.base_url}/clip.mp4"}),
                ("resolve_url", {"url": self.base_url, "includeMediaUrls": True}),
                ("list_formats", {"url": f"{self.base_url}/clip.mp4"}),
                ("download", {"url": f"{self.base_url}/clip.mp4"}),
            ):
                result = client.call(1, tool, arguments)
                self.assertTrue(result["isError"], tool)
                self.assertEqual(
                    client.tool_json(result)["error"]["code"],
                    "network_disabled",
                    tool,
                )
            health = client.call(2, "health", {})
            self.assertFalse(health["isError"])
            self.assertFalse(health["structuredContent"]["mcp"]["networkEnabled"])
            self.assertEqual(
                client.tool_json(health)["mcp"]["network_urls"],
                "disabled-by-default",
            )
            self.assertIn(
                "--allow-network",
                client.tool_json(health)["network_entry"]["opt_in"],
            )
        finally:
            client.close()

    @unittest.skipUnless(BINARY.is_file(), "litchi-capture binary is not built")
    def test_sniff_start_uses_operator_configured_upstream(self):
        client = _McpClient(
            self.out_dir,
            self.state_dir,
            extra_env={sniff.CAPTURE_UPSTREAM_ENV: self.base_url},
        )
        try:
            started = client.call(1, "sniff_start", {})
            self.assertFalse(started["isError"], started)
            session = client.tool_json(started)
            self.assertEqual(session["status"], "running")
            self.assertNotIn("token", session)
            listed = client.call(2, "sniff_list", {})
            self.assertFalse(listed["isError"], listed)
            stopped = client.call(3, "sniff_stop", {})
            self.assertFalse(stopped["isError"], stopped)
            self.assertEqual(client.tool_json(stopped)["status"], "stopped")
            cannot_choose = client.call(4, "sniff_start", {"upstream": self.base_url})
            self.assertTrue(cannot_choose["isError"])
            self.assertEqual(
                client.tool_json(cannot_choose)["error"]["code"],
                "invalid_arguments",
            )
        finally:
            client.close()
            state_path = sniff._state_path()
            if state_path.exists():
                state_path.unlink(missing_ok=True)

    def test_cancel_job_over_mcp(self):
        client = self.client
        submitted = client.call(1, "download", {"url": f"{self.base_url}/slow.mp4"})
        self.assertFalse(submitted["isError"])
        job_id = client.tool_json(submitted)["id"]

        def getter(job_id):
            return client.tool_json(client.call(2, "job_status", {"jobId": job_id}))

        _wait_job(getter, job_id, {"running", "succeeded", "failed"})
        canceled = client.call(3, "cancel_job", {"jobId": job_id})
        self.assertFalse(canceled["isError"])
        done = _wait_job(getter, job_id, {"canceled", "succeeded", "failed"})
        self.assertEqual(done["status"], "canceled", done)
        self.assertNotIn("manifest", done["payload"])
        again = client.tool_json(client.call(4, "cancel_job", {"jobId": job_id}))
        self.assertEqual(again["status"], "canceled")
        missing = client.call(5, "cancel_job", {"jobId": "does-not-exist"})
        self.assertTrue(missing["isError"])
        self.assertEqual(client.tool_json(missing)["error"]["code"], "not_found")


@unittest.skipUnless(FFMPEG, "ffmpeg is required for synthetic media fixtures")
class RestServerTest(AdapterTestBase):
    def setUp(self):
        self.case_tmp = tempfile.TemporaryDirectory(prefix="litchi-p4-rest-")
        self.root = Path(self.case_tmp.name)
        self.out_dir = self.root / "downloads"
        self.token = secrets.token_hex(32)
        self.log = io.StringIO()
        self.server = rest_server.build_server(
            0, self.token, self.out_dir, log_stream=self.log, allow_network=True
        )
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self._old_ffmpeg = os.environ.get("LITCHI_DOWNLOAD_STATE_DIR")
        self._old_upstream = os.environ.get(sniff.CAPTURE_UPSTREAM_ENV)

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        for key, old in (
            (sniff.STATE_DIR_ENV, self._old_ffmpeg),
            (sniff.CAPTURE_UPSTREAM_ENV, self._old_upstream),
        ):
            if old is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = old
        self.case_tmp.cleanup()

    def _request(
        self,
        method: str,
        path: str,
        body=None,
        *,
        token: str | None = None,
        headers: dict | None = None,
        raw_body: bytes | None = None,
    ) -> tuple[int, dict]:
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=15)
        try:
            request_headers = {}
            if token is not None:
                request_headers["Authorization"] = f"Bearer {token}"
            request_headers["Content-Type"] = "application/json"
            if headers:
                request_headers.update(headers)
            if raw_body is not None:
                payload = raw_body
            elif body is not None:
                payload = json.dumps(body).encode("utf-8")
            else:
                payload = None
            conn.request(method, path, body=payload, headers=request_headers)
            response = conn.getresponse()
            data = response.read()
            try:
                parsed = json.loads(data.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                parsed = {"raw": data.decode("utf-8", "replace")}
            return response.status, parsed
        finally:
            conn.close()

    def test_openapi_auth_contract_and_boundaries(self):
        token = self.token
        status, payload = self._request("GET", "/health")
        self.assertEqual(status, 401)
        self.assertEqual(payload["error"]["code"], "unauthorized")
        self.assertNotIn(token, json.dumps(payload))
        status, payload = self._request("GET", "/health", token="wrong-token")
        self.assertEqual(status, 401)

        status, spec = self._request("GET", "/openapi.json", token=token)
        self.assertEqual(status, 200)
        self.assertEqual(spec["openapi"], "3.1.0")
        self.assertEqual(set(spec["paths"]), OPENAPI_PATHS)
        self.assertIn("bearerAuth", spec["components"]["securitySchemes"])
        for path_item in spec["paths"].values():
            for operation in path_item.values():
                self.assertIn({"bearerAuth": []}, operation["security"])
        on_disk = json.loads((CONTRACTS / "openapi.json").read_text(encoding="utf-8"))
        self.assertEqual(spec, on_disk)

        status, health = self._request("GET", "/health", token=token)
        self.assertEqual(status, 200)
        self.assertEqual(health["status"], "ok")
        self.assertEqual(health["adapters"]["http"], "loopback-only")
        self.assertEqual(health["aihot_push"]["status"], "available")
        self.assertEqual(health["aihot_push"]["default_mode"], "dry-run")

        status, matrix = self._request("GET", "/v1/platforms", token=token)
        self.assertEqual(status, 200)
        self.assertEqual(len(matrix["platforms"]), 15)

        clip_url = f"{self.base_url}/clip.mp4"
        status, metadata = self._request(
            "POST", "/v1/resolve", {"url": clip_url}, token=token
        )
        self.assertEqual(status, 200, metadata)
        self.assertEqual(set(metadata), set(self.metadata_schema["properties"]))
        self.assertIsNone(metadata["formats"][0]["mediaUrl"])
        status, collected = self._request(
            "POST",
            "/v1/resolve",
            {"url": clip_url, "includeMediaUrls": True},
            token=token,
        )
        self.assertEqual(status, 200, collected)
        self.assertEqual(collected["formats"][0]["mediaUrl"], clip_url)

        status, formats = self._request(
            "POST", "/v1/formats", {"url": clip_url}, token=token
        )
        self.assertEqual(status, 200, formats)
        self.assertGreaterEqual(len(formats["formats"]), 1)

        status, job = self._request(
            "POST", "/v1/downloads", {"url": clip_url}, token=token
        )
        self.assertEqual(status, 202, job)
        self.assertEqual(job["kind"], "download")

        def getter(job_id):
            code, current = self._request("GET", f"/v1/jobs/{job_id}", token=token)
            self.assertEqual(code, 200, current)
            return current

        done = _wait_job(getter, job["id"], {"succeeded", "failed", "canceled"})
        self.assertEqual(done["status"], "succeeded", done)
        manifest = done["payload"]["manifest"]
        self.assertEqual(set(manifest), set(self.manifest_schema["properties"]))
        self.assertTrue(
            (Path(done["payload"]["outputDir"]) / "manifest.json").is_file()
        )
        self.assertTrue(
            Path(done["payload"]["outputDir"])
            .resolve()
            .is_relative_to(self.out_dir.resolve())
        )

        status, payload = self._request(
            "POST",
            "/v1/downloads",
            {"url": clip_url, "outputDir": "/tmp/escape"},
            token=token,
        )
        self.assertEqual(status, 400)
        self.assertEqual(payload["error"]["code"], "invalid_arguments")

        status, payload = self._request(
            "POST", "/v1/downloads", {"url": "file:///etc/passwd"}, token=token
        )
        self.assertEqual(status, 400)
        self.assertEqual(payload["error"]["code"], "invalid_url")

        status, payload = self._request(
            "POST",
            "/v1/downloads",
            {"url": clip_url, "format": "best; rm -rf /"},
            token=token,
        )
        self.assertEqual(status, 400)
        self.assertEqual(payload["error"]["code"], "invalid_format")

        status, payload = self._request(
            "POST",
            "/v1/downloads",
            {"url": "http://user:pass@127.0.0.1:1/x"},
            token=token,
        )
        self.assertEqual(status, 400)
        self.assertEqual(payload["error"]["code"], "invalid_url")

        status, payload = self._request(
            "GET", "/v1/jobs/..%2Fetc%2Fpasswd", token=token
        )
        self.assertEqual(status, 400)
        self.assertEqual(payload["error"]["code"], "invalid_job_id")

        os.environ[sniff.STATE_DIR_ENV] = str(self.root / "sniff-state")
        os.environ.pop(sniff.CAPTURE_UPSTREAM_ENV, None)
        status, payload = self._request(
            "POST",
            "/v1/sniff/start",
            {"upstream": "http://example.com:8080"},
            token=token,
        )
        self.assertEqual(status, 400)
        self.assertEqual(payload["error"]["code"], "invalid_arguments")
        status, payload = self._request("POST", "/v1/sniff/start", {}, token=token)
        self.assertEqual(status, 400)
        self.assertEqual(payload["error"]["code"], "capture_not_configured")

        status, payload = self._request("POST", "/v1/resolve", {}, token=token)
        self.assertEqual(status, 400)
        self.assertEqual(payload["error"]["code"], "invalid_arguments")

        status, payload = self._request(
            "POST",
            "/v1/resolve",
            {"url": clip_url},
            token=token,
            headers={"Origin": "http://evil.example"},
        )
        self.assertEqual(status, 403)
        self.assertEqual(payload["error"]["code"], "origin_not_allowed")

        status, payload = self._request(
            "POST",
            "/v1/resolve",
            {"url": clip_url},
            token=token,
            headers={"Content-Type": "text/plain"},
        )
        self.assertEqual(status, 415)
        self.assertEqual(payload["error"]["code"], "unsupported_media_type")

        status, payload = self._request(
            "POST", "/v1/resolve", token=token, raw_body=b"{broken"
        )
        self.assertEqual(status, 400)
        self.assertEqual(payload["error"]["code"], "invalid_json")

        status, payload = self._request(
            "POST", "/v1/resolve", token=token, raw_body=b"[]"
        )
        self.assertEqual(status, 400)
        self.assertEqual(payload["error"]["code"], "invalid_json")

        big = b'{"url":"' + b"a" * (rest_server.MAX_BODY_BYTES + 100) + b'"}'
        status, payload = self._request(
            "POST", "/v1/resolve", token=token, raw_body=big
        )
        self.assertEqual(status, 413)
        self.assertEqual(payload["error"]["code"], "request_too_large")

        status, payload = self._request("PUT", "/health", token=token, raw_body=b"")
        self.assertEqual(status, 405)
        self.assertEqual(payload["error"]["code"], "method_not_allowed")

        status, payload = self._request("GET", "/v1/nope", token=token)
        self.assertEqual(status, 404)
        self.assertEqual(payload["error"]["code"], "not_found")

        with socket.create_connection(("127.0.0.1", self.port), timeout=3) as conn:
            conn.sendall(
                (
                    "GET /health HTTP/1.1\r\n"
                    "Host: evil.example\r\n"
                    f"Authorization: Bearer {token}\r\n"
                    "Connection: close\r\n\r\n"
                ).encode("ascii")
            )
            reply = _read_http_response(conn).decode("utf-8", "replace")
        status_line = reply.splitlines()[0]
        self.assertTrue(status_line.startswith("HTTP/1."), status_line)
        self.assertIn("403", status_line)
        self.assertIn("host_not_allowed", reply)
        raw_head, raw_body = reply.split("\r\n\r\n", 1)
        self.assertIn(f"Content-Length: {len(raw_body.encode('utf-8'))}", raw_head)
        error_body = json.loads(raw_body)
        self.assertFalse(error_body["ok"])
        self.assertEqual(error_body["error"]["code"], "host_not_allowed")

        status, payload = self._request(
            "GET",
            "/v1/platforms?token=querysecret&extra=1",
            token=token,
            headers={"Origin": f"http://127.0.0.1:{self.port}"},
        )
        self.assertEqual(status, 200)
        logs = self.log.getvalue()
        self.assertIn("GET /v1/platforms 200", logs)
        self.assertIn("POST /v1/resolve 200", logs)
        for secret in (token, "querysecret", "Authorization", "Bearer"):
            self.assertNotIn(secret, logs)
        self.assertNotIn("?", logs)

    def test_network_disabled_by_default(self):
        server = rest_server.build_server(
            0, self.token, self.out_dir, log_stream=self.log
        )
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            conn_headers = {
                "Authorization": f"Bearer {self.token}",
                "Content-Type": "application/json",
            }
            for path, body in (
                ("/v1/resolve", {"url": f"{self.base_url}/clip.mp4"}),
                ("/v1/formats", {"url": f"{self.base_url}/clip.mp4"}),
                ("/v1/downloads", {"url": f"{self.base_url}/clip.mp4"}),
            ):
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
                try:
                    conn.request(
                        "POST",
                        path,
                        body=json.dumps(body).encode("utf-8"),
                        headers=conn_headers,
                    )
                    response = conn.getresponse()
                    payload = json.loads(response.read().decode("utf-8"))
                finally:
                    conn.close()
                self.assertEqual(response.status, 403, (path, payload))
                self.assertEqual(payload["error"]["code"], "network_disabled", path)
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
            try:
                conn.request("GET", "/health", headers=conn_headers)
                response = conn.getresponse()
                health = json.loads(response.read().decode("utf-8"))
            finally:
                conn.close()
            self.assertEqual(response.status, 200)
            self.assertEqual(health["status"], "ok")
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

    def test_cancel_job_over_rest(self):
        token = self.token
        status, job = self._request(
            "POST",
            "/v1/downloads",
            {"url": f"{self.base_url}/slow.mp4"},
            token=token,
        )
        self.assertEqual(status, 202, job)
        job_id = job["id"]

        def getter(target_id):
            code, current = self._request("GET", f"/v1/jobs/{target_id}", token=token)
            self.assertEqual(code, 200, current)
            return current

        _wait_job(getter, job_id, {"running", "succeeded", "failed"})
        status, canceled = self._request(
            "POST", f"/v1/jobs/{job_id}/cancel", {}, token=token
        )
        self.assertEqual(status, 200, canceled)
        done = _wait_job(getter, job_id, {"canceled", "succeeded", "failed"})
        self.assertEqual(done["status"], "canceled", done)
        self.assertNotIn("manifest", done["payload"])

        status, again = self._request(
            "POST", f"/v1/jobs/{job_id}/cancel", {}, token=token
        )
        self.assertEqual(status, 200)
        self.assertEqual(again["status"], "canceled")

        status, payload = self._request(
            "POST",
            "/v1/jobs/00000000-0000-0000-0000-000000000000/cancel",
            {},
            token=token,
        )
        self.assertEqual(status, 404)
        self.assertEqual(payload["error"]["code"], "not_found")

    @unittest.skipUnless(BINARY.is_file(), "litchi-capture binary is not built")
    def test_sniff_start_list_stop_over_rest(self):
        token = self.token
        os.environ[sniff.STATE_DIR_ENV] = str(self.root / "sniff-state")
        os.environ[sniff.CAPTURE_UPSTREAM_ENV] = self.base_url
        try:
            status, session = self._request(
                "POST",
                "/v1/sniff/start",
                {},
                token=token,
            )
            self.assertEqual(status, 200, session)
            self.assertEqual(session["status"], "running")
            self.assertNotIn("token", session)
            status, listed = self._request("GET", "/v1/sniff", token=token)
            self.assertEqual(status, 200, listed)
            self.assertIn("resources", listed)
            status, stopped = self._request("POST", "/v1/sniff/stop", {}, token=token)
            self.assertEqual(status, 200, stopped)
            self.assertEqual(stopped["status"], "stopped")
            self.assertTrue(all(stopped["portsReleased"].values()))
            self.assertTrue(stopped["storeRemoved"])
            self.assertTrue(stopped["stateRemoved"])
        finally:
            state_path = sniff._state_path()
            if state_path.exists():
                try:
                    sniff.stop()
                except sniff.SniffError:
                    state_path.unlink(missing_ok=True)


@unittest.skipUnless(FFMPEG, "ffmpeg is required for synthetic media fixtures")
class CliAdapterTest(AdapterTestBase):
    def test_cli_formats_health_and_explicit_start_guards(self):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            self.assertEqual(main(["version"]), 0)
        self.assertEqual(out.getvalue().strip(), "0.5.4")

        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main(["health"]), 0)
        health = json.loads(out.getvalue())
        self.assertEqual(health["status"], "ok")
        self.assertEqual(health["stage"], "P5-aihot-push")
        self.assertEqual(health["adapters"]["mcp"], "stdio")
        self.assertEqual(health["adapters"]["http"], "loopback-only")

        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main(["formats", f"{self.base_url}/clip.mp4"]), 0)
        formats = json.loads(out.getvalue())
        self.assertGreaterEqual(len(formats["formats"]), 1)

        old_token = os.environ.pop(rest_server.TOKEN_ENV, None)
        try:
            err = io.StringIO()
            with redirect_stderr(err):
                self.assertEqual(main(["serve", "--port", "0"]), 2)
            self.assertEqual(
                json.loads(err.getvalue())["error"]["code"], "invalid_config"
            )
            err = io.StringIO()
            with redirect_stderr(err):
                self.assertEqual(main(["serve", "--enable", "--port", "0"]), 2)
            err = io.StringIO()
            os.environ[rest_server.TOKEN_ENV] = "too-short"
            with redirect_stderr(err):
                self.assertEqual(main(["serve", "--enable", "--port", "0"]), 2)
            self.assertIn("LITCHI_REST_TOKEN", err.getvalue())
            os.environ.pop(rest_server.TOKEN_ENV, None)
            with self.assertRaises(rest_server.RestConfigError):
                rest_server.build_server(70000, secrets.token_hex(32), self.tmp.name)
            with self.assertRaises(rest_server.RestConfigError):
                rest_server.build_server(0, "short", self.tmp.name)
        finally:
            os.environ.pop(rest_server.TOKEN_ENV, None)
            if old_token is not None:
                os.environ[rest_server.TOKEN_ENV] = old_token

        with self.assertRaises(operations.OperationError):
            operations.validate_url("ftp://example.com/file")
        with self.assertRaises(operations.OperationError):
            operations.validate_format("best\n--exec")
        with self.assertRaises(operations.OperationError):
            operations.validate_job_id("../escape")


if __name__ == "__main__":
    unittest.main()
