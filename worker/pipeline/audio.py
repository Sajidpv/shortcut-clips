"""Keep-segment computation (silence/filler removal), time remapping, audio filter chains."""
from .captions import FILLERS, clean_word

SILENCE_GAP = 0.6
PAD = 0.15


def compute_keep_segments(words: list, duration: float, remove_silence: bool, remove_fillers: bool):
    """words: clip-relative [{s,e,w}]. Returns list of (a,b) kept intervals over [0,duration]."""
    cuts = []
    ws = sorted(words, key=lambda w: w["s"])
    if remove_silence:
        if not ws:
            return [(0.0, duration)]
        prev_end = None
        if ws[0]["s"] > SILENCE_GAP:
            cuts.append((0.0, ws[0]["s"] - PAD))
        for w in ws:
            if prev_end is not None and w["s"] - prev_end > SILENCE_GAP:
                cuts.append((prev_end + PAD, w["s"] - PAD))
            prev_end = max(prev_end or 0, w["e"])
        if duration - prev_end > SILENCE_GAP:
            cuts.append((prev_end + PAD, duration))
    if remove_fillers:
        for w in ws:
            if clean_word(w["w"]) in FILLERS:
                cuts.append((w["s"], w["e"]))
    return subtract(duration, cuts)


def subtract(duration: float, cuts: list) -> list:
    cuts = sorted((max(0, a), min(duration, b)) for a, b in cuts if b > a)
    keep, pos = [], 0.0
    for a, b in cuts:
        if a > pos:
            keep.append((pos, a))
        pos = max(pos, b)
    if pos < duration:
        keep.append((pos, duration))
    return [(a, b) for a, b in keep if b - a >= 0.1] or [(0.0, duration)]


def kept_duration(segs) -> float:
    return sum(b - a for a, b in segs)


def remap_time(t: float, segs) -> float:
    """Clip time -> output time (clamped into removed regions)."""
    acc = 0.0
    for a, b in segs:
        if t < a:
            return acc
        if t <= b:
            return acc + (t - a)
        acc += b - a
    return acc


def remap_words(words: list, segs) -> list:
    out = []
    for w in words:
        mid = (w["s"] + w["e"]) / 2
        if not any(a <= mid <= b for a, b in segs):
            continue
        s, e = remap_time(w["s"], segs), remap_time(w["e"], segs)
        out.append({**w, "s": s, "e": max(e, s + 0.05)})
    return out


def is_identity(segs, duration) -> bool:
    return len(segs) == 1 and segs[0][0] <= 0.001 and segs[0][1] >= duration - 0.001


def select_expr(segs) -> str:
    return "+".join(f"between(t,{a:.3f},{b:.3f})" for a, b in segs)


def music_audio_graph(has_music: bool, music: dict, dur: float, normalize: bool,
                      voice_label="[a_in]", music_idx=1) -> str:
    """Filter graph text producing [aout]. Input voice in `voice_label`, music as input #music_idx."""
    parts = []
    if has_music:
        vol = float(music.get("volume", 0.15))
        fi, fo = float(music.get("fade_in", 0)), float(music.get("fade_out", 0))
        m = f"[{music_idx}:a]aresample=48000,aformat=channel_layouts=stereo,volume={vol:.3f}"
        if fi > 0:
            m += f",afade=t=in:st=0:d={fi:.2f}"
        if fo > 0:
            m += f",afade=t=out:st={max(0, dur - fo):.2f}:d={fo:.2f}"
        m += ",atrim=0:%.3f[mus]" % dur
        parts.append(m)
        if music.get("duck", True):
            parts.append(f"{voice_label}aformat=channel_layouts=stereo,asplit=2[v1][v2]")
            parts.append("[mus][v2]sidechaincompress=threshold=0.03:ratio=10:attack=20:release=400[mduck]")
            parts.append("[v1][mduck]amix=inputs=2:duration=first:normalize=0[mix]")
        else:
            parts.append(f"{voice_label}aformat=channel_layouts=stereo[v1]")
            parts.append("[v1][mus]amix=inputs=2:duration=first:normalize=0[mix]")
        last = "[mix]"
    else:
        last = voice_label
    parts.append(f"{last}" + ("loudnorm=I=-14:TP=-1.5:LRA=11," if normalize else "") +
                 "aresample=48000[aout]")
    return ";".join(parts)
