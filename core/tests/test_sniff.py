import functools
import hashlib
import http.client
import http.server
import io
import json
import os
import shutil
import socket
import stat
import subprocess
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from litchi_download import sniff
from litchi_download.cli import main

REPO_ROOT = Path(__file__).resolve().parents[2]
CONTRACTS = REPO_ROOT / "contracts"
FFMPEG = shutil.which("ffmpeg")
BINARY = Path(
    os.environ.get("LITCHI_CAPTURE_BIN")
    or REPO_ROOT / "capture" / "bin" / "litchi-capture"
)


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass


def _run(cmd: list[str]) -> None:
    result = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise AssertionError(f"command failed: {' '.join(cmd)}\n{result.stderr}")


def _run_cli(args: list[str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(args)
    return code, out.getvalue(), err.getvalue()


def _port_open(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.25):
            return True
    except OSError:
        return False


def _http_get(
    port: int, target: str, token: str | None = None, extra_headers=None
) -> tuple[int, dict[str, str], bytes]:
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        headers = {"Host": f"127.0.0.1:{port}"}
        if token is not None:
            headers["Authorization"] = f"Bearer {token}"
        if extra_headers:
            headers.update(extra_headers)
        conn.request("GET", target, headers=headers)
        resp = conn.getresponse()
        body = resp.read()
        result_headers = {key.lower(): value for key, value in resp.getheaders()}
        return resp.status, result_headers, body
    finally:
        conn.close()


def _raw_request(port: int, payload: str) -> str:
    with socket.create_connection(("127.0.0.1", port), timeout=3) as conn:
        conn.settimeout(3)
        conn.sendall(payload.encode("ascii"))
        chunks = []
        while True:
            chunk = conn.recv(4096)
            if not chunk:
                break
            chunks.append(chunk)
    return b"".join(chunks).decode("utf-8", "replace")


@unittest.skipUnless(FFMPEG, "ffmpeg is required for synthetic media fixtures")
@unittest.skipUnless(BINARY.is_file(), "litchi-capture binary is not built")
class SniffTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="litchi-p3-test-")
        fixture_dir = Path(cls.tmp.name) / "media"
        fixture_dir.mkdir()
        cls.clip = fixture_dir / "clip.mp4"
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
                str(cls.clip),
            ]
        )
        (fixture_dir / "page.html").write_text("<html>page</html>", encoding="utf-8")
        handler = functools.partial(_QuietHandler, directory=str(fixture_dir))
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        cls.base_url = f"http://127.0.0.1:{cls.server.server_address[1]}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.tmp.cleanup()

    def setUp(self):
        self._old_state_dir = os.environ.get(sniff.STATE_DIR_ENV)
        self.case_tmp = tempfile.TemporaryDirectory(prefix="litchi-p3-case-")
        os.environ[sniff.STATE_DIR_ENV] = str(Path(self.case_tmp.name) / "state")
        self.out_dir = Path(self.case_tmp.name) / "out"

    def tearDown(self):
        state_path = sniff._state_path()
        if state_path.exists():
            try:
                sniff.stop()
            except sniff.SniffError:
                state_path.unlink(missing_ok=True)
        if self._old_state_dir is None:
            os.environ.pop(sniff.STATE_DIR_ENV, None)
        else:
            os.environ[sniff.STATE_DIR_ENV] = self._old_state_dir
        self.case_tmp.cleanup()

    def _start(self) -> dict:
        code, out, err = _run_cli(
            [
                "sniff",
                "start",
                "--upstream",
                self.base_url,
                "--capture-binary",
                str(BINARY),
            ]
        )
        self.assertEqual(code, 0, err)
        return json.loads(out)

    def test_start_list_download_stop_end_to_end(self):
        session = self._start()
        self.assertEqual(session["status"], "running")
        self.assertEqual(session["controlHost"], "127.0.0.1")
        self.assertEqual(session["dataHost"], "127.0.0.1")
        self.assertTrue(session["controlUrl"].startswith("http://127.0.0.1:"))
        self.assertTrue(session["proxyUrl"].startswith("http://127.0.0.1:"))
        self.assertNotIn("token", session)
        state_path = sniff._state_path()
        self.assertEqual(stat.S_IMODE(state_path.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(sniff._state_dir().stat().st_mode), 0o700)
        data_token = sniff._load_state()["token"]

        data_port = session["dataPort"]
        # Proxy-form request (what `curl -x http://127.0.0.1:<dataPort>` sends).
        status, headers, body = _http_get(
            data_port,
            f"{self.base_url}/clip.mp4?token=supersecret&x=1",
            data_token,
        )
        self.assertEqual(status, 200, body)
        self.assertEqual(body, self.clip.read_bytes())
        self.assertEqual(headers["x-litchi-capture"], "captured")
        first_id = headers["x-litchi-resource-id"]

        # Origin-form request directly to the data port reuses the fixed upstream.
        status, headers, body = _http_get(
            data_port, "/clip.mp4?again=anothersecret", data_token
        )
        self.assertEqual(status, 200)
        self.assertEqual(headers["x-litchi-capture"], "captured")
        self.assertEqual(body, self.clip.read_bytes())

        # Non-media responses pass through but are not listed.
        status, headers, body = _http_get(data_port, "/page.html", data_token)
        self.assertEqual(status, 200)
        self.assertEqual(headers["x-litchi-capture"], "ignored")
        self.assertEqual(body, b"<html>page</html>")

        # Starting a second session while one is active is refused.
        code, _, err = _run_cli(
            [
                "sniff",
                "start",
                "--upstream",
                self.base_url,
                "--capture-binary",
                str(BINARY),
            ]
        )
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(err)["error"]["code"], "sniff_failed")

        code, out, err = _run_cli(["sniff", "list"])
        self.assertEqual(code, 0, err)
        self.assertNotIn("supersecret", out)
        self.assertNotIn("anothersecret", out)
        self.assertNotIn("token=", out)
        listed = json.loads(out)
        self.assertEqual(len(listed["resources"]), 2)
        self.assertEqual(listed["stats"]["captured"], 2)
        self.assertEqual(listed["stats"]["ignored"], 1)
        self.assertGreater(listed["limits"]["maxResourceBytes"], 0)
        resource = next(r for r in listed["resources"] if r["id"] == first_id)
        self.assertEqual(resource["path"], "/clip.mp4")
        self.assertEqual(resource["kind"], "video")
        self.assertEqual(resource["contentType"], "video/mp4")
        self.assertEqual(resource["sizeBytes"], len(self.clip.read_bytes()))
        self.assertEqual(
            resource["sha256"], hashlib.sha256(self.clip.read_bytes()).hexdigest()
        )

        code, out, err = _run_cli(
            ["sniff", "download", first_id, "--output", str(self.out_dir)]
        )
        self.assertEqual(code, 0, err)
        manifest = json.loads(out)
        schema = json.loads(
            (CONTRACTS / "manifest.schema.json").read_text(encoding="utf-8")
        )
        self.assertEqual(set(manifest), set(schema["properties"]))
        self.assertTrue(set(schema["required"]) <= set(manifest))
        self.assertEqual(manifest["status"], "succeeded")
        self.assertEqual(
            set(manifest["source"]),
            set(schema["properties"]["source"]["properties"]),
        )
        self.assertEqual(manifest["source"]["platform"], "local-capture")
        self.assertEqual(manifest["source"]["extractor"], "litchi-capture")
        self.assertEqual(manifest["source"]["originalUrl"], f"{self.base_url}/clip.mp4")
        self.assertEqual(manifest["engine"]["name"], "litchi-capture")
        self.assertEqual(manifest["engine"]["version"], "0.3.0")
        self.assertEqual(manifest["ffmpeg"]["available"], False)
        entry = manifest["files"][0]
        self.assertEqual(
            set(entry), set(schema["properties"]["files"]["items"]["properties"])
        )
        self.assertEqual(entry["path"], "clip.mp4")
        self.assertEqual(entry["sizeBytes"], len(self.clip.read_bytes()))
        self.assertEqual(
            entry["sha256"], hashlib.sha256(self.clip.read_bytes()).hexdigest()
        )
        manifest_path = self.out_dir.resolve() / "manifest.json"
        self.assertEqual(
            json.loads(manifest_path.read_text(encoding="utf-8")), manifest
        )
        self.assertEqual(
            (self.out_dir.resolve() / "clip.mp4").read_bytes(), self.clip.read_bytes()
        )

        code, out, err = _run_cli(["sniff", "stop"])
        self.assertEqual(code, 0, err)
        stopped = json.loads(out)
        self.assertEqual(stopped["status"], "stopped")
        self.assertTrue(all(stopped["portsReleased"].values()))
        self.assertTrue(stopped["storeRemoved"])
        self.assertTrue(stopped["stateRemoved"])
        self.assertFalse(_port_open(session["controlPort"]))
        self.assertFalse(_port_open(data_port))
        self.assertFalse(Path(session["storeDir"]).exists())
        self.assertFalse(state_path.exists())

        code, _, err = _run_cli(["sniff", "list"])
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(err)["error"]["code"], "sniff_failed")

    def test_negative_control_and_data_requests(self):
        session = self._start()
        control_url = f"{session['controlUrl']}/api/resources"
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with self.assertRaises(urllib.error.HTTPError) as missing_token:
            opener.open(control_url, timeout=5)
        self.assertEqual(missing_token.exception.code, 401)
        request = urllib.request.Request(
            control_url, headers={"Authorization": "Bearer wrong-token"}
        )
        with self.assertRaises(urllib.error.HTTPError) as wrong_token:
            opener.open(request, timeout=5)
        self.assertEqual(wrong_token.exception.code, 401)

        data_port = session["dataPort"]
        data_token = sniff._load_state()["token"]
        data_host = f"127.0.0.1:{data_port}"
        status, _, body = _http_get(data_port, "/clip.mp4")
        self.assertEqual(status, 401)
        self.assertIn(b"unauthorized", body)
        status, _, body = _http_get(data_port, "/clip.mp4", "wrong-token")
        self.assertEqual(status, 401)
        status, _, body = _http_get(
            data_port, "/clip.mp4", data_token, {"Host": "evil.example"}
        )
        self.assertEqual(status, 403)
        self.assertIn(b"host_not_allowed", body)
        status, _, body = _http_get(
            data_port,
            "/clip.mp4",
            data_token,
            {"Origin": "http://evil.example"},
        )
        self.assertEqual(status, 403)
        self.assertIn(b"origin_not_allowed", body)
        status, _, body = _http_get(
            data_port, "http://example.com/escape.mp4", data_token
        )
        self.assertEqual(status, 403)
        self.assertIn(b"target_not_allowed", body)
        auth = f"Authorization: Bearer {data_token}\r\n"
        reply = _raw_request(
            data_port,
            "CONNECT example.com:443 HTTP/1.1\r\nHost: "
            + data_host
            + "\r\n"
            + auth
            + "Connection: close\r\n\r\n",
        )
        self.assertIn("405", reply.splitlines()[0])
        reply = _raw_request(
            data_port,
            "GET /../secret HTTP/1.1\r\nHost: "
            + data_host
            + "\r\n"
            + auth
            + "Connection: close\r\n\r\n",
        )
        self.assertIn("403", reply.splitlines()[0])
        reply = _raw_request(
            data_port,
            "POST /clip.mp4 HTTP/1.1\r\nHost: "
            + data_host
            + "\r\n"
            + auth
            + "Content-Length: 0\r\nConnection: close\r\n\r\n",
        )
        self.assertIn("405", reply.splitlines()[0])

        code, out, err = _run_cli(["sniff", "stop"])
        self.assertEqual(code, 0, err)
        self.assertTrue(json.loads(out)["portsReleased"]["data"])

    def test_start_rejects_unconfigured_or_unsafe_upstreams(self):
        for upstream in (
            "https://127.0.0.1:9000",
            "http://example.com:9000",
            "http://10.0.0.5:9000",
            "http://user:pass@127.0.0.1:9000",
            "http://127.0.0.1:9000/path",
            "http://127.0.0.1:9000/?q=1",
            "http://127.0.0.1",
        ):
            code, _, err = _run_cli(
                [
                    "sniff",
                    "start",
                    "--upstream",
                    upstream,
                    "--capture-binary",
                    str(BINARY),
                ]
            )
            self.assertEqual(code, 1, upstream)
            payload = json.loads(err)
            self.assertEqual(payload["error"]["code"], "sniff_failed", upstream)
            self.assertFalse(sniff._state_path().exists(), upstream)

    def test_state_dir_and_state_file_reject_unsafe_paths(self):
        root = Path(self.case_tmp.name)
        real = root / "real-state"
        real.mkdir()
        link = root / "linked-state"
        link.symlink_to(real, target_is_directory=True)
        try:
            os.environ[sniff.STATE_DIR_ENV] = str(link)
            with self.assertRaises(sniff.SniffError):
                sniff._state_path()
            os.environ[sniff.STATE_DIR_ENV] = "relative/state"
            with self.assertRaises(sniff.SniffError):
                sniff._state_path()
            file_path = root / "as-file"
            file_path.write_text("x", encoding="utf-8")
            os.environ[sniff.STATE_DIR_ENV] = str(file_path)
            with self.assertRaises(sniff.SniffError):
                sniff._state_path()
            state_dir = root / "state-symlink-file"
            state_dir.mkdir(mode=0o700)
            target = root / "elsewhere.json"
            target.write_text("{}", encoding="utf-8")
            (state_dir / "sniff-session.json").symlink_to(target)
            os.environ[sniff.STATE_DIR_ENV] = str(state_dir)
            with self.assertRaises(sniff.SniffError):
                sniff._load_state()
        finally:
            if self._old_state_dir is None:
                os.environ.pop(sniff.STATE_DIR_ENV, None)
            else:
                os.environ[sniff.STATE_DIR_ENV] = self._old_state_dir

    def test_manifest_filename_is_reserved(self):
        for path in ("/manifest.json", "/MANIFEST.JSON", "/sub/manifest.json"):
            self.assertEqual(
                sniff._safe_filename({"path": path, "id": "abc123"}), "abc123.bin"
            )
        self.assertEqual(
            sniff._safe_filename({"path": "/clip.mp4", "id": "abc123"}), "clip.mp4"
        )

    def test_download_and_stop_require_active_session(self):
        code, _, err = _run_cli(["sniff", "list"])
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(err)["error"]["code"], "sniff_failed")
        code, _, err = _run_cli(["sniff", "stop"])
        self.assertEqual(code, 1)
        code, _, err = _run_cli(
            ["sniff", "download", "deadbeef", "--output", str(self.out_dir)]
        )
        self.assertEqual(code, 1)
        self.assertFalse(self.out_dir.exists())

        session = self._start()
        code, _, err = _run_cli(
            ["sniff", "download", "../escape", "--output", str(self.out_dir)]
        )
        self.assertEqual(code, 1)
        self.assertIn("invalid resource id", json.loads(err)["error"]["message"])
        code, _, err = _run_cli(["sniff", "stop"])
        self.assertEqual(code, 0, err)
        self.assertFalse(_port_open(session["controlPort"]))


if __name__ == "__main__":
    unittest.main()
