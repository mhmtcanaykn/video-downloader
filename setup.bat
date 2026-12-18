@echo off
setlocal
cd /d "%~dp0"

echo [1/3] Python kontrol ediliyor...
where python >nul 2>nul
if errorlevel 1 (
    echo HATA: Python bulunamadi. https://www.python.org/downloads/ adresinden Python 3.10+ kurun.
    pause
    exit /b 1
)

python -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)"
if errorlevel 1 (
    echo HATA: Python 3.10 veya uzeri gerekli. Mevcut surum:
    python --version
    pause
    exit /b 1
)

if not exist ".venv" (
    echo [2/3] Sanal ortam olusturuluyor...
    python -m venv .venv
    if errorlevel 1 (
        echo HATA: Sanal ortam olusturulamadi.
        pause
        exit /b 1
    )
)

echo [3/3] Bagimliliklar kuruluyor...
.venv\Scripts\python.exe -m pip install --upgrade pip
if errorlevel 1 (
    echo HATA: pip guncellenemedi.
    pause
    exit /b 1
)

.venv\Scripts\pip.exe install -r requirements.txt
if errorlevel 1 (
    echo HATA: Paketler kurulamadi. Internet baglantinizi kontrol edin.
    pause
    exit /b 1
)

where ffmpeg >nul 2>nul
if errorlevel 1 (
    echo.
    echo UYARI: FFmpeg PATH uzerinde bulunamadi.
    echo 1080p video birlestirme ve MP3 donusturme icin kurun: winget install Gyan.FFmpeg
)

echo.
echo Kurulum tamamlandi! Uygulamayi baslatmak icin baslat.bat dosyasina cift tiklayin.
pause
