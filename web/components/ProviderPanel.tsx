"use client";
import { useState } from "react";
import { AlertTriangle, Check, FlaskConical, KeyRound, Star, Trash2 } from "lucide-react";
import { api } from "@/lib/api";
import { STATUS_LABEL, useProviderStore } from "@/lib/providerStore";
import type { ProviderId, ProviderState, ProviderTestResult } from "@/lib/types";
import { confirmAction } from "./Confirm";
import { OllamaCard } from "./OllamaCard";
import { testLine, tone } from "./ProviderCards";
import { Button, Chip, Field, inputCls, Spinner, toast } from "./ui";

/** Settings for exactly one provider. Nothing from other providers is shown here. */
export function ProviderPanel({ p, isDefault, onDefault }: { p: ProviderState; isDefault: boolean; onDefault: () => void }) {
  const refresh = useProviderStore((s) => s.refresh);
  const testing = useProviderStore((s) => !!s.testing[p.id]);
  const runTest = useProviderStore((s) => s.test);
  const [result, setResult] = useState<ProviderTestResult | null>(null);
  const [key, setKey] = useState("");
  const [replacing, setReplacing] = useState(false);
  const [custom, setCustom] = useState(false);
  const [busy, setBusy] = useState(false);
  const models = p.installed_models?.length ? p.installed_models : p.models_suggested || [];
  const cur = p.model || "";
  const isCustom = custom || (!!cur && models.length > 0 && !models.includes(cur));
  const stale = p.needs_key && !p.key_set;
  const last = stale ? null : (result ?? p.last_test);

  async function saveModel(m: string) {
    try { await api.providerSave(p.id, { model: m }); await refresh(); toast(`Model set to ${m}`); } catch (e) { toast(e instanceof Error ? e.message : String(e), { kind: "error" }); }
  }
  async function saveKey() {
    setBusy(true);
    try { await api.providerSave(p.id, { api_key: key }); setKey(""); setReplacing(false); await refresh(); toast("Key saved. Run Test connection to check it."); } catch (e) { toast(e instanceof Error ? e.message : String(e), { kind: "error" }); }
    setBusy(false);
  }
  async function removeKey() {
    if (!(await confirmAction({ title: `Remove the ${p.label} key?`, body: "The key is deleted from the local .env file. You can add it again later.", confirmLabel: "Remove key", destructive: true }))) return;
    try { await api.providerDeleteKey(p.id); setResult(null); await refresh(); } catch (e) { toast(e instanceof Error ? e.message : String(e), { kind: "error" }); }
  }
  async function test() { setResult(null); const r = await runTest(p.id); setResult(r); }
  async function makeDefault() {
    if (!(await confirmAction({ title: `Make ${p.label} the default?`, body: "New projects will use it unless you pick another provider.", confirmLabel: "Make default" }))) return;
    onDefault();
  }

  return (
    <section className="space-y-5 rounded-2xl border border-line bg-surface p-4 sm:p-5" aria-label={`${p.label} settings`} data-testid="provider-panel" data-provider={p.id}>
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0"><h2 className="text-lg font-semibold">{p.label}</h2><p className="text-sm text-muted">{p.note}</p></div>
        <Chip tone={tone(p.status)}>{STATUS_LABEL[p.status]}</Chip>
      </header>

      {p.id === "basic" && <p className="text-sm text-muted" data-testid="basic-none">No settings. Basic picks moments with simple rules, so it needs no model or key.</p>}

      {p.id !== "basic" && p.id !== "claude_code" && (
        <Field label="Model">
          <div className="space-y-2">
            {models.length > 0 && (
              <select aria-label="Model" className={inputCls} value={isCustom ? "__custom" : cur} onChange={(e) => { if (e.target.value === "__custom") setCustom(true); else { setCustom(false); void saveModel(e.target.value); } }}>
                {!cur && <option value="">Choose a model…</option>}
                {models.map((m) => <option key={m} value={m}>{m}</option>)}<option value="__custom">Custom…</option>
              </select>
            )}
            {(isCustom || models.length === 0) && <CustomModel initial={cur} onSave={saveModel} />}
          </div>
        </Field>
      )}
      {p.id === "claude_code" && models.length > 0 && (
        <Field label="Model alias"><select aria-label="Model" className={inputCls} value={cur} onChange={(e) => void saveModel(e.target.value)}>{models.map((m) => <option key={m}>{m}</option>)}</select></Field>
      )}

      {p.needs_key && (
        <div className="space-y-2">
          <span className="block text-xs font-medium uppercase tracking-wide text-muted">API key</span>
          {p.key_set && !replacing ? (
            <div className="flex flex-wrap items-center gap-2"><Chip tone="ok"><KeyRound size={12} /> Key set</Chip><span className="font-mono text-xs text-muted">••••••••••••</span>
              <Button size="sm" onClick={() => setReplacing(true)}>Replace</Button><Button size="sm" variant="danger" onClick={removeKey}><Trash2 size={14} /> Remove</Button></div>
          ) : (
            <div className="flex flex-col gap-2 sm:flex-row">
              <input type="password" autoComplete="off" aria-label="API key" placeholder="Paste your API key" value={key} onChange={(e) => setKey(e.target.value)} className={`${inputCls} sm:flex-1`} />
              <Button variant={key ? "primary" : "outline"} disabled={!key || busy} onClick={saveKey}>{busy && <Spinner className="!h-3.5 !w-3.5" />} {p.key_set ? "Replace key" : "Save key"}</Button>
              {replacing && <Button variant="ghost" onClick={() => { setReplacing(false); setKey(""); }}>Cancel</Button>}
            </div>
          )}
          <p className="text-xs text-muted">Stored only in the local .env file. It is never shown again.</p>
        </div>
      )}

      {p.id === "claude_code" && (
        <div className="space-y-2 text-sm" data-testid="claude-code-extras">
          <p><span className="text-muted">Version:</span> {p.version || "not detected"} · <span className="text-muted">Sign-in:</span> {p.status === "not_signed_in" ? "not signed in" : p.status === "not_installed" ? "not installed" : "signed in"}</p>
          <p className="text-xs text-muted">Uses your Claude plan through the local Claude Code login, so no API key is needed. Usage counts toward your plan limits.{p.status === "not_installed" && <> Install it with <code className="rounded bg-surface2 px-1">npm install -g @anthropic-ai/claude-code</code>.</>}{p.status === "not_signed_in" && <> Run <code className="rounded bg-surface2 px-1">claude</code> once in Terminal to sign in.</>}</p>
        </div>
      )}

      {p.id === "ollama" && (
        <OllamaCard current={cur} onUse={(m) => void saveModel(m)} />
      )}

      {p.id !== "basic" && (
        <div className="space-y-2 rounded-xl border border-line bg-bg p-3" data-testid="test-area">
          <div className="flex flex-wrap items-center gap-3">
            <Button onClick={test} disabled={testing || stale} data-testid="test-connection">{testing ? <Spinner className="!h-3.5 !w-3.5" /> : <FlaskConical size={14} />} Test connection</Button>
            <span className="text-xs text-muted">{testing ? "Running a small real request…" : stale ? "Add a key to test" : testLine(last)}</span>
          </div>
          {last && last.ok && !testing && <p className="flex items-start gap-2 text-sm text-ok" data-testid="test-ok"><Check size={16} className="mt-0.5 shrink-0" /> Working{last.latency_ms ? ` · ${(last.latency_ms / 1000).toFixed(1)} s` : ""}{last.model ? ` · ${last.model}` : ""}{last.sample ? <span className="text-muted"> — {last.sample}</span> : null}</p>}
          {last && !last.ok && !testing && <p role="alert" className="flex items-start gap-2 text-sm text-danger" data-testid="test-fail"><AlertTriangle size={16} className="mt-0.5 shrink-0" /> {(last.error || "The test failed.").replace(/ in Settings/gi, "")}</p>}
        </div>
      )}

      <div className="flex flex-wrap items-center gap-2 border-t border-line pt-4">
        {isDefault ? <Chip tone="ok"><Star size={12} fill="currentColor" /> Default provider</Chip> : <Button variant={p.status === "needs_key" || p.status === "not_installed" ? "outline" : "primary"} onClick={makeDefault} data-testid="make-default" disabled={p.status === "needs_key" || p.status === "not_installed"}>Make default</Button>}
      </div>
    </section>
  );
}

function CustomModel({ initial, onSave }: { initial: string; onSave: (m: string) => void }) {
  const [v, setV] = useState(initial);
  return (
    <div className="flex flex-col gap-2 sm:flex-row"><input aria-label="Custom model name" className={`${inputCls} sm:flex-1`} placeholder="model name" value={v} onChange={(e) => setV(e.target.value)} />
      <Button disabled={!v || v === initial} onClick={() => onSave(v)}>Save model</Button></div>
  );
}
export type { ProviderId };
