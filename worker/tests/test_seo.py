import re
from worker.pipeline import seo, pick


def test_normalize_fixes_wrong_counts_and_formats():
    raw = {"titles": [{"style": "simple", "text": "A" * 100 + " #Money #viral #extra"},
                      {"style": "hook", "text": "Short hook"}],
           "description": "Too short.",
           "hashtags": ["Money", "#Big Idea", "#money", "!!", "x"] , "keywords": ["A", "a", "b"]}
    out = seo.normalize_seo(raw, "Clip title", "hook")
    assert seo.validate_seo(out) == []
    assert len(out["titles"]) == 5 and [t["style"] for t in out["titles"]] == seo.STYLES
    assert all(len(t["text"]) <= 70 for t in out["titles"])
    assert all(re.search(r"#\w+ #\w+$", t["text"]) for t in out["titles"])
    assert out["hashtags"][:3] == ["#money", "#bigidea", "#x"]
    assert len(set(out["hashtags"])) == 10 and all(h == h.lower() and " " not in h for h in out["hashtags"])
    assert out["keywords"][:2] == ["a", "b"] and len(out["keywords"]) == 10


def test_trims_extra_items_and_long_description():
    raw = {"titles": [{"style": s, "text": f"Title {s} #a #b"} for s in seo.STYLES] * 2,
           "description": ("This is a sentence with several words in it. " * 80),
           "hashtags": [f"#t{i}" for i in range(25)], "keywords": [f"kw {i}" for i in range(30)]}
    out = seo.normalize_seo(raw, "T", "h")
    assert len(out["titles"]) == 5 and len(out["hashtags"]) == 10 and len(out["keywords"]) == 10
    body = out["description"].rsplit("\n\n", 1)[0]
    assert 150 <= seo.word_count(body) <= 300
    assert out["description"].endswith(" ".join(out["hashtags"]))
    assert seo.validate_seo(out) == []


def test_title_length_boundaries():
    t = seo.fit_title("word " * 30, ["#aa", "#bb"])
    assert len(t) <= 70 and t.endswith("#aa #bb")
    assert seo.fit_title("Short", ["#a", "#b"]) == "Short #a #b"


def test_garbage_input():
    out = seo.normalize_seo(None, "", "")
    assert seo.validate_seo(out) == []
    out = seo.normalize_seo({"titles": "x", "hashtags": 5, "keywords": None}, "T", "H", selected=9)
    assert out["selected_title"] == 1 and seo.validate_seo(out) == []


def test_validate_detects_problems():
    out = seo.normalize_seo({}, "T", "H")
    out["hashtags"] = out["hashtags"][:5]
    out["titles"][0]["text"] = "x" * 80
    assert len(seo.validate_seo(out)) >= 2


def test_trend_context_failure_tolerant_and_cached(monkeypatch):
    from worker import db
    db.init()
    monkeypatch.setitem(seo._rate, "last", 0)
    monkeypatch.setattr(seo.time, "sleep", lambda s: None)

    def boom(q):
        raise RuntimeError("offline")
    assert seo.trend_context("how to make money online fast", fetch=boom) == ([], [])
    calls = []

    def ok(q):
        calls.append(q)
        return [q + " 2026", q + " free"]
    s1, src = seo.trend_context("zzunique topic words here", fetch=ok)
    n = len(calls)
    s2, _ = seo.trend_context("zzunique topic words here", fetch=ok)
    assert n >= 1 and len(calls) == n and s1 == s2 and src
    assert n <= 3


def test_template_seo_for_heuristic():
    out = seo.template_seo("Why sleep matters", "Sleep is key", "Sleep helps your brain recover every night.")
    assert seo.validate_seo(out) == []


def test_pick_clips_heuristic_includes_seo():
    words = [{"i": i, "w": w, "s": i * 0.5, "e": i * 0.5 + 0.4}
             for i, w in enumerate("This is an amazing story about money. It changed everything for me.".split())]
    res = pick.pick_clips(words, 8.0, None, {"ai_provider": "heuristic", "max_clips": 1, "clip_length": "auto"},
                          {"ai_provider": "claude"})
    assert res and seo.validate_seo(res[0]["seo"]) == []


TEXT = ("Sleep is the most underrated productivity tool. When you skip sleep, your memory suffers and your focus "
        "drops. Matthew Walker explains that deep sleep cleans your brain every night. Most people think coffee "
        "can replace sleep, but sleep debt keeps growing. So protect your sleep schedule and your focus improves. "
        "Sleep quality matters more than hours.")


def test_extract_phrases_skips_stopwords():
    ph = seo.extract_phrases(TEXT)
    assert ph[0].split()[-1] == "sleep" or "sleep" in ph[0]
    stop = {"right", "here", "thing", "this", "that", "really"}
    assert not any(p in stop for p in ph)
    assert not any(w in seo.STOPW for p in ph for w in p.split()[:1])


def test_basic_seo_quality():
    out = seo.basic_seo("All right, so here we are", "All right", TEXT, use_trends=False)
    topic = out.pop("_topic")
    assert seo.validate_seo(out) == []
    assert "sleep" in topic.lower()
    assert not any("all right" in t["text"].lower() for t in out["titles"])
    assert out["titles"][4]["text"][0].isdigit()
    assert out["hashtags"][0] == "#" + seo.extract_phrases(TEXT)[0].replace(" ", "")
    bad = {"#right", "#here", "#thing", "#this"}
    assert not bad & set(out["hashtags"]) and len(set(out["hashtags"])) == 10
    assert "#shorts" in out["hashtags"] or "#viral" in out["hashtags"]
    assert out["description"].startswith("Here is what nobody tells you about")
    assert out["description"].rstrip().endswith(" ".join(out["hashtags"]))


def test_basic_seo_uses_autocomplete_when_available(monkeypatch):
    import time
    monkeypatch.setattr(time, "sleep", lambda s: None)
    out = seo.basic_seo("t", "h", TEXT + " zzuniqueword zzuniqueword", fetch=lambda q: [f"{q} benefits"])
    assert out["trend_sources"] and any("benefits" in k for k in out["keywords"])


def test_basic_seo_tiny_input_still_valid():
    out = seo.basic_seo("Hi", "Hi", "", use_trends=False)
    out.pop("_topic")
    assert seo.validate_seo(out) == []


def test_basic_provider_and_settings():
    from worker import settings
    assert "basic" in settings.providers_available()
    res = pick.pick_clips([{"i": i, "w": w, "s": i * 0.5, "e": i * 0.5 + 0.4}
                           for i, w in enumerate("Sleep matters a lot. Sleep helps your brain heal every night.".split())],
                          6.0, None, {"ai_provider": "basic", "max_clips": 1}, {})
    assert res and "Sleep" in res[0]["title"] and seo.validate_seo(res[0]["seo"]) == []


TED = ("So in college, I was a government major. I'd write papers and I turned them in. I would finally start the paper "
       "the night before. The Instant Gratification Monkey takes the wheel. Procrastinators have a Monkey in the brain. "
       "The Instant Gratification Monkey doesn't know the future. I've seen it. There's a Panic Monster that wakes up. "
       "The Panic Monster is the only thing the Monkey is afraid of. Procrastination gets worse without the Panic Monster. "
       "People really think they were going to do it, and they said it would be fine. Today, the Dark Playground "
       "is where procrastinators waste time. Procrastination is the problem, and the Monkey wins in the Dark Playground.")
BAD = {"turned", "would", "finally", "i've", "ive", "theres", "there's", "thing", "people", "today", "really",
       "going", "said", "think", "know"}


def test_bad_topics_rejected():
    ph = seo.extract_phrases(TED, 10, title="Inside the Mind of a Master Procrastinator | TED")
    assert ph
    for p in ph:
        for w in p.split():
            assert "'" not in w and not (w.endswith("ly") and len(w) > 4)
        assert not set(p.split()) & BAD
        assert len(p.replace(" ", "")) >= 4
    assert any("monkey" in p or "procrastinat" in p for p in ph[:3])
    assert seo._rejected_word("turned", "turned", False)
    assert not seo._rejected_word("grabbed", "Grabbed", True) and seo._rejected_word("grabbed", "grabbed", False)
    assert seo._rejected_word("finally", "finally", False) and seo._rejected_word("i've", "I've", False)


def test_title_match_boost_and_fallback():
    ph = seo.extract_phrases(TED, 5, title="Procrastinator")
    base = seo.extract_phrases(TED, 5)
    idx = lambda l: min([i for i, p in enumerate(l) if "procrastinat" in p] or [99])
    assert idx(ph) < idx(base)  # title match boosts the phrase
    out = seo.basic_seo("t", "h", "okay so yeah we went there and it was really good.",
                        use_trends=False, project_title="Inside the Mind of a Master Procrastinator | TED")
    assert out["_topic"].lower().startswith("procrastinat") or "mind" in out["_topic"].lower() \
        or "master" in out["_topic"].lower()
    assert all(len(t.lstrip("#")) >= 4 for t in out["hashtags"][:2])


def test_titles_rotate_across_ranks_and_hashtags_clean():
    titles, hooks = set(), set()
    for rank in range(8):
        o = seo.basic_seo("t", "h", TED, use_trends=False, rank=rank, project_title="Procrastinator")
        o.pop("_topic")
        assert seo.validate_seo(o) == []
        titles.add(o["titles"][0]["text"].split(" #")[0])
        hooks.add(o["titles"][1]["text"].split(" #")[0])
        assert not set(o["hashtags"]) & {"#would", "#turned", "#ive", "#theres", "#finally"}
    assert len(titles) == 8 and len(hooks) == 8
    assert all(len(v) >= 6 for v in seo.TEMPLATES.values())


def test_pick_title_has_no_hashtags_and_differs_per_clip():
    words, t = [], 0.0
    for s in TED.split(". "):
        for w in (s + ".").split():
            words.append({"i": len(words), "w": w, "s": t, "e": t + 0.3})
            t += 0.35
    res = pick.pick_clips(words, t, None, {"ai_provider": "basic", "max_clips": 2, "clip_length": "15-30"}, {},
                          video_title="Inside the Mind of a Master Procrastinator | TED")
    assert res and all("#" not in c["title"] for c in res)
    if len(res) > 1:
        assert res[0]["title"] != res[1]["title"]


def test_clean_title_strips_all_hashtags():
    assert seo.clean_title("5: The Most Chaotic GTA 6 Heist #gta6 #chaos") == "5: The Most Chaotic GTA 6 Heist"
    assert seo.clean_title("GTA 6: Who's Next? #gta6 #policechase") == "GTA 6: Who's Next?"
    assert seo.clean_title("Keep #inline tags out #x") == "Keep tags out"


def test_number_titles_rewritten():
    assert seo.fix_number_title("5: The Most Chaotic GTA 6 Heist") == "5 Most Chaotic GTA 6 Heist"
    assert seo.fix_number_title("3 - These Tricks Win") == "3 Tricks Win"
    assert seo.fix_number_title("3 Things About Sleep") == "3 Things About Sleep"
    out = seo.normalize_seo({"titles": [{"style": "number", "text": "5: The Most Chaotic Heist #a #b"}]}, "T", "H")
    num = next(t for t in out["titles"] if t["style"] == "number")["text"]
    assert num.startswith("5 Most Chaotic Heist") and not num.startswith("5:")


def test_repair_existing_clips_idempotent():
    from worker import db, jobs
    db.insert("projects", id="pfix", youtube_url="u", status="ready", created_at=db.now())
    db.insert("clips", id="cfix", project_id="pfix", start_s=0, end_s=30, title="5: The Most Chaotic Heist #gta6 #chaos",
              hook="Hook #a #b", score=1, reason="", hashtags=[], description="", edit_spec={},
              seo={"titles": [{"style": "number", "text": "5: The Most Wild #a #b"}]}, created_at=db.now())
    assert jobs.repair_clip_titles() >= 1
    c = db.one("SELECT title, hook, seo FROM clips WHERE id='cfix'")
    assert c["title"] == "5 Most Chaotic Heist" and c["hook"] == "Hook"
    assert "5 Most Wild" in c["seo"]
    assert jobs.repair_clip_titles() == 0
