"use client";
import Link from "next/link";
import { AlertTriangle } from "lucide-react";
import type { Health, ProviderId, ProviderInfo } from "@/lib/types";
import { Chip } from "./ui";
import { CopyButton } from "./Seo";

const LABEL: Record<ProviderId, string> = { claude: "Claude", ollama: "Local Ollama", basic: "Basic (no AI)" };
const DEFAULT_REASON: Record<ProviderId, string> = { claude: "Anthropic API key missing", ollama: "Ollama is not running", basic: "Unavailable" };

export function providerStatus(h: Health | null, id: ProviderId): { available: boolean; reason: string | null } {
  if (!h) return { available: true, reason: null }; // unknown: do not block
  if (id === "ollama" && h.ollama_up && h.ollama_model_ready === false) return { available: false, reason: "Ollama model not downloaded" };
  const pa = h.providers_available;
  let info: ProviderInfo | undefined;
  if (Array.isArray(pa)) info = pa.includes(id);
  else if (pa) info = pa[id];
  if (info === undefined) info = id === "claude" ? h.anthropic_key_set : id === "ollama" ? h.ollama_up : true;
  if (typeof info === "boolean") return { available: info, reason: info ? null : DEFAULT_REASON[id] };
  if (typeof info === "string") return { available: false, reason: info };
  const ok = info.available ?? info.ok ?? true;
  return { available: ok, reason: ok ? null : info.reason || DEFAULT_REASON[id] };
}

export function ProviderToggle({ value, onChange, health, ollamaModel }: { value: ProviderId; onChange: (p: ProviderId) => void; health: Health | null; ollamaModel?: string }) {
  const cur = providerStatus(health, value);
  return (
    <div>
      <div className="grid grid-cols-3 gap-1 rounded-lg border border-line bg-bg p-1" role="radiogroup" aria-label="AI provider">
        {(["claude", "ollama", "basic"] as const).map((p) => {
          const st = providerStatus(health, p);
          return (
            <button key={p} type="button" role="radio" aria-checked={value === p} aria-disabled={!st.available} title={st.reason || undefined}
              onClick={() => st.available && onChange(p)}
              className={`rounded-md px-1.5 py-1.5 text-xs font-medium ${value === p ? "bg-accent text-ink" : st.available ? "text-muted hover:text-fg" : "cursor-not-allowed text-muted/50 line-through"}`}>{LABEL[p]}</button>
          );
        })}
      </div>
      {health === null && <span className="mt-2 block"><Chip tone="warn"><AlertTriangle size={12} /> Worker not reachable</Chip></span>}
      {!cur.available && (
        <span className="mt-2 flex flex-wrap items-center gap-2"><Chip tone="warn"><AlertTriangle size={12} /> {cur.reason}</Chip>
          {value === "claude" && <Link href="/settings" className="text-xs font-medium text-accent underline">Add Claude key in Settings</Link>}</span>
      )}
      {health?.ollama_up && health.ollama_model_ready === false && (
        <span className="mt-2 flex flex-wrap items-center gap-2 text-xs text-muted">Ollama model not downloaded <code className="rounded bg-surface2 px-1.5 py-0.5 text-fg">ollama pull {ollamaModel || "<model>"}</code><CopyButton label="Copy" text={`ollama pull ${ollamaModel || ""}`.trim()} /></span>
      )}
      {(["claude", "ollama", "basic"] as const).filter((p) => p !== value).map((p) => { const st = providerStatus(health, p); return !st.available ? <span key={p} className="mt-1 block text-[11px] text-muted">{LABEL[p]}: {st.reason}</span> : null; })}
    </div>
  );
}
