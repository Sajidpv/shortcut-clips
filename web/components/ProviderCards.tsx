"use client";
import Link from "next/link";
import { useEffect } from "react";
import { Check, Loader2, Star } from "lucide-react";
import { toDate } from "@/lib/format";
import { canon } from "@/lib/providers";
import { STATUS_LABEL, usable, useProviderStore } from "@/lib/providerStore";
import type { ProviderId, ProviderState, ProviderTestResult } from "@/lib/types";
import { Chip } from "./ui";

export function ago(v: number | string | undefined): string {
  if (v === undefined) return "";
  const s = Math.max(0, (Date.now() - toDate(v).getTime()) / 1000);
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
  return `${Math.floor(s / 86400)} d ago`;
}
export const testLine = (t: ProviderTestResult | null) => t ? (t.ok ? `Tested ${ago(t.at)}${t.latency_ms ? ` · ${(t.latency_ms / 1000).toFixed(1)} s` : ""}` : `Test failed ${ago(t.at)}`) : "Not tested yet";
export const tone = (s: ProviderState["status"]): "ok" | "warn" | "danger" | "neutral" => (s === "ready" ? "ok" : s === "error" ? "danger" : s === "untested" ? "neutral" : "warn");

export function useProviders() {
  const store = useProviderStore();
  useEffect(() => { void store.refresh(); }, []); // eslint-disable-line react-hooks/exhaustive-deps
  return store;
}

/** Selectable grid of providers (used by Settings; Home uses the same cards with disabled handling). */
export function ProviderGrid({ providers, selected, onSelect, defaultId, disableUnusable, setupLinks }: { providers: ProviderState[]; selected: ProviderId; onSelect: (id: ProviderId) => void; defaultId?: ProviderId | null; disableUnusable?: boolean; setupLinks?: boolean }) {
  const testing = useProviderStore((s) => s.testing);
  return (
    <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 xl:grid-cols-3" role="radiogroup" aria-label="AI provider" data-testid="provider-cards">
      {providers.map((p) => {
        const on = canon(selected) === p.id, blocked = !!disableUnusable && !usable(p);
        return (
          <div key={p.id} className={`flex flex-col rounded-xl border bg-bg ${on ? "border-accent" : "border-line"} ${blocked ? "opacity-70" : ""}`} data-testid={`provider-${p.id}`} data-state={p.status}>
            <button type="button" role="radio" aria-checked={on} aria-disabled={blocked} onClick={() => !blocked && onSelect(p.id)} className={`flex min-h-11 flex-1 flex-col gap-1 p-3 text-left ${blocked ? "cursor-not-allowed" : ""}`}>
              <span className="flex items-center justify-between gap-2"><span className="text-sm font-semibold">{p.label}</span>
                <span className="flex items-center gap-1">{defaultId && canon(defaultId) === p.id && <span title="Default provider" className="flex items-center gap-0.5 text-[10px] font-semibold uppercase text-accent"><Star size={11} fill="currentColor" /> Default</span>}{on && <Check size={14} className="text-accent" />}</span></span>
              <span className="text-xs text-muted">{p.note}</span>
              <span className="mt-1 flex flex-wrap items-center gap-2"><Chip tone={tone(p.status)}>{testing[p.id] ? <><Loader2 size={11} className="spin" /> Testing</> : STATUS_LABEL[p.status]}</Chip><span className="text-[11px] text-muted">{p.id === "basic" ? "" : p.status === "needs_key" ? "Add a key to test" : testLine(p.last_test)}</span></span>
              {blocked && <span className="text-[11px] text-muted">{p.detail || STATUS_LABEL[p.status]}</span>}
            </button>
            {blocked && setupLinks && <div className="border-t border-line px-3 py-2 text-xs"><Link href={`/settings?provider=${p.id}`} className="text-accent underline" data-testid={`setup-${p.id}`}>Set up</Link></div>}
          </div>
        );
      })}
    </div>
  );
}
