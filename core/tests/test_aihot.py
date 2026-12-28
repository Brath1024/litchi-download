import http.server
import io
import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from pathlib import Path
from typing import ClassVar

from litchi_download import aihot, operations, state
from litchi_download.cli import main

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = REPO_ROOT / "core" / "src"
ENV_KEYS = (
    aihot.STATE_DIR_ENV,
    aihot.BASE_URL_ENV,
    aihot.TOKEN_ENV,
    aihot.RATE_LIMIT_ENV,
    aihot.MAX_RETRIES_ENV,
    aihot.BACKOFF_MS_ENV,
    aihot.TIMEOUT_S_ENV,
)


@contextmanager
def _env(**updates):
    old = {key: os.environ.get(key) for key in updates}
    for key, value in updates.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value
    try:
        yield
    finally:
        for key, value in old.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def _item(index: int) -> dict:
    return {
        "title": f"Item {index}",
        "url": f"https://example.com/posts/{index}",
        "publishedAt": "2026-12-28T08:00:00+08:00",
        "author": "litchi-test",
    }


class _IngestHandler(http.server.BaseHTTPRequestHandler):
    script: ClassVar[list[dict]] = []
    requests: ClassVar[list[dict]] = []
    default_response = True

    def log_message(self, format, *args):
        pass

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or "0")
        raw = self.rfile.read(length) if length else b""
        try:
            body = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            body = None
        type(self).requests.append(
            {
                "path": self.path,
                "authorization": self.headers.get("Authorization"),
                "contentType": self.headers.get("Content-Type"),
                "body": body,
            }
        )
        if type(self).script:
            step = type(self).script.pop(0)
        elif type(self).default_response:
            count = len(body.get("items", [])) if isinstance(body, dict) else 0
            step = {"status": 200, "body": {"ok": True, "created": count}}
        else:
            step = {"status": 500, "body": {"ok": False, "error": "unconfigured"}}
        if step.get("sleep"):
            time.sleep(step["sleep"])
        status = step.get("status", 200)
        body_out = step.get("body", {"ok": True, "created": 0})
        if isinstance(body_out, (dict, list)):
            payload = json.dumps(body_out).encode("utf-8")
            content_type = "application/json"
        elif isinstance(body_out, bytes):
            payload = body_out
            content_type = "text/plain"
        else:
            payload = str(body_out).encode("utf-8")
            content_type = "text/plain"
        try:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(payload)))
            for key, value in step.get("headers", {}).items():
                self.send_header(key, value)
            self.end_headers()
            self.wfile.write(payload)
        except OSError:
            pass


def _start_server(handler_cls):
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, f"http://127.0.0.1:{server.server_address[1]}"


class AihotPushTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="litchi-p5-test-")
        self.root = Path(self.tmp.name)
        self.state_dir = self.root / "state"
        _IngestHandler.script = []
        _IngestHandler.requests = []
        _IngestHandler.default_response = True
        self.server, self.base_url = _start_server(_IngestHandler)
        self.redirect_hits = []
        outer = self

        class _TargetHandler(http.server.BaseHTTPRequestHandler):
            def log_message(self, format, *args):
                pass

            def do_POST(self):
                outer.redirect_hits.append(self.path)
                self.send_response(200)
                self.end_headers()

        self.target, self.target_url = _start_server(_TargetHandler)
        self.token = secrets.token_hex(24)
        self._old_env = {key: os.environ.get(key) for key in ENV_KEYS}
        self._configure()

    def tearDown(self):
        for key, value in self._old_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        for server in (self.server, self.target):
            server.shutdown()
            server.server_close()
        self.tmp.cleanup()

    def _configure(self, **overrides):
        values = {
            aihot.STATE_DIR_ENV: str(self.state_dir),
            aihot.BASE_URL_ENV: self.base_url,
            aihot.TOKEN_ENV: self.token,
            aihot.RATE_LIMIT_ENV: "10",
            aihot.MAX_RETRIES_ENV: "2",
            aihot.BACKOFF_MS_ENV: "1",
            aihot.TIMEOUT_S_ENV: "5",
        }
        values.update(overrides)
        for key, value in values.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    @property
    def queue_path(self) -> Path:
        return self.state_dir / aihot.QUEUE_FILE

    def _queue(self) -> dict:
        return json.loads(self.queue_path.read_text(encoding="utf-8"))

    def _assert_clean_text(self, text: str):
        self.assertNotIn(self.token, text)
        self.assertNotIn("Bearer ", text)

    def test_dry_run_mapping_batching_and_validation(self):
        with _env(**{aihot.BASE_URL_ENV: None, aihot.TOKEN_ENV: None}):
            items = [_item(index) for index in range(51)]
            items.append({"title": "  Minimal  ", "url": "https://example.com/min"})
            result = aihot.push(items)
        self.assertEqual(result["status"], "dry_run")
        self.assertTrue(result["dryRun"])
        self.assertEqual(result["sourceId"], "litchi-download")
        self.assertEqual(result["sourceName"], "litchi-download")
        self.assertEqual(result["maxBatchSize"], 50)
        self.assertEqual([b["itemCount"] for b in result["batches"]], [50, 2])
        payload = result["batches"][0]["payload"]
        self.assertEqual(set(payload), {"sourceId", "sourceName", "items"})
        self.assertEqual(payload["sourceId"], "litchi-download")
        self.assertEqual(payload["sourceName"], "litchi-download")
        self.assertEqual(
            payload["items"][0],
            {
                "title": "Item 0",
                "url": "https://example.com/posts/0",
                "publishedAt": "2026-12-28T08:00:00+08:00",
                "author": "litchi-test",
            },
        )
        minimal = result["batches"][1]["payload"]["items"][1]
        self.assertEqual(
            minimal, {"title": "Minimal", "url": "https://example.com/min"}
        )
        self.assertEqual(_IngestHandler.requests, [])
        self.assertFalse(self.queue_path.exists())
        self._assert_clean_text(json.dumps(result))

        with self.assertRaises(aihot.AihotError) as extra:
            aihot.push([{**_item(0), "sourceId": "other"}])
        self.assertEqual(extra.exception.code, "invalid_items")
        with self.assertRaises(aihot.AihotError) as missing:
            aihot.push([{"title": "no url"}])
        self.assertEqual(missing.exception.code, "invalid_items")
        with self.assertRaises(aihot.AihotError) as bad_url:
            aihot.push([{"title": "x", "url": "file:///etc/passwd"}])
        self.assertEqual(bad_url.exception.code, "invalid_items")
        with self.assertRaises(aihot.AihotError) as too_many:
            aihot.push([_item(index) for index in range(aihot.MAX_ITEMS_PER_PUSH + 1)])
        self.assertEqual(too_many.exception.code, "invalid_items")
        with self.assertRaises(aihot.AihotError) as bad_flag:
            aihot.push([_item(0)], dry_run="yes")
        self.assertEqual(bad_flag.exception.code, "invalid_arguments")

    def test_real_push_default_is_still_dry_run_and_success_keeps_secrets_out(self):
        default = aihot.push([_item(0)])
        self.assertEqual(default["status"], "dry_run")
        self.assertEqual(_IngestHandler.requests, [])
        self.assertFalse(self.queue_path.exists())

        result = aihot.push([_item(2), _item(3), _item(4)], dry_run=False)
        self.assertEqual(result["status"], "succeeded", result)
        self.assertEqual(result["summary"]["created"], 3)
        self.assertEqual(result["summary"]["requestsAttempted"], 1)
        self.assertEqual(result["queue"]["pendingBatches"], 0)
        self.assertEqual(result["queue"]["unknownBatches"], 0)
        self.assertEqual(len(_IngestHandler.requests), 1)
        sent = _IngestHandler.requests[0]
        self.assertEqual(sent["path"], "/api/ingest/items")
        self.assertEqual(sent["authorization"], f"Bearer {self.token}")
        self.assertEqual(sent["contentType"], "application/json")
        self.assertEqual(
            sent["body"],
            {
                "sourceId": "litchi-download",
                "sourceName": "litchi-download",
                "items": [_item(2), _item(3), _item(4)],
            },
        )
        self._assert_clean_text(json.dumps(result))
        queue_text = self.queue_path.read_text(encoding="utf-8")
        self._assert_clean_text(queue_text)
        self.assertNotIn(self.base_url, queue_text)
        self.assertEqual(self._queue()["batches"], [])
        self.assertEqual(len(self._queue()["requestTimestamps"]), 1)
        self.assertEqual(self.queue_path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.state_dir.stat().st_mode & 0o777, 0o700)

    def test_state_dir_rejects_symlink_and_relative_paths(self):
        root = Path(self.tmp.name)
        real = root / "real-state"
        real.mkdir()
        link = root / "linked-state"
        link.symlink_to(real, target_is_directory=True)
        for unsafe in (str(link), "relative/state"):
            with _env(**{aihot.STATE_DIR_ENV: unsafe}):
                with self.assertRaises(aihot.AihotError) as ctx:
                    aihot.push([_item(0)], dry_run=False)
                self.assertEqual(ctx.exception.code, "invalid_state_dir")
        self.assertEqual(len(_IngestHandler.requests), 0)

    def test_queue_lock_rejects_concurrent_writer(self):
        self.state_dir.mkdir(mode=0o700, exist_ok=True)
        lock_path = self.state_dir / aihot.QUEUE_LOCK_FILE
        try:
            fd = state.lock_exclusive(lock_path)
        except state.StateError as exc:
            self.skipTest(f"advisory file locking unavailable: {exc}")
        try:
            with self.assertRaises(aihot.AihotError) as ctx:
                aihot.push([_item(0)], dry_run=False)
            self.assertEqual(ctx.exception.code, "queue_busy")
            self.assertEqual(len(_IngestHandler.requests), 0)
            self.assertFalse(self.queue_path.exists())
        finally:
            state.unlock(fd)

    def test_rate_limit_and_partial_success_are_persisted(self):
        self._configure(**{aihot.RATE_LIMIT_ENV: "2", aihot.MAX_RETRIES_ENV: "0"})
        _IngestHandler.script = [
            {"status": 200, "body": {"ok": True, "created": 50}},
            {
                "status": 429,
                "body": {"ok": False, "error": "rate limited"},
                "headers": {"Retry-After": "60"},
            },
        ]
        result = aihot.push([_item(index) for index in range(120)], dry_run=False)
        self.assertEqual(result["status"], "partial", result)
        self.assertEqual(result["summary"]["created"], 50)
        self.assertEqual(result["summary"]["requestsAttempted"], 2)
        self.assertEqual(result["queue"]["pendingBatches"], 2)
        self.assertEqual(result["queue"]["pendingItems"], 70)
        self.assertEqual(result["retryAfterSeconds"], 60)
        self.assertEqual(len(_IngestHandler.requests), 2)
        states = [b["state"] for b in result["batches"]]
        self.assertEqual(states.count("succeeded"), 1)
        self.assertEqual(states.count("pending"), 2)
        queue_text = self.queue_path.read_text(encoding="utf-8")
        self._assert_clean_text(queue_text)
        self.assertEqual(
            [b["state"] for b in self._queue()["batches"]], ["pending", "pending"]
        )
        self.assertEqual(len(self._queue()["requestTimestamps"]), 2)

        follow_up = aihot.push([_item(999)], dry_run=False)
        self.assertEqual(follow_up["status"], "rate_limited", follow_up)
        self.assertEqual(follow_up["summary"]["requestsAttempted"], 0)
        self.assertEqual(len(_IngestHandler.requests), 2)
        self.assertEqual(follow_up["queue"]["pendingBatches"], 3)

    def test_retry_counts_requests_and_backoff_is_bounded(self):
        _IngestHandler.script = [
            {"status": 429, "body": {"ok": False}, "headers": {"Retry-After": "0"}},
            {"status": 500, "body": {"ok": False}},
            {"status": 200, "body": {"ok": True, "created": 1}},
        ]
        result = aihot.push([_item(0)], dry_run=False)
        self.assertEqual(result["status"], "succeeded", result)
        self.assertEqual(result["summary"]["requestsAttempted"], 3)
        self.assertEqual(result["batches"][0]["attempts"], 3)
        self.assertEqual(len(_IngestHandler.requests), 3)
        self.assertEqual(len(self._queue()["requestTimestamps"]), 3)

    def test_unknown_commit_state_is_not_blindly_replayed(self):
        _IngestHandler.script = [
            {"status": 500, "body": {"ok": False}},
            {"status": 500, "body": {"ok": False}},
            {"status": 500, "body": {"ok": False}},
        ]
        first = aihot.push([_item(0)], dry_run=False)
        self.assertEqual(first["status"], "unknown", first)
        self.assertEqual(first["summary"]["requestsAttempted"], 3)
        self.assertEqual(first["queue"]["unknownBatches"], 1)
        self.assertEqual(first["unknown"][0]["lastError"], "unknown_commit_state")
        self.assertEqual(len(_IngestHandler.requests), 3)

        _IngestHandler.script = [{"status": 200, "body": {"ok": True, "created": 1}}]
        second = aihot.push([_item(1)], dry_run=False)
        self.assertEqual(second["status"], "partial", second)
        self.assertEqual(second["summary"]["created"], 1)
        self.assertEqual(second["queue"]["pendingBatches"], 0)
        self.assertEqual(second["queue"]["unknownBatches"], 1)
        self.assertEqual(len(_IngestHandler.requests), 4)
        last = _IngestHandler.requests[-1]["body"]["items"]
        self.assertEqual([item["title"] for item in last], ["Item 1"])

        _IngestHandler.script = [{"status": 200, "body": b"not json"}]
        malformed = aihot.push([_item(2)], dry_run=False)
        self.assertEqual(malformed["status"], "unknown", malformed)
        self.assertEqual(malformed["summary"]["requestsAttempted"], 1)
        self.assertEqual(malformed["queue"]["unknownBatches"], 2)

    def test_timeout_is_unknown_but_connection_refused_stays_pending(self):
        self._configure(**{aihot.MAX_RETRIES_ENV: "0", aihot.TIMEOUT_S_ENV: "1"})
        _IngestHandler.script = [
            {"status": 200, "body": {"ok": True, "created": 1}, "sleep": 1.4}
        ]
        timed_out = aihot.push([_item(0)], dry_run=False)
        self.assertEqual(timed_out["status"], "unknown", timed_out)
        self.assertEqual(timed_out["queue"]["unknownBatches"], 1)

        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        closed_port = sock.getsockname()[1]
        sock.close()
        self._configure(**{aihot.BASE_URL_ENV: f"http://127.0.0.1:{closed_port}"})
        refused = aihot.push([_item(1)], dry_run=False)
        self.assertEqual(refused["status"], "pending", refused)
        self.assertEqual(refused["queue"]["pendingBatches"], 1)
        self.assertEqual(refused["batches"][0]["error"]["code"], "transient_error")

    def test_redirect_is_not_followed_and_token_stays_with_primary(self):
        _IngestHandler.script = [
            {
                "status": 302,
                "body": b"",
                "headers": {"Location": f"{self.target_url}/steal"},
            }
        ]
        result = aihot.push([_item(0)], dry_run=False)
        self.assertEqual(result["status"], "pending", result)
        self.assertEqual(result["stoppedReason"], "redirect")
        self.assertEqual(result["batches"][0]["error"]["code"], "redirect_not_allowed")
        self.assertEqual(len(_IngestHandler.requests), 1)
        self.assertEqual(self.redirect_hits, [])
        self.assertEqual(result["queue"]["pendingBatches"], 1)

    def test_auth_pause_reject_and_config_guards(self):
        _IngestHandler.script = [{"status": 401, "body": b"Unauthorized"}]
        unauthorized = aihot.push([_item(0)], dry_run=False)
        self.assertEqual(unauthorized["batches"][0]["error"]["code"], "unauthorized")
        self.assertEqual(unauthorized["queue"]["pendingBatches"], 1)
        self.assertEqual(unauthorized["summary"]["requestsAttempted"], 1)

        queue_path = self.queue_path
        queue_path.unlink()
        _IngestHandler.script = [
            {"status": 409, "body": {"ok": False, "error": "source paused"}}
        ]
        paused = aihot.push([_item(0)], dry_run=False)
        self.assertEqual(paused["batches"][0]["error"]["code"], "source_paused")
        self.assertEqual(paused["queue"]["pendingBatches"], 1)

        queue_path.unlink()
        _IngestHandler.script = [{"status": 400, "body": {"ok": False, "error": "bad"}}]
        rejected = aihot.push([_item(0)], dry_run=False)
        self.assertEqual(rejected["status"], "failed", rejected)
        self.assertEqual(rejected["summary"]["failedBatches"], 1)
        self.assertEqual(rejected["queue"]["pendingBatches"], 0)

        with self.assertRaises(aihot.AihotError) as missing_base:
            self._configure(**{aihot.BASE_URL_ENV: None})
            aihot.push([_item(0)], dry_run=False)
        self.assertEqual(missing_base.exception.code, "invalid_config")
        with self.assertRaises(aihot.AihotError) as bad_base:
            self._configure(**{aihot.BASE_URL_ENV: self.base_url + "/path"})
            aihot.push([_item(0)], dry_run=False)
        self.assertEqual(bad_base.exception.code, "invalid_config")
        with self.assertRaises(aihot.AihotError) as bad_token:
            self._configure(**{aihot.TOKEN_ENV: "short"})
            aihot.push([_item(0)], dry_run=False)
        self.assertEqual(bad_token.exception.code, "invalid_config")
        self.assertNotIn("short", str(bad_token.exception))
        with self.assertRaises(aihot.AihotError) as bad_rate:
            self._configure(**{aihot.RATE_LIMIT_ENV: "0"})
            aihot.push([_item(0)], dry_run=False)
        self.assertEqual(bad_rate.exception.code, "invalid_config")

        self._configure()
        self.queue_path.write_text("{broken", encoding="utf-8")
        with self.assertRaises(aihot.AihotError) as corrupt:
            aihot.push([_item(0)], dry_run=False)
        self.assertEqual(corrupt.exception.code, "queue_corrupt")

    def test_cli_python_api_and_mcp_dry_run_and_send(self):
        dry = operations.aihot_push([_item(0), _item(1)], dry_run=True)
        self.assertEqual(dry["status"], "dry_run")
        self.assertEqual(len(dry["batches"]), 1)

        out, err = io.StringIO(), io.StringIO()
        with _env(**{aihot.BASE_URL_ENV: None, aihot.TOKEN_ENV: None}):
            old_stdin = sys.stdin
            sys.stdin = io.StringIO(json.dumps({"items": [_item(0)]}))
            try:
                with redirect_stdout(out), redirect_stderr(err):
                    self.assertEqual(main(["aihot", "push", "--dry-run", "--json"]), 0)
            finally:
                sys.stdin = old_stdin
        parsed = json.loads(out.getvalue())
        self.assertEqual(parsed["status"], "dry_run")
        self.assertEqual(parsed["batches"][0]["payload"]["items"][0]["title"], "Item 0")

        out = io.StringIO()
        old_stdin = sys.stdin
        sys.stdin = io.StringIO(json.dumps([_item(0)]))
        try:
            with redirect_stdout(out):
                self.assertEqual(main(["aihot", "push", "--send", "--json"]), 0)
        finally:
            sys.stdin = old_stdin
        sent = json.loads(out.getvalue())
        self.assertEqual(sent["status"], "succeeded", sent)
        self._assert_clean_text(out.getvalue())
        self.assertEqual(len(_IngestHandler.requests), 1)

        err = io.StringIO()
        old_stdin = sys.stdin
        sys.stdin = io.StringIO(json.dumps({"items": [_item(0)]}))
        try:
            with redirect_stderr(err):
                self.assertEqual(main(["aihot", "push", "--dry-run", "--send"]), 1)
        finally:
            sys.stdin = old_stdin
        self.assertEqual(
            json.loads(err.getvalue())["error"]["code"], "invalid_arguments"
        )

        err = io.StringIO()
        old_stdin = sys.stdin
        sys.stdin = io.StringIO("{bad json")
        try:
            with redirect_stderr(err):
                self.assertEqual(main(["aihot", "push", "--dry-run"]), 1)
        finally:
            sys.stdin = old_stdin
        self.assertEqual(json.loads(err.getvalue())["error"]["code"], "invalid_items")

        mcp_env = os.environ.copy()
        mcp_env["PYTHONPATH"] = str(SRC_DIR) + (
            os.pathsep + mcp_env["PYTHONPATH"] if mcp_env.get("PYTHONPATH") else ""
        )
        mcp_env[aihot.STATE_DIR_ENV] = str(self.root / "mcp-state")
        mcp_env[aihot.BASE_URL_ENV] = self.base_url
        mcp_env[aihot.TOKEN_ENV] = self.token
        proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "litchi_download",
                "mcp",
                "--output-dir",
                str(self.root / "out"),
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=mcp_env,
            text=True,
        )

        def call(request_id, name, arguments):
            message = {
                "jsonrpc": "2.0",
                "id": request_id,
                "method": "tools/call",
                "params": {"name": name, "arguments": arguments},
            }
            proc.stdin.write(json.dumps(message, ensure_ascii=False) + "\n")
            proc.stdin.flush()
            return json.loads(proc.stdout.readline())

        try:
            init = call(
                1,
                "push_to_aihot",
                {"items": [_item(0)]},
            )
            self.assertIn("result", init)
            self.assertFalse(init["result"]["isError"])
            dry_data = json.loads(init["result"]["content"][0]["text"])
            self.assertEqual(dry_data["status"], "dry_run")

            extra = call(
                2,
                "push_to_aihot",
                {"items": [_item(0)], "sourceId": "attacker"},
            )
            self.assertTrue(extra["result"]["isError"])
            self.assertEqual(
                json.loads(extra["result"]["content"][0]["text"])["error"]["code"],
                "invalid_arguments",
            )

            requests_before = len(_IngestHandler.requests)
            real = call(
                3,
                "push_to_aihot",
                {"items": [_item(0), _item(1)], "dryRun": False},
            )
            self.assertTrue(real["result"]["isError"], real)
            real_data = json.loads(real["result"]["content"][0]["text"])
            self.assertEqual(
                real_data["error"]["code"], "aihot_dry_run_only", real_data
            )
            self.assertEqual(len(_IngestHandler.requests), requests_before)
            explicit_true = call(
                4,
                "push_to_aihot",
                {"items": [_item(0)], "dryRun": True},
            )
            self.assertFalse(explicit_true["result"]["isError"])
            self.assertEqual(
                json.loads(explicit_true["result"]["content"][0]["text"])["status"],
                "dry_run",
            )
            self.assertEqual(len(_IngestHandler.requests), requests_before)
        finally:
            proc.stdin.close()
            proc.wait(timeout=5)
            stderr = proc.stderr.read()
            stdout = proc.stdout.read()
            proc.stdout.close()
            proc.stderr.close()
        self._assert_clean_text(stderr + stdout)


if __name__ == "__main__":
    unittest.main()
