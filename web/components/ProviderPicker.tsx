"use client";
import { useState } from "react";
import { FlaskConical } from "lucide-react";
import { api } from "@/lib/api";
import { canon } from "@/lib/providers";
import { useProviderStore } from "@/lib/providerStore";
import type { ProviderId, ProviderTestResult } from "@/lib/types";
import { CopyButton } from "./Seo";
import { ProviderGrid, testLine, useProviders } from "./ProviderCards";
import { TaskButton } from "./SetupBits";
import { Button, inputCls, Spinner, toast } from "./ui";

/** New-clip provider picker: every provider with status, selected provider's model, inline Test. */
export function ProviderPicker({ value, onChange }: { value: ProviderId; onChange: (p: ProviderId) => void }) {
  const { providers, defaultId, refresh } = useProviders();
  const testing = useProviderStore((s) => s.testing);
  const runTest = useProviderStore((s) => s.test);
  const [res, setRes] = useState<Record<string, ProviderTestResult | null>>({});
  const sel = providers?.find((p) => p.id === canon(value));
  const oll = providers?.find((p) => p.id === "ollama");
  const models = sel ? (sel.installed_models?.length ? sel.installed_models : sel.models_suggested || []) : [];

  async function saveModel(m: string) {
    if (!sel) return;
    try { await api.providerSave(sel.id, { model: m }); await refresh(); } catch (e) { toast(e instanceof Error ? e.message : String(e), { kind: "error" }); }
  }
  if (!providers) return <div className="skeleton h-32 rounded-xl" />;
  return (
    <div className="space-y-3">
      <ProviderGrid providers={providers} selected={value} onSelect={onChange} defaultId={defaultId} disableUnusable setupLinks />
      {sel && sel.id !== "basic" && (
        <div className="flex flex-col gap-3 rounded-xl border border-line bg-bg p-3 sm:flex-row sm:flex-wrap sm:items-center" data-testid="picker-detail">
          {models.length > 0 && (
            <label className="flex items-center gap-2 text-sm"><span className="text-xs font-medium uppercase tracking-wide text-muted">Model</span>
              <select aria-label="Model for this provider" className={`${inputCls} !w-auto min-w-0`} value={models.includes(sel.model || "") ? sel.model || "" : ""} onChange={(e) => void saveModel(e.target.value)}>
                {!models.includes(sel.model || "") && <option value="">{sel.model || "Choose…"}</option>}{models.map((m) => <option key={m} value={m}>{m}</option>)}
              </select></label>
          )}
          <Button size="sm" onClick={async () => { const r = await runTest(sel.id); setRes((x) => ({ ...x, [sel.id]: r })); }} disabled={!!testing[sel.id] || sel.status === "needs_key" || sel.status === "not_installed"} data-testid="picker-test">
            {testing[sel.id] ? <Spinner className="!h-3.5 !w-3.5" /> : <FlaskConical size={14} />} Test
          </Button>
          <span className="text-xs text-muted" data-testid="picker-test-result">
            {testing[sel.id] ? "Testing…" : res[sel.id] ? (res[sel.id]!.ok ? `Working · ${((res[sel.id]!.latency_ms || 0) / 1000).toFixed(1)} s` : res[sel.id]!.error) : testLine(sel.last_test)}
          </span>
        </div>
      )}
      {oll?.status === "model_missing" && (
        <div className="space-y-2 rounded-xl border border-line bg-bg p-3 text-xs" data-testid="ollama-fix">
          <p className="text-muted">Ollama model not downloaded</p>
          <TaskButton kind="ollama_pull" model={oll.model || undefined} label={`Download ${oll.model || "model"}`} testId="home-pull" />
          <p className="flex flex-wrap items-center gap-2 text-muted"><code className="rounded bg-surface2 px-1.5 py-0.5 text-fg">ollama pull {oll.model || "<model>"}</code><CopyButton label="Copy" text={`ollama pull ${oll.model || ""}`.trim()} /></p>
        </div>
      )}
    </div>
  );
}
