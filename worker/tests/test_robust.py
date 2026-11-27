import json
import numpy as np
from worker import settings
from worker.pipeline import download as dl, pick


def test_progress_from_hook_fallbacks():
    f, t = dl.progress_from_hook({"status": "downloading", "downloaded_bytes": 412e6, "total_bytes": 936e6,
                                  "speed": 7.8e6, "eta": 70})
    assert abs(f - 0.44) < 0.01 and "412 MB of 936 MB" in t and "7.8 MB/s" in t and "1:10 left" in t
    f, t = dl.progress_from_hook({"status": "downloading", "downloaded_bytes": 100e6, "total_bytes_estimate": 400e6,
                                  "speed": 5e6})
    assert abs(f - 0.25) < 1e-6 and "left" in t
    f, t = dl.progress_from_hook({"status": "downloading", "downloaded_bytes": 50e6, "fragment_index": 30,
                                  "fragment_count": 120, "speed": 2e6})
    assert abs(f - 0.25) < 1e-6 and "of 200 MB" in t  # total extrapolated from fragments
    f, _ = dl.progress_from_hook({"status": "finished", "downloaded_bytes": 5})
    assert f == 1.0


def test_hook_accumulates_two_streams_and_cancels():
    got = []
    h = dl._make_hook(lambda f, t: got.append(f), lambda: False)
    h({"status": "downloading", "filename": "a", "downloaded_bytes": 50, "total_bytes": 100})
    h({"status": "downloading", "filename": "b", "downloaded_bytes": 10, "total_bytes": 100})
    assert abs(got[-1] - 0.3) < 1e-6
    import pytest
    with pytest.raises(dl.Cancelled):
        dl._make_hook(None, lambda: True)({"status": "downloading"})


def test_ollama_model_match():
    m = settings.model_matches
    assert m("qwen2.5:7b", "qwen2.5:7b") and m("llama3:latest", "llama3") and m("qwen2.5:7b-instruct-q4_K_M", "qwen2.5:7b")
    assert not m("qwen2.5:3b", "qwen2.5:7b") and not m("llama3.1:8b", "qwen2.5:7b")


def test_ollama_status_and_providers(monkeypatch):
    monkeypatch.setattr(settings, "ollama_tags", lambda: [])
    st = settings.ollama_status("qwen2.5:7b")
    assert st["up"] and not st["ready"] and "ollama" not in settings.providers_available()
    monkeypatch.setattr(settings, "ollama_tags", lambda: [{"name": "qwen2.5:7b"}])
    assert settings.ollama_status("qwen2.5:7b")["ready"]
    monkeypatch.setattr(settings, "ollama_tags", lambda: None)
    assert not settings.ollama_status()["up"]


def test_sparse_transcript_skips_llm_and_returns_clips(monkeypatch):
    called = []
    monkeypatch.setattr(pick, "claude_pick", lambda *a, **k: called.append(1) or [])
    monkeypatch.setattr(pick, "llm_seo", lambda *a, **k: (_ for _ in ()).throw(pick.LlmSoftError("offline")))
    words = [{"i": i, "w": "word", "s": i * 20.0, "e": i * 20.0 + 0.3} for i in range(15)]  # 15 words in 5 min
    prof = np.zeros(300)
    prof[100:160] = 1.0  # loud stretch
    monkeypatch.setattr(pick, "energy_profile", lambda p: prof)
    res = pick.pick_clips(words, 300.0, "x.wav", {"ai_provider": "claude", "max_clips": 3, "clip_length": "30-60"},
                          {"claude_model": "m"}, api_key="k", video_title="GTA Online Gameplay Highlights")
    assert not called and len(res) >= 1
    assert 80 <= res[0]["start"] <= 180  # picked the loud part
    assert all(c["end"] - c["start"] >= 24 for c in res)
    assert "energy" in res[0]["reason"] or "audio" in res[0]["reason"].lower()
    assert res[0]["seo"]["titles"] and "#" not in res[0]["title"]


def test_no_words_at_all_still_picks_with_audio(monkeypatch):
    monkeypatch.setattr(pick, "energy_profile", lambda p: np.linspace(0, 1, 120))
    res = pick.pick_clips([], 120.0, "x.wav", {"ai_provider": "basic", "max_clips": 2, "clip_length": "15-30"}, {},
                          video_title="Some Game")
    assert res


def _words(n_per_min=120, minutes=12):
    out, t = [], 0.0
    for i in range(n_per_min * minutes):
        out.append({"i": i, "w": "word." if i % 12 == 11 else "word", "s": t, "e": t + 0.3})
        t += 60.0 / n_per_min
    return out


def test_clip_lengths_enforced_and_no_touching(monkeypatch):
    words = _words()
    monkeypatch.setattr(pick, "energy_profile", lambda p: np.random.default_rng(1).random(720))
    # LLM returns short, touching clips (like the GTA run)
    bad = [{"start": 100, "end": 108, "score": 90, "reason": "r", "topic": "a"},
           {"start": 108, "end": 116, "score": 80, "reason": "r", "topic": "b"},
           {"start": 300, "end": 306, "score": 70, "reason": "r", "topic": "c"}]
    monkeypatch.setattr(pick, "ollama_pick", lambda *a, **k: bad)
    monkeypatch.setattr(pick, "llm_seo", lambda *a, **k: {})
    res = pick.pick_clips(words, 720.0, "x.wav", {"ai_provider": "ollama", "max_clips": 5, "clip_length": "30-60"},
                          {"ollama_model": "m"}, video_title="Some Title")
    assert res
    for c in res:
        assert c["end"] - c["start"] >= 30 - 1e-6 and c["end"] - c["start"] <= 60 + 1e-6
    res.sort(key=lambda c: c["start"])
    assert all(b["start"] - a["end"] >= 5 or b["start"] >= a["end"] and False for a, b in zip(res, res[1:])) or len(res) == 1 \
        or all(b["start"] - a["end"] > 0 for a, b in zip(res, res[1:]))


def test_auto_length_is_20_to_60():
    assert pick.LENGTHS["auto"] == (20, 60)


def test_short_video_not_forced_longer():
    s, e = pick.expand_range(1, 5, [], None, 30, 60, 12.0)
    assert e - s <= 12.0 + 1e-6 and e <= 12.0


def test_expand_prefers_louder_side():
    prof = np.zeros(200)
    prof[110:140] = 1.0
    s, e = pick.expand_range(100, 110, [], prof, 30, 60, 200.0)
    assert e - s >= 30 - 1e-6 and (e - 110) > (100 - s)


def test_merge_neighbours():
    c = [{"start": 10, "end": 40, "score": 50, "reason": ""}, {"start": 42, "end": 70, "score": 80, "reason": ""}]
    m = pick.merge_neighbours(c, 5.0, 90)
    assert len(m) == 1 and m[0]["start"] == 10 and m[0]["end"] == 70 and m[0]["score"] == 80
    m = pick.merge_neighbours(c, 5.0, 40)  # union too long -> keep the better one only
    assert len(m) == 1 and m[0]["score"] == 80


def test_ollama_timeout_falls_back_per_chunk_and_notes(monkeypatch):
    words = _words()
    monkeypatch.setattr(pick, "energy_profile", lambda p: np.random.default_rng(2).random(720))

    def boom(*a, **k):
        raise pick.LlmSoftError("Ollama timed out after 180s")
    monkeypatch.setattr(pick, "ollama_pick", boom)
    monkeypatch.setattr(pick, "llm_seo", boom)
    steps = []
    res = pick.pick_clips(words, 720.0, "x.wav", {"ai_provider": "ollama", "max_clips": 3, "clip_length": "30-60"},
                          {"ollama_model": "m"}, progress_cb=lambda f, t=None: steps.append((f, t)),
                          video_title="Some Title")
    assert res and all(c["seo"]["titles"] for c in res)
    texts = " | ".join(t or "" for _, t in steps)
    assert "Scanning part 1 of" in texts and "Writing titles & SEO 1 of" in texts and "used Basic" in texts
    fr = [f for f, _ in steps]
    assert fr == sorted(fr) and fr[-1] <= 1.0


def test_seo_pass_only_for_kept_clips_and_progress(monkeypatch):
    words = _words()
    monkeypatch.setattr(pick, "energy_profile", lambda p: np.random.default_rng(3).random(720))
    monkeypatch.setattr(pick, "ollama_pick", lambda *a, **k: [
        {"start": 60 * i, "end": 60 * i + 40, "score": 90 - i, "reason": "r", "topic": f"t{i}"} for i in range(1, 9)])
    calls = []
    monkeypatch.setattr(pick, "llm_seo", lambda *a, **k: calls.append(1) or {})
    res = pick.pick_clips(words, 720.0, "x.wav", {"ai_provider": "ollama", "max_clips": 3, "clip_length": "30-60"},
                          {"ollama_model": "m"}, video_title="T")
    assert len(res) == 3 and len(calls) == 3


def test_context_tags_and_gaming_generics():
    from worker.pipeline import seo
    meta = {"tags": ["gta 6", "gta6", "grand theft auto"], "categories": ["Gaming"]}
    title = "30 Minutes of GTA 6 Free Roam (Heists, Shootouts & More)"
    tags = seo.context_tags(title, meta)
    assert tags[0] == "#gta6" and "#gta" in tags
    assert seo.anchor_phrase(title, meta) == "gta 6"
    out = seo.normalize_seo({"titles": [], "hashtags": ["#heist"]}, "Heist", "h", anchors=tags,
                            generic=seo.generic_tags(meta))
    assert seo.validate_seo(out) == []
    assert out["hashtags"][0] == "#gta6" and "#gaming" in out["hashtags"] and "#fyp" not in out["hashtags"]
    for t in out["titles"]:
        assert t["text"].endswith("#gta6 #heist") or t["text"].split()[-2] == "#gta6"
    b = seo.basic_seo("", "", "", use_trends=False, project_title=title, meta=meta)
    b.pop("_topic")
    assert b["hashtags"][0] == "#gta6" and "#gaming" in b["hashtags"] and seo.validate_seo(b) == []
    assert "fyp" not in " ".join(b["hashtags"])


def test_clip_titles_unique_even_if_llm_repeats(monkeypatch):
    words = _words()
    monkeypatch.setattr(pick, "energy_profile", lambda p: np.random.default_rng(4).random(720))
    monkeypatch.setattr(pick, "ollama_pick", lambda *a, **k: [
        {"start": 100 * i, "end": 100 * i + 40, "score": 90 - i, "reason": "r", "topic": "x"} for i in range(1, 5)])
    same = {"titles": [{"style": s, "text": f"Same {s} title"} for s in ("simple", "hook", "clickbait", "question", "number")]}
    monkeypatch.setattr(pick, "llm_seo", lambda *a, **k: same)
    res = pick.pick_clips(words, 720.0, "x.wav", {"ai_provider": "ollama", "max_clips": 4, "clip_length": "30-60"},
                          {"ollama_model": "m"}, video_title="T")
    assert len({c["title"] for c in res}) == len(res) == 4


VT = "30 Minutes of GTA 6 Free Roam (Heists, Shootouts & More)"


def test_bad_titles_rule():
    from worker.pipeline import seo
    sv = {"titles": [{"style": "simple", "text": "30 Minutes of GTA 6 Free Roam: Heist #gta6 #heist"},
                     {"style": "hook", "text": "The Register Raid Goes Wrong #gta6 #raid"},
                     {"style": "number", "text": "Best of 30 Minutes of GTA 6 Free Roam (Heists, Shootouts & More) #a #b"}]}
    assert seo.bad_titles(sv, VT) == [0, 2]
    abbreviated = {"titles": [{"style": "hook", "text": "30 Min GTA 6 Free Roam #a #b"},
                              {"style": "hook", "text": "GTA 6: The Heist Is On! #a #b"}]}
    assert seo.bad_titles(abbreviated, VT) == [0]
    assert seo.bad_titles(sv, "One") == []


def test_no_speech_clip_titles_never_bare_video_title_and_vary_by_rank():
    from worker.pipeline import seo
    meta = {"tags": ["gta 6"], "categories": ["Gaming"]}
    seen = set()
    for rank in range(6):
        sv = seo.basic_seo("", "", "", use_trends=False, project_title=VT, meta=meta, rank=rank, ts=f"{rank}:30")
        sv.pop("_topic")
        assert seo.validate_seo(sv) == [] and seo.bad_titles(sv, VT) == []
        assert any(f"{rank}:30" in t["text"] for t in sv["titles"][:4])
        seen.add(sv["titles"][1]["text"])
    assert len(seen) == 6


def test_llm_titles_copying_video_title_are_replaced_and_deduped(monkeypatch):
    words = [{"i": i, "w": "word", "s": i * 40.0, "e": i * 40.0 + 0.3} for i in range(18)]  # sparse, 12 min
    monkeypatch.setattr(pick, "energy_profile", lambda p: np.random.default_rng(5).random(720))
    copy = {"titles": [{"style": s, "text": f"{VT} part"} for s in ("simple", "hook", "clickbait", "question", "number")]}
    calls = []
    monkeypatch.setattr(pick, "llm_seo", lambda *a, **k: calls.append(1) or copy)
    res = pick.pick_clips(words, 720.0, "x.wav", {"ai_provider": "ollama", "max_clips": 4, "clip_length": "20-30"},
                          {"ollama_model": "m"}, video_title=VT, video_meta={"tags": ["gta 6"], "categories": ["Gaming"]})
    from worker.pipeline import seo
    assert len(res) >= 3 and len({c["title"] for c in res}) == len(res)
    for c in res:
        assert not seo.bad_titles(c["seo"], VT) and not c["title"].lower().startswith("30 minutes")
        assert c["seo"]["selected_title"] in (1, 0, 2, 3, 4)
        assert "audio energy" in c["reason"]
    assert len(calls) >= 2 * len(res)  # one retry per clip after the first answer was rejected


def test_dialogue_window_goes_to_llm_even_in_low_speech_video(monkeypatch):
    # 40 minutes: dense talk in minutes 3-5 only
    words, t = [], 0.0
    for i in range(160):
        words.append({"i": i, "w": "dialogue." if i % 10 == 9 else "dialogue", "s": 180 + i * 0.75, "e": 180 + i * 0.75 + 0.4})
    monkeypatch.setattr(pick, "energy_profile", lambda p: np.random.default_rng(6).random(2400))
    seen = []
    monkeypatch.setattr(pick, "ollama_pick", lambda prompt, *a, **k: seen.append(prompt) or
                        [{"start": 200, "end": 232, "score": 95, "reason": "funny bit", "topic": "bit"}])
    monkeypatch.setattr(pick, "llm_seo", lambda *a, **k: {})
    res = pick.pick_clips(words, 2400.0, "x.wav", {"ai_provider": "ollama", "max_clips": 5, "clip_length": "20-60"},
                          {"ollama_model": "m"}, video_title="Some Game")
    assert seen and any(c["start"] < 260 and c["end"] > 190 for c in res)  # the dialogue moment was found by the LLM
    assert len(res) >= 3  # energy candidates fill the rest
