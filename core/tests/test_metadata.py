import json
import unittest
from pathlib import Path

from litchi_download.metadata import normalize_format, normalize_metadata
from litchi_download.platforms import platform_id_for_url

CONTRACTS = Path(__file__).resolve().parents[2] / "contracts"


class MetadataTest(unittest.TestCase):
    def test_media_links_preserve_query_and_reject_unsafe_values(self):
        link = "https://example.test/a%2Fb?sig=a%2Bb&part=1&part=2"
        self.assertIsNone(normalize_format({"url": link})["mediaUrl"])
        for value in (
            link,
            "file:///tmp/x",
            "https://user@host",
            "http://[",
            "https://a/\nb",
        ):
            result = normalize_format({"url": value}, include_media_urls=True)
            self.assertEqual(result["mediaUrl"], link if value == link else None)

    def test_normalize_fixture_info(self):
        info = {
            "id": "BV1fixture",
            "title": "合成样例",
            "webpage_url": "https://www.bilibili.com/video/BV1fixture",
            "extractor_key": "BiliBili",
            "uploader": "UP主",
            "duration": 12.5,
            "upload_date": "20261227",
            "thumbnail": "https://example.invalid/thumb.jpg",
            "is_live": False,
            "formats": [
                {
                    "format_id": "30280",
                    "ext": "m4a",
                    "acodec": "mp4a.40.2",
                    "vcodec": "none",
                    "filesize_approx": 1000,
                    "tbr": 128.0,
                    "protocol": "https",
                },
                {
                    "format_id": "30080",
                    "ext": "mp4",
                    "width": 1280,
                    "height": 720,
                    "fps": 30,
                    "vcodec": "avc1",
                    "acodec": "none",
                    "filesize": 5000,
                    "tbr": 900.0,
                    "protocol": "https",
                },
            ],
            "subtitles": {"zh-Hans": [{"ext": "srt"}, {"ext": "json3"}]},
        }
        meta = normalize_metadata(
            info,
            original_url="https://www.bilibili.com/video/BV1fixture",
            engine_version="2026.12.12",
            fetched_at="2026-12-27T00:00:00+00:00",
        )
        schema = json.loads(
            (CONTRACTS / "metadata.schema.json").read_text(encoding="utf-8")
        )
        self.assertEqual(set(meta), set(schema["properties"]))
        self.assertTrue(set(schema["required"]) <= set(meta))
        self.assertEqual(meta["platform"], "bilibili")
        self.assertEqual(meta["extractor"], "BiliBili")
        self.assertEqual(meta["durationSeconds"], 12.5)
        self.assertEqual(meta["engine"], {"name": "yt-dlp", "version": "2026.12.12"})
        self.assertEqual(len(meta["formats"]), 2)
        format_schema = schema["properties"]["formats"]["items"]
        for fmt in meta["formats"]:
            self.assertEqual(set(fmt), set(format_schema["properties"]))
            self.assertTrue(set(format_schema["required"]) <= set(fmt))
        audio, video = meta["formats"]
        self.assertTrue(audio["hasAudio"])
        self.assertFalse(audio["hasVideo"])
        self.assertEqual(audio["filesizeBytes"], 1000)
        self.assertTrue(video["hasVideo"])
        self.assertFalse(video["hasAudio"])
        self.assertEqual(video["width"], 1280)
        self.assertEqual(video["filesizeBytes"], 5000)
        self.assertEqual(
            meta["subtitles"],
            [
                {"language": "zh-Hans", "ext": "json3"},
                {"language": "zh-Hans", "ext": "srt"},
            ],
        )

    def test_platform_mapping_by_domain(self):
        cases = {
            "https://www.bilibili.com/video/BV1x": "bilibili",
            "https://b23.tv/abc": "bilibili",
            "https://www.xiaohongshu.com/explore/1": "xiaohongshu",
            "https://weibo.com/tv/show/1": "weibo",
            "https://www.ixigua.com/1": "xigua",
            "https://v.youku.com/v_show/id_1.html": "youku",
            "https://www.iqiyi.com/v_1.html": "iqiyi",
            "https://v.qq.com/x/page/1.html": "tencent",
            "https://www.douyin.com/video/1": "douyin",
            "https://www.kuaishou.com/short-video/1": "kuaishou",
            "https://www.youtube.com/watch?v=1": "youtube",
            "https://youtu.be/1": "youtube",
            "https://www.tiktok.com/@a/video/1": "tiktok",
            "https://x.com/a/status/1": "x",
            "https://twitter.com/a/status/1": "x",
            "https://www.instagram.com/p/1/": "instagram",
            "https://vimeo.com/1": "vimeo",
            "https://www.twitch.tv/videos/1": "twitch",
            "https://example.com/a": "generic",
            "http://127.0.0.1:8000/clip.mp4": "generic",
        }
        for url, expected in cases.items():
            self.assertEqual(platform_id_for_url(url), expected, url)


if __name__ == "__main__":
    unittest.main()
