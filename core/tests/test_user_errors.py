import time
import unittest
from pathlib import Path
from unittest import mock

from litchi_download import operations
from litchi_download.cookies import COOKIES_REQUIRED_MESSAGE, CookieError
from litchi_download.downloader import DownloadError
from litchi_download.resolver import ResolveError


def _chained(message: str, kind: type[Exception] = DownloadError) -> Exception:
    outer = kind("outer failure")
    outer.__cause__ = kind(message)
    return outer


def _has_cjk(text: str) -> bool:
    return any("\u4e00" <= char <= "\u9fff" for char in text)


class UserErrorMappingTest(unittest.TestCase):
    def test_common_upstream_failures_map_to_actionable_chinese(self):
        cases = [
            ("HTTP Error 403: Forbidden", False, "cookies_required"),
            ("HTTP Error 401: Unauthorized", False, "cookies_required"),
            ("HTTP Error 403: Forbidden", True, "access_denied"),
            ("HTTP Error 404: Not Found", False, "media_unavailable"),
            ("HTTP Error 429: Too Many Requests", False, "rate_limited"),
            ("HTTP Error 503: Service Unavailable", False, "server_error"),
            ("The read operation timed out", False, "network_timeout"),
            (
                "Failed to resolve 'example.com' (Name or service not known)",
                False,
                "network_error",
            ),
            ("ERROR: Unsupported URL: https://example.com/x", False, "unsupported_url"),
            ("Requested format is not available", False, "format_unavailable"),
            ("ffmpeg not found", False, "ffmpeg_unavailable"),
            (
                "Fresh cookies (not necessarily logged in) are needed",
                False,
                "cookies_required",
            ),
        ]
        for message, cookie_selected, expected_code in cases:
            with self.subTest(message=message, cookie_selected=cookie_selected):
                code, text = operations.error_payload(
                    _chained(message), cookie_source_selected=cookie_selected
                )
                self.assertEqual(code, expected_code)
                self.assertTrue(_has_cjk(text), text)
                self.assertNotIn("HTTP Error 403", text)

    def test_resolve_fallback_is_chinese_and_actionable(self):
        code, text = operations.error_payload(
            ResolveError("something unexpected"), cookie_source_selected=False
        )
        self.assertEqual(code, "resolve_failed")
        self.assertIn("解析失败", text)
        self.assertIn("重试", text)

    def test_cookie_error_code_and_message_are_preserved(self):
        error = CookieError("cookies_required", COOKIES_REQUIRED_MESSAGE)
        code, text = operations.error_payload(error)
        self.assertEqual(code, "cookies_required")
        self.assertEqual(text, COOKIES_REQUIRED_MESSAGE)

    def test_douyin_note_maps_to_unsupported_content(self):
        error = ResolveError(
            "Douyin note/image posts have no compliant public source",
            code="unsupported_note",
        )
        code, text = operations.error_payload(error)
        self.assertEqual(code, "unsupported_content")
        self.assertIn("图文/笔记", text)


class JobFailureMessageTest(unittest.TestCase):
    def setUp(self):
        self.job_id = None
        self.manager = operations.JobManager(
            Path("/tmp/litchi-user-error-test"), allow_network=True
        )

    def test_failed_job_records_code_and_chinese_message(self):
        with mock.patch.object(
            operations,
            "download_sync",
            side_effect=DownloadError(
                "ERROR: Unable to download webpage: HTTP Error 404: Not Found"
            ),
        ):
            job = self.manager.submit_download("http://127.0.0.1:1/missing.mp4")
            deadline = time.monotonic() + 5
            current = job
            while time.monotonic() < deadline and current["status"] not in {
                "succeeded",
                "failed",
                "canceled",
            }:
                time.sleep(0.02)
                current = self.manager.job_status(job["id"])
        self.assertEqual(current["status"], "failed")
        self.assertTrue(current["error"].startswith("media_unavailable: "))
        self.assertIn("内容不存在", current["error"])
        self.assertNotIn("HTTP Error 404", current["error"])


if __name__ == "__main__":
    unittest.main()
