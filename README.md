# Video Downloader + Browser Extension (v1.0.0)

A desktop video/audio downloader powered by `yt-dlp` and `CustomTkinter`, paired with an IDM-style Manifest V3 browser extension for one-click downloads from YouTube, YouTube Shorts, TikTok, Instagram, and 1000+ supported sites.

## Features
- **Multi-platform support:** YouTube, YouTube Shorts, TikTok, Instagram, and 1000+ `yt-dlp` supported sites.
- **Format & quality options:** MP4 (`Best`, `2160p (4K)`, `1440p`, `1080p`, `720p`, `480p`, `360p`) and MP3 (192 kbps audio extraction with embedded metadata).
- **Subtitles & metadata preview:** Optional TR/EN subtitle download and non-blocking pre-download preview (title, uploader, duration, max resolution, or playlist item count).
- **Browser cookies:** Optional cookie import from Chrome, Edge, Brave, or Firefox for login-gated or age-restricted content.
- **Browser extension (Chrome / Edge / Brave):**
  - Floating **Download** button on supported video pages and large `<video>` players (debounced `MutationObserver`, no polling).
  - Captures direct `.mp4`, `.webm`, `.m3u8` (HLS), and `.mpd` (DASH) streams from network traffic with `Referer` + `User-Agent` forwarding (`chrome.storage.session` backed).
  - Sends downloads to the local desktop bridge (`127.0.0.1:47892`, restricted to browser extension origins).
- **Queue & persistent settings:** Queue downloads from both desktop and extension while a download is active; output folder, format, quality, cookie browser, playlist, and subtitle preferences are automatically saved.
- **Playlist support:** Optional full playlist download with `[index/total]` progress tracking.
- **In-app `yt-dlp` updater:** One-click engine update from the app header.

---

## Installation

### Prerequisites
- **Python 3.10+**
- **FFmpeg** (required for 1080p+ video/audio merging, MP3 conversion, and metadata embedding)
  - Windows: `winget install Gyan.FFmpeg`
  - macOS: `brew install ffmpeg`
  - Linux (Ubuntu/Debian): `sudo apt install ffmpeg`

### Windows
1. Clone or download this repository.
2. Double-click `setup.bat` (checks Python 3.10+, creates `.venv`, and installs dependencies).
3. Double-click `baslat.bat` to launch the app.

### macOS / Linux
```bash
chmod +x setup.sh run.sh
./setup.sh
./run.sh
```

---

## Installing the Browser Extension (Chrome / Edge / Brave)
1. Open `chrome://extensions` (or `edge://extensions`).
2. Enable **Developer mode** in the top-right corner.
3. Click **Load unpacked** and select the `browser-extension` folder.
4. Keep the desktop app running; the extension popup will show **Connected**.

---

## Contributing & Development

Contributions, bug reports, and feature PRs are welcome!

### Project Structure
```text
video-downloader/
├── app.py                  # CustomTkinter desktop GUI, queue, and settings persistence
├── downloader.py           # yt-dlp wrapper, format selection, cookies/headers, preview
├── bridge.py               # Localhost HTTP bridge (127.0.0.1:47892) with origin checks
├── browser-extension/      # Manifest V3 extension (background, content, popup, icons)
├── assets/                 # Desktop app icons (.ico / .png)
├── tests/                  # Automated unit tests (unittest)
├── setup.bat / baslat.bat  # Windows setup & launcher scripts
└── setup.sh / run.sh       # macOS / Linux setup & launcher scripts
```

### Development Setup
```bash
git clone https://github.com/mhmtcanaykn/video-downloader.git
cd video-downloader
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

### Running Tests & Checks
```bash
# Run unit tests
python -m unittest discover -s tests -v

# Syntax check (Python)
python -m py_compile app.py bridge.py downloader.py tests/test_core.py

# Syntax check (Browser extension JS, requires Node.js)
node --check browser-extension/background.js
node --check browser-extension/content.js
node --check browser-extension/popup.js
```

### Pull Request Workflow
1. Fork the repository and create a feature branch: `git checkout -b feat/your-feature`.
2. Keep UI logic in `app.py`, download/network logic in `downloader.py`, and HTTP bridge logic in `bridge.py`.
3. Add or update unit tests in `tests/test_core.py` for any logic or bridge changes.
4. Run the test suite and verify the extension loads cleanly in `chrome://extensions`.
5. Open a Pull Request describing the change and how you tested it.

### Ideas / Roadmap (Good First Contributions)
- Time-range clipping (`--download-sections`) for downloading specific segments.
- Editing-friendly export presets (H.264 + AAC `.mp4`, `.wav`, MP3 bitrate selector).
- Visual queue management (reorder/remove individual items) and download history tab.
- Parallel downloads and bandwidth rate limiting.
- System tray minimization (`pystray`) and optional clipboard monitoring.
- Automated `.exe` releases via GitHub Actions.

---

## Building a Standalone `.exe` (Windows - Optional)
```powershell
.\.venv\Scripts\pip.exe install pyinstaller
.\.venv\Scripts\pyinstaller.exe --noconsole --onefile --name VideoIndirici --icon assets\icon.ico --add-data "assets;assets" --collect-all customtkinter app.py
```
The executable is generated at `dist\VideoIndirici.exe`.

## Updating `yt-dlp`
Use the `yt-dlp ↻` button in the app header, or run:
```powershell
.\.venv\Scripts\pip.exe install -U yt-dlp
```

## Disclaimer & License
This software is intended for personal use with content you own or have permission to download. Please respect platform terms of service and copyright laws.

Licensed under the [MIT License](LICENSE).
