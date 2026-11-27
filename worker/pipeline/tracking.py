"""Pure-python face tracking: association, active-speaker selection with hysteresis. No cv2."""
import math


def _box(f, A):
    """(x0,y0,x1,y1) in height units (x scaled by aspect A=src_w/src_h)."""
    w = f["w"] * A
    h = f.get("h", f["w"] * A)
    return (f["cx"] * A - w / 2, f["cy"] - h / 2, f["cx"] * A + w / 2, f["cy"] + h / 2)


def iou(a, b):
    iw, ih = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
    if iw <= 0 or ih <= 0:
        return 0.0
    i = iw * ih
    return i / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - i)


def build_tracks(samples, A=16 / 9, max_gap=2.0, min_obs=2):
    """Greedy IoU / centre-distance association. Returns tracks [{id, obs:{idx: face}, t0, t1}]."""
    tracks, live = [], []
    for i, s in enumerate(samples):
        t = s["t"]
        faces = s["faces"]
        pairs = []
        for ti, tr in enumerate(live):
            if t - tr["last_t"] > max_gap:
                continue
            lb = _box(tr["last"], A)
            lsz = max(lb[2] - lb[0], lb[3] - lb[1])
            for fi, f in enumerate(faces):
                fb = _box(f, A)
                d = math.hypot((fb[0] + fb[2]) / 2 - (lb[0] + lb[2]) / 2, (fb[1] + fb[3]) / 2 - (lb[1] + lb[3]) / 2)
                sz = max(lsz, fb[2] - fb[0], fb[3] - fb[1])
                ov = iou(lb, fb)
                if ov > 0.1 or d < 0.9 * sz:
                    pairs.append((d / sz - ov, ti, fi))
        pairs.sort()
        used_t, used_f = set(), set()
        for _, ti, fi in pairs:
            if ti in used_t or fi in used_f:
                continue
            used_t.add(ti)
            used_f.add(fi)
            tr = live[ti]
            tr["obs"][i] = faces[fi]
            tr["last"], tr["last_t"], tr["t1"] = faces[fi], t, t
        for fi, f in enumerate(faces):
            if fi not in used_f:
                tr = {"id": len(tracks), "obs": {i: f}, "last": f, "last_t": t, "t0": t, "t1": t}
                tracks.append(tr)
                live.append(tr)
        live = [tr for tr in live if t - tr["last_t"] <= max_gap]
    return [tr for tr in tracks if len(tr["obs"]) >= min_obs]


def _score(tr, i, window, m0):
    vals = []
    for j in range(i - window + 1, i + 1):
        f = tr["obs"].get(j)
        if f:
            vals.append(f["w"] * (0.5 + min(3.0, f.get("motion", 0.0) / m0)))
    return sum(vals) / window if vals else 0.0


def active_speaker(samples, tracks, step=0.25, hold_s=1.5, margin=1.3, lost_s=2.0, window=4):
    """Active track id per sample (None if nobody yet). Hysteresis: no switch within hold_s of the last one
    unless the current speaker has been gone for more than lost_s; a challenger must beat the current by `margin`."""
    if not tracks:
        return [None] * len(samples)
    ms = [f.get("motion", 0.0) for tr in tracks for f in tr["obs"].values()]
    m0 = (sum(ms) / len(ms)) if ms and sum(ms) > 0 else 1.0
    m0 = max(m0, 1e-4)
    cur, last_switch, seen = None, -1e9, {}
    out = []
    for i, s in enumerate(samples):
        t = s["t"]
        for tr in tracks:
            if i in tr["obs"]:
                seen[tr["id"]] = t
        sc = {tr["id"]: _score(tr, i, window, m0) for tr in tracks if tr["t0"] <= t + 1e-6}
        sc = {k: v for k, v in sc.items() if v > 0}
        if not sc:
            out.append(cur)
            continue
        best = max(sc, key=sc.get)
        if cur is None:
            cur, last_switch = best, t
        elif best != cur:
            gone = t - seen.get(cur, -1e9) > lost_s
            if gone or (t - last_switch >= hold_s and sc[best] > margin * sc.get(cur, 0.0)):
                cur, last_switch = best, t
        out.append(cur)
    return out


def most_present(tracks, n=2):
    return sorted(tracks, key=lambda tr: -len(tr["obs"]))[:n]
