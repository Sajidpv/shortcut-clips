from worker.pipeline import audio as aud, cropath, pick


def words(spec):
    return [{"i": i, "w": w, "s": s, "e": e} for i, (w, s, e) in enumerate(spec)]


def test_keep_segments_silence_and_fillers_and_remap():
    ws = words([("hi", 0.0, 0.5), ("um", 0.6, 0.9), ("there", 3.0, 3.5)])
    segs = aud.compute_keep_segments(ws, 4.0, True, True)
    assert segs[0][0] == 0.0
    assert all(b - a >= 0.1 for a, b in segs)
    assert not any(a < 0.75 < b for a, b in segs)  # filler removed
    assert aud.kept_duration(segs) < 4.0 - 1.5
    out = aud.remap_words(ws, segs)
    assert [w["w"] for w in out] == ["hi", "there"]
    assert out[1]["s"] < 3.0


def test_no_cuts_is_identity():
    segs = aud.compute_keep_segments(words([("a", 0, 1)]), 1.2, False, False)
    assert aud.is_identity(segs, 1.2)


def test_crop_path_smooth_deadzone_and_clamp():
    samples = [{"t": i * 0.5, "faces": [{"cx": 0.5 + (0.01 if i % 2 else -0.01), "cy": 0.4, "w": 0.1}]}
               for i in range(20)]
    p = cropath.smooth_path(samples, 1920, 608)
    xs = [x for _, x in p]
    assert max(xs) - min(xs) < 1.0  # jitter absorbed by dead-zone
    far = [{"t": i * 0.5, "faces": [{"cx": 0.99, "cy": 0.4, "w": 0.1}]} for i in range(30)]
    p = cropath.smooth_path(far, 1920, 608)
    assert p[-1][1] <= 1920 - 608 and p[-1][1] > p[0][1] - 1
    keys = cropath.simplify(p)
    assert len(keys) <= 40
    assert "between(t," in cropath.piecewise_expr([(0, 0), (1, 100), (2, 100)])


def test_crop_path_no_face_centres():
    p = cropath.smooth_path([{"t": 0, "faces": []}, {"t": 0.5, "faces": []}], 1920, 608)
    assert abs(p[0][1] - (1920 - 608) / 2) < 1e-6


SENTS = [{"s": i * 5.0, "e": i * 5.0 + 4.5, "text": f"s{i}"} for i in range(20)]


def test_snap_range_boundaries_and_length():
    s, e = pick.snap_range(11.0, 38.0, SENTS, 15, 30)
    assert s == 10.0 and (e, ) [0] in [x["e"] for x in SENTS]
    assert 15 <= e - s <= 30
    s, e = pick.snap_range(0.0, 2.0, SENTS, 15, 30)  # too short -> extended
    assert e - s >= 15


def test_dedupe_overlap():
    c = [{"start": 0, "end": 30, "score": 90}, {"start": 10, "end": 40, "score": 80},
         {"start": 25, "end": 55, "score": 70}]
    out = pick.dedupe(c)
    assert [x["score"] for x in out] == [90, 70]


def test_sentences():
    ws = words([("Hi.", 0, 0.5), ("Next", 1.0, 1.4), ("one", 1.4, 1.8)])
    assert len(pick.to_sentences(ws)) == 2
