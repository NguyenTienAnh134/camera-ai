# audio_alert.py — Phat hien tieng khoc / keu cuu bang YAMNet (v4).
#
# YAMNet (Google, Apache-2.0): MobileNetV1, 521 lop AudioSet, chay CPU,
# khong can train. Lop quan tam (yamnet_class_map.csv, thu tu chuan):
#   19 = "Crying, sobbing", 20 = "Baby cry, infant cry"  -> diem khoc
#   6 = "Shout", 9 = "Yell", 10 = "Children shouting",
#   11 = "Screaming", 22 = "Wail, moan"                 -> diem keu cuu
# v17: quy tac kich hoat doi thanh 3 cua so 1 giay lien tuc vuot
# nguong rieng khoc / keu cuu (mac dinh 0,5 — muc bao thu, xem
# AudioEventDetector). Khi bao, app luu clip am thanh 2-3 giay
# (alerts/audio_<kind>_*.wav) va gui kem dang voice qua Telegram.
# Binh thuong (khong bao) am thanh chi phan loai local, khong ghi
# file nao.
#
# Module nay HOAN TOAN tuy chon:
# - Khong co tensorflow-hub / tflite / sounddevice / mic thi app van chay
#   binh thuong, chi bao "Am thanh: tat" (graceful fallback).
# - Mac dinh trong config: audio_enabled=false, mic khong bao gio bat
#   neu nguoi dung khong bat.
# - Import module nay khong doi bat ky thu vien nang nao; model chi load
#   khi nguoi dung bat am thanh (load_yamnet).
"""Optional cry / call-for-help detection via YAMNet. Pure-stdlib core
(CryDetector) + lazy optional model/mic loading. No hard dependency.

v17: quy tac kich hoat moi — 3 cua so 1 giay lien tiep vuot nguong
(AudioEventDetector), nguong rieng khoc / keu cuu (mac dinh 0,5),
clip am thanh 2-3 giay gui kem dang voice qua Telegram. CryDetector
cu van giu nguyen de tuong thich (test + code cu)."""
import math
import os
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


# --- v17: quy tac kich hoat moi (3 cua so 1 giay lien tiep) ---
# Mac dinh nguong 0,5 cho ca khoc va keu cuu (xem config
# audio_cry_threshold / audio_help_threshold). LUU Y: 0,5 la muc
# BAO THU cho softmax YAMNet (diem thuong phan tan, tieng khoc
# that co the chi dat 0,1-0,3). Neu tren Windows khong bao gio
# kich hoat thi ha nguong xuong 0,1-0,2 trong Cai dat > Am thanh
# (diem song hien trong text canh bao de can chinh).
AUDIO_EVENT_WINDOWS = 3
AUDIO_EVENT_DEFAULT_CRY_THRESHOLD = 0.5
AUDIO_EVENT_DEFAULT_HELP_THRESHOLD = 0.5


class AudioEventDetector:
    """v17: bao khi diem khoc HOAC keu cuu vuot nguong 3 cua so 1 giay
    lien tiep (moi cua so ~0,96 giay = 1 patch YAMNet). 2 loai dem
    rieng, loai nao du 3 cua so truoc thi bao loai do.
    Sau khi bao, phai ha xuong duoi nguong roi moi bao lai duoc
    (re-arm) — tieng khoc keo dai khong spam canh bao (AlertManager
    con chan them bang cooldown 5 phut). update(scores, now) ->
    (kind, cry, help): kind = 'cry' / 'help' / None. now chi de
    tuong thich CryDetector (khong dung dong ho)."""

    def __init__(self, cry_threshold=AUDIO_EVENT_DEFAULT_CRY_THRESHOLD,
                 help_threshold=AUDIO_EVENT_DEFAULT_HELP_THRESHOLD,
                 windows=AUDIO_EVENT_WINDOWS):
        self.cry_threshold = float(cry_threshold)
        self.help_threshold = float(help_threshold)
        self.windows = max(1, int(windows))
        self._cry_streak = 0
        self._help_streak = 0
        self._armed = True

    def reset(self):
        self._cry_streak = 0
        self._help_streak = 0
        self._armed = True

    def update(self, scores, now=None):
        c = cry_score(scores)
        h = help_score(scores)
        if not self._armed:
            if c < self.cry_threshold and h < self.help_threshold:
                self._armed = True
                self._cry_streak = 0
                self._help_streak = 0
            return None, c, h
        if c >= self.cry_threshold:
            self._cry_streak += 1
        else:
            self._cry_streak = 0
        if h >= self.help_threshold:
            self._help_streak += 1
        else:
            self._help_streak = 0
        if self._cry_streak >= self.windows:
            self._armed = False
            self._cry_streak = 0
            self._help_streak = 0
            return "cry", c, h
        if self._help_streak >= self.windows:
            self._armed = False
            self._cry_streak = 0
            self._help_streak = 0
            return "help", c, h
        return None, c, h


def rms_level(chunk_bytes):
    """Muc am thanh RMS 0.0-1.0 tu chunk PCM int16 mono (v17, cho
    dong ho muc on trong app). Khong can numpy."""
    if not chunk_bytes:
        return 0.0
    try:
        import array
        arr = array.array("h")
        arr.frombytes(chunk_bytes[:len(chunk_bytes) // 2 * 2])
        if len(arr) == 0:
            return 0.0
        return min(1.0, math.sqrt(
            sum(v * v for v in arr) / len(arr)) / 32768.0)
    except Exception:
        return 0.0


def level_label(level):
    """Nhan muc on cho UI: <0,01 yen lang, <0,05 thap, <0,20 vua,
    con lai cao (v17)."""
    try:
        level = float(level)
    except Exception:
        level = 0.0
    if level < 0.01:
        return "yên lặng"
    if level < 0.05:
        return "thấp"
    if level < 0.20:
        return "vừa"
    return "cao"


class AudioClipRecorder:
    """Bo dem vong giu am thanh vua doc, de khi bao thi luu thanh
    file .wav 2-3 giay lam bang chung gui kem Telegram voice (v17).
    Chi luu file KHI co canh bao — binh thuong khong ghi file nao
    (rieng tu). Ghi de lien tuc nen clip luon chua tieng vua bao."""

    def __init__(self, clip_seconds=3):
        self.clip_seconds = max(1, min(10, int(clip_seconds or 3)))
        self._buf = b""
        self._max_bytes = int(YAMNET_SAMPLE_RATE * self.clip_seconds) * 2

    def push(self, chunk_bytes):
        if not chunk_bytes:
            return
        self._buf += bytes(chunk_bytes)
        if len(self._buf) > self._max_bytes:
            self._buf = self._buf[-self._max_bytes:]

    def save_wav(self, path):
        """Ghi bo dem ra file WAV 16 kHz mono. Tra True neu ghi duoc
        it nhat 0,5 giay am thanh."""
        if len(self._buf) < YAMNET_SAMPLE_RATE // 2 * 2:
            return False
        try:
            import wave
            with wave.open(path, "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(YAMNET_SAMPLE_RATE)
                w.writeframes(self._buf)
            return True
        except Exception:
            return False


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
    khi phat hien khoc/keu cuu. Tat ca tuy chon: neu thieu model
    hoac mic thi start() tra False va app van chay binh thuong.

    v17: dung AudioEventDetector (3 cua so 1 giay lien tiep, nguong
    rieng khoc/keu cuu) thay cho CryDetector; goi on_event(kind,
    score, clip_path) — clip .wav 2-3 giay luu truoc khi goi, de
    app gui kem dang voice. on_cry cu van duoc goi neu khong co
    on_event (tuong thich). last_level / last_cry_score /
    last_help_score phuc vu dong ho muc on trong app (1 giay/lan).
    Tham so threshold/sustain_seconds/cooldown cu chi con dung lam
    gia tri du phong khi khong truyen cry/help_threshold."""

    def __init__(self, on_cry=None, threshold=CRY_THRESHOLD,
                 sustain_seconds=CRY_SUSTAIN_SECONDS,
                 cooldown=CRY_COOLDOWN, predict_fn=None,
                 cry_threshold=None, help_threshold=None,
                 clip_seconds=3, on_event=None, alerts_dir="alerts"):
        self.on_cry = on_cry
        self.on_event = on_event
        # Tuong thich: khong truyen nguong moi thi dung nguong cu.
        _ct = threshold if cry_threshold is None else cry_threshold
        _ht = threshold if help_threshold is None else help_threshold
        self.detector = AudioEventDetector(_ct, _ht)
        self.clip_seconds = max(0, min(10, int(clip_seconds or 0)))
        self.alerts_dir = alerts_dir
        self.recorder = AudioClipRecorder(max(1, self.clip_seconds))
        self._predict = predict_fn
        self._running = False
        self._thread = None
        self.last_score = 0.0
        self.last_cry_score = 0.0
        self.last_help_score = 0.0
        self.last_level = 0.0
        self.last_clip_path = None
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
        """Xu ly 1 patch am thanh (~0,96 giay): cap nhat muc on,
        luu vao bo dem clip, chay YAMNet, bao neu du 3 cua so
        lien tiep. Khong can numpy (dung array) de test duoc
        headless. Mic thieu / predict loi thi im lang, khong raise."""
        if not chunk_bytes:
            return
        # Clip luon chua tieng vua bao: day vao bo dem truoc.
        self.recorder.push(chunk_bytes)
        self.last_level = rms_level(chunk_bytes)
        try:
            import array
            arr = array.array("h")
            arr.frombytes(chunk_bytes[:len(chunk_bytes) // 2 * 2])
            audio = [v / 32768.0 for v in arr]
        except Exception:
            return
        if self._predict is None:
            return
        try:
            scores = self._predict(audio)
        except Exception:
            return
        if scores is None:
            return
        kind, c, h = self.detector.update(scores, time.time())
        self.last_cry_score = c
        self.last_help_score = h
        self.last_score = max(c, h)
        if kind is None:
            return
        # v17: luu clip am thanh truoc khi goi callback (chi khi bao).
        clip_path = None
        if self.clip_seconds > 0:
            stamp = time.strftime("%Y%m%d_%H%M%S")
            clip_path = os.path.join(
                self.alerts_dir, f"audio_{kind}_{stamp}.wav")
            try:
                os.makedirs(self.alerts_dir, exist_ok=True)
                if self.recorder.save_wav(clip_path):
                    self.last_clip_path = clip_path
                else:
                    clip_path = None
            except Exception:
                clip_path = None
        if self.on_event is not None:
            try:
                self.on_event(kind, max(c, h), clip_path)
            except Exception:
                pass
        elif self.on_cry is not None:
            try:
                self.on_cry(max(c, h))
            except Exception:
                pass
