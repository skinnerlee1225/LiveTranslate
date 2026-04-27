# LiveTranslate

Mac 即時語音翻譯字幕 App — 全本地運行，不需任何雲端 API。

聽到英文或越南文語音，即時辨識並翻譯成繁體中文，以大字幕浮動視窗顯示。
專為多國語言會議場景設計，讓你在筆電旁就能即時看到翻譯字幕。

---

## 功能特色

- **即時語音辨識** — 使用 faster-whisper（base 模型），自動偵測英文 / 越南文
- **即時翻譯** — 使用 Argos Translate 本地神經網路翻譯，延遲約 100-300ms
- **繁體中文輸出** — OpenCC 簡體→繁體（台灣用語）後處理
- **漸進式翻譯** — 邊說邊翻（interim），說完校正（final），不用等整句講完
- **浮動字幕視窗** — 原生 macOS 視窗，always-on-top，大字體對老花眼友善
- **100% 本地運行** — 不需要網路，不需要 API Key，隱私安全
- **多語言支援** — 同時支援英文和越南文輸入，自動偵測語言

## 系統需求

- macOS（Apple Silicon 推薦，M1/M2/M3/M4）
- Python 3.10+
- 約 2GB 磁碟空間（模型 + 語言包）
- 8GB+ RAM

## 安裝

```bash
cd ~/Desktop/LiveTranslate

# 建立虛擬環境
python3 -m venv venv
source venv/bin/activate

# 安裝依賴
pip install -r requirements.txt
```

首次執行時會自動下載：
- faster-whisper base 模型（~150MB）
- Argos Translate 語言包：EN→ZH、VI→EN（各約 ~30MB）

## 使用方式

```bash
bash run.sh
```

或手動：

```bash
source venv/bin/activate
python app.py
```

啟動後會出現浮動視窗，按下「開始」按鈕即可開始聆聽。

## 技術架構

```
麥克風音訊
  │
  ▼
┌─────────────────┐
│  AudioEngine    │  音訊收集 + 能量 VAD + 噪音校準
│  (sounddevice)  │  靜音 1.2s 斷句，最短 0.8s 過濾噪音
└────────┬────────┘
         │ 音訊片段
         ▼
┌─────────────────┐
│  faster-whisper  │  base 模型，int8 量化，CPU 4 線程
│  (CTranslate2)  │  自動偵測 EN/VI，其他語言→EN
└────────┬────────┘
         │ 文字 + 語言
         ▼
┌─────────────────┐
│ Argos Translate  │  EN→ZH 或 VI→EN→ZH（兩段翻譯）
│ + OpenCC s2tw   │  簡體→繁體（台灣用語）
└────────┬────────┘
         │ 繁體中文
         ▼
┌─────────────────┐
│   pywebview UI   │  原生 macOS 視窗（cocoa）
│   (ui.html)     │  大字體字幕、語言標籤、延遲顯示
└─────────────────┘
```

## 檔案結構

```
LiveTranslate/
├── app.py              # 主程式入口，pywebview 整合
├── audio_engine.py     # 音訊引擎：收音 + VAD + Whisper 辨識
├── translator.py       # 翻譯引擎：Argos Translate + OpenCC
├── ui.html             # 前端 UI：字幕顯示介面
├── run.sh              # 一鍵啟動腳本
├── setup.sh            # 安裝腳本
├── requirements.txt    # Python 依賴
└── README.md           # 本文件
```

## 效能數據（M4 Air 24GB）

| 階段 | 引擎 | 延遲 |
|------|------|------|
| 語音辨識 | faster-whisper base (CPU, int8) | ~300-1500ms |
| 翻譯 | Argos Translate | ~50-300ms |
| 簡繁轉換 | OpenCC s2tw | <10ms |
| **總延遲** | | **~0.5-2 秒** |

## 開發歷程

本專案經歷了多次架構迭代以追求最佳的速度與準確度平衡：

1. **v1** — faster-whisper (large-v3-turbo) + Ollama (qwen3:14b) → 太慢（17+ 秒）
2. **v2** — faster-whisper (small) + Ollama (qwen2.5:7b) streaming → 仍慢（~5 秒）
3. **v3** — mlx-whisper (GPU) + Argos Translate → Metal GPU 崩潰（macOS Tahoe 相容性）
4. **v3.2** — faster-whisper (base) + Argos Translate → 穩定，~1-2 秒 ✓

## 授權

MIT License

## 致謝

- [faster-whisper](https://github.com/SYSTRAN/faster-whisper) — CTranslate2 加速的 Whisper
- [Argos Translate](https://github.com/argosopentech/argos-translate) — 開源本地翻譯引擎
- [OpenCC](https://github.com/BYVoid/OpenCC) — 中文簡繁轉換
- [pywebview](https://github.com/nicegui/pywebview) — 原生桌面 WebView
