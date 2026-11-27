from worker.pipeline import captions as cap

W = [{"i": i, "w": w, "s": i * 0.4, "e": i * 0.4 + 0.3} for i, w in enumerate(
    "Hello there. This is a test of grouping words together".split())]


def test_group_breaks_on_sentence_and_size():
    g = cap.group_words(W, 3)
    assert [len(x) for x in g][0] == 2  # "Hello there." ends a sentence
    assert all(len(x) <= 3 for x in g)
    assert sum(len(x) for x in g) == len(W)


def test_edits_hide_and_replace_uppercase():
    out = cap.apply_edits(W, {"0": "HI", "1": ""}, True)
    assert out[0]["w"] == "HI" and all(w["i"] != 1 for w in out)
    assert out[1]["w"] == "THIS"


def test_keyword_and_emoji():
    assert cap.is_keyword("1000") and not cap.is_keyword("the")
    assert cap.emoji_for_group([{"w": "Money!"}]) == "💰"


def test_clip_words_relative():
    abs_words = [{"w": "a", "s": 10.0, "e": 10.5}, {"w": "b", "s": 12.0, "e": 12.4}, {"w": "c", "s": 30, "e": 31}]
    out = cap.build_clip_words(abs_words, 9.0, 20.0)
    assert [w["w"] for w in out] == ["a", "b"] and out[0]["s"] == 1.0 and out[1]["i"] == 1


def test_srt():
    srt = cap.make_srt(W, 3)
    assert srt.startswith("1\n00:00:00,000 --> ")
    assert "Hello there." in srt


def test_merge_hyphen_and_apostrophe_tokens():
    ws = [{"i": 0, "w": "all", "s": 1.0, "e": 1.2}, {"i": 1, "w": "-nighters", "s": 1.25, "e": 1.8},
          {"i": 2, "w": "it", "s": 2.0, "e": 2.1}, {"i": 3, "w": "'s", "s": 2.1, "e": 2.2},
          {"i": 4, "w": "ok", "s": 3.0, "e": 3.2}]
    out = cap.merge_tokens(ws)
    assert [w["w"] for w in out] == ["all-nighters", "it's", "ok"]
    assert out[0]["s"] == 1.0 and out[0]["e"] == 1.8 and [w["i"] for w in out] == [0, 1, 2]


def test_caption_words_do_not_touch():
    import numpy as np
    from worker import spec as sp
    from worker.pipeline import overlay
    s = sp.build_spec({"captions": {"animation": "none", "color": "#FFE600", "highlight_color": "#FFE600",
                                    "words_per_line": 3, "uppercase": True}})
    W, H = 1080, 1920
    words = [{"i": 0, "w": "YEARS", "s": 0, "e": 0.4}, {"i": 1, "w": "AGO", "s": 0.4, "e": 0.8}]
    el = overlay.CaptionEl(s["captions"], words, W, H)
    img = overlay.Image.new("RGBA", (W, H), (0, 0, 0, 0))
    el.draw(img, el.params(0.5))
    cols = np.array(img.getchannel("A")).max(axis=0) > 0
    xs = np.where(cols)[0]
    runs = np.diff(xs)
    assert runs.max() >= el.px * 0.12  # a clear gap between the two words
