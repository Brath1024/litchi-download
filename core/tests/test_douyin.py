import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

from litchi_download.cli import main
from litchi_download.douyin import (
    DouyinNormalizeError,
    normalize_douyin_url,
    prepare_url,
)
from litchi_download.ytdlp_backend import configure_plugin_dirs

CANONICAL = "https://www.douyin.com/video/6961737553342991651"
SHARE_URL = "https://www.iesdouyin.com/share/video/6961737553342991651/?region=CN"
SHORT = "https://v.douyin.com/AbCd123/"


def _fetch_from(routes):
    calls = []

    def fetch(url):
        calls.append(url)
        if url not in routes:
            raise AssertionError(f"unexpected fetch: {url}")
        return routes[url]

    return fetch, calls


class DouyinNormalizeTest(unittest.TestCase):
    def test_share_text_with_canonical_video_url(self):
        text = (
            "8.94 复制打开抖音，看看【合成作者的作品】 "
            f"{CANONICAL}?from=share 复制此链接，打开Dou音搜索！"
        )
        result = normalize_douyin_url(text)
        self.assertEqual(result["schemaVersion"], "1.0")
        self.assertEqual(result["extractedUrl"], f"{CANONICAL}?from=share")
        self.assertEqual(result["finalUrl"], f"{CANONICAL}?from=share")
        self.assertEqual(result["canonicalUrl"], CANONICAL)
        self.assertEqual(result["kind"], "video")
        self.assertEqual(result["id"], "6961737553342991651")
        self.assertEqual(result["status"], "normalized")
        self.assertFalse(result["isShortLink"])
        self.assertEqual(result["hops"], [])
        self.assertEqual(result["hopCount"], 0)
        self.assertIsNone(result["httpStatus"])

    def test_share_video_url_normalizes_without_network(self):
        result = normalize_douyin_url(SHARE_URL)
        self.assertEqual(result["finalUrl"], SHARE_URL)
        self.assertEqual(result["canonicalUrl"], CANONICAL)
        self.assertEqual(result["kind"], "video")
        self.assertEqual(result["status"], "normalized")
        self.assertEqual(result["hopCount"], 0)
        self.assertIsNone(result["httpStatus"])

    def test_short_link_redirect_fixture(self):
        fetch, calls = _fetch_from({SHORT: (302, SHARE_URL)})
        text = f"复制打开抖音 {SHORT} 看看这个作品"
        result = normalize_douyin_url(text, fetch=fetch)
        self.assertEqual(result["extractedUrl"], SHORT)
        self.assertEqual(result["finalUrl"], SHARE_URL)
        self.assertEqual(result["canonicalUrl"], CANONICAL)
        self.assertEqual(result["status"], "normalized")
        self.assertTrue(result["isShortLink"])
        self.assertEqual(
            result["hops"], [{"from": SHORT, "status": 302, "to": SHARE_URL}]
        )
        self.assertEqual(result["hopCount"], 1)
        self.assertEqual(result["httpStatus"], 302)
        self.assertEqual(calls, [SHORT])

    def test_short_link_modal_id_redirect(self):
        target = "https://www.douyin.com/discover?modal_id=6961737553342991651"
        fetch, calls = _fetch_from({SHORT: (301, target)})
        result = normalize_douyin_url(SHORT, fetch=fetch)
        self.assertEqual(result["canonicalUrl"], CANONICAL)
        self.assertEqual(result["status"], "normalized")
        self.assertEqual(calls, [SHORT])

    def test_short_link_http_200_without_redirect_is_unresolved(self):
        fetch, calls = _fetch_from({SHORT: (200, None)})
        result = normalize_douyin_url(SHORT, fetch=fetch)
        self.assertEqual(result["status"], "unresolved")
        self.assertEqual(result["kind"], "unknown")
        self.assertIsNone(result["canonicalUrl"])
        self.assertEqual(calls, [SHORT])

    def test_redirect_chain_limit(self):
        urls = [f"https://v.douyin.com/L{index}/" for index in range(5)]
        routes = {urls[index]: (302, urls[index + 1]) for index in range(4)}
        routes[urls[4]] = (302, CANONICAL)
        fetch, calls = _fetch_from(routes)
        with self.assertRaises(DouyinNormalizeError) as ctx:
            normalize_douyin_url(urls[0], fetch=fetch)
        self.assertEqual(ctx.exception.code, "too_many_redirects")
        self.assertEqual(len(calls), 5)

        routes_ok = {urls[index]: (302, urls[index + 1]) for index in range(3)}
        routes_ok[urls[3]] = (302, CANONICAL)
        fetch_ok, _ = _fetch_from(routes_ok)
        result = normalize_douyin_url(urls[0], fetch=fetch_ok)
        self.assertEqual(result["hopCount"], 4)
        self.assertEqual(result["canonicalUrl"], CANONICAL)

    def test_redirect_loop_rejected(self):
        next_url = "https://v.douyin.com/LoopB/"
        routes = {SHORT: (302, next_url), next_url: (302, SHORT)}
        fetch, calls = _fetch_from(routes)
        with self.assertRaises(DouyinNormalizeError) as ctx:
            normalize_douyin_url(SHORT, fetch=fetch)
        self.assertEqual(ctx.exception.code, "redirect_loop")
        self.assertEqual(calls, [SHORT, next_url])

    def test_disallowed_redirect_host_not_fetched(self):
        target = "https://evil.example/video/6961737553342991651"
        fetch, calls = _fetch_from({SHORT: (302, target)})
        with self.assertRaises(DouyinNormalizeError) as ctx:
            normalize_douyin_url(SHORT, fetch=fetch)
        self.assertEqual(ctx.exception.code, "disallowed_host")
        self.assertEqual(calls, [SHORT])

    def test_disallowed_redirects_scheme_credentials_port_suffix(self):
        cases = {
            "http://www.douyin.com/video/6961737553342991651": "disallowed_scheme",
            "javascript:alert(1)": "disallowed_scheme",
            "file:///etc/passwd": "disallowed_scheme",
            "https://user@www.douyin.com/video/6961737553342991651": (
                "disallowed_credentials"
            ),
            "https://www.douyin.com:8443/video/6961737553342991651": (
                "disallowed_port"
            ),
            "https://v.douyin.com.evil.example/AbCd123": "disallowed_host",
            "//evil.example/video/6961737553342991651": "disallowed_host",
        }
        for location, code in cases.items():
            fetch, calls = _fetch_from({SHORT: (302, location)})
            with self.subTest(location=location):
                with self.assertRaises(DouyinNormalizeError) as ctx:
                    normalize_douyin_url(SHORT, fetch=fetch)
                self.assertEqual(ctx.exception.code, code)
                self.assertEqual(calls, [SHORT])

    def test_no_allowed_douyin_url_in_input(self):
        for text in (
            "no link here",
            "https://evil.example/v.douyin.com/AbCd123",
            "https://v.douyin.com.evil.example/AbCd123",
        ):
            with self.subTest(text=text):
                with self.assertRaises(DouyinNormalizeError) as ctx:
                    normalize_douyin_url(text)
                self.assertEqual(ctx.exception.code, "no_douyin_url")

    def test_note_url_reports_boundary_without_network(self):
        note = "https://www.douyin.com/note/6961737553342991651"
        result = normalize_douyin_url(note)
        self.assertEqual(result["status"], "unsupported_note")
        self.assertEqual(result["kind"], "note")
        self.assertEqual(result["canonicalUrl"], note)
        self.assertIn("no compliant public source", result["reason"])
        self.assertIsNone(result["httpStatus"])

    def test_prepare_url_for_pipeline(self):
        canonical_url, info = prepare_url(f"分享 {CANONICAL} 复制此链接")
        self.assertEqual(canonical_url, CANONICAL)
        self.assertEqual(info["status"], "normalized")

        passthrough, none = prepare_url("http://127.0.0.1:8000/clip.mp4")
        self.assertEqual(passthrough, "http://127.0.0.1:8000/clip.mp4")
        self.assertIsNone(none)

        with self.assertRaises(DouyinNormalizeError) as ctx:
            prepare_url("https://www.douyin.com/note/6961737553342991651")
        self.assertEqual(ctx.exception.code, "unsupported_note")

        with mock.patch(
            "litchi_download.douyin._default_fetch",
            return_value=(302, SHARE_URL),
        ) as fetch:
            canonical_url, info = prepare_url(SHORT)
        self.assertEqual(canonical_url, CANONICAL)
        self.assertEqual(info["hopCount"], 1)
        fetch.assert_called_once_with(SHORT)


class DouyinCliAndPluginTest(unittest.TestCase):
    def test_cli_normalize_share_text(self):
        out = io.StringIO()
        text = f"8.9 复制打开抖音，看看 {CANONICAL} 复制此链接"
        with redirect_stdout(out):
            self.assertEqual(main(["normalize", text]), 0)
        data = json.loads(out.getvalue())
        self.assertEqual(data["status"], "normalized")
        self.assertEqual(data["canonicalUrl"], CANONICAL)

    def test_cli_normalize_error_envelope(self):
        err = io.StringIO()
        with redirect_stderr(err):
            self.assertEqual(main(["normalize", "no link here"]), 1)
        payload = json.loads(err.getvalue())
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["error"]["code"], "normalize_failed")

    def test_cli_resolve_note_rejected_before_network(self):
        err = io.StringIO()
        with redirect_stderr(err):
            code = main(["resolve", "https://www.douyin.com/note/6961737553342991651"])
        self.assertEqual(code, 1)
        payload = json.loads(err.getvalue())
        self.assertEqual(payload["error"]["code"], "resolve_failed")
        self.assertIn("no compliant public source", payload["error"]["message"])

    def test_plugin_loaded_and_matches_only_share_urls(self):
        configure_plugin_dirs()
        from yt_dlp import YoutubeDL

        with YoutubeDL({"quiet": True, "no_warnings": True}) as ydl:
            self.assertIn("LitchiDouyinShare", ydl._ies)
            plugin_ie = ydl._ies["LitchiDouyinShare"]
            self.assertTrue(plugin_ie.suitable(SHORT))
            self.assertTrue(plugin_ie.suitable(SHARE_URL))
            self.assertFalse(plugin_ie.suitable(CANONICAL))
            self.assertFalse(
                plugin_ie.suitable("https://www.douyin.com/note/6961737553342991651")
            )
            instance = plugin_ie(ydl)
            result = instance._real_extract(SHARE_URL)
            self.assertEqual(result["url"], CANONICAL)
            self.assertEqual(result["ie_key"], "Douyin")

            with mock.patch(
                "litchi_download.douyin._default_fetch",
                return_value=(302, SHARE_URL),
            ):
                result = instance._real_extract(SHORT)
            self.assertEqual(result["url"], CANONICAL)
            self.assertEqual(result["ie_key"], "Douyin")

    def test_canonical_video_url_accepted_by_upstream_douyin_extractor(self):
        result = normalize_douyin_url(SHARE_URL)
        from yt_dlp.extractor.tiktok import DouyinIE

        self.assertTrue(DouyinIE.suitable(result["canonicalUrl"]))


if __name__ == "__main__":
    unittest.main()
