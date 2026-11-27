import type { EditSpec, TranscriptWord, CaptionsSpec } from "./types";

export const DEFAULT_SPEC: EditSpec = {
  start: 0, end: 30, aspect: "9:16",
  layout: { mode: "auto_face", bg_color: "#000000", zoom: 1 },
  captions: {
    enabled: true, template_id: "bold_pop", font: "Montserrat-ExtraBold", size: 0.06, color: "#FFFFFF",
    highlight_color: "#FFE600", stroke_color: "#000000", stroke_width: 0.006, bg_box: false,
    bg_color: "#000000AA", uppercase: true, words_per_line: 3, x: 0.5, y: 0.72, animation: "pop",
    auto_emoji: false, keyword_highlight: true, word_edits: {},
  },
  hook: { enabled: true, text: "", duration: 3, style: "bar", y: 0.12, font: "Anton", size: 0.05, color: "#000000", bg_color: "#FFFFFF" },
  handle: { enabled: false, text: "@myhandle", platform: "youtube", x: 0.5, y: 0.92, opacity: 0.85, size: 0.03, color: "#FFFFFF", logo_asset_id: null },
  texts: [], stickers: [],
  music: { enabled: false, asset_id: null, volume: 0.15, duck: true, fade_in: 1, fade_out: 1.5, offset: 0 },
  effects: { progress_bar: false, progress_color: "#FFE600", auto_zoom: false },
  audio: { remove_silence: false, remove_fillers: false, normalize: true },
  broll: [], export: { resolution: "1080p" },
};

const isObj = (v: unknown): v is Record<string, unknown> => !!v && typeof v === "object" && !Array.isArray(v);

/** Deep merge: objects merge recursively, arrays and scalars replace. Unknown keys preserved. */
export function deepMerge<T>(base: T, patch: unknown): T {
  if (!isObj(base) || !isObj(patch)) return (patch === undefined ? base : patch) as T;
  const out: Record<string, unknown> = { ...base };
  for (const [k, v] of Object.entries(patch)) {
    out[k] = isObj(v) && isObj(out[k]) ? deepMerge(out[k], v) : v === undefined ? out[k] : v;
  }
  return out as T;
}
export const withDefaults = (spec: unknown): EditSpec => deepMerge(DEFAULT_SPEC, spec);

export const ASPECT_RATIO: Record<string, number> = { "9:16": 9 / 16, "1:1": 1, "4:5": 4 / 5, "16:9": 16 / 9 };

export interface CapWord { idx: number; text: string; s: number; e: number; hidden: boolean }
export interface CapGroup { words: CapWord[]; s: number; e: number }

/** Words inside the clip (absolute transcript words overlapping [start,end]); idx is index in the clip word list. */
export function clipWords(words: TranscriptWord[], start: number, end: number): TranscriptWord[] {
  return words.filter((w) => w.e > start && w.s < end);
}

/** Same algorithm as worker: consecutive words grouped; break after sentence punctuation or at > words_per_line. */
export function groupWords(words: TranscriptWord[], wpl: number, edits: Record<string, string> = {}, rel = 0): CapGroup[] {
  const groups: CapGroup[] = [];
  let cur: CapWord[] = [];
  const flush = () => {
    if (cur.length) groups.push({ words: cur, s: cur[0].s, e: cur[cur.length - 1].e });
    cur = [];
  };
  words.forEach((w, idx) => {
    const edit = edits[String(idx)];
    const hidden = edit === "";
    const text = edit !== undefined ? edit : w.w;
    if (hidden) return;
    cur.push({ idx, text, s: w.s - rel, e: w.e - rel, hidden });
    if (/[.!?…]$/.test(text.trim()) || cur.length >= Math.max(1, wpl)) flush();
  });
  flush();
  return groups;
}

/** Current group and active word at time t (relative to clip start). */
export function activeAt(groups: CapGroup[], t: number): { group: CapGroup | null; wordPos: number } {
  let g: CapGroup | null = null;
  for (let i = 0; i < groups.length; i++) {
    const next = groups[i + 1];
    if (t >= groups[i].s && (!next || t < next.s)) { g = groups[i]; break; }
  }
  if (!g || t > g.e + 0.6) return { group: null, wordPos: -1 };
  let pos = 0;
  g.words.forEach((w, i) => { if (t >= w.s) pos = i; });
  return { group: g, wordPos: pos };
}

const STOP = new Set("the a an and or but of to in on at is are was were be it this that for with as by you i we they he she not so if".split(" "));
export function isKeyword(w: string): boolean {
  const c = w.replace(/[^\p{L}\p{N}]/gu, "").toLowerCase();
  return c.length >= 6 && !STOP.has(c);
}

const EMOJI_MAP: [RegExp, string][] = [[/money|dollar|cash|rich/i, "💰"], [/fire|hot|burn/i, "🔥"], [/love|heart/i, "❤️"], [/laugh|funny|lol/i, "😂"], [/mind|think|brain/i, "🧠"], [/amazing|wow|incredible/i, "🤯"], [/win|success|best/i, "🏆"], [/time|clock/i, "⏰"]];
export function emojiFor(w: string): string | null {
  for (const [re, e] of EMOJI_MAP) if (re.test(w)) return e;
  return null;
}

export function hexToRgba(hex: string, extraAlpha = 1): string {
  let h = hex.replace("#", "");
  if (h.length === 3) h = h.split("").map((c) => c + c).join("");
  const r = parseInt(h.slice(0, 2), 16), g = parseInt(h.slice(2, 4), 16), b = parseInt(h.slice(4, 6), 16);
  const a = h.length >= 8 ? parseInt(h.slice(6, 8), 16) / 255 : 1;
  return `rgba(${r},${g},${b},${(a * extraAlpha).toFixed(3)})`;
}

export const FALLBACK_FONTS = ["Montserrat-ExtraBold", "Bebas-Neue", "Anton", "Poppins-Bold", "Inter-Bold", "Permanent-Marker"];
export function cssFont(name: string): { family: string; weight: number } {
  const n = name.toLowerCase();
  if (n.startsWith("montserrat")) return { family: "Montserrat, sans-serif", weight: 800 };
  if (n.startsWith("bebas")) return { family: "'Bebas Neue', Impact, sans-serif", weight: 400 };
  if (n.startsWith("anton")) return { family: "Anton, Impact, sans-serif", weight: 400 };
  if (n.startsWith("poppins")) return { family: "Poppins, sans-serif", weight: 700 };
  if (n.startsWith("inter")) return { family: "Inter, sans-serif", weight: 700 };
  if (n.startsWith("permanent")) return { family: "'Permanent Marker', cursive", weight: 400 };
  return { family: `'${name}', Inter, sans-serif`, weight: 700 };
}

export function fmtTime(s: number): string {
  const m = Math.floor(s / 60), r = s - m * 60;
  return `${m}:${r.toFixed(1).padStart(4, "0")}`;
}
export type { CaptionsSpec };
