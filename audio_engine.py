"""
LiveTranslate - 音訊引擎 v3.2（faster-whisper base + 優化 VAD）

v3.2 改動：
  - tiny 模型太不準，升級為 base 模型（速度仍在 300-1500ms 內）
  - VAD 靜音門檻從 0.5s → 1.2s，避免句子被切碎
  - 最短語音從 0.3s → 0.8s，過濾噪音誤觸發
  - 只接受 en/vi 語言偵測，其他一律當英文
"""
from __future__ import annotations

import threading
import time
import queue
import numpy as np

# 音訊參數
SAMPLE_RATE = 16000
CHANNELS = 1
BLOCK_DURATION_MS = 30
BLOCK_SIZE = int(SAMPLE_RATE * BLOCK_DURATION_MS / 1000)

# VAD 參數
ENERGY_THRESHOLD = 0.012
SILENCE_DURATION = 1.2       # 靜音 1.2 秒才斷句（避免切碎句子）
MIN_SPEECH_DURATION = 0.8    # 至少 0.8 秒才辨識（過濾噪音）
MAX_SPEECH_DURATION = 15.0

# 漸進式參數
INTERIM_INTERVAL = 3.0       # interim 間隔拉長（讓句子更完整）

# 支援的語言（其他一律當英文）
SUPPORTED_LANGS = {"en", "vi"}

# faster-whisper 模型（base 兼顧速度與準確度）
WHISPER_MODEL = "base"


class AudioEngine:
    """音訊收集 + VAD + faster-whisper 辨識"""

    def __init__(self, on_interim=None, on_final=None, language="auto"):
        """
        on_interim: callback(text: str, utterance_id: int, language: str)
        on_final: callback(text: str, utterance_id: int, language: str)
        language: "auto" = 自動偵測 en/vi, 或指定 "en", "vi"
        """
        self.on_interim = on_interim
        self.on_final = on_final
        self.language = language

        self._running = False
        self._stream = None
        self._model = None
        self._model_loaded = False

        # VAD 狀態
        self._audio_buffer = []
        self._silence_start = None
        self._speech_start = None
        self._is_speaking = False
        self._last_interim_time = 0
        self._utterance_id = 0

        # 處理佇列
        self._process_queue = queue.Queue()
        self._process_thread = None

        # 噪音校準
        self._energy_baseline = ENERGY_THRESHOLD
        self._calibrating = True
        self._calibration_samples = []

    def _load_whisper(self):
        if self._model_loaded:
            return
        from faster_whisper import WhisperModel
        print(f"[Whisper] 載入 faster-whisper 模型: {WHISPER_MODEL}")
        t0 = time.time()
        self._model = WhisperModel(
            WHISPER_MODEL,
            device="cpu",
            compute_type="int8",
            cpu_threads=4,
        )
        # 用一小段靜音預熱模型
        dummy = np.zeros(SAMPLE_RATE, dtype=np.float32)
        segments, _ = self._model.transcribe(
            dummy, language="en", beam_size=1,
            vad_filter=False,
        )
        list(segments)  # 消費 generator
        elapsed = time.time() - t0
        print(f"[Whisper] ✓ 模型就緒 ({elapsed:.1f}s)")
        self._model_loaded = True

    def _audio_callback(self, indata, frames, time_info, status):
        if not self._running:
            return

        audio = indata[:, 0].copy()
        energy = float(np.sqrt(np.mean(audio ** 2)))

        # 前 1 秒校準背景噪音
        if self._calibrating:
            self._calibration_samples.append(energy)
            if len(self._calibration_samples) >= int(1000 / BLOCK_DURATION_MS):
                avg = np.mean(self._calibration_samples)
                self._energy_baseline = max(avg * 2.5, ENERGY_THRESHOLD)
                self._calibrating = False
                print(f"[VAD] 噪音基準: {self._energy_baseline:.4f}")
            return

        now = time.time()

        if energy > self._energy_baseline:
            if not self._is_speaking:
                self._is_speaking = True
                self._speech_start = now
                self._last_interim_time = now
                self._audio_buffer = []
                self._utterance_id += 1

            self._silence_start = None
            self._audio_buffer.append(audio)

            if now - self._last_interim_time >= INTERIM_INTERVAL:
                self._flush_interim()
                self._last_interim_time = now

            if now - self._speech_start >= MAX_SPEECH_DURATION:
                self._flush_final()
        else:
            if self._is_speaking:
                self._audio_buffer.append(audio)
                if self._silence_start is None:
                    self._silence_start = now
                elif now - self._silence_start >= SILENCE_DURATION:
                    self._flush_final()

    def _flush_interim(self):
        if not self._audio_buffer:
            return
        audio_data = np.concatenate(self._audio_buffer)
        duration = len(audio_data) / SAMPLE_RATE
        if duration < MIN_SPEECH_DURATION:
            return
        self._process_queue.put((audio_data.copy(), self._utterance_id, False))

    def _flush_final(self):
        if not self._audio_buffer:
            return
        audio_data = np.concatenate(self._audio_buffer)
        duration = len(audio_data) / SAMPLE_RATE

        self._audio_buffer = []
        self._is_speaking = False
        self._silence_start = None
        self._speech_start = None

        if duration < MIN_SPEECH_DURATION:
            return
        self._process_queue.put((audio_data, self._utterance_id, True))

    def _process_loop(self):
        while self._running:
            try:
                audio_data, utt_id, is_final = self._process_queue.get(timeout=0.5)
            except queue.Empty:
                continue

            # 跳過過時的 interim
            if not is_final:
                skip = False
                with self._process_queue.mutex:
                    for item in self._process_queue.queue:
                        if item[1] == utt_id and item[2]:
                            skip = True
                            break
                        if item[1] > utt_id:
                            skip = True
                            break
                if skip:
                    continue

            try:
                audio_dur = len(audio_data) / SAMPLE_RATE
                tag = "FINAL" if is_final else "INTERIM"

                t_whisper = time.time()

                # faster-whisper 辨識
                lang_arg = None if self.language == "auto" else self.language
                beam = 1 if not is_final else 3  # interim 用快速 beam=1
                segments, info = self._model.transcribe(
                    audio_data,
                    language=lang_arg,
                    beam_size=beam,
                    best_of=1,
                    vad_filter=False,   # 我們自己做 VAD，不需要再過濾
                    initial_prompt="Meeting discussion in English and Vietnamese.",
                    no_speech_threshold=0.6,
                    compression_ratio_threshold=2.4,
                    condition_on_previous_text=False,
                )

                detected_lang = info.language or "en"
                # 只接受支援的語言
                if detected_lang not in SUPPORTED_LANGS:
                    detected_lang = "en"

                text = " ".join(seg.text.strip() for seg in segments).strip()
                whisper_ms = (time.time() - t_whisper) * 1000

                print(f"[{tag}] Whisper: {whisper_ms:.0f}ms | "
                      f"音訊: {audio_dur:.1f}s | "
                      f"語言: {detected_lang} | "
                      f"文字: {text[:60]}")

                if not text:
                    continue

                if is_final and self.on_final:
                    self.on_final(text, utt_id, detected_lang)
                elif not is_final and self.on_interim:
                    self.on_interim(text, utt_id, detected_lang)

            except Exception as e:
                print(f"[辨識錯誤] {e}")

    def start(self):
        import sounddevice as sd

        self._load_whisper()
        self._running = True
        self._calibrating = True
        self._calibration_samples = []
        self._utterance_id = 0

        self._process_thread = threading.Thread(
            target=self._process_loop, daemon=True
        )
        self._process_thread.start()

        self._stream = sd.InputStream(
            samplerate=SAMPLE_RATE,
            channels=CHANNELS,
            blocksize=BLOCK_SIZE,
            dtype="float32",
            callback=self._audio_callback,
        )
        self._stream.start()

    def stop(self):
        self._running = False
        if self._stream:
            self._stream.stop()
            self._stream.close()
            self._stream = None
        while not self._process_queue.empty():
            try:
                self._process_queue.get_nowait()
            except queue.Empty:
                break

    def is_running(self) -> bool:
        return self._running
