import { DEFAULT_SPEC, deepMerge } from "./editSpec";
import type { ProviderState, ProviderTestResult, ProviderId, SetupItem, SetupState, SetupTask, Asset, BrandKit, Clip, EditSpec, Health, NewProjectBody, Project, Render, Settings, Template, Transcript } from "./types";

const TEXT = `Most people think success comes from working harder. It does not. The real secret is deciding what to ignore. When I started my first company I said yes to everything. Every meeting, every request, every shiny idea. Within a year I was exhausted and the business was going nowhere. Then a mentor told me something that changed my mind completely. He said your focus is the most valuable asset you own. Guard it like money. So I made a list of the three things that actually moved the needle. Everything else got a polite no. Revenue doubled in six months. Here is the framework I used. First, write down every task you did last week. Second, circle the ones that produced a result you can measure. Third, delete or delegate everything else. It sounds simple and it is. The hard part is the discomfort of disappointing people. You will feel guilty. You will worry they will leave. Most of them never notice. The ones who do respect you more for having boundaries. Now let me tell you about the biggest mistake I made. I hired fast and fired slow. A bad hire costs ten times their salary in lost momentum. Today I run a tiny team of five and we ship more than companies with fifty. Culture is not free snacks or a ping pong table. Culture is what you tolerate. If you tolerate mediocre work you will get more of it. Raise the bar and people rise to meet it. Another lesson came from failure. Our biggest product launch flopped in front of ten thousand people. I wanted to hide for a month. Instead I published the numbers openly and asked for feedback. The response was incredible. Customers redesigned half the product with us in public. That flop became our best marketing story. Failure is only fatal when you refuse to learn from it. So what should you do tomorrow morning? Pick one thing. Just one. Do it before you check your phone. Momentum is built from small wins stacked every single day. Do not wait for motivation. Build a system that works when you are tired. Systems beat willpower every time. If this helped, share it with a friend who needs to hear it. And remember that the goal is not to be busy. The goal is to be effective, free, and proud of what you build.`;

export function mockTranscript(): Transcript {
  const toks = TEXT.split(/\s+/);
  let t = 12;
  const words = toks.map((w, i) => {
    const len = 0.22 + Math.min(w.length, 10) * 0.025;
    const s = t, e = t + len;
    t = e + (/[.,!?]$/.test(w) ? 0.3 : 0.04);
    return { i, w, s: +s.toFixed(2), e: +e.toFixed(2) };
  });
  return { language: "en", words };
}

const tr = mockTranscript();
const END = tr.words[tr.words.length - 1].e;

const TITLES = [
  ["Stop saying yes to everything", "Focus is your most valuable asset", 94],
  ["The 3-step focus framework", "Write, circle, delete. That is it.", 88],
  ["Hire fast, fire slow was my biggest mistake", "A bad hire costs 10x their salary", 81],
  ["Culture is what you tolerate", "Forget the ping pong table...", 73],
  ["Our launch flopped in front of 10,000 people", "I wanted to hide for a month", 66],
  ["Do this tomorrow morning", "Pick one thing. Before your phone.", 52],
] as const;

export function mockSeo(title: string, tone = "neutral", n = 0): import("./types").Seo {
  const t = title.length > 40 ? title.slice(0, 40).trim() : title;
  const pre = tone === "hype" ? "INSANE: " : tone === "funny" ? "lol, " : tone === "educational" ? "Learn: " : "";
  return {
    titles: [
      { style: "simple", text: `${pre}${t} #shorts #business` },
      { style: "hook", text: `Nobody tells you this about focus #shorts #mindset` },
      { style: "clickbait", text: `I stopped doing this and doubled revenue #shorts #money` },
      { style: "question", text: `Are you saying yes to the wrong things? #shorts #focus` },
      { style: "number", text: `3 steps to get your focus back #shorts #productivity` },
    ].map((x) => (n ? { ...x, text: x.text.replace("#shorts", `v${n} #shorts`) } : x)),
    selected_title: 0,
    description: `${t}. Here is the one habit that changed how I run my company.\n\nMost founders say yes to everything and burn out. In this clip I share the three-step focus framework: write down last week's tasks, circle what produced measurable results, and delete or delegate the rest. It is simple, and it works for solo creators and small teams alike.\n\nThe hard part is being comfortable disappointing people. Most never notice, and the ones who do respect your boundaries. Try it for one week and see what changes.\n\nWhat is the one thing you will stop doing tomorrow? Tell me in the comments, like the video if it helped and subscribe for more practical founder lessons.\n\n#shorts #business #mindset #focus #productivity`,
    hashtags: ["#shorts", "#business", "#mindset", "#focus", "#productivity", "#entrepreneur", "#founderlife", "#timemanagement", "#startuptips", "#saynotoeverything"],
    keywords: ["how to focus on what matters", "founder productivity tips", "stop saying yes to everything", "time management for entrepreneurs", "focus framework", "how to prioritize tasks", "small team big results", "business mindset shorts", "delegate tasks founder", "avoid burnout startup"],
    trend_sources: ["youtube autocomplete: how to focus on work", "youtube autocomplete: founder productivity"],
  };
}

function mkClips(pid: string): Clip[] {
  const span = (END - 14) / TITLES.length;
  return TITLES.map(([title, hook, score], i) => {
    const start = +(14 + i * span).toFixed(1);
    return {
      id: `c${i + 1}`, project_id: pid, start_s: start, end_s: +(start + Math.min(span - 1, 28)).toFixed(1),
      title, hook, score, reason: "Strong opening claim, clear payoff within the clip and a quotable closing line that invites sharing.",
      hashtags: ["#mindset", "#business", "#focus", "#productivity"],
      description: `${title}. ${hook} Follow for more practical founder lessons.`, thumbnail_url: null, seo: mockSeo(title), original: { start_s: start, end_s: +(start + Math.min(span - 1, 28)).toFixed(1), title, hook, seo: mockSeo(title) },
    };
  });
}

const TEMPLATES: Template[] = [
  { id: "bold_pop", name: "Bold Pop", preview_text: "BIG IDEAS", spec: { font: "Montserrat-ExtraBold", color: "#FFFFFF", highlight_color: "#FFE600", stroke_color: "#000000", stroke_width: 0.006, bg_box: false, uppercase: true, animation: "pop", words_per_line: 3 } },
  { id: "karaoke", name: "Karaoke", preview_text: "sing along", spec: { font: "Poppins-Bold", color: "#FFFFFF", highlight_color: "#22D3EE", stroke_color: "#000000", stroke_width: 0.005, uppercase: false, animation: "karaoke", words_per_line: 4 } },
  { id: "minimal", name: "Minimal", preview_text: "Quiet and clean", spec: { font: "Inter-Bold", color: "#FFFFFF", highlight_color: "#FFFFFF", stroke_color: "#000000", stroke_width: 0.003, size: 0.045, uppercase: false, animation: "none", words_per_line: 5 } },
  { id: "boxed", name: "Boxed", preview_text: "In a box", spec: { font: "Poppins-Bold", color: "#FFFFFF", highlight_color: "#FACC15", stroke_width: 0, bg_box: true, bg_color: "#000000CC", uppercase: false, animation: "pop", words_per_line: 3 } },
  { id: "neon", name: "Neon", preview_text: "GLOW UP", spec: { font: "Bebas-Neue", color: "#E0F2FE", highlight_color: "#FF2E93", stroke_color: "#FF2E93", stroke_width: 0.004, size: 0.075, uppercase: true, animation: "bounce", words_per_line: 3 } },
  { id: "typewriter", name: "Typewriter", preview_text: "typed live", spec: { font: "Inter-Bold", color: "#F5F5F5", highlight_color: "#A3E635", stroke_width: 0.004, uppercase: false, animation: "typewriter", words_per_line: 4 } },
  { id: "two_tone", name: "Two Tone", preview_text: "TWO TONES", spec: { font: "Anton", color: "#FFFFFF", highlight_color: "#FF5A36", stroke_width: 0.005, size: 0.07, uppercase: true, animation: "pop", words_per_line: 2 } },
  { id: "big_hook", name: "Big Hook", preview_text: "HOOK FIRST", spec: { font: "Anton", color: "#FFFFFF", highlight_color: "#C6FF3D", stroke_width: 0.007, size: 0.08, uppercase: true, animation: "pop", words_per_line: 2, hook_enabled: true } },
];

interface DB {
  projects: Project[]; clips: Record<string, Clip & { edit_spec: EditSpec }>; renders: (Render & { _t0: number })[];
  kits: BrandKit[]; assets: Asset[]; settings: Settings; t0: Record<string, number>; n: number;
}

function seed(): DB {
  const pid = "p_demo";
  const clips = mkClips(pid);
  const db: DB = {
    projects: [
      { id: pid, youtube_url: "https://www.youtube.com/watch?v=dQw4w9WgXcQ", title: "How I Built a 7-Figure Company With 5 People", ai_provider: "claude_api", ai_model: "claude-sonnet-5-5", thumbnail_url: null, duration_s: 1260, status: "ready", step: null, progress: 1, error: null, created_at: Math.floor(Date.now() / 1000) - 3600, clip_count: clips.length },
      { id: "p_err", youtube_url: "https://www.youtube.com/watch?v=abc123def45", title: "A 36 minute podcast episode", thumbnail_url: null, duration_s: 2160, status: "error", step: "analyzing", progress: 0.9, error: "Ollama model qwen2.5:7b is not downloaded. Run: ollama pull qwen2.5:7b", error_code: "provider_failed", created_at: Math.floor(Date.now() / 1000) - 600, clip_count: 0 },
    ],
    clips: {}, renders: [
      { id: "r_seed1", clip_id: "c1", status: "done", progress: 1, output_url: null, srt_url: "/api/media/renders/r_seed1.srt", error: null, created_at: Math.floor(Date.now() / 1000) - 600, _t0: 0 },
      { id: "r_seed2", clip_id: "c2", status: "error", progress: 0.4, output_url: null, srt_url: null, error: "ffmpeg exited with code 1 while compositing the overlay track", created_at: Math.floor(Date.now() / 1000) - 900, _t0: 0 },
    ],
    kits: [{ id: "bk1", name: "Default kit", handle: "@shortcutclips", platform: "youtube", logo_asset_id: "a_logo1", fonts: ["Anton"], colors: ["#C6FF3D", "#FFFFFF"], defaults: { captions: { template_id: "bold_pop" } as never, handle: { enabled: true, text: "@shortcutclips" } as never }, is_default: true }],
    assets: [
      { id: "a_m1", kind: "music", name: "Calm Drive.mp3", url: "/api/media/assets/music/calm.mp3", duration_s: 92, license_note: "CC0" },
      { id: "a_m2", kind: "music", name: "Night Pulse.mp3", url: "/api/media/assets/music/pulse.mp3", duration_s: 121, license_note: "CC0" },
      { id: "a_logo1", kind: "logo", name: "logo.png", url: "/api/media/assets/logo/logo.png", duration_s: null, license_note: null },
      { id: "a_s1", kind: "sticker", name: "arrow.png", url: "/api/media/assets/sticker/arrow.png", duration_s: null, license_note: null },
    ],
    settings: { ai_provider: "claude_api", openai_model: "gpt-4.1-mini", gemini_model: "gemini-3.5-flash", claude_model: "claude-sonnet-5-5", ollama_model: "qwen2.5:7b", whisper_model: "small", default_template: "bold_pop", default_brand_kit_id: "bk1", anthropic_key_set: true },
    t0: {}, n: 10,
  };
  for (const c of clips) {
    db.clips[c.id] = { ...c, edit_spec: deepMerge(DEFAULT_SPEC, { start: c.start_s, end: c.end_s, hook: { text: c.hook }, handle: { enabled: true, text: "@shortcutclips" } }) };
  }
  return db;
}

let db: DB | null = null;
const KEY = "sc_mock_db_v3";
function load(): DB {
  if (db) return db;
  try { const s = localStorage.getItem(KEY); if (s) { db = JSON.parse(s); return db!; } } catch {}
  db = seed();
  return db;
}
function save() { try { localStorage.setItem(KEY, JSON.stringify(db)); } catch {} }

function tick(p: Project, d: DB): Project {
  const t0 = d.t0[p.id];
  if (t0 && (p.status === "queued" || p.status === "downloading" || p.status === "transcribing" || p.status === "analyzing" || p.status === "rendering")) {
    const el = (Date.now() - t0) / 1000, tot = 9;
    if (el >= tot) { p.status = "ready"; p.step = null; p.progress = 1; p.tasks = undefined; p.clip_count = p.output_mode === "clips" || !p.output_mode ? 6 : 0; delete d.t0[p.id]; if (p.output_mode === "mashup") { p.mashup_url = `/media/projects/${p.id}/mashup.mp4`; p.mashup_segments = 6; } else if (p.output_mode === "split") { p.split_parts = Array.from({ length: p.split_count || 8 }, (_, index) => ({ index: index + 1, output_url: `/media/projects/${p.id}/split/part_${String(index + 1).padStart(2, "0")}.mp4`, duration_s: +(900 / (p.split_count || 8)).toFixed(2) })); } else if (!d.clips.c1 || d.clips.c1.project_id !== p.id) { const cl = mkClips(p.id); cl.forEach((c, i) => { const id = `${p.id}_c${i + 1}`; d.clips[id] = { ...c, id, edit_spec: deepMerge(DEFAULT_SPEC, { start: c.start_s, end: c.end_s, hook: { text: c.hook } }) }; }); } save(); }
    else { const f = Math.floor(el / 1.8) * 1.8 / tot; p.elapsed_s = Math.floor(el); p.eta_s = Math.max(0, Math.round(tot - el));
      p.tasks = p.output_mode === "split" ? undefined : f >= 0.15 && f < 0.7 ? [{ id: "dl", label: "Downloading video", progress: Math.min(1, f * 2), detail: `${Math.round(f * 600)} MB of 936 MB · 7.8 MB/s` }, { id: "tr", label: "Transcribing", progress: Math.max(0, f - 0.15), detail: "Speech-to-text on downloaded audio" }] : undefined;
      p.status = p.output_mode === "split" ? f < 0.7 ? "downloading" : "rendering" : f < 0.3 ? "downloading" : f < 0.6 ? "transcribing" : "analyzing";
      p.step = p.output_mode === "split" ? f < 0.7 ? "Downloading video" : "Creating parts" : f < 0.3 ? `Downloading video: ${Math.round(f * 3000)} MB of 936 MB · 7.8 MB/s · 0:${String(Math.round(10 - f * 30)).padStart(2, "0")} left` : p.status; p.progress = f; }
  }
  return p;
}
function tickRender(r: Render & { _t0: number }) {
  if (r.status === "done" || r.status === "error") return r;
  const f = (Date.now() - r._t0) / 4000;
  if (f >= 1) { r.status = "done"; r.progress = 1; r.output_url = null; r.srt_url = "/api/media/renders/" + r.id + ".srt"; }
  else { r.status = "rendering"; r.progress = f; }
  return r;
}
// ---- setup fixtures (persisted separately)
interface MSetup { installed: string[]; tasks: (SetupTask & { _t0: number })[]; whisper: Record<string, boolean>; ytdlp: boolean; face: boolean; music: boolean; running: boolean; n: number }
const SKEY = "sc_mock_setup_v1";
let msetup: MSetup | null = null;
function ms(): MSetup {
  if (msetup) return msetup;
  try { const s = localStorage.getItem(SKEY); if (s) { msetup = JSON.parse(s); return msetup!; } } catch {}
  msetup = { installed: ["llama3.2:3b"], tasks: [], whisper: { tiny: true, base: true, small: false, medium: false, "large-v3": false }, ytdlp: false, face: false, music: false, running: true, n: 0 };
  return msetup;
}
const msave = () => { try { localStorage.setItem(SKEY, JSON.stringify(msetup)); } catch {} };
function mtick(): MSetup {
  const m = ms();
  for (const t of m.tasks) {
    if (t.status !== "running") continue;
    const f = (Date.now() - t._t0) / 3000;
    if (f >= 1) {
      t.status = "done"; t.progress = 1; t.detail = null;
      if (t.kind === "ollama_pull" && t.target && !m.installed.includes(t.target)) m.installed.push(t.target);
      if (t.kind === "whisper_download" && t.target) m.whisper[t.target] = true;
      if (t.kind === "ytdlp_update") { t.detail = m.ytdlp ? "Already up to date" : "Updated to 2026.11.20"; m.ytdlp = true; }
      if (t.kind === "face_model_download") m.face = true;
      if (t.kind === "music_generate") m.music = true;
    } else { t.progress = f; t.detail = `${(f * 4.7).toFixed(1)} GB of 4.7 GB · 18 MB/s · 0:${String(Math.ceil(3 - f * 3)).padStart(2, "0")} left`; }
  }
  msave();
  return m;
}
const ollamaState = (d: DB): string => {
  let o: string | null = null; try { o = localStorage.getItem("sc_mock_ollama"); } catch {}
  if (o) return o;
  const m = mtick();
  if (m.tasks.some((t) => t.kind === "ollama_pull" && t.status === "running")) return "downloading";
  if (!m.running) return "not_running";
  return m.installed.includes(d.settings.ollama_model) ? "ok" : "model_missing";
};
function mockSetup(d: DB): SetupState {
  const m = mtick(); const os = ollamaState(d);
  const pull = m.tasks.find((t) => t.kind === "ollama_pull" && t.status === "running");
  const wt = m.tasks.find((t) => t.kind === "whisper_download" && t.status === "running");
  const items: SetupItem[] = [
    { id: "ffmpeg", label: "Video engine (ffmpeg)", status: "ok", detail: "8.1.1", actions: [] },
    { id: "ytdlp", label: "YouTube downloader", status: m.ytdlp ? "ok" : "outdated", detail: m.ytdlp ? "2026.11.20" : "2026.11.10", actions: ["update"] },
    { id: "whisper", label: "Speech-to-text model", status: wt ? "downloading" : m.whisper[d.settings.whisper_model] ? "ok" : "missing", detail: d.settings.whisper_model, actions: m.whisper[d.settings.whisper_model] ? [] : ["download"], progress: wt ? wt.progress : 0.4 },
    { id: "face_model", label: "Face detection model", status: m.face ? "ok" : "missing", actions: m.face ? [] : ["download"] },
    { id: "claude", label: "Claude API", status: d.settings.anthropic_key_set ? "ok" : "missing", detail: d.settings.anthropic_key_set ? "key set" : undefined, actions: ["set_key", "test"] },
    { id: "ollama", label: "Ollama (local AI)", status: os, detail: d.settings.ollama_model, actions: os === "ok" ? [] : os === "not_installed" ? ["install_help"] : os === "not_running" ? ["start"] : ["pull"], progress: pull?.progress ?? 0 },
    { id: "claude_code", label: "Claude Code (your Claude plan)", status: "ok", detail: "2.0.1 · signed in", actions: [] },
    { id: "openai", label: "ChatGPT / OpenAI API", status: "missing", actions: ["set_key", "test"] },
    { id: "gemini", label: "Google Gemini API", status: "missing", actions: ["set_key", "test"] },
    { id: "music", label: "Bundled music", status: m.music ? "ok" : "missing", actions: m.music ? [] : ["generate"] },
  ];
  const ready: ProviderId[] = ["basic", "claude_code"];
  if (d.settings.anthropic_key_set) ready.push("claude_api");
  if (os === "ok") ready.push("ollama");
  return { items, ready_providers: ready, can_start: true };
}

// ---- provider state (Round 6)
interface MProv { keys: Record<string, boolean>; models: Record<string, string>; tests: Record<string, ProviderTestResult> }
const PKEY = "sc_mock_providers_v1";
let mprov: MProv | null = null;
function mp(): MProv {
  if (mprov) return mprov;
  try { const s = localStorage.getItem(PKEY); if (s) { mprov = JSON.parse(s); return mprov!; } } catch {}
  mprov = { keys: { claude_api: true }, models: {}, tests: {} };
  return mprov;
}
const psave = () => { try { localStorage.setItem(PKEY, JSON.stringify(mprov)); } catch {} };
const SUGGEST: Record<string, string[]> = { claude_api: ["claude-sonnet-5-5", "claude-opus-4-5", "claude-haiku-4-5"], claude_code: ["sonnet", "opus"], openai: ["gpt-4.1-mini", "gpt-4.1", "gpt-4o-mini"], gemini: ["gemini-3.5-flash", "gemini-3.5-flash-lite", "gemini-3.8-flash"] };
const DEFMODEL: Record<string, string> = { claude_api: "claude-sonnet-5-5", claude_code: "sonnet", openai: "gpt-4.1-mini", gemini: "gemini-3.5-flash", ollama: "qwen2.5:7b" };
function mockProviders(d: DB): ProviderState[] {
  const m = mp(), os = ollamaState(d);
  const meta: [ProviderState["id"], string, string, boolean][] = [
    ["basic", "Basic (no AI)", "Instant, rule-based picks. No setup.", false], ["ollama", "Local (Ollama)", "Runs on this Mac. Free, private.", false],
    ["claude_code", "Claude (your Claude plan)", "Uses your Claude plan via the Claude Code login. No API key.", false], ["claude_api", "Claude API", "Paid API key from Anthropic.", true],
    ["openai", "ChatGPT / OpenAI API", "Paid API key. A ChatGPT Plus plan does not include API access.", true], ["gemini", "Google Gemini API", "Free tier available with a key from Google AI Studio.", true],
  ];
  return meta.map(([id, label, note, needs_key]) => {
    const key_set = id === "claude_api" ? d.settings.anthropic_key_set || !!m.keys[id] : !!m.keys[id];
    const last = m.tests[id] ?? null;
    let status: ProviderState["status"] = "ready";
    if (id === "ollama") status = os === "ok" ? "ready" : os === "downloading" ? "model_missing" : (os as ProviderState["status"]);
    else if (needs_key && !key_set) status = "needs_key";
    else if (last && !last.ok) status = "error";
    else if (id !== "basic" && !last) status = "untested";
    return { id, label, note, status, detail: last && !last.ok ? last.error : null, needs_key, key_set, model: id === "basic" ? null : id === "ollama" ? d.settings.ollama_model : m.models[id] || DEFMODEL[id], models_suggested: SUGGEST[id], installed_models: id === "ollama" ? ms().installed : undefined, version: id === "claude_code" ? "2.0.1" : undefined, last_test: last };
  });
}

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));
const clipOf = (d: DB, id: string) => { const c = d.clips[id]; if (!c) throw new Error("Clip not found"); return c; };
const mockThumbnailUrl = (time: number) => {
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="480" height="854"><defs><linearGradient id="g" x2="0" y2="1"><stop stop-color="#334155"/><stop offset="1" stop-color="#111827"/></linearGradient></defs><rect width="480" height="854" fill="url(#g)"/><text x="24" y="790" fill="white" font-size="32">Frame at ${time}s</text></svg>`;
  return `data:image/svg+xml,${encodeURIComponent(svg)}`;
};
const mockThumbnailSuggestions = (c: Clip) => Array.from({ length: 6 }, (_, index) => {
  const time_s = +(c.start_s + (c.end_s - c.start_s) * (index + 1) / 7).toFixed(2);
  return { index, time_s, url: mockThumbnailUrl(time_s) };
});
const enrich = (d: DB, r: Render): Render => { const c = d.clips[r.clip_id]; return { ...r, seo: c?.seo, title: c?.seo ? c.seo.titles[c.seo.selected_title]?.text : c?.title, hashtags: c?.hashtags, description: c?.description }; };

function newRender(d: DB, clip_id: string, spec?: unknown): Render & { _t0: number } {
  const r = { id: `r${++d.n}`, clip_id, status: "queued" as const, progress: 0, output_url: null, srt_url: null, error: null, created_at: Math.floor(Date.now() / 1000), _t0: Date.now() };
  d.renders.unshift(r); void spec; return r;
}

export async function mockRequest(method: string, path: string, body?: unknown): Promise<unknown> {
  const r = await mockRequestInner(method, path, body);
  return r instanceof Blob || r === undefined ? r : JSON.parse(JSON.stringify(r));
}

async function mockRequestInner(method: string, path: string, body?: unknown): Promise<unknown> {
  await sleep(120);
  const d = load();
  const [p, qs] = path.split("?");
  const q = new URLSearchParams(qs || "");
  const b = (body ?? {}) as Record<string, unknown>;
  let m: RegExpMatchArray | null;
  const R = (re: RegExp) => (m = p.match(re));
  const M = method.toUpperCase();

  if (p === "/health" ) return { ok: true, ffmpeg: true, whisper_models: ["tiny", "base", "small"], ollama_up: ollamaState(d) !== "not_running" && ollamaState(d) !== "not_installed", ollama_models: ms().installed, ollama_model_ready: ms().installed.includes(d.settings.ollama_model), anthropic_key_set: d.settings.anthropic_key_set, providers_available: { claude: d.settings.anthropic_key_set ? { available: true } : { available: false, reason: "Anthropic API key missing" }, ollama: ms().installed.includes(d.settings.ollama_model) ? { available: true } : { available: false, reason: "Ollama model not downloaded" }, basic: { available: true } } } satisfies Health;
  if (p === "/projects" && M === "POST") {
    const nb = b as unknown as NewProjectBody;
    let host = "";
    try { host = new URL(nb.url).hostname.toLowerCase(); } catch {}
    if (!["youtube.com", "youtu.be", "facebook.com", "fb.watch", "instagram.com", "tiktok.com", "vimeo.com", "twitch.tv", "x.com", "twitter.com"].some((domain) => host === domain || host.endsWith(`.${domain}`))) {
      throw new Error("That does not look like a supported public video platform URL.");
    }
    const id = `p${++d.n}`;
    const pr: Project = { id, youtube_url: nb.url, title: "Untitled video from YouTube", thumbnail_url: null, duration_s: 900, status: "queued", step: "queued", progress: 0, error: null, created_at: Math.floor(Date.now() / 1000), clip_count: 0, output_mode: nb.output_mode ?? "clips", mashup_url: null, mashup_segments: 0, split_parts: [], split_count: nb.max_clips };
    d.projects.unshift(pr); d.t0[id] = Date.now(); save(); return pr;
  }
  if (p === "/projects") { d.projects.forEach((x) => tick(x, d)); return d.projects; }
  if (R(/^\/projects\/([^/]+)\/transcript$/)) return tr;
  if (R(/^\/projects\/([^/]+)\/clips$/)) {
    const id = m![1];
    return Object.values(d.clips).filter((c) => c.project_id === id).map((c) => { const { edit_spec, ...rest } = c; void edit_spec; return rest; }).sort((a, b) => b.score - a.score);
  }
  if (R(/^\/projects\/([^/]+)\/(cancel|retry)$/)) {
    const pr = d.projects.find((x) => x.id === m![1])!;
    if (m![2] === "cancel") { pr.status = "cancelled"; delete d.t0[pr.id]; } else { pr.status = "queued"; pr.error = null; pr.error_code = null; pr.progress = 0; pr.mashup_url = null; pr.split_parts = []; d.t0[pr.id] = Date.now(); if (typeof b.ai_provider === "string") d.settings.ai_provider = b.ai_provider as never; }
    save(); return pr;
  }
  if (R(/^\/projects\/([^/]+)$/)) {
    const i = d.projects.findIndex((x) => x.id === m![1]);
    if (i < 0) throw new Error("Project not found");
    if (M === "DELETE") { d.projects.splice(i, 1); save(); return { ok: true }; }
    return tick(d.projects[i], d);
  }
  if (R(/^\/clips\/([^/]+)\/thumbnail-suggestions$/) && M === "POST") {
    return { suggestions: mockThumbnailSuggestions(clipOf(d, m![1])) };
  }
  if (R(/^\/clips\/([^/]+)\/thumbnail$/) && M === "POST") {
    const c = clipOf(d, m![1]);
    const index = b.index;
    if (typeof index !== "number" || !Number.isInteger(index) || index < 0 || index >= 6) throw new Error("Thumbnail index must be an integer from 0 to 5.");
    c.thumbnail_url = mockThumbnailSuggestions(c)[index].url;
    save();
    return c;
  }
  if (R(/^\/clips\/([^/]+)\/thumbnail\/generate$/) && M === "POST") {
    const c = clipOf(d, m![1]);
    const index = b.index;
    if (typeof index !== "number" || !Number.isInteger(index) || index < 0 || index >= 6) throw new Error("Select a suggested frame first.");
    c.thumbnail_url = mockThumbnailSuggestions(c)[index].url;
    save();
    return c;
  }
  if (R(/^\/clips\/([^/]+)\/duplicate$/)) {
    const c = clipOf(d, m![1]); const id = `c${++d.n}`;
    d.clips[id] = { ...JSON.parse(JSON.stringify(c)), id, title: c.title + " (copy)" }; save(); return d.clips[id];
  }
  if (R(/^\/clips\/([^/]+)\/croppath$/)) {
    const c = clipOf(d, m![1]); const A = q.get("aspect") === "1:1" ? 1 : q.get("aspect") === "4:5" ? 0.8 : q.get("aspect") === "16:9" ? 16 / 9 : 9 / 16;
    const SW = 1920, SH = 1080, dur = c.end_s - c.start_s, h = SH, w = Math.min(SW, SH * A);
    const mk = (cw: number, off: number) => Array.from({ length: Math.ceil(dur * 5) + 1 }, (_, i) => { const t = i / 5; const cut = t > dur / 2 ? 0.55 : 0.2; return { t, x: Math.max(0, Math.min(SW - cw, SW * cut - cw / 2 + Math.sin(t + off) * 40)), y: 0, w: cw, h }; });
    return { fps_sample: 5, source_w: SW, source_h: SH, mode: "auto_face", path: mk(w, 0), split: { top: mk(SH * A * 2 > SW ? SW : SH * A * 2, 0).map((r) => ({ ...r, h: r.w / (A * 2) })), bottom: mk(SH * A * 2 > SW ? SW : SH * A * 2, 2).map((r) => ({ ...r, h: r.w / (A * 2) })) } };
  }
  if (R(/^\/clips\/([^/]+)\/seo$/)) { const c = clipOf(d, m![1]); await sleep(500); d.n++; c.seo = mockSeo(c.title, String(b.tone || "neutral"), d.n); save(); return c.seo; }
  if (R(/^\/clips\/([^/]+)\/render$/)) { const r = newRender(d, m![1], b.edit_spec); save(); return r; }
  if (R(/^\/clips\/([^/]+)$/)) {
    const c = clipOf(d, m![1]);
    if (M === "PATCH") {
      if (b.edit_spec) { c.edit_spec = deepMerge(c.edit_spec, b.edit_spec); c.start_s = c.edit_spec.start; c.end_s = c.edit_spec.end; }
      if (typeof b.title === "string") c.title = b.title;
      if (typeof b.hook === "string") c.hook = b.hook;
      if (b.seo) c.seo = b.seo as never;
      if (typeof b.selected_title === "number" && c.seo) c.seo.selected_title = b.selected_title;
      save();
    }
    return c;
  }
  if (p === "/renders/batch") {
    const ids = (b.clip_ids as string[]) || [];
    const rs = ids.map((id) => newRender(d, id)); save(); return rs;
  }
  if (p === "/renders/delete" && M === "POST") {
    const ids = (b.ids as string[]) || []; d.renders = d.renders.filter((r) => !ids.includes(r.id)); save(); return { deleted: ids, failed: [] };
  }
  if (R(/^\/renders\/([^/]+)$/) && M === "DELETE") {
    const r = d.renders.find((x) => x.id === m![1]); if (!r) throw new Error("Render not found");
    if ((r.status === "rendering" || r.status === "queued") && !q.get("force")) throw new Error("Render is in progress");
    d.renders = d.renders.filter((x) => x.id !== m![1]); save(); return { ok: true };
  }
  if (R(/^\/clips\/([^/]+)$/) && M === "DELETE") { delete d.clips[m![1]]; save(); return { ok: true }; }
  if (R(/^\/renders\/([^/]+)$/)) { const r = d.renders.find((x) => x.id === m![1]); if (!r) throw new Error("Render not found"); return enrich(d, tickRender(r)); }
  if (p === "/renders") return d.renders.map((r) => enrich(d, tickRender(r)));
  if (R(/^\/brand-kits\/([^/]+)$/)) {
    const i = d.kits.findIndex((k) => k.id === m![1]);
    if (M === "DELETE") { d.kits.splice(i, 1); save(); return { ok: true }; }
    if (M === "PATCH") {
      if (b.is_default) d.kits.forEach((k) => (k.is_default = false));
      d.kits[i] = { ...d.kits[i], ...(b as object) }; save();
    }
    return d.kits[i];
  }
  if (p === "/brand-kits") {
    if (M === "POST") { const k: BrandKit = { id: `bk${++d.n}`, name: "New kit", handle: "@handle", platform: "youtube", logo_asset_id: null, fonts: [], colors: [], defaults: {}, is_default: false, ...(b as object) }; d.kits.push(k); save(); return k; }
    return d.kits;
  }
  if (R(/^\/assets\/([^/]+)$/) && M === "DELETE") { d.assets = d.assets.filter((a) => a.id !== m![1]); save(); return { ok: true }; }
  if (p === "/assets") {
    if (M === "POST") {
      const fd = body as FormData; const f = fd.get("file") as File; const kind = fd.get("kind") as Asset["kind"];
      const a: Asset = { id: `a${++d.n}`, kind, name: f.name, url: URL.createObjectURL(f), duration_s: null, license_note: "uploaded" };
      d.assets.push(a); save(); return a;
    }
    const k = q.get("kind"); return d.assets.filter((a) => !k || a.kind === k);
  }
  if (p === "/defaults") { const c = clipOf(d, q.get("clip_id") || ""); const o = (c as unknown as { original?: { start_s: number; end_s: number; hook: string } }).original; return deepMerge(DEFAULT_SPEC, { start: o?.start_s ?? c.start_s, end: o?.end_s ?? c.end_s, hook: { text: o?.hook ?? c.hook }, handle: { enabled: true, text: "@shortcutclips" } }); }
  if (p === "/providers") return mockProviders(d);
  if (R(/^\/providers\/([^/]+)\/key$/) && M === "DELETE") { mp().keys[m![1]] = false; if (m![1] === "claude_api") d.settings.anthropic_key_set = false; delete mp().tests[m![1]]; psave(); save(); return { ok: true }; }
  if (R(/^\/providers\/([^/]+)\/test$/) && M === "POST") {
    await sleep(900);
    const st = mockProviders(d).find((x) => x.id === m![1])!;
    const ok = st.status !== "needs_key" && st.status !== "not_installed" && st.status !== "not_running" && st.status !== "model_missing";
    const r: ProviderTestResult = ok ? { ok: true, at: Math.floor(Date.now() / 1000), latency_ms: 1200, model: st.model, sample: "3 moments found in the sample transcript" } : { ok: false, at: Math.floor(Date.now() / 1000), error: st.needs_key ? "No API key set" : `Provider not ready (${st.status})` };
    mp().tests[m![1]] = r; psave(); return r;
  }
  if (R(/^\/providers\/([^/]+)$/)) {
    if (M === "PUT") {
      const id = m![1];
      if (typeof b.model === "string") { if (id === "ollama") d.settings.ollama_model = b.model; else mp().models[id] = b.model; }
      if (b.api_key) { mp().keys[id] = true; if (id === "claude_api") d.settings.anthropic_key_set = true; delete mp().tests[id]; }
      psave(); save();
    }
    const st = mockProviders(d).find((x) => x.id === m![1]); if (!st) throw new Error("Provider not found"); return st;
  }
  if (R(/^\/projects\/([^/]+)\/repick$/) && M === "POST") {
    const pr = d.projects.find((x) => x.id === m![1])!;
    pr.status = "analyzing"; pr.step = "analyzing"; pr.progress = 0.66; pr.error = null; pr.error_code = null; pr.ai_provider = b.ai_provider as never; pr.ai_model = mp().models[b.ai_provider as string] || DEFMODEL[b.ai_provider as string] || null;
    Object.keys(d.clips).filter((k) => d.clips[k].project_id === pr.id).forEach((k) => delete d.clips[k]);
    d.t0[pr.id] = Date.now() - 6000; save(); return pr;
  }
  if (p === "/setup") return mockSetup(d);
  if (p === "/setup/tasks" && M === "POST") {
    const m = mtick(); const kind = b.kind as SetupTask["kind"]; const target = (b.model as string) ?? null;
    const run = m.tasks.find((t) => t.kind === kind && t.target === target && t.status === "running"); if (run) return run;
    const t = { id: `task${++m.n}`, kind, target, status: "running" as const, progress: 0, detail: "Starting…", error: null, _t0: Date.now() };
    m.tasks.push(t); msave(); return t;
  }
  if (p === "/setup/tasks") { mtick(); return ms().tasks; }
  if (R(/^\/setup\/tasks\/([^/]+)\/cancel$/)) { const t = ms().tasks.find((x) => x.id === m![1]); if (t) { t.status = "cancelled"; msave(); } return t; }
  if (p === "/setup/ollama/start") { ms().running = true; msave(); return { ok: true }; }
  if (p === "/setup/ollama/models") {
    mtick();
    return { installed: ms().installed.map((name) => ({ name, size_bytes: 4.7e9, modified: Math.floor(Date.now() / 1000) - 86400 })), system_ram_gb: 16,
      recommended: [{ name: "qwen2.5:3b", size_gb: 1.9, ram_gb: 8, note: "fast, lighter quality" }, { name: "qwen2.5:7b", size_gb: 4.7, ram_gb: 16, note: "recommended" }, { name: "llama3.1:8b", size_gb: 4.9, ram_gb: 16 }, { name: "qwen2.5:14b", size_gb: 9, ram_gb: 32, note: "best quality, slower" }] };
  }
  if (R(/^\/setup\/ollama\/models\/(.+)$/) && M === "DELETE") { ms().installed = ms().installed.filter((n) => n !== decodeURIComponent(m![1])); msave(); return { ok: true }; }
  if (p === "/setup/whisper/models") { mtick(); return Object.entries(ms().whisper).map(([name, downloaded]) => ({ name, engine: "faster-whisper", size_mb: { tiny: 75, base: 145, small: 480, medium: 1500, "large-v3": 3000 }[name] ?? 500, downloaded })); }
  if (R(/^\/setup\/(openai|gemini)\/test$/)) { const ok = !!b.api_key; return { ok, model: m![1] === "openai" ? "gpt-4.1-mini" : "gemini-3.5-flash", error: ok ? null : "Enter a key to test" }; }
  if (p === "/setup/claude/test") { const ok = !!(b.api_key || d.settings.anthropic_key_set); if (ok && b.api_key) { d.settings.anthropic_key_set = true; save(); } return { ok, model: d.settings.claude_model, error: ok ? null : "No API key set" }; }
  if (p === "/templates") return TEMPLATES;
  if (p === "/fonts") throw new Error("404");
  if (p === "/settings") { if (M === "PUT") { const { anthropic_api_key, ...rest } = b as Record<string, unknown>; if (anthropic_api_key) d.settings.anthropic_key_set = true; d.settings = { ...d.settings, ...(rest as object) }; save(); } return d.settings; }
  throw new Error(`Mock: no route ${M} ${p}`);
}
