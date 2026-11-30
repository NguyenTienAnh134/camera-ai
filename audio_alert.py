# audio_alert.py — Phat hien tieng khoc / keu cuu bang YAMNet (v4).
#
# YAMNet (Google, Apache-2.0): MobileNetV1, 521 lop AudioSet, chay CPU,
# khong can train. Lop quan tam (yamnet_class_map.csv, thu tu chuan):
#   19 = "Crying, sobbing", 20 = "Baby cry, infant cry"  -> diem khoc
#   6 = "Shout", 9 = "Yell", 10 = "Children shouting",
#   11 = "Screaming", 22 = "Wail, moan"                 -> diem keu cuu
# Crywatch (YAMNet distill INT8) dung diem khoc = softmax[19] + softmax[20]
# va luu y nguong phai thap (~0,05) vi softmax cua YAMNet bi phan tan -
# KHONG dung nguong 0,5 mac dinh. Mac dinh o day: 0,08, can lien tuc
# 2,5 giay moi bao (khoc 1 tieng ngan co the la ho), cooldown 60 giay.
#
# Module nay HOAN TOAN tuy chon:
# - Khong co tensorflow-hub / tflite / sounddevice / mic thi app van chay
#   binh thuong, chi bao "Am thanh: tat" (graceful fallback).
# - Mac dinh trong config: audio_enabled=false, mic khong bao gio bat
#   neu nguoi dung khong bat. Am thanh chi phan loai local, khong ghi
#   file, khong gui di - xem README / DISCLAIMER.
# - Import module nay khong doi bat ky thu vien nang nao; model chi load
#   khi nguoi dung bat am thanh (load_yamnet).
"""Optional cry / call-for-help detection via YAMNet. Pure-stdlib core
(CryDetector) + lazy optional model/mic loading. No hard dependency."""
import math
import threading
import time

# Lop YAMNet (xem dau file). Diem khoc = tong 2 lop nay.
CRY_CLASS_IDS = (19, 20)          # Crying, sobbing / Baby cry, infant cry
HELP_CLASS_IDS = (6, 9, 10, 11, 22)  # Shout / Yell / Children shouting /
# Screaming / Wail, moan
CRY_THRESHOLD = 0.08
CRY_SUSTAIN_SECONDS = 2.5
CRY_COOLDOWN = 60.0
YAMNET_SAMPLE_RATE = 16000  # YAMNet yeu cau 16 kHz mono
YAMNET_PATCH_SECONDS = 0.96  # 1 patch YAMNet = 0,96 giay


def cry_score(scores):
    """Diem khoc tu vector diem YAMNet (521 so): softmax[19] + softmax[20].
    scores co the la list/tuple/dict (dict: key la id lop). Tra 0.0 neu
    khong co du lieu."""
    if scores is None:
        return 0.0
    try:
        if isinstance(scores, dict):
            return float(scores.get(19, 0.0) or 0.0) + float(scores.get(20, 0.0) or 0.0)
        return float(scores[19]) + float(scores[20])
    except Exception:
        return 0.0


def help_score(scores):
    """Diem keu cuu: tong diem cac lop het / keu (6, 9, 10, 11, 22)."""
    if scores is None:
        return 0.0
    try:
        if isinstance(scores, dict):
            return sum(float(scores.get(i, 0.0) or 0.0) for i in HELP_CLASS_IDS)
        return sum(float(scores[i]) for i in HELP_CLASS_IDS)
    except Exception:
        return 0.0


def combined_distress_score(scores):
    """Diem cao nhat trong 2 loai: khoc hoac keu cuu."""
    return max(cry_score(scores), help_score(scores))


class CryDetector:
    """Logic thuan tuy: bao khi diem vuot nguong lien tuc du
    CRY_SUSTAIN_SECONDS giay, roi cooldown CRY_COOLDOWN giay.
    update(scores, now) -> (triggered, score): triggered True dung 1 lan
    khi vua du thoi gian keo dai. clock rieng de test duoc bang FakeClock."""

    def __init__(self, threshold=CRY_THRESHOLD,
                 sustain_seconds=CRY_SUSTAIN_SECONDS,
                 cooldown=CRY_COOLDOWN):
        self.threshold = threshold
        self.sustain_seconds = sustain_seconds
        self.cooldown = cooldown
        self._above_since = None
        self._last_trigger = -1e18

    def reset(self):
        self._above_since = None

    def update(self, scores, now):
        """scores: vector diem YAMNet 1 patch (0,96 giay). Tra
        (triggered, score)."""
        score = combined_distress_score(scores)
        if score >= self.threshold:
            if self._above_since is None:
                self._above_since = now
            if (now - self._above_since >= self.sustain_seconds
                    and now - self._last_trigger >= self.cooldown):
                self._last_trigger = now
                self._above_since = None
                return True, score
            return False, score
        self._above_since = None
        return False, score


def yamnet_available():
    """True neu co the load YAMNet (tensorflow-hub hoac tflite)."""
    try:
        import tensorflow_hub  # noqa: F401
        return True
    except Exception:
        pass
    try:
        import tflite_runtime.interpreter  # noqa: F401
        return True
    except Exception:
        pass
    try:
        import tensorflow.lite  # noqa: F401
        return True
    except Exception:
        return False


def load_yamnet():
    """Load model YAMNet tu TensorFlow Hub (can mang lan dau). Tra ve
    ham predict(waveform_16k_mono) -> vector 521 diem, hoac None neu
    khong load duoc. Ham nay KHONG duoc goi luc import - chi khi bat
    am thanh trong app."""
    try:
        import tensorflow_hub as hub
        model = hub.load("https://tfhub.dev/google/yamnet/1")
    except Exception:
        return None

    def predict(waveform):
        try:
            import numpy as np
            wav = np.asarray(waveform, dtype=np.float32).reshape(-1)
            scores, _embeddings, _log_mel = model(wav)
            # Lay patch cuoi cung (moi nhat), 521 diem.
            return [float(v) for v in scores[-1]]
        except Exception:
            return None

    return predict


def mic_available():
    """True neu co thu vien doc mic (sounddevice)."""
    try:
        import sounddevice  # noqa: F401
        return True
    except Exception:
        return False


class AudioMonitor:
    """Doc mic 16 kHz mono, chay YAMNet moi 0,96 giay, goi callback
    khi phat hien khoc/keu cuu keo dai. Tat ca tuy chon: neu thieu
    model hoac mic thi start() tra False va app van chay binh thuong."""

    def __init__(self, on_cry=None, threshold=CRY_THRESHOLD,
                 sustain_seconds=CRY_SUSTAIN_SECONDS,
                 cooldown=CRY_COOLDOWN, predict_fn=None):
        self.on_cry = on_cry
        self.detector = CryDetector(threshold, sustain_seconds, cooldown)
        self._predict = predict_fn
        self._running = False
        self._thread = None
        self.last_score = 0.0
        self.status = "tat"  # tat / dang chay / loi

    def start(self):
        """Khoi dong thread doc mic. Tra True neu chay duoc."""
        if self._running:
            return True
        if self._predict is None:
            self._predict = load_yamnet()
        if self._predict is None:
            self.status = "loi: khong load duoc YAMNet"
            return False
        if not mic_available():
            self.status = "loi: thieu sounddevice (pip install sounddevice)"
            return False
        self._running = True
        self.status = "dang chay"
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        return True

    def stop(self):
        self._running = False
        self.status = "tat"

    def _loop(self):
        try:
            import queue
            import sounddevice as sd
            q = queue.Queue()

            def _cb(indata, _frames, _time, _status):
                q.put(bytes(indata))

            stream = sd.RawInputStream(
                samplerate=YAMNET_SAMPLE_RATE, channels=1,
                dtype="int16", blocksize=int(YAMNET_SAMPLE_RATE * YAMNET_PATCH_SECONDS),
                callback=_cb)
            with stream:
                buf = b""
                need = int(YAMNET_SAMPLE_RATE * YAMNET_PATCH_SECONDS) * 2
                while self._running:
                    try:
                        buf += q.get(timeout=1.0)
                    except Exception:
                        continue
                    while len(buf) >= need:
                        chunk, buf = buf[:need], buf[need:]
                        self._process_chunk(chunk)
        except Exception as e:
            self.status = f"loi mic: {e}"
            self._running = False

    def _process_chunk(self, chunk_bytes):
        try:
            import numpy as np
            audio = np.frombuffer(chunk_bytes, dtype=np.int16).astype(np.float32) / 32768.0
        except Exception:
            return
        scores = self._predict(audio)
        if scores is None:
            return
        triggered, score = self.detector.update(scores, time.time())
        self.last_score = score
        if triggered and self.on_cry is not None:
            try:
                self.on_cry(score)
            except Exception:
                pass
