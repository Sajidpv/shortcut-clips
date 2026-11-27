import { create } from "zustand";
import type { EditSpec } from "./types";

interface EditorState {
  spec: EditSpec | null;
  past: EditSpec[];
  future: EditSpec[];
  version: number; // bumps on every user change (drives autosave)
  lastKey: string; lastAt: number;
  init: (s: EditSpec) => void;
  update: (fn: (d: EditSpec) => EditSpec, coalesceKey?: string) => void;
  undo: () => void;
  redo: () => void;
}

export const useEditor = create<EditorState>((set, get) => ({
  spec: null, past: [], future: [], version: 0, lastKey: "", lastAt: 0,
  init: (s) => set({ spec: s, past: [], future: [], version: 0 }),
  update: (fn, key = "") => {
    const { spec, past, lastKey, lastAt } = get();
    if (!spec) return;
    const next = fn(spec);
    if (next === spec) return;
    const now = Date.now();
    const coalesce = key && key === lastKey && now - lastAt < 700;
    set((st) => ({ spec: next, past: coalesce ? past : [...past.slice(-99), spec], future: [], version: st.version + 1, lastKey: key, lastAt: now }));
  },
  undo: () => { const { past, spec, future } = get(); if (!past.length || !spec) return; set((st) => ({ spec: past[past.length - 1], past: past.slice(0, -1), future: [spec, ...future], version: st.version + 1, lastKey: "" })); },
  redo: () => { const { future, spec, past } = get(); if (!future.length || !spec) return; set((st) => ({ spec: future[0], future: future.slice(1), past: [...past, spec], version: st.version + 1, lastKey: "" })); },
}));

/** Section patch helper. */
export function patch<K extends keyof EditSpec>(section: K, part: Partial<EditSpec[K]>, key?: string) {
  useEditor.getState().update((d) => ({ ...d, [section]: { ...(d[section] as object), ...(part as object) } }), key ?? `${String(section)}.${Object.keys(part)[0]}`);
}

export const useSeo = create<{ seo: import("./types").Seo | null; set: (s: import("./types").Seo | null) => void }>((set) => ({ seo: null, set: (seo) => set({ seo }) }));

// ---- Player ----
interface PlayerState {
  abs: number; playing: boolean; muted: boolean; loop: boolean; videoOk: boolean;
  set: (p: Partial<PlayerState>) => void;
}
export const usePlayer = create<PlayerState>((set) => ({
  abs: 0, playing: false, muted: false, loop: true, videoOk: true,
  set: (p) => set(p),
}));
export const videoRef: { current: HTMLVideoElement | null } = { current: null };

export function seekAbs(t: number) {
  usePlayer.getState().set({ abs: t });
  const v = videoRef.current;
  if (v && usePlayer.getState().videoOk) { try { v.currentTime = t; } catch {} }
}
export function setPlaying(on: boolean) {
  const v = videoRef.current;
  const p = usePlayer.getState();
  const spec = useEditor.getState().spec;
  if (on && spec && (p.abs >= spec.end - 0.05 || p.abs < spec.start)) seekAbs(spec.start);
  usePlayer.setState({ playing: on });
  if (v && p.videoOk) { if (on) v.play().catch(() => {}); else v.pause(); }
}
