import json
from pathlib import Path


class Cancelled(Exception):
    pass


def transcribe(audio: Path, out_json: Path, model_name="small", language="auto", progress_cb=None,
               cancelled=lambda: False) -> dict:
    from faster_whisper import WhisperModel
    import wave
    import numpy as np
    # decode the 16 kHz mono wav ourselves (avoids PyAV decode_audio incompatibilities)
    with wave.open(str(audio)) as w:
        pcm = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
    model = WhisperModel(model_name, device="cpu", compute_type="int8")
    segments, info = model.transcribe(pcm, word_timestamps=True, vad_filter=True,
                                      language=None if language in (None, "", "auto") else language)
    dur = max(info.duration, 0.1)
    words = []
    for seg in segments:
        if cancelled():
            raise Cancelled()
        for w in seg.words or []:
            t = w.word.strip()
            if t:
                words.append({"i": len(words), "w": t, "s": round(w.start, 3), "e": round(w.end, 3)})
        if progress_cb:
            progress_cb(min(1.0, seg.end / dur))
    from .captions import merge_tokens
    words = merge_tokens(words)
    data = {"language": info.language, "duration": dur, "words": words}
    out_json.write_text(json.dumps(data))
    return data


def load(path: Path) -> dict:
    """Read transcript.json, merging stray '-xyz' / "'s" tokens (fixes older transcripts on load)."""
    from .captions import merge_tokens
    d = json.loads(Path(path).read_text())
    d["words"] = merge_tokens(d["words"])
    return d
