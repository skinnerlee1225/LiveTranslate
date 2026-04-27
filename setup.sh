#!/bin/bash
# LiveTranslate - 安裝腳本
# 全本地即時語音翻譯，不需 Ollama

set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
VENV_DIR="$SCRIPT_DIR/venv"

echo "========================================"
echo "  LiveTranslate 安裝程式"
echo "  即時英文/越南文語音 → 繁體中文字幕"
echo "  全本地運行，不需雲端 API"
echo "========================================"
echo ""

# 1. 檢查 Python
echo "[1/3] 檢查 Python..."
if command -v python3 &>/dev/null; then
    PYTHON=$(command -v python3)
    PY_VER=$($PYTHON --version 2>&1)
    echo "  ✓ $PY_VER"
else
    echo "  ✗ 找不到 Python3！請先安裝 Python"
    echo "    brew install python3"
    exit 1
fi

# 2. 建立虛擬環境
echo ""
echo "[2/3] 建立虛擬環境..."
if [ ! -d "$VENV_DIR" ]; then
    $PYTHON -m venv "$VENV_DIR"
    echo "  ✓ 虛擬環境已建立: $VENV_DIR"
else
    echo "  ✓ 虛擬環境已存在"
fi

# 啟用虛擬環境
source "$VENV_DIR/bin/activate"

# 3. 安裝 Python 套件
echo ""
echo "[3/3] 安裝 Python 套件..."
pip install --upgrade pip -q
pip install -r "$SCRIPT_DIR/requirements.txt" -q
echo "  ✓ 所有套件安裝完成"

# 確保啟動腳本可執行
chmod +x "$SCRIPT_DIR/run.sh"

# 完成
echo ""
echo "========================================"
echo "  安裝完成！"
echo ""
echo "  啟動方式："
echo "    cd $SCRIPT_DIR"
echo "    bash run.sh"
echo ""
echo "  首次執行會自動下載："
echo "    - Whisper base 語音辨識模型 (~150MB)"
echo "    - Argos 翻譯語言包 (~60MB)"
echo "========================================"
