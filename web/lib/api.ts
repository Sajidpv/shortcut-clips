import { mockRequest } from "./mock";
import type { Asset, AssetKind, BrandKit, Clip, EditSpec, FontInfo, Health, NewProjectBody, Project, Render, Settings, Template, Transcript, DeepPartial } from "./types";

export const MOCK = process.env.NEXT_PUBLIC_MOCK === "1";
const BASE = "/api";

export class ApiError extends Error {}

async function req<T>(method: string, path: string, body?: unknown): Promise<T> {
  if (MOCK) return (await mockRequest(method, path, body)) as T;
  const isForm = typeof FormData !== "undefined" && body instanceof FormData;
  let res: Response;
  try {
    res = await fetch(BASE + path, {
      method,
      headers: body && !isForm ? { "Content-Type": "application/json" } : undefined,
      body: body ? (isForm ? (body as FormData) : JSON.stringify(body)) : undefined,
      cache: "no-store",
    });
  } catch {
    throw new ApiError("Cannot reach the local worker at 127.0.0.1:8787. Is it running?");
  }
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try { const j = await res.json(); if (j?.detail) msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail); } catch {}
    throw new ApiError(msg);
  }
  return (await res.json()) as T;
}

/** Media url helper: absolute-ish paths from the API are used as-is; /media/... gets the /api prefix. */
export function mediaUrl(u: string | null | undefined): string | null {
  if (!u) return null;
  if (/^(https?:|blob:|data:)/.test(u) || u.startsWith("/api/")) return u;
  return BASE + (u.startsWith("/") ? u : "/" + u);
}
export const sourceUrl = (pid: string) => `${BASE}/media/projects/${pid}/source.mp4`;

export const api = {
  health: () => req<Health>("GET", "/health"),
  createProject: (b: NewProjectBody) => req<Project>("POST", "/projects", b),
  projects: () => req<Project[]>("GET", "/projects"),
  project: (id: string) => req<Project>("GET", `/projects/${id}`),
  cancelProject: (id: string) => req<Project>("POST", `/projects/${id}/cancel`),
  retryProject: (id: string, ai_provider?: import("./types").ProviderId) => req<Project>("POST", `/projects/${id}/retry`, ai_provider ? { ai_provider } : undefined),
  deleteProject: (id: string) => req<{ ok: boolean }>("DELETE", `/projects/${id}`),
  transcript: (id: string) => req<Transcript>("GET", `/projects/${id}/transcript`),
  clips: (pid: string) => req<Clip[]>("GET", `/projects/${pid}/clips`),
  clip: (id: string) => req<Clip & { edit_spec: EditSpec }>("GET", `/clips/${id}`),
  patchClip: (id: string, b: { edit_spec?: DeepPartial<EditSpec> | Record<string, unknown>; title?: string; hook?: string; seo?: import("./types").Seo; selected_title?: number }) => req<Clip & { edit_spec: EditSpec }>("PATCH", `/clips/${id}`, b),
  thumbnailSuggestions: (id: string) => req<{ suggestions: import("./types").ThumbnailSuggestion[] }>("POST", `/clips/${id}/thumbnail-suggestions`),
  selectThumbnail: (id: string, index: number) => req<Clip>("POST", `/clips/${id}/thumbnail`, { index }),
  generateThumbnail: (id: string, b: { index: number; provider: import("./types").ThumbnailProvider; prompt: string }) => req<Clip>("POST", `/clips/${id}/thumbnail/generate`, b),
  regenSeo: (id: string, b: { tone?: import("./types").SeoTone; language?: string; ai_provider?: string }) => req<import("./types").Seo>("POST", `/clips/${id}/seo`, b),
  cropPath: async (id: string, aspect: string): Promise<import("./crop").CropPath | null> => { try { return await req("GET", `/clips/${id}/croppath?aspect=${encodeURIComponent(aspect)}`); } catch { return null; } },
  duplicateClip: (id: string) => req<Clip>("POST", `/clips/${id}/duplicate`),
  renderClip: (id: string, edit_spec?: EditSpec) => req<Render>("POST", `/clips/${id}/render`, edit_spec ? { edit_spec } : {}),
  batchRender: (b: { clip_ids: string[]; template_id?: string; brand_kit_id?: string }) => req<Render[]>("POST", "/renders/batch", b),
  deleteRender: (id: string, force = false) => req<{ ok?: boolean }>("DELETE", `/renders/${id}${force ? "?force=1" : ""}`),
  deleteRenders: (ids: string[]) => req<{ deleted: string[]; failed: { id: string; reason: string }[] }>("POST", "/renders/delete", { ids }),
  deleteClip: (id: string) => req<{ ok?: boolean }>("DELETE", `/clips/${id}`),
  providerTest: (path: string, api_key?: string) => req<{ ok: boolean; model?: string; error?: string | null }>("POST", `/setup/${path}/test`, api_key ? { api_key } : {}),
  renders: () => req<Render[]>("GET", "/renders"),
  render: (id: string) => req<Render>("GET", `/renders/${id}`),
  templates: () => req<Template[]>("GET", "/templates"),
  fonts: async (): Promise<FontInfo[] | null> => { try { const r = await req<(string | FontInfo)[]>("GET", "/fonts"); return r.map((f) => (typeof f === "string" ? { id: f, name: f } : f)); } catch { return null; } },
  brandKits: () => req<BrandKit[]>("GET", "/brand-kits"),
  createBrandKit: (b: Partial<BrandKit>) => req<BrandKit>("POST", "/brand-kits", b),
  patchBrandKit: (id: string, b: Partial<BrandKit>) => req<BrandKit>("PATCH", `/brand-kits/${id}`, b),
  deleteBrandKit: (id: string) => req<{ ok: boolean }>("DELETE", `/brand-kits/${id}`),
  assets: (kind?: AssetKind) => req<Asset[]>("GET", `/assets${kind ? `?kind=${kind}` : ""}`),
  uploadAsset: (file: File, kind: AssetKind) => { const fd = new FormData(); fd.append("file", file); fd.append("kind", kind); return req<Asset>("POST", "/assets", fd); },
  deleteAsset: (id: string) => req<{ ok: boolean }>("DELETE", `/assets/${id}`),
  defaults: async (clipId: string): Promise<EditSpec | null> => { try { const r = await req<EditSpec & { edit_spec?: EditSpec }>("GET", `/defaults?clip_id=${encodeURIComponent(clipId)}`); return r.edit_spec ?? r; } catch { return null; } },
  providers: () => req<import("./types").ProviderState[]>("GET", "/providers"),
  providerSave: (id: string, b: { model?: string; api_key?: string }) => req<unknown>("PUT", `/providers/${id}`, b),
  providerDeleteKey: (id: string) => req<unknown>("DELETE", `/providers/${id}/key`),
  providerRunTest: (id: string) => req<import("./types").ProviderTestResult>("POST", `/providers/${id}/test`),
  repick: (id: string, b: { ai_provider: string; clip_length?: string; max_clips?: number }) => req<Project>("POST", `/projects/${id}/repick`, b),
  setup: () => req<import("./types").SetupState>("GET", "/setup"),
  setupTasks: () => req<import("./types").SetupTask[]>("GET", "/setup/tasks"),
  startTask: (b: { kind: import("./types").TaskKind; model?: string; engine?: string }) => req<import("./types").SetupTask>("POST", "/setup/tasks", b),
  cancelTask: (id: string) => req<import("./types").SetupTask>("POST", `/setup/tasks/${id}/cancel`),
  ollamaStart: () => req<unknown>("POST", "/setup/ollama/start"),
  ollamaModels: () => req<import("./types").OllamaModels>("GET", "/setup/ollama/models"),
  deleteOllamaModel: (name: string) => req<unknown>("DELETE", `/setup/ollama/models/${encodeURIComponent(name)}`),
  whisperModels: () => req<import("./types").WhisperModel[]>("GET", "/setup/whisper/models"),
  claudeTest: (api_key?: string) => req<{ ok: boolean; model?: string; error?: string | null }>("POST", "/setup/claude/test", api_key ? { api_key } : {}),
  settings: () => req<Settings>("GET", "/settings"),
  saveSettings: (b: Partial<Settings>) => req<Settings>("PUT", "/settings", b),
};

/** Subscribe to project changes. SSE in real mode (polling fallback); polling in mock mode. */
export function watchProject(id: string, cb: (p: Project) => void): () => void {
  return watch(`/projects/${id}/events`, () => api.project(id), cb, (p) => p.status === "ready" || p.status === "error" || p.status === "cancelled");
}
export function watchRender(id: string, cb: (r: Render) => void): () => void {
  return watch(`/renders/${id}/events`, () => api.render(id), cb, (r) => r.status === "done" || r.status === "error");
}
function watch<T>(sse: string, poll: () => Promise<T>, cb: (v: T) => void, done: (v: T) => boolean): () => void {
  let stopped = false, es: EventSource | null = null, timer: ReturnType<typeof setTimeout> | null = null;
  const loop = async () => {
    if (stopped) return;
    try { const v = await poll(); if (stopped) return; cb(v); if (done(v)) return; } catch {}
    timer = setTimeout(loop, 1000);
  };
  if (MOCK || typeof EventSource === "undefined") { loop(); } else {
    es = new EventSource(BASE + sse);
    es.onmessage = (ev) => { try { const v = JSON.parse(ev.data) as T; cb(v); if (done(v)) { es?.close(); } } catch {} };
    es.onerror = () => { es?.close(); es = null; loop(); };
  }
  return () => { stopped = true; es?.close(); if (timer) clearTimeout(timer); };
}

export function validateVideoUrl(url: string): string | null {
  const u = url.trim();
  if (!u) return "Paste a public video link to get started.";
  try {
    const parsed = new URL(u);
    if (!["http:", "https:"].includes(parsed.protocol) || !parsed.hostname || parsed.username || parsed.password) {
      return "Enter a public video link using http or https.";
    }
  } catch {
    return "That does not look like a supported public video platform URL.";
  }
  return null;
}
