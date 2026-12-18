# Video İndirici + Tarayıcı Eklentisi

YouTube, YouTube Shorts, TikTok ve Instagram videolarını MP4/MP3 olarak indirebilen masaüstü uygulaması ve IDM benzeri tek tık tarayıcı eklentisi.

## Özellikler
- **Çoklu platform:** YouTube, YouTube Shorts, TikTok, Instagram ve `yt-dlp` destekli diğer siteler.
- **Format ve kalite:** MP4 (`En İyi`, `1080p`, `720p`, `480p`) ve MP3 (ses çıkarma).
- **Tarayıcı eklentisi (Chrome / Edge / Brave):**
  - Video sayfalarında sağ altta yüzen **⬇ İndir** butonu.
  - Ağ trafiğinden doğrudan `.mp4`, `.webm`, `.m3u8` (HLS) ve `.mpd` (DASH) akışlarını yakalar.
  - Tek tıkla yerel masaüstü uygulamasına (`127.0.0.1:47892`) gönderir.
- **Otomatik kuyruk:** İndirme sürerken tarayıcıdan yeni video yollarsanız sıraya alır.
- **Playlist desteği:** İsteğe bağlı tüm oynatma listesini indirme.

---

## Kurulum

### Gereksinimler
- **Python 3.10+**
- **FFmpeg** (1080p+ video/ses birleştirme ve MP3 dönüştürme için)
  - Windows: `winget install Gyan.FFmpeg`
  - macOS: `brew install ffmpeg`
  - Linux (Ubuntu/Debian): `sudo apt install ffmpeg`

### Windows (Tek Tık Kurulum)
1. Depoyu klonlayın veya ZIP olarak indirin.
2. `setup.bat` dosyasına çift tıklayın (sanal ortamı ve paketleri otomatik kurar).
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

## Tek Dosya `.exe` Oluşturma (Windows - Opsiyonel)
Python kurulu olmayan kullanıcılarla paylaşmak için GitHub Releases altında `.exe` yayınlayabilirsiniz:
```powershell
.\.venv\Scripts\pip.exe install pyinstaller
.\.venv\Scripts\pyinstaller.exe --noconsole --onefile --name VideoIndirici --collect-all customtkinter app.py
```
Çıktı `dist\VideoIndirici.exe` konumunda oluşur.

## yt-dlp Güncelleme
Platformlar sık güncellendiği için indirme hatası alırsanız motoru güncelleyin:
```powershell
.\.venv\Scripts\pip.exe install -U yt-dlp
```

## Yasal Uyarı
Bu yazılım yalnızca kişisel kullanım ve telif hakkına sahip olduğunuz ya da indirme izniniz bulunan içerikler içindir. Platformların kullanım koşullarına ve telif yasalarına uyun.
