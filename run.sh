#!/bin/bash
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
source "$SCRIPT_DIR/venv/bin/activate"

# 確保必要套件已安裝
pip install -q faster-whisper argostranslate opencc-python-reimplemented 2>/dev/null

cd "$SCRIPT_DIR"
python app.py
