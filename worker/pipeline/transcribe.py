"""Word-level transcription: mlx-whisper (Apple GPU) when available, faster-whisper (CPU int8) otherwise."""
import importlib.util
import json
import platform
from pathlib import Path


class Cancelled(Exception):
    pass


MLX_REPOS = {
    "tiny": "mlx-community/whisper-tiny-mlx", "base": "mlx-community/whisper-base-mlx",
    "small": "mlx-community/whisper-small-mlx", "medium": "mlx-community/whisper-medium-mlx",
    "large-v3": "mlx-community/whisper-large-v3-mlx", "large-v2": "mlx-community/whisper-large-v2-mlx",
    "turbo": "mlx-community/whisper-large-v3-turbo", "large-v3-turbo": "mlx-community/whisper-large-v3-turbo",
}
FASTER_NAMES = {"turbo": "large-v3-turbo", "large-v3-turbo": "large-v3-turbo"}
MODELS = ["tiny", "base", "small", "medium", "large-v3", "turbo", "tiny.en", "base.en", "small.en", "medium.en",
          "large-v2", "large-v3-turbo", "distil-large-v3"]


class SmoothProgress:
    """Turns coarse checkpoints into a steady progress stream. Between real checkpoints it extrapolates with the
    measured rate (audio seconds per wall second), capped just below where the next checkpoint will land, so the
    reported value never runs ahead of reality (and never goes backwards)."""

    def __init__(self, cb, dur, tick=0.25, window_s=30.0):
        import threading
        self.cb, self.dur, self.tick = cb, max(dur, 1.0), tick
        self.step = window_s / self.dur  # expected size of one checkpoint step
        self.rate = 8.0 / self.dur  # initial guess: 8x real time
        self.last_f, self.last_t, self.shown = 0.0, None, 0.0
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._th = threading.Thread(target=self._run, daemon=True)

    def start(self):
        self.last_t = __import__("time").time()
        self._th.start()
        return self

    def checkpoint(self, f):
        import time
        now = time.time()
        with self._lock:
            delta, dt = f - self.last_f, now - self.last_t
            if delta > 0 and dt > 0.05:
                r = delta / dt
                self.rate = r if self.rate is None else 0.5 * self.rate + 0.5 * r
                self.step = max(delta, 1e-6) if delta > 0 else self.step
            self.last_f, self.last_t = f, now
            self.shown = max(self.shown, f)
            v = self.shown
        self.cb(v)

    def _run(self):
        import time
        while not self._stop.wait(self.tick):
            with self._lock:
                import math
                cap = 0.95 * self.step  # approach (never reach) where the next checkpoint should land
                x = self.rate * (time.time() - self.last_t)
                est = min(self.last_f + cap * (1 - math.exp(-x / max(cap, 1e-9))), 0.999)
                if est <= self.shown:
                    continue
                self.shown = est
            self.cb(est)

    def stop(self):
        self._stop.set()


def mlx_available() -> bool:
    return platform.machine() == "arm64" and importlib.util.find_spec("mlx_whisper") is not None


def engines_available() -> list:
    return (["mlx"] if mlx_available() else []) + ["faster"]


def resolve_engine(engine: str, model: str) -> str:
    if engine == "mlx":
        return "mlx" if mlx_available() and model in MLX_REPOS else "faster"
    if engine == "faster":
        return "faster"
    return "mlx" if mlx_available() and model in MLX_REPOS else "faster"


def _load_pcm(audio: Path):
    import wave
    import numpy as np
    # decode the 16 kHz mono wav ourselves (avoids PyAV decode_audio incompatibilities)
    with wave.open(str(audio)) as w:
        return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0


def _transcribe_faster(pcm, model_name, language, progress_cb, cancelled):
    from faster_whisper import WhisperModel
    model = WhisperModel(FASTER_NAMES.get(model_name, model_name), device="cpu", compute_type="int8")
    segments, info = model.transcribe(pcm, word_timestamps=True, vad_filter=True,
                                      language=None if language in (None, "", "auto") else language)
    dur = max(info.duration, 0.1)
    words = []
    sp = SmoothProgress(progress_cb, dur, window_s=15.0).start() if progress_cb else None
    try:
        for seg in segments:
            if cancelled():
                raise Cancelled()
            for w in seg.words or []:
                t = w.word.strip()
                if t:
                    words.append({"i": len(words), "w": t, "s": round(w.start, 3), "e": round(w.end, 3)})
            if sp:
                sp.checkpoint(min(1.0, seg.end / dur))
    finally:
        if sp:
            sp.stop()
    return words, info.language


def _transcribe_mlx(pcm, model_name, language, progress_cb, cancelled):
    import mlx_whisper
    import sys
    import importlib
    importlib.import_module("mlx_whisper.transcribe")
    mt = sys.modules["mlx_whisper.transcribe"]  # the package attribute of that name is the function
    dur = max(len(pcm) / 16000.0, 0.1)
    real_tqdm = mt.tqdm

    sp = SmoothProgress(progress_cb, dur).start() if progress_cb else None

    class Progress:  # mlx_whisper reports progress through tqdm; use it for progress + cancellation
        def __init__(self, *a, **k):
            self.total = k.get("total") or 1
            self.n = 0

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def update(self, n=1):
            self.n += n
            if cancelled():
                raise Cancelled()
            if sp:
                sp.checkpoint(min(1.0, self.n / self.total))

        def close(self):
            pass

    mt.tqdm = type("T", (), {"tqdm": Progress})  # module-style shim: mt.tqdm.tqdm(...)
    try:
        r = mlx_whisper.transcribe(pcm, path_or_hf_repo=MLX_REPOS[model_name], word_timestamps=True,
                                   language=None if language in (None, "", "auto") else language,
                                   condition_on_previous_text=False, verbose=None)
    finally:
        mt.tqdm = real_tqdm
        if sp:
            sp.stop()
    words = []
    for seg in r.get("segments", []):
        for w in seg.get("words", []) or []:
            t = str(w["word"]).strip()
            if t:
                words.append({"i": len(words), "w": t, "s": float(round(float(w["start"]), 3)), "e": float(round(float(w["end"]), 3))})
    return words, r.get("language", "en")


def transcribe(audio: Path, out_json: Path, model_name="small", language="auto", progress_cb=None,
               cancelled=lambda: False, engine="auto") -> dict:
    from .captions import merge_tokens
    pcm = _load_pcm(audio)
    eng = resolve_engine(engine, model_name)
    used = eng
    if eng == "mlx":
        try:
            words, lang = _transcribe_mlx(pcm, model_name, language, progress_cb, cancelled)
        except Cancelled:
            raise
        except Exception:  # mlx failed (model download, GPU...) -> CPU fallback
            used = "faster"
            words, lang = _transcribe_faster(pcm, model_name, language, progress_cb, cancelled)
    else:
        words, lang = _transcribe_faster(pcm, model_name, language, progress_cb, cancelled)
    words = merge_tokens(words)
    data = {"language": lang, "duration": max(len(pcm) / 16000.0, 0.1), "engine": used, "words": words}
    out_json.write_text(json.dumps(data))
    return data


def load(path: Path) -> dict:
    """Read transcript.json, merging stray '-xyz' / "'s" tokens (fixes older transcripts on load)."""
    from .captions import merge_tokens
    d = json.loads(Path(path).read_text())
    d["words"] = merge_tokens(d["words"])
    return d
