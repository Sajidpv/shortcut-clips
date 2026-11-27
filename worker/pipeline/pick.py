"""Moment picker: sentences, snapping, LLM providers (Claude / Ollama), heuristic fallback."""
import json
import math
import re
import wave

import numpy as np

from . import providers
from . import seo as seomod

LENGTHS = {"15-30": (15, 30), "30-60": (30, 60), "60-90": (60, 90), "auto": (20, 60)}


class PickError(Exception):
    pass


def to_sentences(words: list) -> list:
    out, cur = [], []
    for w in words:
        if cur and (w["s"] - cur[-1]["e"] > 0.8 or len(cur) >= 30):
            out.append(cur)
            cur = []
        cur.append(w)
        if re.search(r"[.!?]['\")]?$", w["w"]):
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return [{"s": c[0]["s"], "e": c[-1]["e"], "text": " ".join(x["w"] for x in c)} for c in out]


def energy_profile(wav_path, hop=1.0):
    """Per-second RMS, returned as percentile ranks 0..1."""
    try:
        with wave.open(str(wav_path)) as w:
            sr, n = w.getframerate(), w.getnframes()
            data = np.frombuffer(w.readframes(n), dtype=np.int16).astype(np.float32) / 32768
    except Exception:
        return None
    step = int(sr * hop)
    if step == 0 or len(data) < step:
        return None
    k = len(data) // step
    rms = np.sqrt((data[: k * step].reshape(k, step) ** 2).mean(axis=1))
    order = rms.argsort().argsort()
    return order / max(1, k - 1)


def energy_score(profile, s, e) -> float:
    if profile is None:
        return 50.0
    a, b = int(s), max(int(s) + 1, int(math.ceil(e)))
    seg = profile[a:b]
    return float(seg.mean() * 100) if len(seg) else 50.0


def snap_range(start, end, sents, min_len, max_len):
    """Snap [start,end] to sentence boundaries and enforce the length range."""
    if not sents:
        return start, end
    si = min(range(len(sents)), key=lambda i: abs(sents[i]["s"] - start))
    ei = min(range(si, len(sents)), key=lambda i: abs(sents[i]["e"] - end)) if si < len(sents) else si
    s = sents[si]["s"]
    while ei > si and sents[ei]["e"] - s > max_len:
        ei -= 1
    while sents[ei]["e"] - s < min_len and ei + 1 < len(sents) and sents[ei + 1]["e"] - s <= max_len:
        ei += 1
    return s, sents[ei]["e"]


def overlap_frac(a, b):
    o = min(a[1], b[1]) - max(a[0], b[0])
    return max(0.0, o) / max(1e-6, min(a[1] - a[0], b[1] - b[0]))


def dedupe(cands, max_overlap=0.3):
    out = []
    for c in sorted(cands, key=lambda c: -c["score"]):
        if all(overlap_frac((c["start"], c["end"]), (o["start"], o["end"])) <= max_overlap for o in out):
            out.append(c)
    return out


HOOKY = re.compile(r"\b(never|secret|biggest|worst|best|why|how|mistake|truth|actually|crazy|insane|"
                   r"amazing|\d+)\b", re.I)


MIN_WORDS_PER_CLIP = 40
MIN_WINDOW_WORDS = 40  # a 12-minute window with fewer words than this skips the LLM pick


def is_sparse(words, n, duration=0.0) -> bool:
    """Too little speech for an LLM to find moments (gameplay, music, silence)."""
    if len(words) < MIN_WORDS_PER_CLIP * max(1, n):
        return True
    return duration > 300 and len(words) / (duration / 60.0) < 25


def scene_profile(video_path, duration):
    """Per-second scene-change density (percentile ranks 0..1) via ffmpeg keyframe-only scene detection."""
    import subprocess
    from .. import paths
    try:
        r = subprocess.run([paths.FFMPEG, "-hide_banner", "-skip_frame", "nokey", "-i", str(video_path), "-an",
                            "-vf", "scale=160:-2,select='gt(scene,0.2)',showinfo", "-f", "null", "-"],
                           capture_output=True, text=True, timeout=600)
    except Exception:
        return None
    times = [float(m) for m in re.findall(r"pts_time:([\d.]+)", r.stderr)]
    n = int(math.ceil(duration)) + 1
    if not times or n < 2:
        return None
    cnt = np.zeros(n)
    for t in times:
        if t < n:
            cnt[int(t)] += 1
    k = np.convolve(cnt, np.ones(10) / 10, mode="same")  # ~10 s smoothing
    order = k.argsort().argsort()
    return order / max(1, n - 1)


def sparse_pick(duration, sents, n, min_len, max_len, profile, scene):
    """Time-grid windows scored by audio energy (60%) + scene-change density (40%); a little credit for speech."""
    L = max(min_len, min(max_len, (min_len + max_len) / 2))
    L = min(L, duration)
    cands, t = [], 0.0
    while t + min(L, duration) <= duration + 1e-6:
        s, e = t, min(duration, t + L)
        en = energy_score(profile, s, e)
        sc = (0.6 * en + 0.4 * scene_score(scene, s, e)) if scene is not None else en
        spoken = sum(1 for x in sents if x["s"] >= s and x["e"] <= e)
        sc = min(100.0, sc + min(10, 2 * spoken))
        # snap to sentence boundaries only when one is close
        near_s = [x["s"] for x in sents if abs(x["s"] - s) <= 3]
        near_e = [x["e"] for x in sents if abs(x["e"] - e) <= 3]
        if near_s:
            s = min(near_s, key=lambda v: abs(v - s))
        if near_e:
            e = min(near_e, key=lambda v: abs(v - e))
        if e - s >= min(min_len, duration) * 0.8:
            cands.append({"start": s, "end": e, "title": "", "hook": "", "score": round(sc, 1),
                          "reason": "Little speech in this video, so this moment was chosen by audio energy and "
                                    "scene changes.", "hashtags": [], "description": ""})
        t += max(5.0, L / 4)
    return cands


def scene_score(scene, s, e):
    if scene is None:
        return 50.0
    seg = scene[int(s):max(int(s) + 1, int(math.ceil(e)))]
    return float(seg.mean() * 100) if len(seg) else 50.0


def heuristic_pick(sents, n, min_len, max_len, profile):
    """Basic (no AI) picker: windows of sentences scored on energy + hook words + questions."""
    cands = []
    for i in range(len(sents)):
        j = i
        while j < len(sents) and sents[j]["e"] - sents[i]["s"] < min_len:
            j += 1
        if j >= len(sents):
            j = len(sents) - 1
        if sents[j]["e"] - sents[i]["s"] > max_len:
            continue
        text = " ".join(s["text"] for s in sents[i:j + 1])
        sc = 0.6 * energy_score(profile, sents[i]["s"], sents[j]["e"]) + \
            min(25, 5 * len(HOOKY.findall(text))) + (8 if "?" in sents[i]["text"] else 0)
        first = sents[i]["text"]
        cands.append({"start": sents[i]["s"], "end": sents[j]["e"], "title": first[:60],
                      "hook": first[:80], "score": min(100, sc),
                      "reason": "Basic mode (no AI): audio energy + hook words.",
                      "hashtags": ["#shorts", "#viral", "#fyp"], "description": first[:150]})
    return cands


# ------------------------------------------------------------------ LLM calls
PICK_ITEM = {"type": "object", "properties": {
    "start": {"type": "number"}, "end": {"type": "number"}, "score": {"type": "number"},
    "reason": {"type": "string"}, "topic": {"type": "string"}},
    "required": ["start", "end", "score", "reason", "topic"]}
PICK_SCHEMA = {"type": "object", "properties": {"clips": {"type": "array", "items": PICK_ITEM}},
               "required": ["clips"]}
LLM_TIMEOUT = 180


class LlmSoftError(Exception):
    """Timeout / server hiccup / bad JSON: the caller falls back to the heuristic for this call."""


def context_block(title="", meta=None) -> str:
    meta = meta or {}
    parts = []
    if title:
        parts.append(f"Video title: {title}")
    if meta.get("channel"):
        parts.append(f"Channel: {meta['channel']}")
    if meta.get("categories"):
        parts.append("Categories: " + ", ".join(map(str, meta["categories"][:4])))
    if meta.get("tags"):
        parts.append("Tags: " + ", ".join(map(str, meta["tags"][:15])))
    if meta.get("description"):
        parts.append("Description: " + str(meta["description"])[:500].replace("\n", " "))
    return "\n".join(parts)


def build_prompt(sents, n, min_len, max_len, trends="", ctx=""):
    lines = "\n".join(f"[{s['s']:.1f}-{s['e']:.1f}] {s['text']}" for s in sents)
    return (f"Pick up to {n} moments from this video transcript for standalone short vertical videos. "
            f"EVERY clip must be between {min_len:.0f} and {max_len:.0f} seconds long (end minus start; never "
            f"shorter than {min_len:.0f} s). Start at a sentence start and end at a sentence end, use the exact "
            "timestamps, no overlaps, make sense without the rest of the video, strong hook. For each give start, "
            "end, score 0-100 (virality), a one-sentence reason and a 2-4 word topic. Keep it short.\n\n"
            f"{ctx}\n\nTRANSCRIPT:\n{lines}")


_EXPECTED = {"pick": 350.0, "seo": 800.0}  # running average of output tokens per call kind


class TokenMeter:
    """Counts streamed tokens and reports (fraction, 'N tokens · R tok/s') about 3x per second."""

    def __init__(self, kind, cap, prog):
        import time
        self.kind, self.cap, self.prog, self.n = kind, cap, prog, 0
        self.t0 = self.last = time.time()
        self.expected = max(50.0, min(float(cap), _EXPECTED.get(kind, 400.0)))

    def add(self, k=1.0):
        import time
        self.n += k
        now = time.time()
        if self.prog and now - self.last >= 0.3:
            self.last = now
            rate = self.n / max(now - self.t0, 0.1)
            self.prog(min(0.95, self.n / self.expected), f"{int(self.n)} tokens · {rate:.0f} tok/s")

    def done(self):
        _EXPECTED[self.kind] = 0.5 * _EXPECTED.get(self.kind, self.n) + 0.5 * max(self.n, 1)
        if self.prog:
            self.prog(1.0, f"{int(self.n)} tokens")


def claude_json(prompt, model, api_key, schema, name="submit", max_tokens=1500, timeout=LLM_TIMEOUT, prog=None,
                kind="pick"):
    if not api_key:
        raise PickError("No Anthropic API key. Add ANTHROPIC_API_KEY in Settings to use Claude.")
    import anthropic
    client = anthropic.Anthropic(api_key=api_key, timeout=timeout)
    tool = {"name": name, "description": "Submit the result.", "input_schema": schema}
    meter = TokenMeter(kind, max_tokens, prog)
    try:
        with client.messages.stream(model=model, max_tokens=max_tokens, tools=[tool],
                                    tool_choice={"type": "tool", "name": name},
                                    messages=[{"role": "user", "content": prompt}]) as stream:
            for ev in stream:
                if getattr(ev, "type", "") == "input_json":
                    meter.add(max(1, len(getattr(ev, "partial_json", "") or "") / 4))
            r = stream.get_final_message()
    except anthropic.AuthenticationError:
        raise PickError("Anthropic rejected the API key. Check it in Settings.")
    except (anthropic.APITimeoutError, anthropic.RateLimitError, anthropic.InternalServerError) as e:
        raise LlmSoftError(str(e))
    except anthropic.APIError as e:
        raise PickError(f"Claude request failed: {e}")
    meter.done()
    for b in r.content:
        if b.type == "tool_use":
            return b.input
    raise LlmSoftError("Claude returned no data.")


def ollama_json(prompt, model, base_url, schema, num_predict=700, keep_alive="10m", timeout=LLM_TIMEOUT, prog=None,
                kind="pick"):
    import time
    import httpx
    meter = TokenMeter(kind, num_predict, prog)
    deadline = time.time() + timeout
    text = []
    try:
        with httpx.stream("POST", f"{base_url}/api/chat", timeout=httpx.Timeout(15, read=60), json={
                "model": model, "stream": True, "format": schema, "keep_alive": keep_alive,
                "options": {"num_ctx": 8192, "temperature": 0.3, "num_predict": num_predict},
                "messages": [{"role": "user", "content": prompt}]}) as r:
            if r.status_code == 404:
                raise PickError(f"Ollama doesn't have the model '{model}'. Try: ollama pull {model}")
            if r.status_code >= 400:
                raise LlmSoftError(f"Ollama error {r.status_code}")
            for line in r.iter_lines():
                if time.time() > deadline:
                    raise LlmSoftError(f"Ollama timed out after {timeout}s")
                if not line:
                    continue
                m = json.loads(line)
                if m.get("error"):
                    raise LlmSoftError(str(m["error"])[:200])
                piece = (m.get("message") or {}).get("content", "")
                if piece:
                    text.append(piece)
                    meter.add(1)
                if m.get("done"):
                    if m.get("eval_count"):
                        meter.n = m["eval_count"]
                    break
    except httpx.ConnectError:
        raise PickError(f"Ollama is not running at {base_url}. Start Ollama or switch provider in Settings.")
    except httpx.TimeoutException:
        raise LlmSoftError(f"Ollama timed out after {timeout}s")
    except httpx.HTTPError as e:
        raise LlmSoftError(str(e))
    meter.done()
    try:
        return json.loads("".join(text))
    except Exception:
        raise LlmSoftError("Ollama returned invalid JSON.")


def claude_pick(prompt, model, api_key, prog=None):
    return claude_json(prompt, model, api_key, PICK_SCHEMA, "submit_clips", 1500, prog=prog).get("clips", [])


def ollama_pick(prompt, model, base_url, keep_alive="10m", prog=None):
    return ollama_json(prompt, model, base_url, PICK_SCHEMA, 700, keep_alive, prog=prog).get("clips", [])


def seo_prompt(title, hook, transcript_text, tone, language, ctx, trends, topic=""):
    return (f"Write SEO metadata for a short-form video clip taken from a longer video.\n{ctx}\n"
            f"Clip topic: {topic or title}\nClip transcript (may be sparse): {transcript_text[:2500] or '(little speech)'}\n"
            f"Tone: {tone or 'neutral'}. Language: {language or 'same as the transcript'}.\n"
            f"{seomod.SEO_INSTRUCTIONS} Titles must describe THIS moment from the clip transcript above; they must NOT repeat, contain or start with the video title. Hashtags and keywords must relate to the video title/tags above.{trends}")


def generic_pick(provider, prompt, cfg, prog=None):
    return providers.llm_json(provider, prompt, PICK_SCHEMA, cfg, "pick", 1500, prog).get("clips", [])


def llm_seo(provider, prompt, cfg, api_key, ollama_url, prog=None):
    if provider in ("claude_code", "openai", "gemini"):
        return providers.llm_json(provider, prompt, seomod.SEO_SCHEMA, cfg, "seo", 3000, prog)
    if provider == "ollama":
        return ollama_json(prompt, cfg["ollama_model"], ollama_url, seomod.SEO_SCHEMA, 1400,
                           cfg.get("ollama_keep_alive", "10m"), prog=prog, kind="seo")
    return claude_json(prompt, cfg["claude_model"], api_key, seomod.SEO_SCHEMA, "submit_seo", 3000, prog=prog,
                       kind="seo")


# ------------------------------------------------------------------ length handling
def expand_range(s, e, sents, profile, min_len, max_len, duration):
    """Grow [s,e] to at least min_len: sentence boundaries when speech is nearby, otherwise towards the louder
    side (audio energy). Shrinks to max_len from the end."""
    min_len = min(min_len, duration)
    if e - s > max_len:
        e = s + max_len
    need = min_len - (e - s)
    if need > 1e-6:
        before = energy_score(profile, max(0, s - need), s) if profile is not None else 50.0
        after = energy_score(profile, e, min(duration, e + need)) if profile is not None else 50.0
        share_back = 0.5 if before + after <= 0 else max(0.25, min(0.75, after / (before + after)))
        s2 = max(0.0, s - need * (1 - share_back))
        e2 = min(duration, e + need * share_back)
        # one side clamped by the video edge: give the remainder to the other side
        short = min_len - (e2 - s2)
        if short > 1e-6:
            if s2 <= 0:
                e2 = min(duration, e2 + short)
            else:
                s2 = max(0.0, s2 - short)
        s, e = s2, e2
        # snap to a nearby sentence boundary when that keeps the length legal
        for cand in sorted((x["s"] for x in sents if abs(x["s"] - s) <= 2.5), key=lambda v: abs(v - s)):
            if min_len <= e - cand <= max_len:
                s = cand
                break
        for cand in sorted((x["e"] for x in sents if abs(x["e"] - e) <= 2.5), key=lambda v: abs(v - e)):
            if min_len <= cand - s <= max_len:
                e = cand
                break
    return max(0.0, s), min(duration, e)


def merge_neighbours(cands, gap=5.0, max_len=60.0):
    """Merge clips that touch or are closer than `gap` seconds when the union still fits max_len; otherwise
    keep only the higher-scored one (so no two output clips touch)."""
    out = []
    for c in sorted(cands, key=lambda c: c["start"]):
        if out and c["start"] - out[-1]["end"] < gap:
            p = out[-1]
            if max(c["end"], p["end"]) - min(c["start"], p["start"]) <= max_len:
                p["start"], p["end"] = min(p["start"], c["start"]), max(p["end"], c["end"])
                if c["score"] > p["score"]:
                    p.update({k: c[k] for k in c if k not in ("start", "end")})
            elif c["score"] > p["score"]:
                out[-1] = c
            continue
        out.append(dict(c))
    return out


def finalize_candidates(raw, sents, profile, min_len, max_len, duration, provider, n, notes_by_idx=None):
    cands = []
    for c in raw:
        try:
            s, e = float(c["start"]), float(c["end"])
        except (KeyError, TypeError, ValueError):
            continue
        near = sents and any(abs(x["s"] - s) <= 3 for x in sents) and any(abs(x["e"] - e) <= 3 for x in sents)
        if near and (e - s) >= 2:
            s, e = snap_range(s, e, sents, min(min_len, duration), max_len)
        s, e = expand_range(s, e, sents, profile, min_len, max_len, duration)
        if e - s < 2:
            continue
        llm = max(0.0, min(100.0, float(c.get("score", 50) or 50)))
        en = energy_score(profile, s, e)
        score = 0.85 * llm + 0.15 * en if (provider != "basic" and c.get("source") == "llm") else llm
        cands.append({"start": s, "end": e, "score": round(score, 1), "reason": str(c.get("reason", "")),
                      "topic": str(c.get("topic", "")), "title": str(c.get("title", "")), "source": c.get("source", ""),
                      "hook": str(c.get("hook", "")), "hashtags": [], "description": ""})
    cands = merge_neighbours(dedupe(cands), 5.0, max_len)  # drop heavy overlaps first, then merge close neighbours
    out = dedupe(cands)[:n]
    # merging can leave a clip short again: enforce the minimum one last time
    for c in out:
        c["start"], c["end"] = expand_range(c["start"], c["end"], sents, profile, min_len, max_len, duration)
    return sorted(out, key=lambda c: -c["score"])


# ------------------------------------------------------------------ main entry
def pick_clips(words, duration, audio_path, options, cfg, api_key="", ollama_url="", progress_cb=None,
               video_title="", video_path=None, video_meta=None, seo_fetch=None):
    """options: clip_length, max_clips, ai_provider. progress_cb(fraction, step_text).
    Returns clips sorted by score, each with title/hook/seo."""
    from concurrent.futures import ThreadPoolExecutor
    cb = progress_cb or (lambda f, t=None: None)
    meta = video_meta or {}
    sents = to_sentences(words)
    n = int(options.get("max_clips", 5))
    have_media = bool(audio_path or video_path)
    low_speech = is_sparse(words, n, duration) and have_media
    if not sents and not have_media:
        raise PickError("No speech was detected in this video, so no clips could be picked.")
    min_len, max_len = LENGTHS.get(options.get("clip_length", "auto"), LENGTHS["auto"])
    max_len = min(max_len, duration)
    min_len = min(min_len, max_len)
    provider = providers.canon(options.get("ai_provider") or cfg.get("ai_provider", "claude_api"))
    profile = energy_profile(audio_path) if audio_path else None
    cb(0.0, "Scanning…")
    llm = provider in providers.LLM
    notes = []

    # --- pick pass: ~12 minute time windows (1 minute overlap); only windows with almost no words skip the LLM
    wins, t0 = [], 0.0
    while t0 < max(duration, 1.0):
        wins.append((t0, min(duration, t0 + 720.0)))
        if t0 + 720.0 >= duration:
            break
        t0 += 660.0

    def win_sents(w):
        return [x for x in sents if x["s"] >= w[0] - 0.01 and x["e"] <= w[1] + 0.01]

    sparse_win = [have_media and sum(len(x["text"].split()) for x in win_sents(w)) < MIN_WINDOW_WORDS for w in wins]
    energy_all = []
    if have_media and (low_speech or any(sparse_win) or not sents):
        scene = scene_profile(video_path, duration) if video_path else None
        energy_all = sparse_pick(duration, sents, n, min_len, max_len, profile, scene)
        for c in energy_all:
            c["source"] = "energy"
    raw, sugg, sources = [], [], []
    ctx = context_block(video_title, meta)
    if llm and not all(sparse_win):
        sugg, sources = seomod.trend_context(seomod.anchor_phrase(video_title, meta) or video_title, video_title,
                                             fetch=seo_fetch)
    trends = seomod.trend_prompt(sugg)
    for wi, (w, sp) in enumerate(zip(wins, sparse_win)):
        label = f"Scanning part {wi + 1} of {len(wins)}…"
        lo, span = 0.66 * wi / len(wins), 0.66 / len(wins)
        cb(lo, label)
        live = lambda f, txt, lo=lo, span=span, label=label: cb(lo + span * f, f"{label.rstrip('…')} · {txt}")
        ws = win_sents(w)
        if sp:
            got = [c for c in energy_all if c["start"] >= w[0] - 1 and c["end"] <= w[1] + 1]
        elif not llm:
            got = [dict(c, source="heuristic") for c in heuristic_pick(ws, n, min_len, max_len, profile)]
        else:
            prompt = build_prompt(ws, n, min_len, max_len, trends, ctx)
            try:
                if provider == "ollama":
                    got = ollama_pick(prompt, cfg["ollama_model"], ollama_url, cfg.get("ollama_keep_alive", "10m"), live)
                elif provider == "claude_api":
                    got = claude_pick(prompt, cfg["claude_model"], api_key, live)
                else:
                    got = generic_pick(provider, prompt, cfg, live)
                got = [dict(c, source="llm") for c in got]
            except LlmSoftError as e:
                notes.append(f"part {wi + 1}: {e}")
                cb(0.66 * (wi + 1) / len(wins), f"{label} ({provider} failed, used Basic for this part)")
                got = [dict(c, source="heuristic", reason=c["reason"] + " (Basic fallback: AI call failed.)")
                       for c in heuristic_pick(ws, n, min_len, max_len, profile)]
        raw += got
    if low_speech or not sents:  # low-speech video: energy/scene candidates compete with the dialogue picks
        raw += [c for c in energy_all if c not in raw]
    # agreement boost: a speech pick that sits on a loud / busy stretch ranks higher
    for c in raw:
        if c.get("source") in ("llm", "heuristic"):
            for e in energy_all:
                if e["score"] >= 55 and overlap_frac((c["start"], c["end"]), (e["start"], e["end"])) > 0.3:
                    c["score"] = min(100, float(c.get("score", 50) or 50) + 8)
                    break
    final = finalize_candidates(raw, sents, profile, min_len, max_len, duration, provider, n)
    if not final:
        raise PickError("No usable clips were found in this video.")

    # --- SEO pass: only for the kept clips, always from the clip's own transcript
    anchors = seomod.context_tags(video_title, meta)
    generic = seomod.generic_tags(meta)
    sugg2, src2 = ([], [])
    if llm:
        sugg2, src2 = (sugg, sources) if sugg else seomod.trend_context(
            seomod.anchor_phrase(video_title, meta) or video_title, fetch=seo_fetch)
    trend_txt = seomod.trend_prompt(sugg2)
    done = [0]
    avoid = set()

    def clip_text(c):
        return " ".join(x["text"] for x in sents if x["s"] >= c["start"] - 0.01 and x["e"] <= c["end"] + 0.01)

    def ts(c):
        return f"{int(c['start'] // 60)}:{int(c['start'] % 60):02d}"

    def basic_for(rank, c):
        sv = seomod.basic_seo(c["topic"] or "", c["hook"], clip_text(c), project_title=video_title, rank=rank,
                              avoid=set(avoid), meta=meta, fetch=seo_fetch, ts=ts(c))
        sv.pop("_topic", None)
        return sv

    def seo_one(rank, c):
        text = clip_text(c)
        speech = text.strip() or (f"(no speech) Gameplay moment at {ts(c)}, high action / loud audio. "
                                  f"This is clip number {rank + 1} of {len(final)}; describe what is likely "
                                  "happening in a different way from the other clips.")
        if llm:
            try:
                def ask(extra=""):
                    return llm_seo(provider, seo_prompt(video_title, c["hook"], speech, "neutral", None, ctx,
                                                        trend_txt, c["topic"]) + extra, cfg, api_key, ollama_url,
                                   seo_prog(rank) if provider == "ollama" else None)

                def norm(r):
                    return seomod.normalize_seo(r, c["topic"] or f"Moment at {ts(c)}", c["hook"],
                                                trend_sources=src2, anchors=anchors, generic=generic, selected=1)
                sv = norm(ask())
                if seomod.bad_titles(sv, video_title):
                    sv = norm(ask("\nYour previous titles repeated the video title. Write 5 NEW titles about this "
                                  "specific moment; none may start with or contain the video title."))
                bad = seomod.bad_titles(sv, video_title)
                if bad:  # replace what is still bad with the basic template titles for this clip
                    bv = basic_for(rank, c)
                    for k in bad:
                        sv["titles"][k] = bv["titles"][k]
                return sv, None
            except LlmSoftError as e:
                notes.append(f"seo {rank + 1}: {e}")
                return basic_for(rank, c), f"clip {rank + 1}: {provider} failed, used Basic SEO"
        return basic_for(rank, c), None

    total = len(final)

    def seo_prog(rank):
        return lambda f, txt: cb(0.66 + 0.34 * (rank + f) / total,
                                 f"Writing titles & SEO {rank + 1} of {total} · {txt}")

    if provider in ("claude_api", "openai", "gemini"):
        with ThreadPoolExecutor(max_workers=4) as ex:
            futs = [ex.submit(seo_one, r, c) for r, c in enumerate(final)]
            for r, f in enumerate(futs):
                sv, note = f.result()
                final[r]["seo"] = sv
                done[0] += 1
                cb(0.66 + 0.34 * done[0] / total, f"Writing titles & SEO {done[0]} of {total}…")
    else:
        for r, c in enumerate(final):
            cb(0.66 + 0.34 * r / total, f"Writing titles & SEO {r + 1} of {total}…")
            sv, note = seo_one(r, c)
            c["seo"] = sv
            avoid.add((c.get("topic") or "").lower())
    used_titles = set()
    for r, c in enumerate(final):
        sv = c["seo"]
        sv["selected_title"] = 1  # default: the hook style
        order = [1, 0, 2, 3, 4]
        for k in order:
            if seomod.strip_tags(sv["titles"][k]["text"]).lower() not in used_titles:
                sv["selected_title"] = k  # no two clips of a project share a title
                break
        used_titles.add(seomod.strip_tags(sv["titles"][sv["selected_title"]]["text"]).lower())
        c["title"] = seomod.clean_title(sv["titles"][sv["selected_title"]]["text"])[:80]
        c["hook"] = seomod.clean_title(sv["titles"][0]["text"])[:80]
        c["hashtags"] = sv["hashtags"][:6]
        c["description"] = sv["description"].split("\n\n")[0][:300]
        if not c["reason"] or c.get("source") == "energy":
            c["reason"] = ("Chosen by audio energy and scene changes; " + (c["reason"] or "")).strip(" ;") \
                if c.get("source") == "energy" else "Picked by audio energy and speech boundaries (Basic mode)."
    if notes:
        cb(1.0, "Done (some AI calls fell back to Basic)")
    return final


def regenerate_seo(clip_title, hook, transcript_text, tone, language, provider, cfg, api_key, ollama_url,
                   trend_fetch=None, project_title="", video_meta=None):
    """Regenerate only the seo object for one clip. Raises PickError on provider problems."""
    meta = video_meta or {}
    anchors = seomod.context_tags(project_title, meta)
    generic = seomod.generic_tags(meta)
    provider = providers.canon(provider)
    if provider == "basic":
        out = seomod.basic_seo(clip_title, hook, transcript_text, trend_fetch, project_title=project_title, meta=meta)
        out.pop("_topic", None)
        return out
    seeds = [seomod.anchor_phrase(project_title, meta) or project_title, clip_title, hook]
    sugg, sources = seomod.trend_context(*seeds, fetch=trend_fetch)
    prompt = seo_prompt(project_title or clip_title, hook, transcript_text, tone, language,
                        context_block(project_title, meta), seomod.trend_prompt(sugg), clip_title)
    try:
        raw = llm_seo(provider, prompt, cfg, api_key, ollama_url)
    except LlmSoftError as e:
        raise PickError(f"{provider} SEO request failed: {e}")
    return seomod.normalize_seo(raw, clip_title, hook, trend_sources=sources, anchors=anchors, generic=generic)
