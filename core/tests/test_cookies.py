import http.client
import io
import json
import tempfile
import threading
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import ClassVar
from unittest import mock

from litchi_download import cookies, operations, rest_server
from litchi_download.cli import main as cli_main
from litchi_download.cookies import (
    CookieError,
    CookieSourceError,
    normalize_cookie_source,
)
from litchi_download.downloader import download
from litchi_download.ytdlp_backend import suppress_cookie_console_output

SECRET_COOKIE = "sekret-cookie-value-DO-NOT-LEAK-9f2a"
SECRET_PATH = "/tmp/litchi-private-cookie-path-7c1d.txt"


def _retry_error(message: str) -> Exception:
    try:
        from yt_dlp.utils import DownloadError

        return DownloadError(message)
    except ImportError:
        return RuntimeError(message)


class CookieSourceValidationTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="litchi-cookie-test-")
        self.root = Path(self.tmp.name)
        self.cookie_file = self.root / "cookies.txt"
        self.cookie_file.write_text(
            f"# Netscape HTTP Cookie File\n.example.com\tTRUE\t/\tFALSE\t0\tname\t{SECRET_COOKIE}\n",
            encoding="utf-8",
        )

    def tearDown(self):
        self.tmp.cleanup()

    def test_explicit_only_no_default_browser(self):
        self.assertEqual(normalize_cookie_source(), {})
        self.assertEqual(normalize_cookie_source(None, None), {})
        for browser in cookies.SUPPORTED_BROWSERS:
            self.assertEqual(
                normalize_cookie_source(browser), {"cookiesfrombrowser": (browser,)}
            )
        self.assertEqual(
            normalize_cookie_source(" Chrome "),
            {"cookiesfrombrowser": ("chrome",)},
        )
        for bad in ["", "   ", "firefox-private", "default", "chrome; rm -rf /"]:
            with self.subTest(bad=bad):
                with self.assertRaises(CookieSourceError) as ctx:
                    normalize_cookie_source(bad)
                self.assertEqual(ctx.exception.code, "invalid_cookie_source")
                if bad.strip():
                    self.assertNotIn(bad.strip(), str(ctx.exception))

    def test_cookie_file_validation_never_reads_content(self):
        with mock.patch("builtins.open", side_effect=AssertionError("must not read")):
            result = normalize_cookie_source(cookies_file=str(self.cookie_file))
        self.assertEqual(result, {"cookiefile": str(self.cookie_file)})
        self.assertEqual(
            self.cookie_file.read_text(encoding="utf-8").count(SECRET_COOKIE), 1
        )
        directory = self.root / "dir"
        directory.mkdir()
        nonexistent = self.root / "missing.txt"
        for bad_path in [
            str(directory),
            str(nonexistent),
            "relative/cookies.txt",
            str(self.root) + "/bad\nname.txt",
            "/" + "x" * cookies.MAX_COOKIE_FILE_PATH,
        ]:
            with self.subTest(path=bad_path):
                with self.assertRaises(CookieSourceError) as ctx:
                    normalize_cookie_source(cookies_file=bad_path)
                self.assertEqual(ctx.exception.code, "invalid_cookie_source")
                self.assertNotIn(SECRET_PATH, str(ctx.exception))
                self.assertNotIn(str(self.root), str(ctx.exception))

    def test_both_sources_rejected(self):
        with self.assertRaises(CookieSourceError) as ctx:
            normalize_cookie_source("chrome", str(self.cookie_file))
        self.assertEqual(ctx.exception.code, "invalid_cookie_source")


class CookieErrorMappingTest(unittest.TestCase):
    def test_fresh_cookies_maps_to_actionable_chinese_error(self):
        error = cookies.cookie_error_from_failure(
            _retry_error(
                "ERROR: [Douyin] 7723604881277629297: Fresh cookies "
                "(not necessarily logged in) are needed"
            )
        )
        self.assertIsNotNone(error)
        self.assertEqual(error.code, "cookies_required")
        self.assertIn("本机浏览器", str(error))
        self.assertIn("显式选择", str(error))
        self.assertIn("不会自动读取默认浏览器", str(error))
        code, message = operations.error_payload(error)
        self.assertEqual(code, "cookies_required")
        self.assertIn("Cookie", message)

    def test_permission_or_keychain_maps_to_authorization_guidance(self):
        for signal in (
            "find-generic-password failed",
            "cannot decrypt v10 cookies: no key found",
            "Security keychain locked: User interaction is not allowed",
            "Permission denied while reading browser cookies",
        ):
            with self.subTest(signal=signal):
                error = cookies.cookie_error_from_failure(
                    _retry_error(f"ERROR: {signal}; Fresh cookies needed"),
                    cookie_source_selected=True,
                )
                self.assertIsNotNone(error)
                self.assertEqual(error.code, "cookies_permission_denied")
                self.assertIn("钥匙串", str(error))
                self.assertIn("允许", str(error))
                self.assertIn("未取得 Cookie", str(error))

        flagged = cookies.cookie_error_from_failure(
            _retry_error("ERROR: Fresh cookies needed"),
            cookie_source_selected=True,
            permission_signal=True,
        )
        self.assertEqual(flagged.code, "cookies_permission_denied")

    def test_unavailable_source_maps_without_echoing_path(self):
        error = cookies.cookie_error_from_failure(
            _retry_error(
                f"ERROR: could not find safari cookies database in {SECRET_PATH}"
            ),
            cookie_source_selected=True,
        )
        self.assertIsNotNone(error)
        self.assertEqual(error.code, "cookies_unavailable")
        self.assertIn("cookie 文件", str(error))
        self.assertIn("Netscape", str(error))
        self.assertNotIn(SECRET_PATH, str(error))

    def test_unrelated_error_is_not_mapped(self):
        self.assertIsNone(
            cookies.cookie_error_from_failure(_retry_error("HTTP Error 404"))
        )
        self.assertIsNone(
            cookies.cookie_error_from_failure(
                _retry_error("network timeout"), cookie_source_selected=True
            )
        )


class FakeYdl:
    instances: ClassVar[list["FakeYdl"]] = []
    fail_message: ClassVar[str | None] = None
    logger_warning: ClassVar[str | None] = None

    def __init__(self, opts):
        self.opts = opts
        self.saved = False
        self.exited = False
        FakeYdl.instances.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.exited = True
        self.save_cookies()

    def save_cookies(self):
        self.saved = True

    def extract_info(self, url, download):
        if FakeYdl.logger_warning:
            self.opts["logger"].warning(FakeYdl.logger_warning)
        if FakeYdl.fail_message:
            raise _retry_error(FakeYdl.fail_message)
        if download:
            out_dir = Path(self.opts["outtmpl"]["default"]).parent
            out_dir.mkdir(parents=True, exist_ok=True)
            media = out_dir / "clip.mp4"
            media.write_bytes(b"synthetic-media")
            return {
                "id": "clip",
                "title": "clip",
                "webpage_url": url,
                "requested_downloads": [{"filepath": str(media)}],
            }
        return {
            "id": "clip",
            "title": "clip",
            "webpage_url": url,
            "formats": [],
        }


class CookieFlowTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="litchi-cookie-flow-")
        self.root = Path(self.tmp.name)
        self.cookie_file = self.root / "cookies.txt"
        self.cookie_content = f"# Netscape HTTP Cookie File\n.example.com\tTRUE\t/\tFALSE\t0\tname\t{SECRET_COOKIE}\n"
        self.cookie_file.write_text(self.cookie_content, encoding="utf-8")
        FakeYdl.instances = []
        FakeYdl.fail_message = None
        FakeYdl.logger_warning = None

    def tearDown(self):
        self.tmp.cleanup()

    def test_resolve_opts_anonymous_default_and_explicit_sources(self):
        from litchi_download import resolver

        url = "http://127.0.0.1:9/clip.mp4"
        with mock.patch.object(resolver, "youtube_dl_class", return_value=FakeYdl):
            resolver.resolve(url)
        anonymous = FakeYdl.instances[-1]
        self.assertNotIn("cookiefile", anonymous.opts)
        self.assertNotIn("cookiesfrombrowser", anonymous.opts)

        with mock.patch.object(resolver, "youtube_dl_class", return_value=FakeYdl):
            resolver.resolve(url, cookies_from_browser="safari")
        browser = FakeYdl.instances[-1]
        self.assertEqual(browser.opts["cookiesfrombrowser"], ("safari",))
        self.assertNotIn("cookiefile", browser.opts)

        with mock.patch.object(resolver, "youtube_dl_class", return_value=FakeYdl):
            resolver.resolve(url, cookies_file=str(self.cookie_file))
        file_ydl = FakeYdl.instances[-1]
        self.assertEqual(file_ydl.opts["cookiefile"], str(self.cookie_file))
        self.assertTrue(file_ydl.exited)
        self.assertFalse(file_ydl.saved)
        self.assertEqual(
            self.cookie_file.read_text(encoding="utf-8"), self.cookie_content
        )

    def test_resolve_cookie_failures_map_to_specific_codes(self):
        from litchi_download import resolver

        url = "http://127.0.0.1:9/clip.mp4"
        FakeYdl.fail_message = (
            "ERROR: [Douyin] 7723604881277629297: Fresh cookies "
            "(not necessarily logged in) are needed"
        )
        with (
            mock.patch.object(resolver, "youtube_dl_class", return_value=FakeYdl),
            self.assertRaises(CookieError) as ctx,
        ):
            resolver.resolve(url)
        self.assertEqual(ctx.exception.code, "cookies_required")

        FakeYdl.logger_warning = "cannot decrypt v10 cookies: no key found"
        with (
            mock.patch.object(resolver, "youtube_dl_class", return_value=FakeYdl),
            self.assertRaises(CookieError) as ctx,
        ):
            resolver.resolve(url, cookies_from_browser="chrome")
        self.assertEqual(ctx.exception.code, "cookies_permission_denied")
        self.assertIn("钥匙串", str(ctx.exception))

        FakeYdl.logger_warning = None
        FakeYdl.fail_message = (
            "ERROR: could not find chrome cookies database in SecretPath"
        )
        with (
            mock.patch.object(resolver, "youtube_dl_class", return_value=FakeYdl),
            self.assertRaises(CookieError) as ctx,
        ):
            resolver.resolve(url, cookies_from_browser="chrome")
        self.assertEqual(ctx.exception.code, "cookies_unavailable")
        self.assertNotIn("SecretPath", str(ctx.exception))

    def test_download_redacts_cookies_and_never_rewrites_cookie_file(self):
        from litchi_download import downloader

        out_dir = self.root / "out"
        stdout, stderr = io.StringIO(), io.StringIO()
        with (
            mock.patch.object(downloader, "youtube_dl_class", return_value=FakeYdl),
            redirect_stdout(stdout),
            redirect_stderr(stderr),
        ):
            manifest, manifest_path = download(
                "http://127.0.0.1:9/clip.mp4",
                out_dir,
                cookies_file=str(self.cookie_file),
            )
        self.assertFalse(FakeYdl.instances[-1].saved)
        self.assertEqual(
            self.cookie_file.read_text(encoding="utf-8"), self.cookie_content
        )
        manifest_text = manifest_path.read_text(encoding="utf-8")
        serialized = json.dumps(manifest, ensure_ascii=False)
        combined = stdout.getvalue() + stderr.getvalue() + manifest_text + serialized
        self.assertNotIn(SECRET_COOKIE, combined)
        self.assertNotIn(str(self.cookie_file), combined)
        self.assertNotIn("cookiefile", serialized.lower())
        self.assertNotIn("cookiesfrombrowser", serialized.lower())

    def test_cookie_parser_warning_cannot_echo_cookie_contents(self):
        from yt_dlp.cookies import load_cookies

        malformed = self.root / "malformed.txt"
        malformed.write_text(
            f"not-a-cookie-line-{SECRET_COOKIE}-extra-fields\n", encoding="utf-8"
        )
        suppress_cookie_console_output()

        class DummyYdl:
            def report_warning(self, *args, **kwargs):
                pass

        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            try:
                load_cookies(str(malformed), None, DummyYdl())
            except Exception:  # noqa: BLE001, S110 - malformed fixture may raise or warn
                pass
        self.assertNotIn(SECRET_COOKIE, stdout.getvalue() + stderr.getvalue())


class AdapterCookieBoundaryTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="litchi-cookie-adapter-")
        self.root = Path(self.tmp.name)
        self.out_dir = self.root / "out"
        self.out_dir.mkdir()
        self.log = io.StringIO()
        self.token = "cookie-test-token-0123456789abcdef0123456789abcdef"
        self.server = rest_server.build_server(
            0, self.token, self.out_dir, log_stream=self.log, allow_network=True
        )
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.cookie_file = self.root / "cookies.txt"
        self.cookie_file.write_text(
            f"# Netscape HTTP Cookie File\n.example.com\tTRUE\t/\tFALSE\t0\tn\t{SECRET_COOKIE}\n",
            encoding="utf-8",
        )

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        self.tmp.cleanup()

    def _post(self, path, body):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            conn.request(
                "POST",
                path,
                body=json.dumps(body).encode("utf-8"),
                headers={
                    "Authorization": f"Bearer {self.token}",
                    "Content-Type": "application/json",
                },
            )
            response = conn.getresponse()
            return response.status, json.loads(response.read().decode("utf-8"))
        finally:
            conn.close()

    def test_rest_forwards_explicit_cookie_fields_without_logging_or_payload(self):
        metadata = {
            "schemaVersion": "1.0",
            "platform": "generic",
            "extractor": "Generic",
            "id": "clip",
            "title": "clip",
            "url": "http://127.0.0.1:9/clip.mp4",
            "originalUrl": "http://127.0.0.1:9/clip.mp4",
            "durationSeconds": None,
            "formats": [],
            "uploader": None,
            "uploadDate": None,
            "thumbnailUrl": None,
            "isLive": False,
            "subtitles": [],
            "fetchedAt": "2026-12-28T00:00:00+00:00",
            "engine": {"name": "yt-dlp", "version": "test"},
        }
        with mock.patch.object(
            operations, "resolve_url", return_value=metadata
        ) as resolve_mock:
            status, payload = self._post(
                "/v1/resolve",
                {
                    "url": "http://127.0.0.1:9/clip.mp4",
                    "cookiesFile": str(self.cookie_file),
                },
            )
        self.assertEqual(status, 200, payload)
        resolve_mock.assert_called_once_with(
            "http://127.0.0.1:9/clip.mp4",
            include_media_urls=False,
            cookies_from_browser=None,
            cookies_file=str(self.cookie_file),
        )
        self.assertNotIn(SECRET_COOKIE, self.log.getvalue())
        self.assertNotIn(str(self.cookie_file), self.log.getvalue())
        self.assertNotIn(str(self.cookie_file), json.dumps(payload, ensure_ascii=False))

        with mock.patch.object(
            operations, "list_formats", return_value={"formats": []}
        ) as formats_mock:
            status, payload = self._post(
                "/v1/formats",
                {
                    "url": "http://127.0.0.1:9/clip.mp4",
                    "cookiesFromBrowser": "chrome",
                },
            )
        self.assertEqual(status, 200, payload)
        formats_mock.assert_called_once_with(
            "http://127.0.0.1:9/clip.mp4",
            cookies_from_browser="chrome",
            cookies_file=None,
        )

        fake_job = {
            "id": "job-1",
            "kind": "download",
            "status": "queued",
            "progress": 0.0,
            "createdAt": "2026-12-28T00:00:00+00:00",
            "updatedAt": "2026-12-28T00:00:00+00:00",
            "payload": {
                "url": "http://127.0.0.1:9/clip.mp4",
                "outputDir": str(self.out_dir / "job-1"),
                "formatSelector": operations.DEFAULT_FORMAT,
            },
        }
        with mock.patch.object(
            self.server.jobs, "submit_download", return_value=fake_job
        ) as submit_mock:
            status, payload = self._post(
                "/v1/downloads",
                {
                    "url": "http://127.0.0.1:9/clip.mp4",
                    "cookiesFile": str(self.cookie_file),
                },
            )
        self.assertEqual(status, 202, payload)
        submit_mock.assert_called_once_with(
            "http://127.0.0.1:9/clip.mp4",
            None,
            cookies_from_browser=None,
            cookies_file=str(self.cookie_file),
        )
        payload_text = json.dumps(payload["payload"]).lower()
        self.assertNotIn("cookiesfrombrowser", payload_text)
        self.assertNotIn("cookiesfile", payload_text)
        self.assertNotIn("cookiefile", payload_text)
        self.assertNotIn(str(self.cookie_file), json.dumps(payload))
        self.assertNotIn(str(self.cookie_file), self.log.getvalue())

    def test_rest_rejects_both_cookie_sources(self):
        status, payload = self._post(
            "/v1/resolve",
            {
                "url": "http://127.0.0.1:9/clip.mp4",
                "cookiesFromBrowser": "chrome",
                "cookiesFile": str(self.cookie_file),
            },
        )
        self.assertEqual(status, 400, payload)
        self.assertEqual(payload["error"]["code"], "invalid_cookie_source")
        self.assertNotIn(SECRET_COOKIE, json.dumps(payload))
        self.assertNotIn(str(self.cookie_file), json.dumps(payload))

    def test_rest_network_guard_still_explicit_with_cookie_fields(self):
        server = rest_server.build_server(
            0, self.token, self.out_dir, log_stream=io.StringIO()
        )
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            for path in ("/v1/resolve", "/v1/formats", "/v1/downloads"):
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
                try:
                    conn.request(
                        "POST",
                        path,
                        body=json.dumps(
                            {
                                "url": "http://127.0.0.1:9/clip.mp4",
                                "cookiesFromBrowser": "chrome",
                            }
                        ).encode("utf-8"),
                        headers={
                            "Authorization": f"Bearer {self.token}",
                            "Content-Type": "application/json",
                        },
                    )
                    response = conn.getresponse()
                    payload = json.loads(response.read().decode("utf-8"))
                finally:
                    conn.close()
                self.assertEqual(response.status, 403, (path, payload))
                self.assertEqual(payload["error"]["code"], "network_disabled")
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

    def test_mcp_does_not_expose_cookie_arguments(self):
        from litchi_download import mcp_server

        by_name = {tool["name"]: tool for tool in mcp_server.TOOLS}
        for name in ("resolve_url", "list_formats", "download"):
            schema = by_name[name]["inputSchema"]
            self.assertNotIn("cookiesFromBrowser", schema["properties"])
            self.assertNotIn("cookiesFile", schema["properties"])
            for payload in (
                {"url": "http://127.0.0.1:9/clip.mp4", "cookiesFile": SECRET_PATH},
                {
                    "url": "http://127.0.0.1:9/clip.mp4",
                    "cookiesFromBrowser": "chrome",
                },
            ):
                with self.assertRaises(operations.OperationError) as ctx:
                    mcp_server._validate_arguments(by_name[name], payload)
                self.assertEqual(ctx.exception.code, "invalid_arguments")

    def test_cli_explicit_cookie_flags_and_error_codes(self):
        out = io.StringIO()
        with redirect_stdout(out), self.assertRaises(SystemExit) as ctx:
            cli_main(["resolve", "--help"])
        self.assertEqual(ctx.exception.code, 0)
        self.assertIn("--cookies-from-browser", out.getvalue())
        self.assertIn("--cookies-file", out.getvalue())
        for argv in (
            ["resolve", "--cookies-from-browser", "nope", "http://127.0.0.1:9/x"],
            [
                "resolve",
                "--cookies-file",
                str(self.root / "missing"),
                "http://127.0.0.1:9/x",
            ],
            [
                "download",
                "--cookies-from-browser",
                "nope",
                "-o",
                str(self.out_dir),
                "http://127.0.0.1:9/x",
            ],
        ):
            err = io.StringIO()
            with redirect_stderr(err):
                self.assertEqual(cli_main(argv), 1)
            payload = json.loads(err.getvalue())
            self.assertEqual(payload["error"]["code"], "invalid_cookie_source")
            self.assertNotIn(str(self.root), err.getvalue())

    def test_job_failure_records_cookie_code_and_message_without_path(self):
        manager = operations.JobManager(self.out_dir, allow_network=True)
        with mock.patch(
            "litchi_download.operations.download_sync",
            side_effect=CookieError(
                "cookies_permission_denied", cookies.COOKIES_PERMISSION_DENIED_MESSAGE
            ),
        ):
            job = manager.submit_download(
                "http://127.0.0.1:9/clip.mp4", cookies_file=str(self.cookie_file)
            )
            import time

            deadline = time.time() + 5
            current = job
            while time.time() < deadline and current["status"] not in {
                "failed",
                "succeeded",
                "canceled",
            }:
                time.sleep(0.02)
                current = manager.job_status(job["id"])
        self.assertEqual(current["status"], "failed")
        self.assertTrue(current["error"].startswith("cookies_permission_denied:"))
        self.assertIn("钥匙串", current["error"])
        self.assertNotIn(str(self.cookie_file), json.dumps(current, ensure_ascii=False))
        payload_text = json.dumps(current["payload"]).lower()
        self.assertNotIn("cookiesfrombrowser", payload_text)
        self.assertNotIn("cookiesfile", payload_text)
        self.assertNotIn("cookiefile", payload_text)


if __name__ == "__main__":
    unittest.main()
