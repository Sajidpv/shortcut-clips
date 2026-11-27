import { create } from "zustand";
import { api } from "./api";
import { canon, PROVIDERS } from "./providers";
import type { ProviderId, ProviderState, ProviderStatus, ProviderTestResult } from "./types";

const SETUP_ID: Record<string, string> = { claude_api: "claude" };

/** Fallback when GET /providers is not available: derive from /setup and /health. */
async function derive(): Promise<ProviderState[]> {
  const [setup, health, settings] = await Promise.all([api.setup().catch(() => null), api.health().catch(() => null), api.settings().catch(() => null)]);
  return PROVIDERS.map((m) => {
    const item = setup?.items.find((i) => i.id === (SETUP_ID[m.id] ?? m.id));
    let status: ProviderStatus = "ready";
    if (item) status = (item.status === "ok" ? "ready" : item.status === "missing" || item.status === "invalid" ? "needs_key" : (["not_installed", "not_running", "model_missing", "not_signed_in"].includes(item.status) ? item.status : "error")) as ProviderStatus;
    else if (m.id === "ollama" && health) status = health.ollama_up ? (health.ollama_model_ready === false ? "model_missing" : "ready") : "not_running";
    else if (m.id === "claude_api" && health) status = health.anthropic_key_set ? "ready" : "needs_key";
    const model = m.modelField ? ((settings as unknown as Record<string, string | undefined> | null)?.[m.modelField] ?? null) : null;
    return { id: m.id, label: m.label, note: m.note, status, detail: item?.detail ?? null, needs_key: m.auth === "key", key_set: status !== "needs_key", model, models_suggested: undefined, last_test: null };
  });
}

interface S {
  providers: ProviderState[] | null; loaded: boolean; defaultId: ProviderId | null; testing: Record<string, boolean>; error: string | null;
  refresh: () => Promise<void>;
  test: (id: ProviderId) => Promise<ProviderTestResult | null>;
}
export const useProviderStore = create<S>((set, get) => ({
  providers: null, loaded: false, defaultId: null, testing: {}, error: null,
  refresh: async () => {
    let list: ProviderState[] | null = null, err: string | null = null;
    try { list = await api.providers(); } catch (e) { try { list = await derive(); } catch { err = e instanceof Error ? e.message : String(e); } }
    const st = await api.settings().catch(() => null);
    set({ providers: list, loaded: true, error: err, defaultId: st ? canon(st.ai_provider) : get().defaultId });
  },
  test: async (id) => {
    set((s) => ({ testing: { ...s.testing, [id]: true } }));
    let r: ProviderTestResult | null = null;
    try { r = await api.providerRunTest(id); } catch (e) { r = { ok: false, error: e instanceof Error ? e.message : String(e) }; }
    set((s) => ({ testing: { ...s.testing, [id]: false } }));
    await get().refresh();
    return r;
  },
}));

export const usable = (p: ProviderState | undefined) => !!p && (p.status === "ready" || p.status === "untested");
export const STATUS_LABEL: Record<ProviderStatus, string> = { ready: "Ready", needs_key: "Needs key", not_installed: "Not installed", not_running: "Not running", model_missing: "Model missing", not_signed_in: "Sign in needed", error: "Error", untested: "Untested" };
