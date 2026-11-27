from worker.pipeline import cropath, framing, tracking

A = 16 / 9


def face(cx, cy=0.4, w=0.08, motion=0.01):
    return {"cx": cx, "cy": cy, "w": w, "h": w * A, "score": 0.9, "motion": motion}


def samples(spec, step=0.25):
    """spec: list of lists of faces per sample."""
    return [{"t": round(i * step, 3), "faces": f} for i, f in enumerate(spec)]


def test_association_keeps_two_people_separate():
    sm = samples([[face(0.25 + 0.003 * i), face(0.75)] for i in range(12)])
    tr = tracking.build_tracks(sm, A)
    assert len(tr) == 2
    assert all(len(t["obs"]) == 12 for t in tr)
    xs = sorted(sum(f["cx"] for f in t["obs"].values()) / 12 for t in tr)
    assert xs[0] < 0.4 < 0.6 < xs[1]


def test_association_survives_gap_and_drops_blips():
    sm = samples([[face(0.5)]] * 4 + [[]] * 4 + [[face(0.505)]] * 4 + [[]] * 2 + [[face(0.1, w=0.05)]])
    tr = tracking.build_tracks(sm, A, max_gap=2.0)
    assert len(tr) == 1 and len(tr[0]["obs"]) == 8  # one-off blip filtered by min_obs; gap bridged


def test_speaker_hysteresis_and_motion_bias():
    # B talks (high motion) most of the time, with a brief 2-sample burst of A talking
    sp = []
    for i in range(40):
        a_m = 0.08 if 10 <= i < 12 else 0.005
        b_m = 0.005 if 10 <= i < 12 else 0.08
        sp.append([face(0.25, motion=a_m), face(0.75, motion=b_m)])
    sm = samples(sp)
    tr = tracking.build_tracks(sm, A)
    act = tracking.active_speaker(sm, tr, 0.25)
    b = max(tr, key=lambda t: sum(f["cx"] for f in t["obs"].values()))["id"]
    assert act[-1] == b
    switches = sum(1 for x, y in zip(act, act[1:]) if x != y)
    assert switches <= 1  # the 0.5 s burst does not flip the crop


def test_speaker_switches_when_other_speaks_long_enough():
    sp = [[face(0.25, motion=0.08), face(0.75, motion=0.005)] for _ in range(20)] + \
         [[face(0.25, motion=0.005), face(0.75, motion=0.08)] for _ in range(20)]
    sm = samples(sp)
    tr = tracking.build_tracks(sm, A)
    act = tracking.active_speaker(sm, tr, 0.25)
    assert act[5] != act[-1]
    first_switch = next(i for i, (x, y) in enumerate(zip(act, act[1:])) if x != y) + 1
    assert first_switch >= 20  # never before the second speaker starts
    # min 1.5 s between switches
    idx = [i for i, (x, y) in enumerate(zip(act, act[1:])) if x != y]
    assert all(b - a >= 6 for a, b in zip(idx, idx[1:]))


def test_hard_cut_on_speaker_change_and_hold_through_gap():
    sp = [[face(0.25, motion=0.08), face(0.75, motion=0.005)] for _ in range(20)] + \
         [[face(0.25, motion=0.005), face(0.75, motion=0.08)] for _ in range(20)]
    pl = framing.plan({"step": 0.25, "samples": samples(sp)}, "auto_face", 1920, 1080, 1080, 1920, 1.0, 10)
    xs = [p["x"] for p in pl["pane"]["path"]]
    jumps = [abs(b - a) for a, b in zip(xs, xs[1:])]
    assert max(jumps) > 600          # hard cut, not a slow pan
    assert sorted(jumps)[-2] < 60    # everything else is smooth
    keys = pl["pane"]["keys"]
    assert any(k0[0] == k1[0] for k0, k1 in zip(keys, keys[1:]))  # step pair in the expression
    # hold through a 1.5 s gap
    sg = samples([[face(0.7)]] * 6 + [[]] * 6 + [[face(0.7)]] * 6)
    p = cropath.smooth_targets([s["t"] for s in sg], [s["faces"][0]["cx"] if s["faces"] else None for s in sg],
                               1920, 608)
    assert abs(p[9][1] - p[5][1]) < 1e-6


def test_piecewise_has_no_double_count_syntax():
    e = cropath.piecewise_expr([(0, 0), (1, 100), (1, 300), (2, 300), (3, 350)])
    assert "gte(t,1.000)*lt(t,2.000)" in e and "between" not in e


def test_split_two_tracks_each_own_crop():
    sp = [[face(0.25), face(0.75)] for _ in range(16)]
    pl = framing.plan({"step": 0.25, "samples": samples(sp)}, "split", 1920, 1080, 1080, 1920, 1.0, 4)
    assert pl["tracks"] == 2 and not pl["bottom"].get("fit")
    xt = pl["top"]["path"][0]["x"] + pl["top"]["cw"] / 2
    xb = pl["bottom"]["path"][0]["x"] + pl["bottom"]["cw"] / 2
    assert abs(xt - xb) > 600  # two different speakers


def test_split_single_track_falls_back_to_face_plus_fit():
    sp = [[face(0.4)] for _ in range(16)]
    pl = framing.plan({"step": 0.25, "samples": samples(sp)}, "split", 1920, 1080, 1080, 1920, 1.0, 4)
    assert pl["tracks"] == 1 and pl["bottom"]["fit"] is True
    j = framing.croppath_json(pl, 1920, 1080, 0.25)
    assert j["split"]["bottom_fit"] and j["fps_sample"] == 4.0 and j["mode"] == "split"
    assert {"t", "x", "y", "w", "h"} <= set(j["split"]["top"][0])


def test_split_no_faces_static_defaults_and_render_chain(tmp_path):
    from worker import spec as sp_
    from worker.pipeline import render
    pl = framing.plan(None, "split", 1920, 1080, 1080, 1920, 1.0, 4)
    assert pl["tracks"] == 0
    s = sp_.build_spec({"start": 0, "end": 4, "layout": {"mode": "split"}, "captions": {"enabled": False}})
    one = {"width": 1920, "height": 1080, "step": 0.25, "samples": samples([[face(0.4)]] * 12)}
    ctx = render.Ctx(s, "x.mp4", 1920, 1080, [], str(tmp_path / "o.mp4"), tmp_path, True, one)
    cmd, *_ = render.prepare(ctx)
    g = (tmp_path / "graph.txt").read_text()
    assert "boxblur=20:5" in g and "vstack" in g


def test_tiny_audience_faces_ignored():
    sp = [[face(0.5, w=0.12), face(0.1, 0.7, w=0.015), face(0.9, 0.7, w=0.02)] for _ in range(10)]
    kept = framing.filter_faces(samples(sp))
    assert all(len(s["faces"]) == 1 for s in kept)
    only_tiny = framing.filter_faces(samples([[face(0.1, w=0.015)]] * 5))
    assert all(not s["faces"] for s in only_tiny)


def test_fleeting_second_track_uses_fit_bottom():
    sp = [[face(0.4)] + ([face(0.8, w=0.06)] if i in (3, 4, 5) else []) for i in range(30)]
    pl = framing.plan({"step": 0.25, "samples": samples(sp)}, "split", 1920, 1080, 1080, 1920, 1.0, 7)
    assert pl["bottom"].get("fit")
    j = framing.croppath_json(pl, 1920, 1080, 0.25)
    assert j["split"]["bottom_mode"] == "fit" and j["split"]["bottom_fit"] is True
    two = framing.plan({"step": 0.25, "samples": samples([[face(0.25), face(0.75)]] * 16)}, "split",
                       1920, 1080, 1080, 1920, 1.0, 4)
    assert framing.croppath_json(two, 1920, 1080, 0.25)["split"]["bottom_mode"] == "crop"
