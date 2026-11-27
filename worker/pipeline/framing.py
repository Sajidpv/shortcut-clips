"""Reframing plan from face samples: crop sizes, tracked x paths with hard cuts, split-screen assignment.
Pure python (no cv2) so the API process and tests can use it."""
from . import cropath, tracking


def even(n):
    return max(2, int(n) // 2 * 2)


def crop_geom(src_w, src_h, W, H, zoom=1.0):
    a = W / H
    if src_w / src_h > a:
        ch, cw = src_h, src_h * a
    else:
        cw, ch = src_w, src_w / a
    z = max(1.0, float(zoom or 1.0))
    return even(cw / z), even(ch / z)


def half_geom(sw, sh, W, ph, zoom=1.0):
    """Crop size for a W x ph split pane (about half the source width, aspect of the pane)."""
    cw = even(sw * 0.5 / max(1.0, float(zoom or 1.0)))
    ch = cw * ph / W
    if ch > sh:
        ch = sh
        cw = even(ch * W / ph)
    return int(cw), even(ch)


def _median(v, default):
    v = sorted(v)
    return v[len(v) // 2] if v else default


def _y_for(cy, ch, sh):
    """Vertical crop offset keeping the face in the upper-middle of the crop."""
    return min(max(0.0, cy * sh - 0.4 * ch), max(0.0, sh - ch))


def _path_entries(path3, cw, ch, y):
    return [{"t": round(t, 3), "x": round(x, 1), "y": round(y, 1), "w": cw, "h": ch} for t, x, _ in path3]


def single_path(samples, tracks, src_w, src_h, cw, ch, step):
    """Active-speaker following path. Returns (keys, entries, y, info)."""
    times = [s["t"] for s in samples]
    active = tracking.active_speaker(samples, tracks, step)
    by_id = {tr["id"]: tr for tr in tracks}
    targets, cuts, prev = [], [], None
    for i, a in enumerate(active):
        f = by_id[a]["obs"].get(i) if a is not None else None
        targets.append(f["cx"] if f else None)
        if a is not None and prev is not None and a != prev:
            cuts.append(i)
        if a is not None:
            prev = a
    path3 = cropath.smooth_targets(times, targets, src_w, cw, cuts)
    cys = [by_id[a]["obs"][i]["cy"] for i, a in enumerate(active) if a is not None and i in by_id[a]["obs"]]
    y = _y_for(_median(cys, 0.45), ch, src_h) if ch < src_h else 0.0
    keys = cropath.keys_with_cuts(path3) if path3 else []
    return keys, _path_entries(path3, cw, ch, y), y, {"switches": len(cuts)}


def track_path(tr, samples, src_w, src_h, cw, ch):
    times = [s["t"] for s in samples]
    targets = [tr["obs"][i]["cx"] if i in tr["obs"] else None for i in range(len(samples))]
    path3 = cropath.smooth_targets(times, targets, src_w, cw)
    y = _y_for(_median([f["cy"] for f in tr["obs"].values()], 0.45), ch, src_h) if ch < src_h else 0.0
    return cropath.keys_with_cuts(path3), _path_entries(path3, cw, ch, y), y


def static_pane(cx, cy, cw, ch, sw, sh, dur):
    x = min(max(0.0, cx * sw - cw / 2), sw - cw)
    y = min(max(0.0, cy * sh - 0.4 * ch), max(0.0, sh - ch))
    return {"keys": [(0.0, x)], "x": x, "y": y, "cw": cw, "ch": ch,
            "path": [{"t": 0.0, "x": round(x, 1), "y": round(y, 1), "w": cw, "h": ch},
                     {"t": round(dur, 3), "x": round(x, 1), "y": round(y, 1), "w": cw, "h": ch}]}


def filter_faces(samples, min_abs=0.025, rel=0.2):
    """Drop tiny detections (audience members / false positives) relative to the largest face in the clip."""
    mx = max([f["w"] for s in samples for f in s["faces"]] or [0])
    thr = max(min_abs, rel * mx)
    return [{**s, "faces": [f for f in s["faces"] if f["w"] >= thr]} for s in samples]


def plan(faces, mode, src_w, src_h, W, H, zoom=1.0, dur=0.0):
    """Returns a plan dict.
    auto_face/center: {"mode","pane": {keys,x,y,cw,ch,path}}
    split: {"mode","top": pane, "bottom": pane | {"fit": True, ...}, "tracks": n}
    fit_blur: {"mode","pane": full-frame}"""
    samples = filter_faces((faces or {}).get("samples") or [])
    step = (faces or {}).get("step") or (samples[1]["t"] - samples[0]["t"] if len(samples) > 1 else 0.5)
    A = src_w / src_h
    dur = dur or (samples[-1]["t"] if samples else 0.0)
    if mode == "fit_blur":
        full = {"keys": [(0, 0)], "x": 0, "y": 0, "cw": src_w, "ch": src_h,
                "path": [{"t": 0.0, "x": 0, "y": 0, "w": src_w, "h": src_h}]}
        return {"mode": mode, "pane": full}
    if mode in ("center", "auto_face"):
        cw, ch = crop_geom(src_w, src_h, W, H, zoom)
        cx0, cy0 = (src_w - cw) / 2, (src_h - ch) / 2
        tracks = tracking.build_tracks(samples, A) if mode == "auto_face" and samples else []
        if not tracks:
            return {"mode": mode, "pane": {"keys": [(0.0, cx0)], "x": cx0, "y": cy0, "cw": cw, "ch": ch,
                    "path": [{"t": 0.0, "x": round(cx0, 1), "y": round(cy0, 1), "w": cw, "h": ch},
                             {"t": round(dur, 3), "x": round(cx0, 1), "y": round(cy0, 1), "w": cw, "h": ch}]}}
        keys, entries, y, info = single_path(samples, tracks, src_w, src_h, cw, ch, step)
        return {"mode": mode, "pane": {"keys": keys, "x": cx0, "y": cy0 if ch >= src_h else y, "cw": cw, "ch": ch,
                                       "path": entries}, "switches": info["switches"], "tracks": len(tracks)}
    if mode == "split":
        hh = even(H // 2)
        hb = H - hh
        tracks = tracking.build_tracks(samples, A) if samples else []
        top2 = tracking.most_present(tracks, 2)
        if len(top2) == 2 and len(top2[1]["obs"]) < max(4, 0.25 * len(top2[0]["obs"])):
            top2 = top2[:1]  # a fleeting second track is not a second speaker
        cwt, cht = half_geom(src_w, src_h, W, hh, zoom)
        cwb, chb = half_geom(src_w, src_h, W, hb, zoom)
        if len(top2) >= 2:
            ta, tb = top2
            # the more present speaker goes on top
            kt, pt, yt = track_path(ta, samples, src_w, src_h, cwt, cht)
            kb, pb, yb = track_path(tb, samples, src_w, src_h, cwb, chb)
            return {"mode": mode, "tracks": len(tracks),
                    "top": {"keys": kt, "x": 0, "y": yt, "cw": cwt, "ch": cht, "path": pt},
                    "bottom": {"keys": kb, "x": 0, "y": yb, "cw": cwb, "ch": chb, "path": pb}}
        if len(top2) == 1:  # one speaker: face on top, wide shot (fit) below
            kt, pt, yt = track_path(top2[0], samples, src_w, src_h, cwt, cht)
            return {"mode": mode, "tracks": 1,
                    "top": {"keys": kt, "x": 0, "y": yt, "cw": cwt, "ch": cht, "path": pt},
                    "bottom": {"fit": True, "cw": src_w, "ch": src_h, "x": 0, "y": 0,
                               "path": [{"t": 0.0, "x": 0, "y": 0, "w": src_w, "h": src_h}]}}
        lc, lcy = cropath.side_centre([], "left", 0.25)
        top = static_pane(0.25, 0.4, cwt, cht, src_w, src_h, dur)
        bot = static_pane(0.75, 0.4, cwb, chb, src_w, src_h, dur)
        return {"mode": mode, "tracks": 0, "top": top, "bottom": bot}
    raise ValueError(f"unknown layout mode {mode}")


def croppath_json(pl, src_w, src_h, step):
    out = {"fps_sample": round(1.0 / step, 3) if step else 0, "source_w": src_w, "source_h": src_h,
           "mode": pl["mode"], "tracks": pl.get("tracks", 0)}
    if pl["mode"] == "split":
        out["path"] = pl["top"]["path"]
        fit = bool(pl["bottom"].get("fit"))
        out["split"] = {"top": pl["top"]["path"], "bottom": pl["bottom"]["path"], "bottom_fit": fit,
                        "bottom_mode": "fit" if fit else "crop"}
    else:
        out["path"] = pl["pane"]["path"]
    return out
