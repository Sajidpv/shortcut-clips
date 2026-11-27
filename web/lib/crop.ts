export interface CropRect { t: number; x: number; y: number; w: number; h: number }
export interface CropPath {
  fps_sample: number; source_w: number; source_h: number; mode?: string;
  path: CropRect[]; split?: { top: CropRect[]; bottom: CropRect[]; bottom_mode?: "fit" | "crop" | string };
}

/** Interpolated crop rect at time t (seconds relative to clip start). A horizontal jump > 25% of source width is a hard cut. */
export function rectAt(path: CropRect[] | undefined, t: number, srcW: number): CropRect | null {
  if (!path || !path.length) return null;
  if (t <= path[0].t) return path[0];
  const last = path[path.length - 1];
  if (t >= last.t) return last;
  let lo = 0, hi = path.length - 1;
  while (hi - lo > 1) { const m = (lo + hi) >> 1; if (path[m].t <= t) lo = m; else hi = m; }
  const a = path[lo], b = path[hi];
  if (Math.abs(b.x - a.x) > 0.25 * srcW) return a;
  const k = (t - a.t) / Math.max(1e-6, b.t - a.t);
  const L = (p: number, q: number) => p + (q - p) * k;
  return { t, x: L(a.x, b.x), y: L(a.y, b.y), w: L(a.w, b.w), h: L(a.h, b.h) };
}

/** CSS that positions a full-source <video> inside its container so that `r` fills the container. */
export function videoStyleFor(r: CropRect, sw: number, sh: number): React.CSSProperties {
  return { position: "absolute", left: `${(-r.x / r.w) * 100}%`, top: `${(-r.y / r.h) * 100}%`, width: `${(sw / r.w) * 100}%`, height: `${(sh / r.h) * 100}%`, objectFit: "fill", maxWidth: "none" };
}
