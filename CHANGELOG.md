# Changelog

All notable changes to this project are documented here.

## [v1.1.0] - 2026-12-18
### Added
- **GitHub Actions CI & Release:** Automated Ubuntu + Windows test matrix (`ci.yml`) and tag-triggered Windows `.exe` + `browser-extension.zip` releases (`release.yml`).
- **Video Edit Workflow:** Time-range clipping (`Start` / `End`), **Edit Compatible (H.264/AAC)** format preference, lossless **WAV** output, MP3 bitrate selector (`128k` / `192k` / `320k`), and MP3 cover art embedding.
- **Visual Queue & History:** Tabbed bottom panel (`Log` / `Queue` / `History`) with queue reorder/remove controls, persistent `history.json`, and one-click **Play** / **Show in Folder**.
- **System Tray:** Optional minimize-to-tray support via `pystray` + `Pillow` (graceful fallback when unavailable).
- **Tests:** Expanded unit test suite to 16 tests.

## [v1.0.0] - 2026-12-18
### Added
- Desktop app (`CustomTkinter` + `yt-dlp`) supporting YouTube, YouTube Shorts, TikTok, Instagram, and 1000+ sites.
- Manifest V3 browser extension with floating **Download** button (`MutationObserver`), HLS/DASH/MP4/WebM stream capture (`chrome.storage.session`), and `Referer`/`User-Agent` forwarding.
- Origin-restricted localhost bridge (`127.0.0.1:47892`), URL validation, FFmpeg fallback handling, persistent settings, metadata preview, browser cookie support, TR/EN subtitles, in-app `yt-dlp` updater, icons, and setup scripts.
