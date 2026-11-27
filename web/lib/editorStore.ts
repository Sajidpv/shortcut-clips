import { create } from "zustand";
import { pickSection, same, SPEC_SECTIONS, type Pick, type SpecSection } from "./sections";
import type { EditSpec } from "./types";

interface EditorState {
  spec: EditSpec | null;
  past: EditSpec[];
  future: EditSpec[];
  /** Per-section undo stacks: previous values of each section's subtree. */
  sections: Partial<Record<SpecSection, Pick[]>>;
  /** Per-section redo stacks, cleared by a new edit in that section. */
  redoSections: Partial<Record<SpecSection, Pick[]>>;
  version: number; // bumps on every user change (drives autosave)
  lastKey: string; lastAt: number;
  init: (s: EditSpec) => void;
  update: (fn: (d: EditSpec) => EditSpec, coalesceKey?: string) => void;
  undo: () => void;
  redo: () => void;
  sectionUndo: (sec: SpecSection) => void;
  sectionRedo: (sec: SpecSection) => void;
}

const changed = (a: EditSpec, b: EditSpec) => SPEC_SECTIONS.filter((sec) => !same(pickSection(a, sec), pickSection(b, sec)));

export const useEditor = create<EditorState>((set, get) => ({
  spec: null, past: [], future: [], sections: {}, redoSections: {}, version: 0, lastKey: "", lastAt: 0,
  init: (s) => set({ spec: s, past: [], future: [], sections: {}, redoSections: {}, version: 0 }),
  update: (fn, key = "") => {
    const { spec, past, lastKey, lastAt } = get();
    if (!spec) return;
    const next = fn(spec);
    if (next === spec) return;
    const now = Date.now();
    const coalesce = key && key === lastKey && now - lastAt < 700;
    const sections = { ...get().sections }, redoSections = { ...get().redoSections };
    for (const sec of changed(spec, next)) { const stack = sections[sec] ?? []; if (!coalesce || !stack.length) sections[sec] = [...stack.slice(-49), pickSection(spec, sec)]; delete redoSections[sec]; }
    set((st) => ({ spec: next, past: coalesce ? past : [...past.slice(-99), spec], future: [], sections, redoSections, version: st.version + 1, lastKey: key, lastAt: now }));
  },
  undo: () => {
    const { past, spec, future } = get(); if (!past.length || !spec) return;
    const prev = past[past.length - 1], sections = { ...get().sections }, redoSections = { ...get().redoSections };
    for (const sec of changed(spec, prev)) { delete redoSections[sec]; const stack = sections[sec] ?? []; sections[sec] = stack.length && same(stack[stack.length - 1], pickSection(prev, sec)) ? stack.slice(0, -1) : []; }
    set((st) => ({ spec: prev, past: past.slice(0, -1), future: [spec, ...future], sections, redoSections, version: st.version + 1, lastKey: "" }));
  },
  redo: () => {
    const { future, spec, past } = get(); if (!future.length || !spec) return;
    const nxt = future[0], sections = { ...get().sections }, redoSections = { ...get().redoSections };
    for (const sec of changed(spec, nxt)) { sections[sec] = [...(sections[sec] ?? []), pickSection(spec, sec)]; delete redoSections[sec]; }
    set((st) => ({ spec: nxt, future: future.slice(1), past: [...past, spec], sections, redoSections, version: st.version + 1, lastKey: "" }));
  },
  sectionUndo: (sec) => {
    const { spec, past, sections, redoSections } = get(); const stack = sections[sec];
    if (!spec || !stack?.length) return;
    const top = stack[stack.length - 1];
    set((st) => ({ spec: { ...spec, ...top }, past: [...past.slice(-99), spec], future: [], sections: { ...sections, [sec]: stack.slice(0, -1) }, redoSections: { ...redoSections, [sec]: [...(redoSections[sec] ?? []), pickSection(spec, sec)] }, version: st.version + 1, lastKey: "" }));
  },
  sectionRedo: (sec) => {
    const { spec, past, sections, redoSections } = get(); const stack = redoSections[sec];
    if (!spec || !stack?.length) return;
    const top = stack[stack.length - 1];
    set((st) => ({ spec: { ...spec, ...top }, past: [...past.slice(-99), spec], future: [], redoSections: { ...redoSections, [sec]: stack.slice(0, -1) }, sections: { ...sections, [sec]: [...(sections[sec] ?? []), pickSection(spec, sec)] }, version: st.version + 1, lastKey: "" }));
  },
}));

/** Section patch helper. */
export function patch<K extends keyof EditSpec>(section: K, part: Partial<EditSpec[K]>, key?: string) {
  useEditor.getState().update((d) => ({ ...d, [section]: { ...(d[section] as object), ...(part as object) } }), key ?? `${String(section)}.${Object.keys(part)[0]}`);
}

type SeoEntry = { seo: import("./types").Seo | null; title: string };
export const useSeo = create<{ seo: import("./types").Seo | null; set: (s: import("./types").Seo | null) => void; history: SeoEntry[]; redo: SeoEntry[]; push: (e: SeoEntry) => void; pop: (cur: SeoEntry) => SeoEntry | null; unpop: (cur: SeoEntry) => SeoEntry | null; clear: () => void }>((set, get) => ({
  seo: null, history: [], redo: [],
  set: (seo) => set({ seo }),
  push: (e) => set((s) => ({ history: [...s.history.slice(-49), e], redo: [] })),
  pop: (cur) => { const h = get().history; if (!h.length) return null; set((s) => ({ history: h.slice(0, -1), redo: [...s.redo, cur] })); return h[h.length - 1]; },
  unpop: (cur) => { const r = get().redo; if (!r.length) return null; set((s) => ({ redo: r.slice(0, -1), history: [...s.history, cur] })); return r[r.length - 1]; },
  clear: () => set({ history: [], redo: [] }),
}));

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
