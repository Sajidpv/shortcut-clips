"""Pure-python crop path computation from face samples (no cv2 import here)."""


def pick_center(faces: list, prev: float | None):
    """faces: [{cx,cy,w}] normalised. Choose largest, biased to previous position."""
    if not faces:
        return None
    best, bs = None, -1e9
    for f in faces:
        s = f["w"] * 4 - (abs(f["cx"] - prev) if prev is not None else 0)
        if s > bs:
            best, bs = f, s
    return best["cx"]


def smooth_path(samples: list, src_w: float, crop_w: float, alpha: float = 0.35,
                dead_px: float | None = None, lost_hold: float = 1.5):
    """samples: [{t, faces}] -> [(t, x_px)] smoothed crop-left positions, clamped to the frame.

    EMA + dead-zone: x only moves when the target differs from the current by more than dead_px.
    """
    if dead_px is None:
        dead_px = crop_w * 0.12
    max_x = max(0.0, src_w - crop_w)
    centre_x = max_x / 2
    out, cur, prev_cx, last_seen = [], None, None, None
    for s in samples:
        cx = pick_center(s["faces"], prev_cx)
        if cx is not None:
            prev_cx, last_seen = cx, s["t"]
            target = min(max_x, max(0.0, cx * src_w - crop_w / 2))
        elif last_seen is not None and s["t"] - last_seen < lost_hold:
            target = cur if cur is not None else centre_x
        else:
            target = centre_x
        if cur is None:
            cur = target
        elif abs(target - cur) > dead_px:
            cur = cur + alpha * (target - cur)
        out.append((s["t"], cur))
    return out


def simplify(path: list, tol: float = 6.0, max_pts: int = 40):
    """Ramer-Douglas-Peucker on (t,x) with x tolerance in px, then cap keyframes."""
    if len(path) <= 2:
        return list(path)

    def rdp(lo, hi, pts, keep):
        t0, x0 = pts[lo]
        t1, x1 = pts[hi]
        worst, wi = 0.0, None
        for i in range(lo + 1, hi):
            t, x = pts[i]
            xi = x0 + (x1 - x0) * ((t - t0) / (t1 - t0) if t1 != t0 else 0)
            d = abs(x - xi)
            if d > worst:
                worst, wi = d, i
        if wi is not None and worst > tol:
            keep.add(wi)
            rdp(lo, wi, pts, keep)
            rdp(wi, hi, pts, keep)

    t = tol
    while True:
        keep = {0, len(path) - 1}
        tol = t
        rdp(0, len(path) - 1, path, keep)
        if len(keep) <= max_pts:
            break
        t *= 1.6
    return [path[i] for i in sorted(keep)]


def piecewise_expr(keys: list, var: str = "t") -> str:
    """Linear interpolation between keyframes as a sum of between() terms (no nesting)."""
    if not keys:
        return "0"
    if len(keys) == 1 or all(abs(k[1] - keys[0][1]) < 0.5 for k in keys):
        return f"{keys[0][1]:.1f}"
    terms = []
    for (t0, x0), (t1, x1) in zip(keys, keys[1:]):
        if t1 <= t0:
            continue
        slope = (x1 - x0) / (t1 - t0)
        terms.append(f"between({var},{t0:.3f},{t1:.3f})*({x0:.2f}+({slope:.4f})*({var}-{t0:.3f}))")
    return "+".join(terms) if terms else f"{keys[0][1]:.1f}"


def side_centre(samples: list, side: str, default: float):
    """Median face cx (normalised) for faces on the left/right half; default if none."""
    xs = []
    for s in samples:
        for f in s["faces"]:
            if (f["cx"] < 0.5) == (side == "left"):
                xs.append((f["cx"], f.get("cy", 0.4)))
    if not xs:
        return default, 0.4
    xs.sort()
    m = xs[len(xs) // 2]
    return m
