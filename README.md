# Video İndirici + Tarayıcı Eklentisi (v1.0.0)

YouTube, YouTube Shorts, TikTok, Instagram ve `yt-dlp` destekli 1000+ siteden MP4/MP3 indirebilen masaüstü uygulaması ve IDM benzeri tek tık tarayıcı eklentisi.

## Özellikler
- **Çoklu platform:** YouTube, YouTube Shorts, TikTok, Instagram ve `yt-dlp` destekli 1000+ site.
- **Format ve kalite:** MP4 (`En İyi`, `2160p (4K)`, `1440p`, `1080p`, `720p`, `480p`, `360p`) ve MP3 (192 kbps ses çıkarma + metadata gömme).
- **Altyazı & Önizleme:** İsteğe bağlı TR/EN altyazı indirme ve indirmeden önce başlık/kanal/süre/çözünürlük önizlemesi (**Bilgi**).
- **Tarayıcı çerezleri:** Giriş veya yaş doğrulaması isteyen içerikler için Chrome, Edge, Brave ve Firefox çerez desteği.
- **Tarayıcı eklentisi (Chrome / Edge / Brave):**
  - Video sayfalarında sağ altta yüzen **⬇ İndir** butonu (`MutationObserver` ile düşük kaynak tüketimi).
  - Ağ trafiğinden doğrudan `.mp4`, `.webm`, `.m3u8` (HLS) ve `.mpd` (DASH) akışlarını `Referer` + `User-Agent` ile yakalar (`chrome.storage.session` kalıcı).
  - Tek tıkla yerel masaüstü uygulamasına (`127.0.0.1:47892`, yalnızca eklenti origin'lerine açık) gönderir.
- **Kuyruk & Kalıcı Ayarlar:** İndirme sürerken hem masaüstünden hem eklentiden kuyruğa ekleme, kuyruğu temizleme; seçilen klasör, format, kalite, çerez ve altyazı ayarları otomatik kaydedilir.
- **Playlist desteği:** İsteğe bağlı tüm oynatma listesini `[index/toplam]` ilerleme sayacıyla indirme.
- **Uygulama içi güncelleme:** Üst çubuktan tek tıkla `yt-dlp` güncelleme.

---

## Kurulum

### Gereksinimler
- **Python 3.10+**
- **FFmpeg** (1080p+ video/ses birleştirme, MP3 dönüştürme ve metadata gömme için)
  - Windows: `winget install Gyan.FFmpeg`
  - macOS: `brew install ffmpeg`
  - Linux (Ubuntu/Debian): `sudo apt install ffmpeg`

### Windows (Tek Tık Kurulum)
1. Depoyu klonlayın veya ZIP olarak indirin.
2. `setup.bat` dosyasına çift tıklayın (Python 3.10+ kontrolü yapar, sanal ortamı ve paketleri kurar).
3. `baslat.bat` dosyasına çift tıklayıp uygulamayı açın.

### macOS / Linux
```bash
chmod +x setup.sh run.sh
./setup.sh
./run.sh
```

---

## Tarayıcı Eklentisini Yükleme (Chrome / Edge / Brave)
1. Tarayıcıda `chrome://extensions` (Edge için `edge://extensions`) adresini açın.
2. Sağ üstten **Geliştirici modu (Developer mode)** seçeneğini açın.
3. **Paketi açılmış öğe yükle (Load unpacked)** butonuna tıklayın.
4. Bu proje içindeki `browser-extension` klasörünü seçin.
5. Masaüstü uygulamasını (`baslat.bat`) açık tutun; eklenti simgesi **Masaüstü Bağlı** gösterecektir.

---

## Testleri Çalıştırma
```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

## Tek Dosya `.exe` Oluşturma (Windows - Opsiyonel)
```powershell
.\.venv\Scripts\pip.exe install pyinstaller
.\.venv\Scripts\pyinstaller.exe --noconsole --onefile --name VideoIndirici --icon assets\icon.ico --add-data "assets;assets" --collect-all customtkinter app.py
```
Çıktı `dist\VideoIndirici.exe` konumunda oluşur.

## yt-dlp Güncelleme
Uygulama üst çubuğundaki `yt-dlp ↻` butonunu kullanabilir veya manuel güncelleyebilirsiniz:
```powershell
.\.venv\Scripts\pip.exe install -U yt-dlp
```

## Yasal Uyarı
Bu yazılım yalnızca kişisel kullanım ve telif hakkına sahip olduğunuz ya da indirme izniniz bulunan içerikler içindir. Platformların kullanım koşullarına ve telif yasalarına uyun.
