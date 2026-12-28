"""yt-dlp plugin extractor for Douyin share URLs and short links."""

from typing import ClassVar

from litchi_download.douyin import DouyinNormalizeError, normalize_douyin_url
from yt_dlp.extractor.common import InfoExtractor
from yt_dlp.utils import ExtractorError, UnsupportedError

__all__ = ["LitchiDouyinShareIE"]


class LitchiDouyinShareIE(InfoExtractor):
    IE_NAME = "douyin:share"
    _VALID_URL = (
        r"https?://(?:"
        r"v\.douyin\.com/[A-Za-z0-9_-]+"
        r"|(?:www\.)?(?:ies)?douyin\.com/share/video/[0-9]+"
        r")"
    )
    _TESTS: ClassVar[list[dict]] = [
        {
            "url": "https://www.iesdouyin.com/share/video/6961737553342991651/",
            "only_matching": True,
        },
        {"url": "https://v.douyin.com/AbCd123/", "only_matching": True},
    ]

    def _real_extract(self, url):
        try:
            normalized = normalize_douyin_url(url)
        except DouyinNormalizeError as exc:
            raise ExtractorError(str(exc), expected=True) from exc
        if normalized["status"] != "normalized":
            raise UnsupportedError(normalized["reason"])
        return self.url_result(normalized["canonicalUrl"], ie="Douyin")
