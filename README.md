# Video Downloader + Browser Extension

[![CI](https://github.com/mhmtcanaykn/video-downloader/actions/workflows/ci.yml/badge.svg)](https://github.com/mhmtcanaykn/video-downloader/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/mhmtcanaykn/video-downloader?color=2563eb)](https://github.com/mhmtcanaykn/video-downloader/releases)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776ab?logo=python&logoColor=white)](https://www.python.org/)
[![Manifest V3](https://img.shields.io/badge/Chrome%20Extension-Manifest%20V3-4285F4?logo=googlechrome&logoColor=white)](browser-extension/manifest.json)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

[English](#english) | [Türkçe](#türkçe) | [Changelog](CHANGELOG.md) | [Releases](https://github.com/mhmtcanaykn/video-downloader/releases)

---

## Screenshots

| Dark Theme | Light Theme · Compact View |
|:---:|:---:|
| ![Dark theme with the download history open](docs/screenshots/dark.png) | ![Light theme with the history, queue and log panel collapsed](docs/screenshots/light.png) |

---

## English

A desktop video/audio downloader powered by `yt-dlp` and `CustomTkinter`, paired with an IDM-style Manifest V3 browser extension for one-click downloads from YouTube, YouTube Shorts, TikTok, Instagram, and 1000+ supported sites.

### Features
- **Multi-platform support:** YouTube, YouTube Shorts, TikTok, Instagram, and 1000+ `yt-dlp` supported sites.
- **Fast HLS/DASH downloads:** `Parallel parts` setting (1-16, default 8) fetches stream segments concurrently.
- **Simultaneous downloads & speed limit:** Run 1-4 queue items at once (default 2), each with its own progress bar and cancel button in the Queue tab. An optional total speed limit (1-50 MB/s) is shared evenly between the slots; while it is on, stream segments are fetched one at a time so the total stays within the limit.
- **Format & quality options:** MP4 (`Best`, `2160p (4K)`, `1440p`, `1080p`, `720p`, `480p`, `360p`), MP3 (`128k` / `192k` / `320k` with cover art & metadata), and lossless **WAV** for video editors.
- **Video editing workflow:** Time-range clipping (`Start` / `End` timestamps) and **Edit Compatible (H.264/AAC)** mode for Premiere Pro, DaVinci Resolve, and CapCut.
- **Subtitles & metadata preview:** Optional TR/EN subtitle download and non-blocking pre-download preview (title, uploader, duration, max resolution, or playlist item count).
- **Any website:** Pages without a dedicated `yt-dlp` extractor are scanned for HLS/DASH/MP4 streams and player iframes; streams the extension captured are tried too, and Cloudflare-protected pages are retried with browser impersonation (`curl_cffi`). DRM-protected services (Netflix, Disney+, etc.) are not supported.
- **Custom site support:** Drop a `yt-dlp` extractor plugin into `yt_dlp_plugins/extractor/` (see `_example_site.py`); for the `.exe`, use `yt-dlp-plugins/<name>/yt_dlp_plugins/extractor/` next to it.
- **Browser cookies:** Optional cookie import from Chrome, Edge, Brave, or Firefox for login-gated or age-restricted content.
- **Browser extension (Chrome / Edge / Brave):**
  - **Download** button pinned to the top-right corner of the video player (follows scroll/resize; debounced `MutationObserver`, no polling).
  - Captures direct `.mp4`, `.webm`, `.m3u8` (HLS), and `.mpd` (DASH) streams from network traffic with `Referer` + `User-Agent` forwarding (`chrome.storage.session` backed).
  - Sends downloads to the local desktop bridge (`127.0.0.1:47892`, restricted to browser extension origins).
- **Settings → Appearance:** Pick an accent, panel corners, opacity and animations. Mica and Acrylic require Windows 11 22H2 or later with transparency enabled. A solid theme is available on all platforms.
- **Mini window:** Drag to move, click to expand and click the details to open Queue. The × hides it for this batch without cancelling downloads. Disable it in Appearance to keep titles off screen. Queue cards show available artwork, transfer size, speed and remaining time.
- **Visual queue, history & system tray:** Reorder/remove queued items, play or reveal completed files from persistent history, and optionally minimize to the system tray.
- **Playlist support:** Optional full playlist download with `[index/total]` progress tracking.
- **In-app `yt-dlp` updater:** One-click engine update from the app header.

### Installation

**Prerequisites**
- **Python 3.10+**
- **FFmpeg** (required for 1080p+ video/audio merging, MP3 conversion, and metadata embedding)
  - Windows: `winget install Gyan.FFmpeg`
  - macOS: `brew install ffmpeg`
  - Linux (Ubuntu/Debian): `sudo apt install ffmpeg`

**Windows**
1. Clone or download this repository.
2. Double-click `setup.bat` (checks Python 3.10+, creates `.venv`, and installs dependencies).
3. Double-click `baslat.bat` to launch the app.

**macOS / Linux**
```bash
chmod +x setup.sh run.sh
./setup.sh
./run.sh
```

### Installing the Browser Extension (Chrome / Edge / Brave)
1. Open `chrome://extensions` (or `edge://extensions`).
2. Enable **Developer mode** in the top-right corner.
3. Click **Load unpacked** and select the `browser-extension` folder.
4. Keep the desktop app running; the extension popup will show **Connected**.

### Contributing & Development

Contributions, bug reports, and feature PRs are welcome!

**Project Structure**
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

**Development Setup & Tests**
```bash
git clone https://github.com/mhmtcanaykn/video-downloader.git
cd video-downloader
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

# Run app
python app.py

# Run unit tests
python -m unittest discover -s tests -v

# Syntax checks
python -m py_compile app.py bridge.py downloader.py tests/test_core.py
node --check browser-extension/background.js
node --check browser-extension/content.js
node --check browser-extension/popup.js
```

**Pull Request Workflow**
1. Fork the repository and create a feature branch: `git checkout -b feat/your-feature`.
2. Keep UI logic in `app.py`, download/network logic in `downloader.py`, and HTTP bridge logic in `bridge.py`.
3. Add or update unit tests in `tests/test_core.py` for logic or bridge changes.
4. Run tests and verify the extension loads cleanly in `chrome://extensions`.
5. Open a Pull Request describing the change and how you tested it.

**Roadmap / Good First Contributions**
- Optional automatic clipboard URL monitoring.
- Dynamic bridge port configuration in UI.
- macOS / Linux native app packaging.

### Building a Standalone `.exe` (Windows - Optional)
```powershell
.\.venv\Scripts\pip.exe install pyinstaller
.\.venv\Scripts\pyinstaller.exe --noconsole --onefile --name VideoIndirici --icon assets\icon.ico --add-data "assets;assets" --collect-all customtkinter app.py
```

### Updating `yt-dlp`
Use the `yt-dlp ↻` button in the app header, or run:
```powershell
.\.venv\Scripts\pip.exe install -U yt-dlp
```

### Disclaimer & License
For personal use with content you own or have permission to download. Please respect platform terms of service and copyright laws. Licensed under the [MIT License](LICENSE).

---

## Türkçe

`yt-dlp` ve `CustomTkinter` tabanlı masaüstü video/ses indirici ile YouTube, YouTube Shorts, TikTok, Instagram ve desteklenen 1000+ siteden tek tıkla indirme sağlayan IDM benzeri Manifest V3 tarayıcı eklentisi.

### Özellikler
- **Çoklu platform:** YouTube, YouTube Shorts, TikTok, Instagram ve `yt-dlp` destekli 1000+ site.
- **Hızlı HLS/DASH indirme:** `Paralel parça` ayarı (1-16, varsayılan 8) akış parçalarını aynı anda indirir.
- **Eşzamanlı indirme & hız sınırı:** Kuyruktan aynı anda 1-4 öğe indirilir (varsayılan 2); her birinin Kuyruk sekmesinde kendi ilerleme çubuğu ve iptal düğmesi vardır. İsteğe bağlı toplam hız sınırı (1-50 MB/s) indirmeler arasında eşit paylaşılır; sınır açıkken akış parçaları sırayla indirilir, böylece toplam hız sınırı aşmaz.
- **Format ve kalite:** MP4 (`En İyi`, `2160p (4K)`, `1440p`, `1080p`, `720p`, `480p`, `360p`), MP3 (`128k` / `192k` / `320k` + kapak resmi ve metadata gömme) ve kurgu için kayıpsız **WAV**.
- **Video edit iş akışı:** Zaman aralığı kesit indirme (`Başlangıç` / `Bitiş`) ve Premiere Pro, DaVinci Resolve, CapCut için **Edit Uyumlu (H.264/AAC)** modu.
- **Altyazı & Önizleme:** İsteğe bağlı TR/EN altyazı indirme ve indirmeden önce başlık, kanal, süre, maksimum çözünürlük veya playlist öğe sayısı önizlemesi (**Bilgi**).
- **Herhangi bir site:** Özel `yt-dlp` desteği olmayan sayfalar HLS/DASH/MP4 akışları ve oynatıcı iframe'leri için taranır; eklentinin yakaladığı akışlar da denenir, Cloudflare korumalı sayfalar tarayıcı taklidiyle (`curl_cffi`) yeniden denenir. DRM korumalı servisler (Netflix, Disney+ vb.) desteklenmez.
- **Özel site desteği:** `yt_dlp_plugins/extractor/` klasörüne `yt-dlp` eklentisi ekleyin (`_example_site.py` şablonuna bakın); `.exe` için yanındaki `yt-dlp-plugins/<ad>/yt_dlp_plugins/extractor/` klasörünü kullanın.
- **Tarayıcı çerezleri:** Giriş veya yaş doğrulaması isteyen içerikler için Chrome, Edge, Brave ve Firefox çerez desteği.
- **Tarayıcı eklentisi (Chrome / Edge / Brave):**
  - Video oynatıcısının sağ üst köşesine sabitlenen **⬇ İndir** butonu (kaydırma/boyut değişimini takip eder; debounced `MutationObserver`, polling yok).
  - Ağ trafiğinden doğrudan `.mp4`, `.webm`, `.m3u8` (HLS) ve `.mpd` (DASH) akışlarını `Referer` + `User-Agent` ile yakalar (`chrome.storage.session` kalıcı).
  - Tek tıkla yerel masaüstü köprüsüne (`127.0.0.1:47892`, yalnızca tarayıcı eklenti origin'lerine açık) gönderir.
- **Ayarlar → Görünüm:** Vurgu rengini, köşeleri, opaklığı ve animasyonları ayarla. Mica ve Acrylic için Windows 11 22H2 veya üzeri ve açık saydamlık efektleri gerekir. Düz tema tüm platformlarda kullanılabilir.
- **Mini pencere:** Sürükleyerek taşı, tıklayarak genişlet ve ayrıntılardan Kuyruk sekmesini aç. × düğmesi indirmeleri durdurmadan o grup için pencereyi gizler. Başlıkların ekranda görünmesini istemiyorsan Görünüm ayarlarından kapat. Kuyruk kartlarında varsa kapak, aktarım boyutu, hız ve kalan süre görünür.
- **Görsel kuyruk, geçmiş & sistem tepsisi:** Kuyruktaki öğeleri sırala/sil, kalıcı geçmişten tek tıkla **Oynat** / **Klasörde Göster** ve isteğe bağlı sistem tepsisine küçült.
- **Playlist desteği:** İsteğe bağlı tüm oynatma listesini `[index/toplam]` ilerleme sayacıyla indirme.
- **Uygulama içi güncelleme:** Üst çubuktan tek tıkla `yt-dlp` güncelleme.

### Kurulum

**Gereksinimler**
- **Python 3.10+**
- **FFmpeg** (1080p+ video/ses birleştirme, MP3 dönüştürme ve metadata gömme için)
  - Windows: `winget install Gyan.FFmpeg`
  - macOS: `brew install ffmpeg`
  - Linux (Ubuntu/Debian): `sudo apt install ffmpeg`

**Windows**
1. Depoyu klonlayın veya ZIP olarak indirin.
2. `setup.bat` dosyasına çift tıklayın (Python 3.10+ kontrolü yapar, `.venv` kurar ve paketleri yükler).
3. `baslat.bat` dosyasına çift tıklayıp uygulamayı başlatın.

**macOS / Linux**
```bash
chmod +x setup.sh run.sh
./setup.sh
./run.sh
```

### Tarayıcı Eklentisini Yükleme (Chrome / Edge / Brave)
1. Tarayıcıda `chrome://extensions` (Edge için `edge://extensions`) adresini açın.
2. Sağ üstten **Geliştirici modu (Developer mode)** seçeneğini açın.
3. **Paketi açılmış öğe yükle (Load unpacked)** butonuna tıklayın ve `browser-extension` klasörünü seçin.
4. Masaüstü uygulamasını açık tutun; eklenti simgesi **Masaüstü Bağlı** gösterecektir.

### Katkı Sağlama ve Geliştirme

Katkılar, hata bildirimleri ve özellik Pull Request'leri memnuniyetle karşılanır.

**Geliştirme Kurulumu ve Testler**
```bash
git clone https://github.com/mhmtcanaykn/video-downloader.git
cd video-downloader
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

# Uygulamayı çalıştır
python app.py

# Birim testlerini çalıştır
python -m unittest discover -s tests -v
```

**Pull Request Akışı**
1. Depoyu fork'layın ve yeni bir dal oluşturun: `git checkout -b feat/ozellik-adi`.
2. Arayüz mantığını `app.py`, indirme/ağ mantığını `downloader.py`, HTTP köprü mantığını `bridge.py` içinde tutun.
3. Mantık veya köprü değişiklikleri için `tests/test_core.py` dosyasına birim testi ekleyin.
4. Testleri çalıştırın ve eklentinin `chrome://extensions` üzerinde hatasız yüklendiğini doğrulayın.
5. Değişikliği ve nasıl test ettiğinizi açıklayan bir Pull Request açın.

**Yol Haritası / Katkı Fikirleri**
- İsteğe bağlı otomatik pano URL izleme.
- Arayüzden dinamik köprü portu seçimi.
- macOS / Linux yerel uygulama paketleme.

### Tek Dosya `.exe` Oluşturma (Windows - Opsiyonel)
```powershell
.\.venv\Scripts\pip.exe install pyinstaller
.\.venv\Scripts\pyinstaller.exe --noconsole --onefile --name VideoIndirici --icon assets\icon.ico --add-data "assets;assets" --collect-all customtkinter app.py
```

### yt-dlp Güncelleme
Uygulama üst çubuğundaki `yt-dlp ↻` butonunu kullanabilir veya manuel güncelleyebilirsiniz:
```powershell
.\.venv\Scripts\pip.exe install -U yt-dlp
```

### Yasal Uyarı ve Lisans
Yalnızca kişisel kullanım ve telif hakkına sahip olduğunuz ya da indirme izniniz bulunan içerikler içindir. Platformların kullanım koşullarına ve telif yasalarına uyun. [MIT Lisansı](LICENSE) ile lisanslanmıştır.
