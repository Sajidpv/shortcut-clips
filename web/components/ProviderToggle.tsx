"use client";
import Link from "next/link";
import { useState } from "react";
import { Check } from "lucide-react";
import { api } from "@/lib/api";
import { canon, PROVIDERS, type CanonProvider } from "@/lib/providers";
import { useSetupStore } from "@/lib/setupStore";
import type { Health, ProviderId } from "@/lib/types";
import { Button, Chip, inputCls, Spinner, toast } from "./ui";
import { CopyButton } from "./Seo";
import { TaskButton } from "./SetupBits";

/** Availability from /health (used where the setup checklist is not loaded). */
export function providerStatus(h: Health | null, id: ProviderId): { available: boolean; reason: string | null } {
  const c = canon(id);
  if (!h) return { available: true, reason: null };
  if (c === "ollama" && h.ollama_up && h.ollama_model_ready === false) return { available: false, reason: "Ollama model not downloaded" };
  const pa = h.providers_available;
  let info: unknown;
  if (Array.isArray(pa)) info = pa.some((x) => canon(x) === c);
  else if (pa) info = (pa as Record<string, unknown>)[c] ?? (c === "claude_api" ? (pa as Record<string, unknown>).claude : undefined);
  if (info === undefined) info = c === "claude_api" ? h.anthropic_key_set : c === "ollama" ? h.ollama_up : true;
  const DEF: Record<CanonProvider, string> = { basic: "Unavailable", ollama: "Ollama is not running", claude_code: "Claude Code is not signed in", claude_api: "API key missing", openai: "API key missing", gemini: "API key missing" };
  if (typeof info === "boolean") return { available: info, reason: info ? null : DEF[c] };
  if (typeof info === "string") return { available: false, reason: info };
  const o = info as { available?: boolean; ok?: boolean; reason?: string | null };
  const ok = o.available ?? o.ok ?? true;
  return { available: ok, reason: ok ? null : o.reason || DEF[c] };
}

const STATE_LABEL: Record<string, string> = { ok: "Ready", missing: "Needs key", invalid: "Needs key", not_installed: "Not installed", not_signed_in: "Sign in needed", not_running: "Not running", model_missing: "Model missing", downloading: "Downloading" };
const SETUP_ID: Record<CanonProvider, string> = { basic: "basic", ollama: "ollama", claude_code: "claude_code", claude_api: "claude", openai: "openai", gemini: "gemini" };

export function ProviderToggle({ value, onChange, health, ollamaModel }: { value: ProviderId; onChange: (p: ProviderId) => void; health: Health | null; ollamaModel?: string }) {
  const setup = useSetupStore((s) => s.setup);
  const refresh = useSetupStore((s) => s.refresh);
  const [keys, setKeys] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState<string | null>(null);
  const [help, setHelp] = useState<string | null>(null);
  const cur = canon(value);

  const stateOf = (id: CanonProvider): string => {
    if (id === "basic") return "ok";
    const item = setup?.items.find((i) => i.id === SETUP_ID[id]);
    if (id === "ollama" && health?.ollama_up && health.ollama_model_ready === false) return "model_missing";
    if (item) return item.status;
    return providerStatus(health, id).available ? "ok" : id === "ollama" ? "not_running" : "missing";
  };

  async function test(id: CanonProvider, path: string) {
    setBusy(id);
    try {
      const r = await api.providerTest(path, keys[id] || undefined);
      if (r.ok) { toast(`Key works (${r.model || "ok"}) and is saved`); setKeys((k) => ({ ...k, [id]: "" })); await refresh(); } else toast(r.error || "Key rejected", { kind: "error" });
    } catch (e) { toast(e instanceof Error ? e.message : String(e), { kind: "error" }); }
    setBusy(null);
  }

  return (
    <div>
      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 xl:grid-cols-3" role="radiogroup" aria-label="AI provider" data-testid="provider-cards">
        {PROVIDERS.map((m) => {
          const st = stateOf(m.id), ready = st === "ok", on = cur === m.id;
          return (
            <div key={m.id} className={`flex flex-col rounded-xl border bg-bg ${on ? "border-accent" : "border-line"}`} data-testid={`provider-${m.id}`} data-state={st}>
              <button type="button" role="radio" aria-checked={on} onClick={() => onChange(m.id)} className="flex min-h-11 flex-1 flex-col gap-1 p-3 text-left">
                <span className="flex items-center justify-between gap-2"><span className="text-sm font-semibold">{m.label}</span>{on && <Check size={14} className="text-accent" />}</span>
                <span className="text-xs text-muted">{m.note}</span>
                <span className="mt-1"><Chip tone={ready ? "ok" : st === "downloading" ? "warn" : "warn"}>{STATE_LABEL[st] || st}</Chip></span>
              </button>
              {!ready && m.id !== "basic" && (
                <div className="space-y-2 border-t border-line p-3 text-xs">
                  {m.auth === "key" && (
                    <div className="flex flex-wrap gap-2">
                      <input type="password" autoComplete="off" aria-label={`${m.label} API key`} placeholder="API key" value={keys[m.id] || ""} onChange={(e) => setKeys((k) => ({ ...k, [m.id]: e.target.value }))} className={`${inputCls} min-w-0 flex-1`} />
                      <Button type="button" size="sm" variant={keys[m.id] ? "primary" : "outline"} disabled={!keys[m.id] || busy === m.id} onClick={() => test(m.id, m.testPath!)}>{busy === m.id ? <Spinner className="!h-3.5 !w-3.5" /> : null} Test &amp; save</Button>
                    </div>
                  )}
                  {m.id === "claude_code" && (st === "not_signed_in"
                    ? <p className="text-muted">Run <code className="rounded bg-surface2 px-1">claude</code> once in Terminal to sign in, then check again.</p>
                    : <><Button type="button" size="sm" onClick={() => setHelp(help === m.id ? null : m.id)}>How to install</Button>
                      {help === m.id && <p className="flex flex-wrap items-center gap-2"><code className="rounded bg-surface2 px-1.5 py-0.5">npm install -g @anthropic-ai/claude-code</code><CopyButton label="Copy" text="npm install -g @anthropic-ai/claude-code" /></p>}</>)}
                  {m.id === "ollama" && (st === "model_missing"
                    ? <div className="space-y-2"><span>Ollama model not downloaded</span><TaskButton kind="ollama_pull" model={ollamaModel || undefined} label={`Download ${ollamaModel || "model"}`} testId="home-pull" />
                        <p className="flex flex-wrap items-center gap-2 text-muted"><code className="rounded bg-surface2 px-1.5 py-0.5 text-fg">ollama pull {ollamaModel || "<model>"}</code><CopyButton label="Copy" text={`ollama pull ${ollamaModel || ""}`.trim()} /></p></div>
                    : <Link href="/setup" className="text-accent underline">{st === "not_installed" ? "How to install" : "Open setup"}</Link>)}
                </div>
              )}
            </div>
          );
        })}
      </div>
      {health === null && <span className="mt-2 block"><Chip tone="warn">Worker not reachable</Chip></span>}
    </div>
  );
}
