"""Headless regression tests for the desktop appearance and transfer UI."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import app
import desktop_ui
import downloader
import i18n


class TransferGestureTests(unittest.TestCase):
    def test_only_one_release_per_press(self):
        island = desktop_ui.TransferIsland(Mock())
        island.position, island.size, island.scale = (100, 20), (230, 46), 1
        island._animate = Mock()
        event = SimpleNamespace(x_root=100, y_root=20, x=15, y=15)
        island._drag(event)
        island._up(event)
        island._down(event)
        island._up(event)
        island._up(event)
        island._animate.assert_called_once_with()
        self.assertTrue(island.expanded)


class AppearanceTests(unittest.TestCase):
    def test_invalid_settings_fall_back_independently(self):
        defaults = desktop_ui.preferences({})
        self.assertEqual(desktop_ui.preferences(None), defaults)
        raw = dict(accent=[], opacity=-10, radius=16, motion="False", island=0, material="glass")
        self.assertEqual(desktop_ui.preferences(raw), dict(defaults, radius=16))

    def test_settings_round_trip(self):
        custom = dict(accent="rose", opacity=90, radius=8, motion=False,
                      island=False, material="acrylic")
        with tempfile.TemporaryDirectory() as folder:
            path = str(Path(folder) / "settings.json")
            with patch.object(app, "_get_settings_path", return_value=path):
                app.save_settings({"appearance": custom})
                self.assertEqual(app.load_settings(folder)["appearance"], custom)

    def test_no_dwm_on_unsupported_systems(self):
        with patch.object(desktop_ui, "supports_glass", return_value=False):
            self.assertFalse(desktop_ui.apply_backdrop(None, "mica"))

    def test_motion_switch_cancels_pending_frame(self):
        owner = Mock()
        owner.after.return_value = "pending"
        tween = desktop_ui.Tween(owner)
        draw = Mock()
        tween.start(True, draw)
        tween.start(False, draw)
        owner.after_cancel.assert_called_once_with("pending")
        draw.assert_called_with(1.0)
        self.assertIsNone(tween.timer)

    def test_dismissal_lasts_until_queue_is_idle(self):
        parent = SimpleNamespace(_jobs={1: object()}, appearance={"island": True})
        island = desktop_ui.TransferIsland(parent)
        island._dismiss()
        island.sync()
        self.assertTrue(island.dismissed)
        self.assertIsNone(island.window)
        parent._jobs.clear()
        island.sync()
        self.assertFalse(island.dismissed)

    def test_translations(self):
        for lang in ("tr", "en"):
            for key in ("appearance", "island", "material", "glass_note", "open_queue",
                        "apply_style", "radius", "motion", "opacity", "accent"):
                self.assertIn(key, i18n.TRANSLATIONS[lang])


class TransferTests(unittest.TestCase):
    def test_progress_hook_supplies_card_metadata(self):
        events = []
        ydl = Mock()
        ydl.__enter__ = Mock(return_value=ydl)
        ydl.__exit__ = Mock(return_value=False)

        def make_ydl(opts):
            def transfer(_urls):
                hook = opts["progress_hooks"][0]
                hook({"status": "downloading", "total_bytes_estimate": 1000,
                      "downloaded_bytes": 475, "filename": "test.mp4",
                      "info_dict": {"title": "Example", "thumbnail": "https://example.org/a.jpg"}})
                hook({"status": "downloading", "downloaded_bytes": 600})
            ydl.download.side_effect = transfer
            return ydl

        with tempfile.TemporaryDirectory() as folder, patch.object(
            downloader.yt_dlp, "YoutubeDL", make_ydl
        ), patch.object(downloader, "is_ffmpeg_available", return_value=True):
            opts = downloader.DownloadOptions("https://youtu.be/test", folder)
            downloader.download_media(opts, on_progress=events.append)
        self.assertEqual(events[0].title, "Example")
        self.assertEqual(events[0].thumbnail, "https://example.org/a.jpg")
        self.assertEqual(events[0].percent, 0.475)
        self.assertTrue(events[0].estimated)
        self.assertEqual(events[0].total_bytes, 1000)
        self.assertEqual(events[1].total_bytes, 0)
        self.assertEqual(events[1].downloaded_bytes, 600)

    def test_late_cover_is_ignored(self):
        parent = SimpleNamespace(_jobs={})
        app.VideoDownloaderApp._set_job_art(parent, 4, "old", None)
        stale = SimpleNamespace(art_url="new", art=None)
        parent._jobs[4] = stale
        app.VideoDownloaderApp._set_job_art(parent, 4, "old", None)
        self.assertIsNone(stale.art)


if __name__ == "__main__":
    unittest.main()
