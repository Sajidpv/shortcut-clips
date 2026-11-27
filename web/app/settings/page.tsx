"use client";
import { useEffect, useState } from "react";
import { Check, X } from "lucide-react";
import { api } from "@/lib/api";
import { Button, Chip, ErrorBox, Field, inputCls, PageHeader, Spinner, toast, useAsync } from "@/components/ui";
import { TaskButton, useSetupLoaded } from "@/components/SetupBits";
import { confirmAction, resetConfirmations } from "@/components/Confirm";
import { canon, providerMeta } from "@/lib/providers";
import { ProviderToggle } from "@/components/ProviderToggle";
import type { Settings } from "@/lib/types";

const WHISPER = ["tiny", "base", "small", "medium", "large-v3"];

export default function SettingsPage() {
  const s = useAsync(() => api.settings());
  const health = useAsync(() => api.health());
  const tpls = useAsync(() => api.templates());
  const kits = useAsync(() => api.brandKits());
  const whisper = useAsync(() => api.whisperModels());
  const setupTasks = useSetupLoaded().tasks;
  const wDone = setupTasks.filter((t) => t.kind === "whisper_download" && t.status === "done").length;
  const [testing, setTesting] = useState(false);
  useEffect(() => { if (wDone) whisper.reload(); }, [wDone]); // eslint-disable-line react-hooks/exhaustive-deps
  const [edit, setEdit] = useState<Partial<Settings>>({});
  const form: Settings | null = s.data ? { ...s.data, ...edit } : null;
  const [key, setKey] = useState("");
  const [saving, setSaving] = useState(false);

  async function save() {
    if (!form) return;
    if (s.data && canon(form.ai_provider) !== canon(s.data.ai_provider) && !(await confirmAction({ title: "Change the default AI provider?", body: `New projects will use ${providerMeta(form.ai_provider).label}.`, confirmLabel: "Change", skipKey: "provider_default" }))) return;
    setSaving(true);
    try {
      const body: Partial<Settings> = { ai_provider: form.ai_provider, claude_model: form.claude_model, openai_model: form.openai_model, gemini_model: form.gemini_model, ollama_model: form.ollama_model, whisper_model: form.whisper_model, default_template: form.default_template, default_brand_kit_id: form.default_brand_kit_id };
      if (key) body.anthropic_api_key = key;
      const r = await api.saveSettings(body);
      s.set(r); setEdit({}); setKey(""); toast("Settings saved"); health.reload();
    } catch (e) { toast(e instanceof Error ? e.message : String(e), { kind: "error" }); }
    setSaving(false);
  }
  const set = (p: Partial<Settings>) => setEdit((f) => ({ ...f, ...p }));
  const H = health.data;
  const row = (label: string, ok: boolean | undefined, extra?: string) => (
    <li className="flex items-center justify-between py-2 text-sm"><span>{label}</span><span className={`flex items-center gap-1.5 ${ok ? "text-ok" : "text-danger"}`}>{ok ? <Check size={14} /> : <X size={14} />}{ok ? "OK" : "Not available"}{extra && <span className="text-muted"> {extra}</span>}</span></li>
  );
  return (
    <div className="mx-auto grid max-w-5xl gap-8 p-4 sm:p-6 md:p-10 lg:grid-cols-[1fr_300px]">
      <div className="lg:col-span-2"><PageHeader title="Settings" /></div>
      <div className="space-y-5">
        {s.error && <ErrorBox message={s.error} onRetry={s.reload} />}
        {s.loading && <div className="skeleton h-80 rounded-xl" />}
        {form && (
          <form onSubmit={(e) => { e.preventDefault(); save(); }} className="space-y-5 rounded-2xl border border-line bg-surface p-5">
            <div><h3 className="mb-1 text-xs font-medium uppercase tracking-wide text-muted">AI provider</h3><ProviderToggle value={form.ai_provider} onChange={(p) => set({ ai_provider: p })} health={health.data} ollamaModel={form.ollama_model} /></div>
            <Field label="OpenAI model"><input className={inputCls} value={form.openai_model || ""} placeholder="gpt-4.1-mini" onChange={(e) => set({ openai_model: e.target.value })} /></Field>
            <Field label="Gemini model"><input className={inputCls} value={form.gemini_model || ""} placeholder="gemini-2.5-flash" onChange={(e) => set({ gemini_model: e.target.value })} /></Field>
            <Field label="Claude model"><input className={inputCls} value={form.claude_model} onChange={(e) => set({ claude_model: e.target.value })} /></Field>
            <Field label="Ollama model" hint={health.data?.ollama_up === false ? "Ollama is not running." : health.data && health.data.ollama_model_ready === false ? "This model is not downloaded yet." : undefined}>
              <div className="space-y-2">
                {(health.data?.ollama_models?.length ?? 0) > 0 && (
                  <select aria-label="Installed Ollama models" className={inputCls} value={health.data!.ollama_models!.includes(form.ollama_model) ? form.ollama_model : "__custom"} onChange={(e) => e.target.value !== "__custom" && set({ ollama_model: e.target.value })}>
                    {health.data!.ollama_models!.map((m) => <option key={m} value={m}>{m}</option>)}<option value="__custom">Custom...</option>
                  </select>
                )}
                {(!health.data?.ollama_models?.length || !health.data.ollama_models.includes(form.ollama_model)) && <input className={inputCls} aria-label="Ollama model name" placeholder="e.g. qwen2.5:7b" value={form.ollama_model} onChange={(e) => set({ ollama_model: e.target.value })} />}
              </div>
            </Field>
            <Field label="Anthropic API key" hint="Stored in the local .env file. It is never shown again.">
              <div className="flex items-center gap-2"><input type="password" autoComplete="off" className={inputCls} value={key} onChange={(e) => setKey(e.target.value)} placeholder={form.anthropic_key_set ? "Enter a new key to replace" : "sk-ant-..."} aria-label="Anthropic API key" />{form.anthropic_key_set ? <Chip tone="ok">set</Chip> : <Chip tone="warn">not set</Chip>}
                <Button type="button" size="sm" variant={key ? "primary" : "outline"} disabled={testing || !key} onClick={async () => { setTesting(true); try { const r = await api.claudeTest(key || undefined); if (r.ok) { toast("Claude key works and is saved"); setKey(""); s.reload(); health.reload(); } else toast(r.error || "Key rejected", { kind: "error" }); } catch (e) { toast(e instanceof Error ? e.message : String(e), { kind: "error" }); } setTesting(false); }}>{testing ? <Spinner className="!h-3.5 !w-3.5" /> : null} Test &amp; save</Button></div>
            </Field>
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
      <aside className="h-fit rounded-2xl border border-line bg-surface p-5">
        <h2 className="mb-2 font-semibold">Health</h2>
        {health.loading && <Spinner />}
        {health.error && <ErrorBox message={health.error} onRetry={health.reload} />}
        {H && <ul className="divide-y divide-line">{row("Worker", H.ok)}{row("ffmpeg", !!H.ffmpeg)}{row("Ollama", H.ollama_up)}{row("Anthropic key", H.anthropic_key_set)}<li className="py-2 text-sm text-muted">Whisper models: {H.whisper_models.join(", ") || "none downloaded"}</li></ul>}
        <Button size="sm" className="mt-3" onClick={health.reload}>Re-check</Button>
      </aside>
    </div>
  );
}
