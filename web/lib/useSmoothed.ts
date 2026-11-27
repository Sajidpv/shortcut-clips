import { useEffect, useRef, useState } from "react";

const STAGES = [1 / 3, 2 / 3, 1];
const nextBoundary = (v: number, bounds: number[]) => bounds.find((b) => b > v + 1e-6) ?? 1;

/**
 * Smooths jumpy server progress: between events, creeps toward a ceiling
 * (last value + 50% of the gap to the next stage boundary) at the observed rate.
 * Never exceeds the ceiling and never goes backwards (until `resetKey` changes).
 */
export function useSmoothed(target: number, active: boolean, resetKey: string, bounds: number[] = STAGES): number {
  const [disp, setDisp] = useState(target);
  const st = useRef<{ target: number; at: number; rate: number; disp: number; key: string } | null>(null);

  useEffect(() => {
    const now = Date.now();
    if (!st.current) st.current = { target, at: now, rate: 0, disp: target, key: resetKey };
    const s = st.current;
    if (s.key !== resetKey) { st.current = { target, at: now, rate: 0, disp: target, key: resetKey }; setDisp(target); return; }
    if (target !== s.target) {
      const dt = (now - s.at) / 1000;
      if (target > s.target && dt > 0.2) { const r = (target - s.target) / dt; s.rate = s.rate ? 0.5 * s.rate + 0.5 * r : r; }
      s.target = target; s.at = now;
      if (target > s.disp) { s.disp = target; setDisp(target); }
    }
  }, [target, resetKey]);

  useEffect(() => {
    if (!active) return;
    const h = setInterval(() => {
      const s = st.current;
      if (!s) return;
      const ceil = s.target + 0.5 * (nextBoundary(s.target, bounds) - s.target);
      const rate = s.rate > 0 ? s.rate : (ceil - s.target) / 8;
      const v = Math.min(ceil, s.target + (rate * (Date.now() - s.at)) / 1000);
      if (v > s.disp) { s.disp = v; setDisp(v); }
    }, 250);
    return () => clearInterval(h);
  }, [active, bounds]);

  return active && target < 1 ? Math.max(disp, target) : target;
}
