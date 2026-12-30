import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout

from litchi_download.cli import main

EXPECTED_PLATFORMS = {
    "bilibili",
    "xiaohongshu",
    "weibo",
    "xigua",
    "youku",
    "iqiyi",
    "tencent",
    "douyin",
    "kuaishou",
    "youtube",
    "tiktok",
    "x",
    "instagram",
    "vimeo",
    "twitch",
}
PROBE_OUTCOMES = {
    "metadata_found",
    "metadata_missing",
    "blocked",
    "http_error",
    "error",
    "skipped_robots",
    "skipped_robots_unreachable",
    "untested",
}


class CliTest(unittest.TestCase):
    def test_version(self):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main(["version"]), 0)
        self.assertEqual(out.getvalue().strip(), "0.5.4")

    def test_capabilities_p5(self):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main(["capabilities"]), 0)
        data = json.loads(out.getvalue())
        self.assertEqual(data["stage"], "P5-aihot-push")
        self.assertEqual(data["adapters"]["cli"], "available")
        self.assertEqual(data["adapters"]["mcp"], "stdio")
        self.assertEqual(data["adapters"]["http"], "loopback-only")
        self.assertEqual(data["http"]["default"], "disabled")
        self.assertEqual(data["http"]["openapi"], "contracts/openapi.json")
        self.assertEqual(data["mcp"]["transport"], "stdio")
        self.assertEqual(data["engines"]["api_extractor"], "available")
        self.assertEqual(
            data["engines"]["authorized_local_capture"], "available-loopback-only"
        )
        self.assertEqual(data["capture"]["default"], "disabled")
        self.assertEqual(data["capture"]["tls_interception"], "not-implemented")
        self.assertEqual(data["capture"]["ca_install"], "not-implemented")
        self.assertEqual(data["dependencies"]["yt-dlp"], "2026.12.12")
        self.assertEqual(data["normalizers"]["douyin_share"], "available")
        push = data["aihot_push"]
        self.assertEqual(push["status"], "available")
        self.assertEqual(push["default_mode"], "dry-run")
        self.assertEqual(push["endpoint"], "/api/ingest/items")
        self.assertEqual(push["source_id"], "litchi-download")
        self.assertEqual(push["source_name"], "litchi-download")
        self.assertEqual(push["max_batch_size"], 50)
        self.assertEqual(push["rate_limit_per_minute"], 10)
        self.assertEqual(push["token_env"], "LITCHI_AIHOT_INGEST_TOKEN")

    def test_platforms_json_lists_all_targets(self):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main(["platforms", "--json"]), 0)
        data = json.loads(out.getvalue())
        self.assertIsNotNone(data["probedAt"])
        self.assertIn("robots.txt", data["probeMethod"])
        by_id = {item["id"]: item for item in data["platforms"]}
        self.assertEqual(set(by_id), EXPECTED_PLATFORMS)
        self.assertEqual(by_id["kuaishou"]["ytdlp"]["support"], "not_supported")
        self.assertEqual(by_id["douyin"]["ytdlp"]["support"], "partial")
        for platform_id in EXPECTED_PLATFORMS:
            item = by_id[platform_id]
            self.assertTrue(item["probeUrl"].startswith("https://"))
            self.assertIn(item["probe"]["outcome"], PROBE_OUTCOMES)
            self.assertTrue(item["probe"]["reason"])
            self.assertIn("domains", item)
            self.assertIn("extractors", item["ytdlp"])

    def test_platforms_human_default(self):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main(["platforms"]), 0)
        lines = out.getvalue().strip().splitlines()
        self.assertEqual(len(lines), len(EXPECTED_PLATFORMS))

    def test_resolve_error_envelope(self):
        err = io.StringIO()
        with redirect_stderr(err):
            self.assertEqual(main(["resolve", "not a url"]), 1)
        payload = json.loads(err.getvalue())
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["error"]["code"], "invalid_url")
        self.assertIn("链接格式无效", payload["error"]["message"])
        self.assertTrue(payload["error"]["message"])


if __name__ == "__main__":
    unittest.main()
