"""Asset store helpers + generated CC0 music loops."""
import subprocess
import wave
from pathlib import Path

import numpy as np

from . import db, paths

SR = 44100
NOTE = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def freq(n: str, octave: int) -> float:
    semis = NOTE[n[0]] + (1 if n.endswith("#") else 0) + (octave - 4) * 12 - 9
    return 440.0 * 2 ** (semis / 12)


def _tone(f, dur, kind="sine"):
    t = np.arange(int(SR * dur)) / SR
    if kind == "saw":
        y = sum(((f * d * t) % 1.0 * 2 - 1) for d in (0.997, 1.003)) / 2
        y = np.convolve(y, np.ones(12) / 12, mode="same")  # soften
    else:
        y = np.sin(2 * np.pi * f * t) + 0.3 * np.sin(2 * np.pi * 2 * f * t)
    return y


def _env(n, a=0.3, r=0.5):
    e = np.ones(n)
    na, nr = int(a * SR), int(r * SR)
    e[:na] = np.linspace(0, 1, na)
    e[-nr:] = np.minimum(e[-nr:], np.linspace(1, 0, nr))
    return e


def _place(buf, y, at):
    i = int(at * SR)
    y = y[: max(0, len(buf) - i)]
    buf[i:i + len(y)] += y


CHORDS = [("A", ["A", "C", "E"]), ("F", ["F", "A", "C"]), ("C", ["C", "E", "G"]), ("G", ["G", "B", "D"])]


def gen_pad(total=32.0):
    buf = np.zeros(int(SR * total))
    d = total / 4
    for k, (_, notes) in enumerate(CHORDS):
        for n in notes:
            y = _tone(freq(n, 3 if n in "AF" and False else 4), d + 0.8, "saw") * 0.12
            _place(buf, y * _env(len(y), 1.2, 1.5), k * d)
        y = _tone(freq(CHORDS[k][0], 2), d + 0.5) * 0.18
        _place(buf, y * _env(len(y), 0.5, 1.0), k * d)
    return buf


def gen_lofi(total=32.0, bpm=80):
    buf = np.zeros(int(SR * total))
    beat = 60 / bpm
    rng = np.random.default_rng(7)
    bars = int(total / (beat * 4))
    for bar in range(bars):
        t0 = bar * beat * 4
        root, notes = CHORDS[bar % 4]
        for n in notes:  # electric piano-ish chord, offbeat stabs
            for off in (0.0, 2.5):
                y = _tone(freq(n, 4), beat * 1.4) * 0.08
                y *= np.exp(-np.arange(len(y)) / SR * 3.0)
                _place(buf, y, t0 + off * beat)
        y = _tone(freq(root, 2), beat * 1.8) * 0.3
        y *= np.exp(-np.arange(len(y)) / SR * 2.0)
        _place(buf, y, t0)
        _place(buf, y * 0.8, t0 + 2.5 * beat)
        for b in range(4):
            tb = t0 + b * beat
            if b in (0, 2):  # kick
                n = int(0.25 * SR)
                tt = np.arange(n) / SR
                k = np.sin(2 * np.pi * (45 + 90 * np.exp(-tt * 25)) * tt) * np.exp(-tt * 12) * 0.7
                _place(buf, k, tb)
            if b in (1, 3):  # snare
                n = int(0.2 * SR)
                s = rng.standard_normal(n) * np.exp(-np.arange(n) / SR * 22) * 0.25
                _place(buf, s, tb)
            for h in (0, 0.5):  # hats
                n = int(0.05 * SR)
                hh = np.diff(rng.standard_normal(n + 1)) * np.exp(-np.arange(n) / SR * 90) * 0.12
                _place(buf, hh, tb + h * beat)
    return buf


def gen_drift(total=32.0):
    buf = np.zeros(int(SR * total))
    t = np.arange(len(buf)) / SR
    for f, g in ((freq("D", 3), 0.12), (freq("A", 3), 0.1), (freq("F#" if False else "E", 4), 0.07), (freq("D", 4), 0.06)):
        lfo = 0.7 + 0.3 * np.sin(2 * np.pi * (0.05 + f / 5000) * t)
        buf += np.sin(2 * np.pi * f * t) * g * lfo
    return buf


def _write(buf, wav_path: Path):
    buf = buf / max(1e-6, np.abs(buf).max()) * 0.6
    fade = int(0.05 * SR)  # loop-safe edges
    buf[:fade] *= np.linspace(0, 1, fade)
    buf[-fade:] *= np.linspace(1, 0, fade)
    pcm = (buf * 32767).astype(np.int16)
    st = np.stack([pcm, pcm], axis=1).reshape(-1)
    with wave.open(str(wav_path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(st.tobytes())


def probe_duration(path) -> float:
    try:
        out = subprocess.run([paths.FFPROBE, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                              str(path)], capture_output=True, text=True).stdout.strip()
        return float(out)
    except Exception:
        return 0.0


def add_asset(kind: str, name: str, rel_path: str, license_note: str = "") -> dict:
    aid = db.new_id()
    dur = probe_duration(paths.DATA / rel_path) if kind in ("music", "sfx", "broll") else 0.0
    db.insert("assets", id=aid, kind=kind, name=name, path=rel_path, duration_s=dur,
              license_note=license_note, created_at=db.now())
    return asset_json(db.one("SELECT * FROM assets WHERE id=?", (aid,)))


def asset_json(r: dict) -> dict:
    return {"id": r["id"], "kind": r["kind"], "name": r["name"], "url": "/media/" + r["path"],
            "duration_s": r["duration_s"], "license_note": r["license_note"]}


def ensure_bundled_music():
    if db.one("SELECT id FROM assets WHERE kind='music' AND license_note='generated, CC0' LIMIT 1"):
        return
    d = paths.DATA / "assets" / "music"
    d.mkdir(parents=True, exist_ok=True)
    for name, fn, slug in (("Soft Pads (generated)", gen_pad, "soft_pads"),
                           ("Lo-fi Beat (generated)", gen_lofi, "lofi_beat"),
                           ("Calm Drift (generated)", gen_drift, "calm_drift")):
        wav = d / f"{slug}.wav"
        _write(fn(), wav)
        m4a = d / f"{slug}.m4a"
        r = subprocess.run([paths.FFMPEG, "-y", "-loglevel", "error", "-i", str(wav), "-c:a", "aac", "-b:a", "128k",
                            str(m4a)])
        if r.returncode == 0:
            wav.unlink()
            f = m4a
        else:
            f = wav
        add_asset("music", name, f"assets/music/{f.name}", "generated, CC0")


def asset_abs_path(aid):
    if not aid:
        return None
    r = db.one("SELECT path FROM assets WHERE id=?", (aid,))
    return str(paths.DATA / r["path"]) if r else None
