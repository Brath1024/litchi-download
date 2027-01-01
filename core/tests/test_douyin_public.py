import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import ClassVar
from unittest import mock

from litchi_download import douyin_public, downloader, operations, resolver
from litchi_download.cli import main as cli_main
from litchi_download.cookies import CookieError

CONTRACTS = Path(__file__).resolve().parents[2] / "contracts"
CANONICAL = "https://www.douyin.com/video/7723604881277629297"
VIDEO_ID = "7723604881277629297"
URI = "v2800fgi0000dcns2ovog65lrqje5e8g"
PLAYWM_URL = (
    "https://aweme.snssdk.com/aweme/v1/playwm/?"
    "line=0&logo_name=aweme_diversion_search&ratio=720p&video_id=" + URI
)
FIXTURE_HTML = """<!doctype html><html><body><script>
window._ROUTER_DATA = {
  "loaderData": {
    "video_(id)/page": {
      "videoInfoRes": {
        "item_list": [
          {
            "aweme_id": "7723604881277629297",
            "desc": "合成公开分享视频",
            "statistics": {"play_count": -1, "digg_count": 12, "comment_count": 0, "share_count": 3, "collect_count": true},
            "create_time": 1798378530,
            "author": {"nickname": "合成作者"},
            "video": {
              "duration": 369662,
              "width": 1920,
              "height": 1080,
              "play_addr": {
                "uri": "v2800fgi0000dcns2ovog65lrqje5e8g",
                "url_list": [
                  "https://aweme.snssdk.com/aweme/v1/playwm/?line=0&logo_name=aweme_diversion_search&ratio=720p&video_id=v2800fgi0000dcns2ovog65lrqje5e8g"
                ]
              },
              "cover": {"url_list": ["https://p3.example.invalid/cover.jpg"]}
            }
          }
        ]
      }
    },
    "video_layout": {}
  }
};
</script></body></html>"""


class FakeResponse:
    def __init__(
        self,
        data: bytes = b"synthetic-public-video",
        *,
        content_type: str = "video/mp4",
        final_url: str = "",
        status: int = 200,
    ):
        self.data = data
        self.offset = 0
        self.status = status
        self.headers = {
            "Content-Type": content_type,
            "Content-Length": str(len(data)),
        }
        self.final_url = final_url
        self.closed = False

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.closed = True

    def geturl(self):
        return self.final_url

    def read(self, size=-1):
        if size is None or size < 0:
            size = len(self.data) - self.offset
        chunk = self.data[self.offset : self.offset + size]
        self.offset += len(chunk)
        return chunk


class FakeYdl:
    calls: ClassVar[list] = []
    fail_message: ClassVar[str | None] = None

    def __init__(self, opts):
        self.opts = opts
        self.saved = False

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.saved = True

    def save_cookies(self):
        self.saved = True

    def extract_info(self, url, download):
        FakeYdl.calls.append((url, download, self.opts))
        if FakeYdl.fail_message:
            raise RuntimeError(FakeYdl.fail_message)
        if download:
            out_dir = Path(self.opts["outtmpl"]["default"]).parent
            out_dir.mkdir(parents=True, exist_ok=True)
            media = out_dir / "ytdlp.mp4"
            media.write_bytes(b"ytdlp-media")
            return {
                "id": "ytdlp",
                "title": "ytdlp",
                "webpage_url": url,
                "requested_downloads": [{"filepath": str(media)}],
            }
        return {"id": "ytdlp", "title": "ytdlp", "webpage_url": url, "formats": []}


class DouyinPublicParseTest(unittest.TestCase):
    def test_classifies_playwm_and_play_candidates_explicitly(self):
        self.assertTrue(douyin_public.classify_candidate_url(PLAYWM_URL)["watermarked"])
        self.assertTrue(
            douyin_public.classify_candidate_url(
                "https://aweme.snssdk.com/aweme/v1/play/?watermark=1&video_id=x"
            )["watermarked"]
        )
        no_watermark = douyin_public.classify_candidate_url(
            "https://aweme.snssdk.com/aweme/v1/play/?line=0&ratio=1080p&video_id=x"
        )
        self.assertFalse(no_watermark["watermarked"])
        self.assertEqual(no_watermark["ratio"], "1080p")

    def test_parse_share_html_extracts_public_formats_and_never_mislabels_playwm(self):
        parsed = douyin_public.parse_share_html(FIXTURE_HTML, VIDEO_ID)
        self.assertEqual(parsed["id"], VIDEO_ID)
        self.assertEqual(parsed["title"], "合成公开分享视频")
        self.assertEqual(parsed["uploader"], "合成作者")
        self.assertAlmostEqual(parsed["duration"], 369.662)
        self.assertEqual(parsed["uploadDate"], "20261227")
        self.assertEqual(parsed["thumbnail"], "https://p3.example.invalid/cover.jpg")
        by_id = {fmt["formatId"]: fmt for fmt in parsed["formats"]}
        self.assertIn("public-play-1080p", by_id)
        self.assertIn("public-play-720p", by_id)
        self.assertIn("public-playwm-720p", by_id)
        self.assertFalse(by_id["public-play-1080p"]["watermark"])
        self.assertFalse(by_id["public-play-720p"]["watermark"])
        self.assertTrue(by_id["public-playwm-720p"]["watermark"])
        for fmt_id in ("public-play-1080p", "public-play-720p"):
            self.assertIn("/aweme/v1/play/", by_id[fmt_id]["url"])
            self.assertNotIn("playwm", by_id[fmt_id]["url"])
            self.assertNotIn("logo_name", by_id[fmt_id]["url"])
        self.assertIn("playwm", by_id["public-playwm-720p"]["url"])
        self.assertEqual(by_id["public-play-1080p"]["width"], 1920)
        self.assertEqual(by_id["public-play-720p"]["height"], 720)
        self.assertTrue(parsed["watermarkedCandidateAvailable"])

    def test_parse_errors_are_bounded_and_actionable(self):
        cases = {
            "no marker": ("<html>no router here</html>", "douyin_public_unavailable"),
            "bad json": (
                "window._ROUTER_DATA = {not json",
                "douyin_public_unavailable",
            ),
            "no video": (
                (
                    'window._ROUTER_DATA = {"loaderData": {"video_(id)/page": '
                    '{"videoInfoRes": {"item_list": [{"aweme_id": "1", '
                    '"images": [{"url_list": ["x"]}]}]}}}}'
                ),
                "douyin_public_unsupported",
            ),
        }
        for label, (html, code) in cases.items():
            with self.subTest(label=label):
                with self.assertRaises(douyin_public.DouyinPublicError) as ctx:
                    douyin_public.parse_share_html(html, "1")
                self.assertEqual(ctx.exception.code, code)
                self.assertIn("公开", str(ctx.exception))

    def test_default_requests_send_no_cookie_or_authorization(self):
        captured = {}

        class FakeOpener:
            def open(self, request, timeout=None):
                captured["headers"] = {
                    key.lower(): value for key, value in request.header_items()
                }
                return FakeResponse(
                    FIXTURE_HTML.encode("utf-8"),
                    content_type="text/html; charset=utf-8",
                    final_url=douyin_public.SHARE_BASE_URL.format(video_id=VIDEO_ID),
                )

        with mock.patch(
            "urllib.request.build_opener", return_value=FakeOpener()
        ) as build:
            html = douyin_public._default_fetch_share_html(
                douyin_public.SHARE_BASE_URL.format(video_id=VIDEO_ID)
            )
        self.assertIn("window._ROUTER_DATA", html)
        build.assert_called_once()
        self.assertNotIn("cookie", captured["headers"])
        self.assertNotIn("authorization", captured["headers"])
        self.assertIn("iphone", captured["headers"]["user-agent"].lower())

    def test_public_url_validation_rejects_non_https_and_unknown_hosts(self):
        for url in (
            "http://aweme.snssdk.com/aweme/v1/play/?video_id=x",
            "https://evil.example/aweme/v1/play/?video_id=x",
            "https://user@aweme.snssdk.com/aweme/v1/play/?video_id=x",
            "https://aweme.snssdk.com:8443/aweme/v1/play/?video_id=x",
        ):
            with self.subTest(url=url):
                with self.assertRaises(douyin_public.DouyinPublicError) as ctx:
                    douyin_public._validate_public_url(
                        url, douyin_public._media_host_allowed
                    )
                self.assertEqual(ctx.exception.code, "douyin_public_disallowed_url")

    def test_resolve_public_video_returns_contract_metadata(self):
        metadata = douyin_public.resolve_public_video(
            VIDEO_ID,
            canonical_url=CANONICAL,
            fetch_html=lambda url: FIXTURE_HTML,
        )
        schema = json.loads(
            (CONTRACTS / "metadata.schema.json").read_text(encoding="utf-8")
        )
        self.assertEqual(set(metadata), set(schema["properties"]))
        self.assertEqual(metadata["platform"], "douyin")
        self.assertEqual(metadata["extractor"], "DouyinPublicSSR")
        self.assertEqual(metadata["id"], VIDEO_ID)
        self.assertEqual(metadata["title"], "合成公开分享视频")
        self.assertEqual(
            metadata["statistics"],
            {"views": None, "likes": 12, "comments": 0, "shares": 3, "favorites": None},
        )
        self.assertEqual(
            metadata["engine"],
            {"name": "litchi-douyin-public", "version": "1.0"},
        )
        format_schema = schema["properties"]["formats"]["items"]
        for fmt in metadata["formats"]:
            self.assertEqual(set(fmt), set(format_schema["properties"]))
        self.assertEqual(
            [fmt["formatId"] for fmt in metadata["formats"]],
            ["public-play-1080p", "public-play-720p", "public-playwm-720p"],
        )
        self.assertFalse(metadata["formats"][0]["watermark"])
        self.assertIsNone(metadata["formats"][0]["mediaUrl"])
        collected = douyin_public.resolve_public_video(
            VIDEO_ID,
            canonical_url=CANONICAL,
            fetch_html=lambda url: FIXTURE_HTML,
            include_media_urls=True,
        )
        parsed = douyin_public.parse_share_html(FIXTURE_HTML, VIDEO_ID)
        self.assertEqual(
            [fmt["mediaUrl"] for fmt in collected["formats"]],
            [fmt["url"] for fmt in parsed["formats"]],
        )
        self.assertTrue(metadata["formats"][-1]["watermark"])
        self.assertTrue(
            metadata["formats"][-1]["formatId"].startswith("public-playwm-")
        )

    def test_capabilities_expose_adapter_and_disable_env(self):
        caps = operations.capabilities()["douyin_public_ssr"]
        self.assertEqual(caps["engine"], "litchi-douyin-public")
        self.assertTrue(caps["enabled"])
        self.assertEqual(caps["fallback"], "explicit-local-cookie")
        with mock.patch.dict("os.environ", {"LITCHI_DOUYIN_PUBLIC_SSR": "0"}):
            self.assertFalse(douyin_public.is_enabled())
            self.assertFalse(operations.capabilities()["douyin_public_ssr"]["enabled"])


class DouyinPublicResolverTest(unittest.TestCase):
    def setUp(self):
        FakeYdl.calls = []
        FakeYdl.fail_message = None

    def test_resolver_uses_anonymous_public_ssr_before_ytdlp(self):
        with (
            mock.patch.object(
                douyin_public, "_default_fetch_share_html", return_value=FIXTURE_HTML
            ) as fetch,
            mock.patch.object(resolver, "youtube_dl_class", return_value=FakeYdl),
        ):
            metadata = resolver.resolve(CANONICAL)
        self.assertEqual(metadata["extractor"], "DouyinPublicSSR")
        self.assertEqual(metadata["engine"]["name"], "litchi-douyin-public")
        fetch.assert_called_once_with(
            douyin_public.SHARE_BASE_URL.format(video_id=VIDEO_ID)
        )
        self.assertEqual(FakeYdl.calls, [])

    def test_resolver_falls_back_to_ytdlp_and_cookie_prompt_when_adapter_fails(self):
        with (
            mock.patch.object(
                douyin_public,
                "resolve_public_video",
                side_effect=douyin_public.DouyinPublicError(
                    "douyin_public_unavailable", "公开分享页结构变化或限流"
                ),
            ),
            mock.patch.object(resolver, "youtube_dl_class", return_value=FakeYdl),
        ):
            metadata = resolver.resolve(CANONICAL)
        self.assertEqual(metadata["engine"]["name"], "yt-dlp")
        self.assertEqual(len(FakeYdl.calls), 1)

        FakeYdl.fail_message = (
            "ERROR: [Douyin] 7723604881277629297: Fresh cookies "
            "(not necessarily logged in) are needed"
        )
        with (
            mock.patch.object(
                douyin_public,
                "resolve_public_video",
                side_effect=douyin_public.DouyinPublicError(
                    "douyin_public_unavailable", "公开分享页结构变化或限流"
                ),
            ),
            mock.patch.object(resolver, "youtube_dl_class", return_value=FakeYdl),
            self.assertRaises(CookieError) as ctx,
        ):
            resolver.resolve(CANONICAL)
        self.assertEqual(ctx.exception.code, "cookies_required")

    def test_resolver_can_disable_public_adapter_explicitly(self):
        with (
            mock.patch.dict("os.environ", {"LITCHI_DOUYIN_PUBLIC_SSR": "off"}),
            mock.patch.object(
                douyin_public, "_default_fetch_share_html", return_value=FIXTURE_HTML
            ) as fetch,
            mock.patch.object(resolver, "youtube_dl_class", return_value=FakeYdl),
        ):
            metadata = resolver.resolve(CANONICAL)
        self.assertEqual(metadata["engine"]["name"], "yt-dlp")
        fetch.assert_not_called()

    def test_cli_resolve_uses_public_ssr_without_cookie(self):
        out = io.StringIO()
        err = io.StringIO()
        with (
            mock.patch.object(
                douyin_public, "_default_fetch_share_html", return_value=FIXTURE_HTML
            ),
            redirect_stdout(out),
            redirect_stderr(err),
        ):
            code = cli_main(["resolve", CANONICAL])
        self.assertEqual(code, 0, err.getvalue())
        data = json.loads(out.getvalue())
        self.assertEqual(data["extractor"], "DouyinPublicSSR")
        self.assertEqual(data["engine"]["name"], "litchi-douyin-public")


class DouyinPublicDownloadTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="litchi-douyin-public-")
        self.out = Path(self.tmp.name) / "out"

    def tearDown(self):
        self.tmp.cleanup()

    def _media_opener(self, requests, *, fail_first=False, final_override=None):
        state = {"calls": 0}

        def open_media(url):
            requests.append(url)
            state["calls"] += 1
            if fail_first and state["calls"] == 1:
                raise douyin_public.DouyinPublicError(
                    "douyin_public_media_failed", "公开媒体请求失败（HTTP 403）"
                )
            final_url = final_override or url
            return FakeResponse(
                b"synthetic-public-video",
                content_type="video/mp4",
                final_url=final_url,
            )

        return open_media

    def test_download_public_default_prefers_no_watermark_and_writes_manifest(self):
        requests = []
        with (
            mock.patch.object(
                douyin_public, "_default_fetch_share_html", return_value=FIXTURE_HTML
            ),
            mock.patch.object(
                douyin_public,
                "_default_open_media",
                self._media_opener(requests),
            ),
            mock.patch.object(
                downloader,
                "ffmpeg_info",
                return_value={"available": False, "version": None},
            ),
        ):
            manifest, manifest_path = downloader.download(CANONICAL, self.out)
        self.assertEqual(len(requests), 1)
        self.assertIn("/aweme/v1/play/", requests[0])
        self.assertIn("ratio=1080p", requests[0])
        self.assertNotIn("playwm", requests[0])
        self.assertEqual(manifest["source"]["extractor"], "DouyinPublicSSR")
        self.assertEqual(manifest["source"]["platform"], "douyin")
        self.assertIs(manifest["source"]["watermark"], False)
        self.assertEqual(
            manifest["engine"],
            {"name": "litchi-douyin-public", "version": "1.0"},
        )
        self.assertEqual(len(manifest["files"]), 1)
        self.assertEqual(manifest_path, self.out.resolve() / "manifest.json")
        self.assertTrue((self.out.resolve() / manifest["files"][0]["path"]).is_file())
        self.assertEqual(list(self.out.resolve().glob("*.part")), [])

    def test_download_public_falls_back_to_720p_then_to_explicit_cookie_prompt(self):
        requests = []
        with (
            mock.patch.object(
                douyin_public, "_default_fetch_share_html", return_value=FIXTURE_HTML
            ),
            mock.patch.object(
                douyin_public,
                "_default_open_media",
                self._media_opener(requests, fail_first=True),
            ),
            mock.patch.object(
                downloader,
                "ffmpeg_info",
                return_value={"available": False, "version": None},
            ),
        ):
            manifest, _ = downloader.download(CANONICAL, self.out)
        self.assertEqual(len(requests), 2)
        self.assertIn("ratio=1080p", requests[0])
        self.assertIn("ratio=720p", requests[1])
        self.assertIs(manifest["source"]["watermark"], False)

        # Both public candidates fail -> existing yt-dlp path handles it and maps
        # Fresh cookies to cookies_required (never a fake public success).
        requests.clear()
        FakeYdl.calls = []
        FakeYdl.fail_message = (
            "ERROR: [Douyin] 7723604881277629297: Fresh cookies "
            "(not necessarily logged in) are needed"
        )

        def always_fail(url):
            requests.append(url)
            raise douyin_public.DouyinPublicError(
                "douyin_public_media_failed", "公开媒体请求失败（HTTP 429）"
            )

        with (
            mock.patch.object(
                douyin_public, "_default_fetch_share_html", return_value=FIXTURE_HTML
            ),
            mock.patch.object(douyin_public, "_default_open_media", always_fail),
            mock.patch.object(downloader, "youtube_dl_class", return_value=FakeYdl),
            self.assertRaises(CookieError) as ctx,
        ):
            downloader.download(CANONICAL, self.out)
        self.assertEqual(ctx.exception.code, "cookies_required")
        self.assertEqual(len(FakeYdl.calls), 1)
        self.assertEqual(list(self.out.resolve().glob("*.part")), [])

    def test_explicit_playwm_selection_is_marked_watermarked(self):
        requests = []
        with (
            mock.patch.object(
                douyin_public, "_default_fetch_share_html", return_value=FIXTURE_HTML
            ),
            mock.patch.object(
                douyin_public,
                "_default_open_media",
                self._media_opener(requests),
            ),
            mock.patch.object(
                downloader,
                "ffmpeg_info",
                return_value={"available": False, "version": None},
            ),
        ):
            manifest, _ = downloader.download(
                CANONICAL, self.out, format_selector="public-playwm-720p"
            )
        self.assertEqual(len(requests), 1)
        self.assertIn("playwm", requests[0])
        self.assertIs(manifest["source"]["watermark"], True)

    def test_no_watermark_selection_rejects_redirect_to_playwm_and_falls_back(self):
        requests = []
        with (
            mock.patch.object(
                douyin_public, "_default_fetch_share_html", return_value=FIXTURE_HTML
            ),
            mock.patch.object(
                douyin_public,
                "_default_open_media",
                self._media_opener(requests, final_override=PLAYWM_URL),
            ),
            mock.patch.object(
                downloader,
                "ffmpeg_info",
                return_value={"available": False, "version": None},
            ),
            self.assertRaises(douyin_public.DouyinPublicError) as ctx,
        ):
            douyin_public.download_public_video(
                VIDEO_ID,
                canonical_url=CANONICAL,
                output_dir=self.out,
                format_selector="public-play-1080p",
            )
        self.assertEqual(ctx.exception.code, "douyin_public_watermark_candidate")
        self.assertEqual(list(self.out.resolve().glob("*.part")), [])

    def test_public_download_rejects_non_video_and_size_limits(self):
        with (
            mock.patch.object(
                douyin_public,
                "_default_fetch_share_html",
                return_value=FIXTURE_HTML,
            ),
            self.assertRaises(douyin_public.DouyinPublicError) as ctx,
        ):
            douyin_public.download_public_video(
                VIDEO_ID,
                canonical_url=CANONICAL,
                output_dir=self.out,
                format_selector="public-play-1080p",
                open_media=lambda url: FakeResponse(
                    b"<html>no</html>",
                    content_type="text/html",
                    final_url=url,
                ),
            )
        self.assertEqual(ctx.exception.code, "douyin_public_invalid_media")
        self.assertEqual(list(self.out.resolve().glob("*.part")), [])

        with (
            mock.patch.object(
                douyin_public, "_default_fetch_share_html", return_value=FIXTURE_HTML
            ),
            mock.patch.object(douyin_public, "MAX_MEDIA_BYTES", 10),
            self.assertRaises(douyin_public.DouyinPublicError) as ctx,
        ):
            douyin_public.download_public_video(
                VIDEO_ID,
                canonical_url=CANONICAL,
                output_dir=self.out,
                format_selector="public-play-1080p",
                open_media=lambda url: FakeResponse(
                    b"0123456789abcdef",
                    content_type="video/mp4",
                    final_url=url,
                ),
            )
        self.assertEqual(ctx.exception.code, "douyin_public_too_large")
        self.assertEqual(list(self.out.resolve().glob("*.part")), [])

    def test_public_download_propagates_cancel_and_cleans_partial_file(self):
        class JobCanceled(Exception):
            pass

        def progress_hook(data):
            if data.get("status") == "downloading":
                raise JobCanceled()

        with (
            mock.patch.object(
                douyin_public, "_default_fetch_share_html", return_value=FIXTURE_HTML
            ),
            mock.patch.object(douyin_public, "is_enabled", return_value=True),
            self.assertRaises(JobCanceled),
        ):
            douyin_public.download_public_video(
                VIDEO_ID,
                canonical_url=CANONICAL,
                output_dir=self.out,
                format_selector="public-play-1080p",
                progress_hook=progress_hook,
                open_media=lambda url: FakeResponse(
                    b"synthetic-public-video",
                    content_type="video/mp4",
                    final_url=url,
                ),
            )
        self.assertEqual(list(self.out.resolve().glob("*.part")), [])

    def test_download_can_disable_public_adapter_and_uses_ytdlp(self):
        out = Path(self.tmp.name) / "ytdlp-out"
        FakeYdl.calls = []
        FakeYdl.fail_message = None
        with (
            mock.patch.dict("os.environ", {"LITCHI_DOUYIN_PUBLIC_SSR": "0"}),
            mock.patch.object(
                douyin_public, "_default_fetch_share_html", return_value=FIXTURE_HTML
            ) as fetch,
            mock.patch.object(downloader, "youtube_dl_class", return_value=FakeYdl),
            mock.patch.object(
                downloader,
                "ffmpeg_info",
                return_value={"available": False, "version": None},
            ),
            mock.patch.object(
                downloader,
                "build_manifest",
                return_value={"schemaVersion": "1.0", "status": "succeeded"},
            ),
            mock.patch.object(
                downloader,
                "write_manifest",
                return_value=out / "manifest.json",
            ),
        ):
            manifest, _ = downloader.download(CANONICAL, out)
        fetch.assert_not_called()
        self.assertEqual(len(FakeYdl.calls), 1)
        self.assertEqual(manifest["status"], "succeeded")

    def test_unknown_format_selector_skips_public_adapter(self):
        out = Path(self.tmp.name) / "manual-format"
        FakeYdl.calls = []
        FakeYdl.fail_message = None
        with (
            mock.patch.object(
                douyin_public, "_default_fetch_share_html", return_value=FIXTURE_HTML
            ) as fetch,
            mock.patch.object(downloader, "youtube_dl_class", return_value=FakeYdl),
            mock.patch.object(
                downloader,
                "ffmpeg_info",
                return_value={"available": False, "version": None},
            ),
            mock.patch.object(
                downloader,
                "build_manifest",
                return_value={"schemaVersion": "1.0", "status": "succeeded"},
            ),
            mock.patch.object(
                downloader,
                "write_manifest",
                return_value=out / "manifest.json",
            ),
        ):
            downloader.download(CANONICAL, out, format_selector="137+140")
        fetch.assert_not_called()
        self.assertEqual(len(FakeYdl.calls), 1)


if __name__ == "__main__":
    unittest.main()
