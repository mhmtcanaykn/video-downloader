#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -x ".venv/bin/python" ]; then
  echo "HATA: Sanal ortam bulunamadı. Önce ./setup.sh çalıştırın."
  exit 1
fi

exec .venv/bin/python app.py
