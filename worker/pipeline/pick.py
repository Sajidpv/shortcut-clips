"""Moment picker: sentences, snapping, LLM providers (Claude / Ollama), heuristic fallback."""
import json
import math
import re
import wave

import numpy as np

from . import seo as seomod

LENGTHS = {"15-30": (15, 30), "30-60": (30, 60), "60-90": (60, 90), "auto": (8, 90)}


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


SCHEMA_ITEM = {
    "type": "object",
    "properties": {
        "start": {"type": "number", "description": "clip start in seconds (a sentence start)"},
        "end": {"type": "number", "description": "clip end in seconds (a sentence end)"},
        "title": {"type": "string", "description": "max 60 chars"},
        "hook": {"type": "string", "description": "max 80 chars, on-screen text for the first 3 seconds"},
        "score": {"type": "number", "description": "virality 0-100"},
        "reason": {"type": "string"},
        "hashtags": {"type": "array", "items": {"type": "string"}},
        "description": {"type": "string"},
        "seo": seomod.SEO_SCHEMA,
    },
    "required": ["start", "end", "title", "hook", "score", "reason", "hashtags", "description", "seo"],
}
CLIPS_SCHEMA = {"type": "object", "properties": {"clips": {"type": "array", "items": SCHEMA_ITEM}},
                "required": ["clips"]}


def build_prompt(sents, n, min_len, max_len, trends=""):
    lines = "\n".join(f"[{s['s']:.1f}-{s['e']:.1f}] {s['text']}" for s in sents)
    return (f"You pick the {n} best moments from a video transcript to turn into standalone short-form vertical "
            f"videos (TikTok/Reels/Shorts). Each clip must be {min_len:.0f}-{max_len:.0f} seconds long, start at the "
            "beginning of a sentence and end at the end of a sentence (use the exact timestamps given), make sense "
            "without the rest of the video, open with a strong hook, and not overlap other picks. Score each 0-100 "
            "for virality (hook strength, emotion, surprise, clear payoff). title <= 60 chars; hook <= 80 chars; "
            "3-6 hashtags without spaces; a one-sentence description. " + seomod.SEO_INSTRUCTIONS +
            " Return them via the tool/JSON." + trends + f"\n\nTRANSCRIPT:\n{lines}")


def claude_pick(prompt, model, api_key):
    if not api_key:
        raise PickError("No Anthropic API key. Add ANTHROPIC_API_KEY in Settings to use Claude.")
    import anthropic
    client = anthropic.Anthropic(api_key=api_key)
    tool = {"name": "submit_clips", "description": "Submit the chosen clips.", "input_schema": CLIPS_SCHEMA}
    try:
        r = client.messages.create(model=model, max_tokens=8000, tools=[tool],
                                   tool_choice={"type": "tool", "name": "submit_clips"},
                                   messages=[{"role": "user", "content": prompt}])
    except anthropic.AuthenticationError:
        raise PickError("Anthropic rejected the API key. Check it in Settings.")
    except anthropic.APIError as e:
        raise PickError(f"Claude request failed: {e}")
    for b in r.content:
        if b.type == "tool_use":
            return b.input.get("clips", [])
    raise PickError("Claude returned no clips.")


def ollama_pick(prompt, model, base_url):
    import httpx
    try:
        r = httpx.post(f"{base_url}/api/chat", timeout=600, json={
            "model": model, "stream": False, "format": CLIPS_SCHEMA,
            "messages": [{"role": "user", "content": prompt}]})
        r.raise_for_status()
    except httpx.ConnectError:
        raise PickError(f"Ollama is not running at {base_url}. Install/start Ollama or switch provider to Claude in Settings.")
    except httpx.HTTPError as e:
        raise PickError(f"Ollama request failed ({e}). Is the model '{model}' pulled? Try: ollama pull {model}")
    try:
        return json.loads(r.json()["message"]["content"]).get("clips", [])
    except Exception:
        raise PickError("Ollama returned invalid JSON.")


HOOKY = re.compile(r"\b(never|secret|biggest|worst|best|why|how|mistake|truth|actually|crazy|insane|"
                   r"amazing|\d+)\b", re.I)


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


def pick_clips(words, duration, audio_path, options, cfg, api_key="", ollama_url="", progress_cb=None,
               video_title=""):
    """options: clip_length, max_clips, ai_provider. Returns list of clip dicts sorted by score."""
    sents = to_sentences(words)
    if not sents:
        raise PickError("No speech was detected in this video, so no clips could be picked.")
    min_len, max_len = LENGTHS.get(options.get("clip_length", "auto"), LENGTHS["auto"])
    max_len = min(max_len, duration)
    min_len = min(min_len, max(3.0, (sents[-1]["e"] - sents[0]["s"]) * 0.9), max_len)
    n = int(options.get("max_clips", 5))
    provider = options.get("ai_provider") or cfg.get("ai_provider", "claude")
    if provider == "heuristic":
        provider = "basic"
    profile = energy_profile(audio_path) if audio_path else None

    # windows of ~12 minutes with 1 minute overlap
    windows, i = [], 0
    while i < len(sents):
        j, t0 = i, sents[i]["s"]
        while j < len(sents) and sents[j]["s"] - t0 < 720:
            j += 1
        windows.append(sents[i:j])
        if j >= len(sents):
            break
        k = j
        while k > i + 1 and sents[j - 1]["e"] - sents[k - 1]["s"] < 60:
            k -= 1
        i = max(k, i + 1)
    raw = []
    sugg, sources = ([], [])
    if provider != "basic":
        sugg, sources = seomod.trend_context(video_title)
    trends = seomod.trend_prompt(sugg)
    for wi, win in enumerate(windows):
        if provider == "basic":
            got = heuristic_pick(win, n, min_len, max_len, profile)
        else:
            prompt = build_prompt(win, n, min_len, max_len, trends)
            if provider == "ollama":
                got = ollama_pick(prompt, cfg["ollama_model"], ollama_url)
            elif provider == "claude":
                got = claude_pick(prompt, cfg["claude_model"], api_key)
            else:
                raise PickError(f"Unknown AI provider '{provider}'.")
        raw += got
        if progress_cb:
            progress_cb((wi + 1) / len(windows))
    cands = []
    for c in raw:
        try:
            s, e = snap_range(float(c["start"]), float(c["end"]), sents, min_len, max_len)
        except (KeyError, TypeError, ValueError):
            continue
        if e - s < 2:
            continue
        llm = max(0.0, min(100.0, float(c.get("score", 50))))
        en = energy_score(profile, s, e)
        score = llm if provider == "basic" else 0.85 * llm + 0.15 * en
        tags = [("#" + t.lstrip("#").replace(" ", "")) for t in (c.get("hashtags") or [])][:6]
        title = str(c.get("title", ""))[:60]
        hook = str(c.get("hook", ""))[:80]
        if provider == "basic":
            sv = None
        else:
            sv = seomod.normalize_seo(c.get("seo"), title, hook, trend_sources=sources,
                                      kw_hint=[t.lstrip("#") for t in tags])
        cands.append({"seo": sv, "start": s, "end": e, "title": title,
                      "hook": hook, "score": round(score, 1),
                      "reason": str(c.get("reason", "")), "hashtags": tags,
                      "description": str(c.get("description", ""))})
    final = dedupe(cands)[:n]
    if provider == "basic":
        avoid = set()
        for rank, c in enumerate(final):
            text = " ".join(x["text"] for x in sents if x["s"] >= c["start"] - 0.01 and x["e"] <= c["end"] + 0.01)
            sv = seomod.basic_seo(c["title"], c["hook"], text, project_title=video_title, rank=rank, avoid=avoid)
            avoid.add(sv.pop("_topic").lower())
            c["seo"] = sv
            c["title"] = seomod.strip_tags(sv["titles"][sv["selected_title"]]["text"])[:80]
            c["hook"] = seomod.strip_tags(sv["titles"][1]["text"])[:80]
    return final


def regenerate_seo(clip_title, hook, transcript_text, tone, language, provider, cfg, api_key, ollama_url, trend_fetch=None,
                    project_title=""):
    """Regenerate only the seo object for one clip. Raises PickError on provider problems."""
    if provider in ("basic", "heuristic"):
        out = seomod.basic_seo(clip_title, hook, transcript_text, trend_fetch, project_title=project_title)
        out.pop("_topic", None)
        return out
    sugg, sources = seomod.trend_context(clip_title, hook, fetch=trend_fetch)
    prompt = (f"Write SEO metadata for a short-form video clip.\nTitle: {clip_title}\nHook: {hook}\n"
              f"Tone: {tone or 'neutral'}. Language: {language or 'same as the transcript'}.\n"
              f"{seomod.SEO_INSTRUCTIONS}{seomod.trend_prompt(sugg)}\n\nCLIP TRANSCRIPT:\n{transcript_text[:6000]}")
    if provider == "ollama":
        import httpx
        try:
            r = httpx.post(f"{ollama_url}/api/chat", timeout=600, json={
                "model": cfg["ollama_model"], "stream": False, "format": seomod.SEO_SCHEMA,
                "messages": [{"role": "user", "content": prompt}]})
            r.raise_for_status()
            raw = json.loads(r.json()["message"]["content"])
        except httpx.ConnectError:
            raise PickError(f"Ollama is not running at {ollama_url}. Install/start Ollama or switch to Claude.")
        except Exception as e:
            raise PickError(f"Ollama SEO request failed: {e}")
    else:
        if not api_key:
            raise PickError("No Anthropic API key. Add ANTHROPIC_API_KEY in Settings to use Claude.")
        import anthropic
        try:
            r = anthropic.Anthropic(api_key=api_key).messages.create(
                model=cfg["claude_model"], max_tokens=4000,
                tools=[{"name": "submit_seo", "description": "Submit SEO metadata.", "input_schema": seomod.SEO_SCHEMA}],
                tool_choice={"type": "tool", "name": "submit_seo"}, messages=[{"role": "user", "content": prompt}])
        except anthropic.APIError as e:
            raise PickError(f"Claude request failed: {e}")
        raw = next((b.input for b in r.content if b.type == "tool_use"), None)
        if raw is None:
            raise PickError("Claude returned no SEO data.")
    return seomod.normalize_seo(raw, clip_title, hook, trend_sources=sources)
