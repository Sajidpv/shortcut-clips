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
