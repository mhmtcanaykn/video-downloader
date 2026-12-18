from __future__ import annotations

import json
import os
import sys
import unittest
import urllib.error
import urllib.request
from unittest.mock import patch

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

import app  # noqa: E402
import bridge  # noqa: E402
import downloader  # noqa: E402
import i18n  # noqa: E402


class TestDownloaderHelpers(unittest.TestCase):
    def test_detect_platform(self) -> None:
        self.assertEqual(
            downloader.detect_platform("https://www.youtube.com/watch?v=abc"),
            "YouTube",
        )
        self.assertEqual(
            downloader.detect_platform("https://youtube.com/shorts/xyz"),
            "YouTube Shorts",
        )
        self.assertEqual(
            downloader.detect_platform("https://youtu.be/abc"),
            "YouTube",
        )
        self.assertEqual(
            downloader.detect_platform("https://www.tiktok.com/@u/video/123"),
            "TikTok",
        )
        self.assertEqual(
            downloader.detect_platform("https://www.instagram.com/reel/abc/"),
            "Instagram",
        )
        self.assertEqual(
            downloader.detect_platform("https://fakeyoutube.com/watch?v=1"),
            "Diğer",
        )

    def test_is_valid_http_url(self) -> None:
        self.assertTrue(downloader.is_valid_http_url("https://youtu.be/abc"))
        self.assertTrue(downloader.is_valid_http_url("http://example.com/v.mp4"))
        self.assertFalse(downloader.is_valid_http_url("file:///C:/test.mp4"))
        self.assertFalse(downloader.is_valid_http_url("javascript:alert(1)"))
        self.assertFalse(downloader.is_valid_http_url(""))

    def test_format_selector_with_and_without_ffmpeg(self) -> None:
        self.assertEqual(
            downloader._build_format_selector("mp3", "En İyi", ffmpeg_available=True),
            "bestaudio/best",
        )
        self.assertIn(
            "height<=2160",
            downloader._build_format_selector("mp4", "2160p", ffmpeg_available=True),
        )
        self.assertIn(
            "+",
            downloader._build_format_selector("mp4", "1080p", ffmpeg_available=True),
        )
        self.assertNotIn(
            "+",
            downloader._build_format_selector("mp4", "1080p", ffmpeg_available=False),
        )
        self.assertEqual(
            downloader._build_format_selector("mp4", "En İyi", ffmpeg_available=False),
            "best[ext=mp4]/best",
        )

    def test_apply_network_options(self) -> None:
        opts: dict = {}
        downloader._apply_network_options(
            opts,
            referer="https://example.com/page",
            user_agent="TestAgent/1.0\r\nX-Injected: 1",
            cookies_from_browser="chrome",
        )
        self.assertEqual(opts["http_headers"]["Referer"], "https://example.com/page")
        self.assertNotIn("\n", opts["http_headers"]["User-Agent"])
        self.assertNotIn("\r", opts["http_headers"]["User-Agent"])
        self.assertEqual(opts["cookiesfrombrowser"], ("chrome",))

    def test_mp3_without_ffmpeg_raises_clearly(self) -> None:
        with patch.object(downloader, "is_ffmpeg_available", return_value=False):
            with self.assertRaises(RuntimeError):
                downloader.download_media(
                    downloader.DownloadOptions(
                        url="https://youtu.be/abc",
                        output_dir=".",
                        media_type="mp3",
                    )
                )

    def test_invalid_url_raises_value_error(self) -> None:
        with self.assertRaises(ValueError):
            downloader.download_media(
                downloader.DownloadOptions(url="file:///etc/passwd", output_dir=".")
            )

    def test_parse_timestamp_to_seconds(self) -> None:
        self.assertIsNone(downloader.parse_timestamp_to_seconds(""))
        self.assertEqual(downloader.parse_timestamp_to_seconds("45"), 45.0)
        self.assertEqual(downloader.parse_timestamp_to_seconds("01:30"), 90.0)
        self.assertEqual(downloader.parse_timestamp_to_seconds("1:02:03"), 3723.0)
        with self.assertRaises(ValueError):
            downloader.parse_timestamp_to_seconds("01:75")
        with self.assertRaises(ValueError):
            downloader.parse_timestamp_to_seconds("-5")
        with self.assertRaises(ValueError):
            downloader.parse_timestamp_to_seconds("abc")

    def test_edit_compatible_and_wav_formats(self) -> None:
        sel = downloader._build_format_selector(
            "mp4", "1080p", ffmpeg_available=True, edit_compatible=True
        )
        self.assertIn("vcodec^=avc1", sel)
        self.assertIn("acodec^=mp4a", sel)
        self.assertEqual(
            downloader._build_format_selector("wav", "En İyi", ffmpeg_available=True),
            "bestaudio/best",
        )

    def test_clip_and_wav_validations(self) -> None:
        with patch.object(downloader, "is_ffmpeg_available", return_value=False):
            with self.assertRaises(RuntimeError):
                downloader.download_media(
                    downloader.DownloadOptions(
                        url="https://youtu.be/abc", output_dir=".", media_type="wav"
                    )
                )
            with self.assertRaises(RuntimeError):
                downloader.download_media(
                    downloader.DownloadOptions(
                        url="https://youtu.be/abc",
                        output_dir=".",
                        clip_start="00:10",
                        clip_end="00:20",
                    )
                )
        with patch.object(downloader, "is_ffmpeg_available", return_value=True):
            with self.assertRaises(ValueError):
                downloader.download_media(
                    downloader.DownloadOptions(
                        url="https://youtu.be/abc",
                        output_dir=".",
                        clip_start="01:00",
                        clip_end="00:30",
                    )
                )

    def test_parse_batch_urls(self) -> None:
        raw = """
        # comment line
        https://youtu.be/aaa
        https://youtu.be/bbb
        https://youtu.be/aaa
        not-a-url
        file:///C:/secret.mp4
        http://example.com/v.mp4
        """
        urls, skipped = downloader.parse_batch_urls(raw)
        self.assertEqual(
            urls,
            [
                "https://youtu.be/aaa",
                "https://youtu.be/bbb",
                "http://example.com/v.mp4",
            ],
        )
        self.assertEqual(skipped, 2)

    def test_sponsorblock_postprocessors(self) -> None:
        captured_opts: dict = {}

        class DummyYDL:
            def __init__(self, opts: dict) -> None:
                captured_opts.update(opts)

            def __enter__(self) -> "DummyYDL":
                return self

            def __exit__(self, *_args: object) -> None:
                pass

            def download(self, _urls: list[str]) -> None:
                pass

        with (
            patch.object(downloader, "is_ffmpeg_available", return_value=True),
            patch.object(downloader.yt_dlp, "YoutubeDL", DummyYDL),
        ):
            downloader.download_media(
                downloader.DownloadOptions(
                    url="https://youtu.be/abc",
                    output_dir=".",
                    sponsorblock=True,
                )
            )
        pp_keys = [pp["key"] for pp in captured_opts.get("postprocessors", [])]
        self.assertIn("SponsorBlock", pp_keys)
        self.assertIn("ModifyChapters", pp_keys)

        logs: list[str] = []
        captured_opts.clear()
        with (
            patch.object(downloader, "is_ffmpeg_available", return_value=False),
            patch.object(downloader.yt_dlp, "YoutubeDL", DummyYDL),
        ):
            downloader.download_media(
                downloader.DownloadOptions(
                    url="https://youtu.be/abc",
                    output_dir=".",
                    sponsorblock=True,
                ),
                on_log=logs.append,
            )
        self.assertTrue(any("SponsorBlock" in m for m in logs))

    def test_fetch_media_info_thumbnail(self) -> None:
        class DummyYDL:
            def __init__(self, _opts: dict) -> None:
                pass

            def __enter__(self) -> "DummyYDL":
                return self

            def __exit__(self, *_args: object) -> None:
                pass

            def extract_info(self, _url: str, download: bool = False) -> dict:
                return {
                    "title": "Sample Video",
                    "uploader": "Channel",
                    "duration": 120,
                    "thumbnail": "https://i.ytimg.com/vi/abc/hqdefault.jpg",
                    "formats": [{"height": 1080}],
                }

        with patch.object(downloader.yt_dlp, "YoutubeDL", DummyYDL):
            info = downloader.fetch_media_info("https://youtu.be/abc")
        self.assertEqual(info.thumbnail, "https://i.ytimg.com/vi/abc/hqdefault.jpg")
        self.assertEqual(info.max_height, 1080)


class TestAppHelpers(unittest.TestCase):
    def test_format_duration(self) -> None:
        self.assertEqual(app._format_duration(0), "")
        self.assertEqual(app._format_duration(65), "1:05")
        self.assertEqual(app._format_duration(3661), "1:01:01")

    def test_format_filesize(self) -> None:
        self.assertEqual(app._format_filesize(0), "")
        self.assertEqual(app._format_filesize(512), "512 B")
        self.assertEqual(app._format_filesize(1024 * 1024), "1.0 MB")

    def test_i18n_keys_and_formatting(self) -> None:
        self.assertEqual(
            set(i18n.TRANSLATIONS["tr"].keys()),
            set(i18n.TRANSLATIONS["en"].keys()),
        )
        self.assertEqual(i18n.tr("en", "app_title"), "Video Downloader")
        self.assertEqual(i18n.tr("tr", "app_title"), "Video İndirici")
        self.assertEqual(i18n.tr("en", "queue_clear_count", count=3), "Clear Queue (3)")
        self.assertEqual(i18n.tr("unknown", "app_title"), "Video İndirici")
        self.assertEqual(i18n.tr("en", "batch_added", count=5), "Added 5 URLs to queue.")

    def test_settings_defaults_and_theme(self) -> None:
        with patch.object(app, "_get_settings_path", return_value="nonexistent_settings_file.json"):
            cfg = app.load_settings("C:/Downloads")
        self.assertEqual(cfg["theme"], "dark")
        self.assertFalse(cfg["sponsorblock"])
        self.assertEqual(cfg["language"], "tr")


class TestLocalBridgeServer(unittest.TestCase):
    def setUp(self) -> None:
        self.received: list[tuple] = []
        self.port = 47901
        self.server = bridge.LocalBridgeServer(
            on_download_request=lambda *args: self.received.append(args),
            port=self.port,
        )
        self.assertTrue(self.server.start())
        self.base = f"http://127.0.0.1:{self.port}"

    def tearDown(self) -> None:
        self.server.stop()

    def _request(
        self,
        path: str,
        method: str = "GET",
        headers: dict | None = None,
        body: bytes | None = None,
    ) -> tuple[int, dict, dict]:
        req = urllib.request.Request(
            self.base + path, data=body, headers=headers or {}, method=method
        )
        try:
            with urllib.request.urlopen(req, timeout=3) as resp:
                return resp.status, dict(resp.headers), json.loads(resp.read().decode())
        except urllib.error.HTTPError as err:
            return err.code, dict(err.headers), json.loads(err.read().decode())

    def test_rejects_web_origin(self) -> None:
        status, headers, _ = self._request("/health", headers={"Origin": "https://evil.com"})
        self.assertEqual(status, 403)
        self.assertNotIn("Access-Control-Allow-Origin", headers)

        status, _, _ = self._request(
            "/download", method="OPTIONS", headers={"Origin": "https://evil.com"}
        )
        self.assertEqual(status, 403)

    def test_requires_json_content_type(self) -> None:
        status, _, _ = self._request(
            "/download",
            method="POST",
            headers={
                "Origin": "chrome-extension://abcdefghijklmnop",
                "Content-Type": "text/plain",
            },
            body=b'{"url": "https://youtu.be/abc"}',
        )
        self.assertEqual(status, 415)

    def test_accepts_extension_download_request(self) -> None:
        payload = json.dumps(
            {
                "url": "https://youtu.be/abc",
                "media_type": "mp4",
                "quality": "2160p",
                "referer": "https://youtube.com/watch?v=abc",
                "user_agent": "Chrome/120",
            }
        ).encode("utf-8")
        origin = "chrome-extension://abcdefghijklmnop"
        status, headers, data = self._request(
            "/download",
            method="POST",
            headers={"Origin": origin, "Content-Type": "application/json"},
            body=payload,
        )
        self.assertEqual(status, 200)
        self.assertEqual(headers.get("Access-Control-Allow-Origin"), origin)
        self.assertEqual(data["quality"], "2160p")
        self.assertEqual(len(self.received), 1)
        self.assertEqual(self.received[0][4], "https://youtube.com/watch?v=abc")
        self.assertEqual(self.received[0][5], "Chrome/120")

    def test_rejects_invalid_url_payload(self) -> None:
        payload = json.dumps({"url": "file:///C:/secret.txt"}).encode("utf-8")
        status, _, _ = self._request(
            "/download",
            method="POST",
            headers={
                "Origin": "chrome-extension://abcdefghijklmnop",
                "Content-Type": "application/json",
            },
            body=payload,
        )
        self.assertEqual(status, 400)

    def test_health_reports_app_version(self) -> None:
        status, _, data = self._request("/health")
        self.assertEqual(status, 200)
        self.assertEqual(data["version"], downloader.APP_VERSION)

    def test_accepts_wav_media_type(self) -> None:
        payload = json.dumps(
            {"url": "https://youtu.be/abc", "media_type": "wav"}
        ).encode("utf-8")
        status, _, data = self._request(
            "/download",
            method="POST",
            headers={
                "Origin": "chrome-extension://abcdefghijklmnop",
                "Content-Type": "application/json",
            },
            body=payload,
        )
        self.assertEqual(status, 200)
        self.assertEqual(data["media_type"], "wav")


if __name__ == "__main__":
    unittest.main()
