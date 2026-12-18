#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

if ! command -v python3 >/dev/null 2>&1; then
  echo "HATA: python3 bulunamadı. Python 3.10+ kurun."
  exit 1
fi

if ! python3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)"; then
  echo "HATA: Python 3.10 veya üzeri gerekli. Mevcut sürüm: $(python3 --version)"
  exit 1
fi

if [ ! -d ".venv" ]; then
  python3 -m venv .venv
fi

.venv/bin/python -m pip install --upgrade pip
.venv/bin/pip install -r requirements.txt

if ! command -v ffmpeg >/dev/null 2>&1; then
  echo "UYARI: ffmpeg bulunamadı. 1080p birleştirme ve MP3 için ffmpeg kurun (brew install ffmpeg / sudo apt install ffmpeg)."
fi

echo "Kurulum tamamlandı. Başlatmak için: ./run.sh"
