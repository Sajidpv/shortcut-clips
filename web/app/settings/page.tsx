"use client";
import { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { Check, X } from "lucide-react";
import { api } from "@/lib/api";
import { Button, Chip, ErrorBox, Field, inputCls, PageHeader, Spinner, toast, useAsync } from "@/components/ui";
import { TaskButton, useSetupLoaded } from "@/components/SetupBits";
import { resetConfirmations } from "@/components/Confirm";
import { ProviderGrid, testLine, tone, useProviders } from "@/components/ProviderCards";
import { ProviderPanel } from "@/components/ProviderPanel";
import { canon, PROVIDERS } from "@/lib/providers";
import { STATUS_LABEL, useProviderStore } from "@/lib/providerStore";
import type { ProviderId, Settings } from "@/lib/types";

const WHISPER = ["tiny", "base", "small", "medium", "large-v3"];

export default function SettingsPage() {
  return <Suspense fallback={<div className="p-10"><Spinner /></div>}><SettingsInner /></Suspense>;
}

function SettingsInner() {
  const router = useRouter();
  const params = useSearchParams();
  const { providers, loaded, error, defaultId, refresh } = useProviders();
  const s = useAsync(() => api.settings());
  const health = useAsync(() => api.health());
  const tpls = useAsync(() => api.templates());
  const kits = useAsync(() => api.brandKits());
  const whisper = useAsync(() => api.whisperModels());
  const setupTasks = useSetupLoaded().tasks;
  const wDone = setupTasks.filter((t) => t.kind === "whisper_download" && t.status === "done").length;
  useEffect(() => { if (wDone) whisper.reload(); }, [wDone]); // eslint-disable-line react-hooks/exhaustive-deps

  const q = params.get("provider");
  const [picked, setPicked] = useState<ProviderId | null>(null);
  const selected: ProviderId = picked ?? (q && PROVIDERS.some((p) => p.id === canon(q as ProviderId)) ? canon(q as ProviderId) : (defaultId ?? "basic"));
  const sel = providers?.find((p) => p.id === selected);

  const [edit, setEdit] = useState<Partial<Settings>>({});
  const form: Settings | null = s.data ? { ...s.data, ...edit } : null;
  const [saving, setSaving] = useState(false);
  const set = (p: Partial<Settings>) => setEdit((f) => ({ ...f, ...p }));

  function choose(id: ProviderId) { setPicked(id); router.replace(`/settings?provider=${id}`, { scroll: false }); }
  async function makeDefault(id: ProviderId) {
    try { await api.saveSettings({ ai_provider: id }); s.reload(); await refresh(); toast("Default provider updated"); } catch (e) { toast(e instanceof Error ? e.message : String(e), { kind: "error" }); }
  }
  async function saveGeneral() {
    if (!form) return;
    setSaving(true);
    try {
      const r = await api.saveSettings({ whisper_model: form.whisper_model, default_template: form.default_template, default_brand_kit_id: form.default_brand_kit_id });
      s.set(r); setEdit({}); toast("Settings saved");
    } catch (e) { toast(e instanceof Error ? e.message : String(e), { kind: "error" }); }
    setSaving(false);
  }
  const H = health.data;
  const testing = useProviderStore((x) => x.testing);

  return (
    <div className="mx-auto grid max-w-5xl gap-8 p-4 sm:p-6 md:p-10 lg:grid-cols-[1fr_300px]">
      <div className="lg:col-span-2"><PageHeader title="Settings" /></div>
      <div className="min-w-0 space-y-6">
        <section className="space-y-4" aria-labelledby="ai-h">
          <h2 id="ai-h" className="text-lg font-semibold">AI provider</h2>
          {error && <ErrorBox message={error} onRetry={() => void refresh()} />}
          {!loaded && <div className="skeleton h-40 rounded-xl" />}
          {providers && <ProviderGrid providers={providers} selected={selected} onSelect={choose} defaultId={defaultId} />}
          {sel && <ProviderPanel key={sel.id} p={sel} isDefault={!!defaultId && canon(defaultId) === sel.id} onDefault={() => void makeDefault(sel.id)} />}
        </section>

        {s.error && <ErrorBox message={s.error} onRetry={s.reload} />}
        {s.loading && <div className="skeleton h-60 rounded-xl" />}
        {form && (
          <form onSubmit={(e) => { e.preventDefault(); void saveGeneral(); }} className="space-y-5 rounded-2xl border border-line bg-surface p-4 sm:p-5">
            <h2 className="text-lg font-semibold">General</h2>
            <Field label="Whisper model">
              <select className={inputCls} value={form.whisper_model} onChange={(e) => set({ whisper_model: e.target.value })}>{WHISPER.map((w) => { const wm = whisper.data?.find((x) => x.name === w); return <option key={w} value={w}>{w}{wm ? (wm.downloaded ? " ✓ downloaded" : " (not downloaded)") : ""}</option>; })}</select>
              {(() => { const wm = whisper.data?.find((x) => x.name === form.whisper_model); return wm && !wm.downloaded ? <div className="mt-2"><TaskButton kind="whisper_download" model={wm.name} engine={wm.engine} label={`Download ${wm.name} (${wm.size_mb} MB)`} testId="whisper-dl" /></div> : null; })()}
            </Field>
            <Field label="Default caption template"><select className={inputCls} value={form.default_template} onChange={(e) => set({ default_template: e.target.value })}>{(tpls.data || []).map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}{!tpls.data?.some((t) => t.id === form.default_template) && <option value={form.default_template}>{form.default_template}</option>}</select></Field>
            <Field label="Default brand kit"><select className={inputCls} value={form.default_brand_kit_id || ""} onChange={(e) => set({ default_brand_kit_id: e.target.value || null })}><option value="">None</option>{(kits.data || []).map((k) => <option key={k.id} value={k.id}>{k.name}</option>)}</select></Field>
            <div className="flex flex-wrap gap-2"><Button type="submit" variant="primary" disabled={saving}>{saving && <Spinner />} Save settings</Button>
              <Button type="button" onClick={() => { resetConfirmations(); toast("Confirmations reset"); }}>Reset confirmations</Button></div>
          </form>
        )}
      </div>

      <aside className="h-fit rounded-2xl border border-line bg-surface p-4 sm:p-5" data-testid="health-card">
        <h2 className="mb-2 font-semibold">Health</h2>
        {health.loading && <Spinner />}
        {health.error && <ErrorBox message={health.error} onRetry={health.reload} />}
        {H && (
          <ul className="divide-y divide-line text-sm">
            <HRow label="Worker" ok={H.ok} />
            <HRow label="ffmpeg" ok={!!H.ffmpeg} />
            {providers?.map((p) => (
              <li key={p.id} className="flex items-center justify-between gap-2 py-2" data-testid={`health-${p.id}`}>
                <span className="min-w-0"><span className="block truncate">{p.label}</span>{p.id !== "basic" && p.status !== "needs_key" && p.last_test && <span className="block text-[11px] text-muted" data-testid={`health-tested-${p.id}`}>{testLine(p.last_test).replace(/^Tested /, "tested ").replace(" · ", " · ")}</span>}</span>
                <span className="shrink-0"><Chip tone={tone(p.status)}>{testing[p.id] ? "Testing" : STATUS_LABEL[p.status]}</Chip></span>
              </li>
            ))}
            <li className="py-2 text-muted">Whisper models: {H.whisper_models.join(", ") || "none downloaded"}</li>
          </ul>
        )}
        <Button size="sm" className="mt-3" onClick={() => { health.reload(); void refresh(); }}>Re-check</Button>
      </aside>
    </div>
  );
}

function HRow({ label, ok }: { label: string; ok: boolean }) {
  return <li className="flex items-center justify-between py-2"><span>{label}</span><span className={`flex items-center gap-1.5 ${ok ? "text-ok" : "text-danger"}`}>{ok ? <Check size={14} /> : <X size={14} />}{ok ? "OK" : "Not available"}</span></li>;
}
