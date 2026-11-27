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


def smooth_targets(times, targets, src_w, crop_w, cuts=(), alpha=0.35, dead_px=None, hold_s=2.0):
    """targets: normalised face cx or None per sample. EMA + dead-zone; holds through gaps up to hold_s then eases
    to centre; sample indexes in `cuts` jump straight to the target (hard cut). Returns [(t, x_px, is_cut)]."""
    if dead_px is None:
        dead_px = crop_w * 0.12
    max_x = max(0.0, src_w - crop_w)
    centre_x = max_x / 2
    out, cur, last_seen = [], None, None
    cuts = set(cuts)
    for i, (t, cx) in enumerate(zip(times, targets)):
        cut = False
        if cx is not None:
            last_seen = t
            target = min(max_x, max(0.0, cx * src_w - crop_w / 2))
        elif last_seen is not None and t - last_seen <= hold_s:
            target = cur if cur is not None else centre_x
        else:
            target = centre_x
        if cur is None:
            cur = target
        elif i in cuts:
            cur, cut = target, True
        elif cx is None and last_seen is not None and t - last_seen <= hold_s:
            pass  # hold
        elif abs(target - cur) > dead_px or cx is None:
            cur = cur + alpha * (target - cur)
        out.append((t, cur, cut))
    return out


def smooth_path(samples: list, src_w: float, crop_w: float, alpha: float = 0.35,
                dead_px: float | None = None, lost_hold: float = 2.0):
    """samples: [{t, faces}] -> [(t, x_px)] (largest-face pick, no tracking). Kept for simple callers/tests."""
    prev, targets = None, []
    for s in samples:
        cx = pick_center(s["faces"], prev)
        if cx is not None:
            prev = cx
        targets.append(cx)
    return [(t, x) for t, x, _ in smooth_targets([s["t"] for s in samples], targets, src_w, crop_w, (), alpha,
                                                 dead_px, lost_hold)]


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
    """Linear interpolation between keyframes using gte*lt terms (no nesting, no double count at joins).
    Two keys with the same time form a hard step."""
    if not keys:
        return "0"
    if len(keys) == 1 or all(abs(k[1] - keys[0][1]) < 0.5 for k in keys):
        return f"{keys[0][1]:.1f}"
    terms = []
    if keys[0][0] > 0:
        terms.append(f"lt({var},{keys[0][0]:.3f})*{keys[0][1]:.2f}")
    for (t0, x0), (t1, x1) in zip(keys, keys[1:]):
        if t1 <= t0:
            continue
        slope = (x1 - x0) / (t1 - t0)
        terms.append(f"gte({var},{t0:.3f})*lt({var},{t1:.3f})*({x0:.2f}+({slope:.4f})*({var}-{t0:.3f}))")
    terms.append(f"gte({var},{keys[-1][0]:.3f})*{keys[-1][1]:.2f}")
    return "+".join(terms)


def keys_with_cuts(path3: list, tol: float = 6.0, max_pts: int = 40):
    """path3: [(t,x,is_cut)] -> keyframes; each hard cut becomes a same-time step pair."""
    segs, cur = [], []
    for t, x, cut in path3:
        if cut and cur:
            segs.append(cur)
            cur = []
        cur.append((t, x))
    segs.append(cur)
    keys = []
    for k, seg in enumerate(segs):
        sk = simplify(seg, tol, max(4, max_pts // len(segs)))
        if k > 0:
            keys.append((sk[0][0], keys[-1][1]))  # hold old position until the cut instant
        keys += sk
    return keys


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
