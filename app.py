#!/usr/bin/env python3
"""
LiveTranslate - Mac 即時翻譯 App v3

v3: mlx-whisper (GPU) + Argos Translate (快速翻譯)
不再依賴 Ollama，全本地、全速運行

使用方式：
    python app.py
"""
import os
import time
import threading

import webview

from audio_engine import AudioEngine
from translator import init_translator, get_engine_name, translate_stream

UI_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui.html")


def _safe_js(text: str) -> str:
    return text.replace("\\", "\\\\").replace("'", "\\'").replace("\n", " ")


class Api:
    """暴露給前端 JS 的 Python API"""

    def __init__(self):
        self.window = None
        self.engine = None
        self._translate_lock = threading.Lock()

    def set_window(self, window):
        self.window = window

    # --- 初始化（不再需要 Ollama）---

    def check_ollama(self) -> bool:
        """保留介面相容，直接回 True"""
        return True

    def auto_select_model(self) -> str:
        """初始化 Argos Translate 並回傳引擎名稱"""
        ok = init_translator()
        if not ok:
            return ""
        return get_engine_name()

    def load_whisper(self) -> bool:
        try:
            self.engine = AudioEngine(
                on_interim=self._on_interim,
                on_final=self._on_final,
                language="auto",
            )
            self.engine._load_whisper()
            return True
        except Exception as e:
            print(f"[Whisper 載入失敗] {e}")
            return False

    # --- 控制 ---

    def start_listening(self):
        if self.engine and not self.engine.is_running():
            self.engine.start()

    def stop_listening(self):
        if self.engine and self.engine.is_running():
            self.engine.stop()

    # --- interim 回呼 ---

    def _on_interim(self, text: str, utterance_id: int, language: str = "en"):
        if not text.strip() or not self.window:
            return

        safe_lang = _safe_js(language)
        self.window.evaluate_js(
            f"onInterimStart({utterance_id}, '{safe_lang}')"
        )

        t0 = time.time()

        def _on_token(partial):
            if self.window:
                self.window.evaluate_js(
                    f"onInterimUpdate({utterance_id}, '{_safe_js(partial)}')"
                )

        zh = translate_stream(text, on_token=_on_token, source_lang=language, is_interim=True)

        elapsed = (time.time() - t0) * 1000
        if self.window:
            self.window.evaluate_js(
                f"onInterimDone({utterance_id}, '{_safe_js(zh)}', {elapsed})"
            )

    # --- final 回呼 ---

    def _on_final(self, text: str, utterance_id: int, language: str = "en"):
        if not text.strip() or not self.window:
            return

        safe_lang = _safe_js(language)
        self.window.evaluate_js(
            f"onFinalStart({utterance_id}, '{safe_lang}')"
        )

        t0 = time.time()

        def _on_token(partial):
            if self.window:
                self.window.evaluate_js(
                    f"onFinalUpdate({utterance_id}, '{_safe_js(partial)}')"
                )

        with self._translate_lock:
            zh = translate_stream(text, on_token=_on_token, source_lang=language)

        elapsed = (time.time() - t0) * 1000
        if self.window:
            self.window.evaluate_js(
                f"onFinalDone({utterance_id}, '{_safe_js(zh)}', {elapsed})"
            )


def main():
    api = Api()

    window = webview.create_window(
        title="LiveTranslate",
        url=UI_PATH,
        width=580,
        height=460,
        resizable=True,
        on_top=True,
        js_api=api,
        min_size=(400, 300),
        background_color="#1a1a2e",
    )
    api.set_window(window)

    webview.start(debug=False, gui="cocoa")


if __name__ == "__main__":
    main()
