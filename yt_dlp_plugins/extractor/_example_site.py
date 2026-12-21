"""Template for a site-specific yt-dlp extractor.

yt-dlp skips modules whose names start with "_", so this file is never loaded.
To support a site that generic extraction and page scanning cannot handle:

1. Copy this file to a name without the leading underscore, e.g. ``mysite.py``.
2. Fix ``_VALID_URL`` and the extraction steps for the site.
3. Restart the app. yt-dlp loads every module in ``yt_dlp_plugins/extractor``
   from the app folder (source install) or from ``yt-dlp-plugins/<name>/``
   next to ``VideoIndirici.exe``.

Docs: https://github.com/yt-dlp/yt-dlp/wiki/Plugin-Development
"""

from yt_dlp.extractor.common import InfoExtractor


class ExampleSiteIE(InfoExtractor):
    _VALID_URL = r"https?://(?:www\.)?example\.com/watch/(?P<id>[\w-]+)"

    def _real_extract(self, url):
        video_id = self._match_id(url)
        webpage = self._download_webpage(url, video_id)

        # Find the stream URL however the site exposes it (JSON, data attribute...).
        m3u8_url = self._search_regex(
            r'"hls"\s*:\s*"([^"]+\.m3u8[^"]*)"', webpage, "m3u8 url"
        )

        return {
            "id": video_id,
            "title": self._og_search_title(webpage, default=video_id),
            "formats": self._extract_m3u8_formats(
                m3u8_url, video_id, "mp4", headers={"Referer": url}
            ),
            "http_headers": {"Referer": url},
        }
