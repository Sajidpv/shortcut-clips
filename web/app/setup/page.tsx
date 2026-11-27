"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { AlertTriangle, Check, CircleDashed, ExternalLink, Loader2, Play, RefreshCw, X } from "lucide-react";
import { api } from "@/lib/api";
import { findTask, useSetupStore } from "@/lib/setupStore";
import { Button, Chip, ErrorBox, inputCls, PageHeader, Spinner, toast, useAsync } from "@/components/ui";
import { TaskBar, TaskButton, useSetupLoaded } from "@/components/SetupBits";
import { OllamaCard } from "@/components/OllamaCard";
import { CopyButton } from "@/components/Seo";
import type { SetupItem, TaskKind } from "@/lib/types";

const TASK: Record<string, TaskKind> = { whisper: "whisper_download", ytdlp: "ytdlp_update", face_model: "face_model_download", music: "music_generate", ollama: "ollama_pull" };
const LABEL: Record<string, string> = { ok: "Ready", missing: "Missing", error: "Error", outdated: "Update available", downloading: "Downloading", invalid: "Invalid key", not_signed_in: "Sign in needed", not_installed: "Not installed", not_running: "Not running", model_missing: "Model missing" };

function Icon({ s }: { s: string }) {
  if (s === "ok") return <Check className="text-ok" size={18} />;
  if (s === "downloading") return <Loader2 className="spin text-accent" size={18} />;
  if (s === "outdated") return <CircleDashed className="text-warn" size={18} />;
  if (s === "error" || s === "invalid") return <X className="text-danger" size={18} />;
  return <AlertTriangle className="text-warn" size={18} />;
}

export default function SetupPage() {
  const { setup, tasks, error, loaded, refresh } = useSetupLoaded();
  const settings = useAsync(() => api.settings());
  const whisper = useAsync(() => api.whisperModels());
  const model = settings.data?.ollama_model || "qwen2.5:7b";
  const [saving, setSaving] = useState(false);
  useEffect(() => { try { localStorage.setItem("sc_setup_seen", "1"); } catch {} }, []);

  async function use(m: string) {
    setSaving(true);
    try { await api.saveSettings({ ollama_model: m }); settings.reload(); await refresh(); toast(`Using ${m}`); } catch (e) { toast(e instanceof Error ? e.message : String(e), { kind: "error" }); }
    setSaving(false);
  }
  return (
    <div className="mx-auto max-w-4xl space-y-6 p-4 sm:p-6 md:p-10">
      <PageHeader title="Setup" sub="Everything Shortcut Clips needs, checked and fixable from here."
        right={<Button onClick={() => void refresh()}><RefreshCw size={14} /> Check again</Button>} />
      {error && <ErrorBox message={error} onRetry={() => void refresh()} />}
      {!loaded && <Spinner />}
      {setup && (
        <>
          <div className={`rounded-xl border p-4 text-sm ${setup.can_start ? "border-ok/40 bg-ok/10 text-ok" : "border-warn/40 bg-warn/10 text-warn"}`} role="status" data-testid="setup-summary">
            {setup.can_start ? "Ready to make clips." : "Finish the items below before starting."} Providers ready: {setup.ready_providers.join(", ") || "none"}.
          </div>
          <ul className="divide-y divide-line rounded-2xl border border-line bg-surface" data-testid="setup-list">
            {setup.items.map((it) => <Row key={it.id} it={it} model={model} whisperModel={settings.data?.whisper_model || "small"} engine={whisper.data?.find((w) => w.name === settings.data?.whisper_model)?.engine} onChanged={() => { void refresh(); whisper.reload(); settings.reload(); }} />)}
          </ul>
          <OllamaCard current={model} onUse={(m) => !saving && use(m)} />
        </>
      )}
      {tasks.some((t) => t.status === "running") && <p className="text-xs text-muted">Downloads continue in the background if you leave this page.</p>}
    </div>
  );
}

function Row({ it, model, whisperModel, engine, onChanged }: { it: SetupItem; model: string; whisperModel: string; engine?: string; onChanged: () => void }) {
  const tasks = useSetupStore((s) => s.tasks);
  const kind = TASK[it.id];
  const target = it.id === "ollama" ? model : it.id === "whisper" ? whisperModel : null;
  const t = kind ? findTask(tasks, kind, target) : undefined;
  const running = t?.status === "running";
  const [key, setKey] = useState("");
  const [busy, setBusy] = useState(false);
  const [help, setHelp] = useState(false);
  const has = (a: string) => it.actions.includes(a);
  const status = running && it.status !== "ok" ? "downloading" : it.status;
  const taskBtn = (label: string, k: TaskKind, m?: string, e?: string, v: "primary" | "outline" = "primary") => <TaskButton kind={k} model={m} engine={e} label={label} variant={v} testId={`act-${it.id}`} confirm={k === "ytdlp_update" ? { title: "Update the YouTube downloader?", body: "This runs pip install -U yt-dlp in the app's environment.", confirmLabel: "Update", skipKey: "ytdlp_update" } : undefined} />;

  async function test() {
    setBusy(true);
    try { const r = await api.providerTest(it.id === "claude" ? "claude" : it.id, key || undefined); if (r.ok) { toast(`Claude works (${r.model || "ok"}). Key saved.`); setKey(""); } else toast(r.error || "Key rejected", { kind: "error" }); onChanged(); } catch (e) { toast(e instanceof Error ? e.message : String(e), { kind: "error" }); }
    setBusy(false);
  }
  return (
    <li className="flex gap-3 p-4" data-testid={`setup-${it.id}`} data-status={status}>
      <span className="mt-0.5"><Icon s={status} /></span>
      <div className="min-w-0 flex-1 space-y-2">
        <div className="flex flex-wrap items-center gap-2"><span className="font-medium">{it.label}</span><Chip tone={status === "ok" ? "ok" : status === "error" || status === "invalid" ? "danger" : "warn"}>{LABEL[status] || status}</Chip>{it.detail && <span className="text-xs text-muted">{it.detail}</span>}</div>
        {status === "downloading" && !running && <div className="h-1.5 overflow-hidden rounded-full bg-line"><div className="h-full bg-accent" style={{ width: `${Math.round((it.progress ?? 0) * 100)}%` }} /></div>}
        {running && t && <TaskBar task={t} />}
        {t?.status === "error" && <TaskBar task={t} />}
        {!running && (
          <div className="flex flex-wrap items-center gap-2">
            {has("update") && (it.status === "ok" ? taskBtn("Check for update", "ytdlp_update", undefined, undefined, "outline") : taskBtn("Update", "ytdlp_update"))}
            {it.id === "ytdlp" && t?.status === "done" && <span className="text-xs text-muted" data-testid="ytdlp-result">{t.detail || "Already up to date"}</span>}
            {it.id === "whisper" && it.status === "ok" && <Link href="/settings" className="text-xs text-accent underline">Change model</Link>}
            {has("download") && it.id === "whisper" && it.status !== "ok" && taskBtn(`Download ${whisperModel}`, "whisper_download", whisperModel, engine)}
            {has("download") && it.id === "face_model" && it.status !== "ok" && taskBtn("Download", "face_model_download")}
            {has("generate") && taskBtn("Generate music", "music_generate")}
            {has("pull") && taskBtn(`Download ${model}`, "ollama_pull", model)}
            {has("start") && <Button size="sm" variant="primary" disabled={busy} onClick={async () => { setBusy(true); try { await api.ollamaStart(); } catch (e) { toast(e instanceof Error ? e.message : String(e), { kind: "error" }); } setBusy(false); onChanged(); }}><Play size={14} /> Start Ollama</Button>}
            {it.id === "claude_code" && it.status === "not_signed_in" && <span className="text-xs text-muted">Run <code className="rounded bg-surface2 px-1">claude</code> once in Terminal to sign in, then check again.</span>}
            {it.id === "claude_code" && it.status === "not_installed" && <span className="flex flex-wrap items-center gap-2 text-xs"><code className="rounded bg-surface2 px-1.5 py-0.5">npm install -g @anthropic-ai/claude-code</code><CopyButton label="Copy" text="npm install -g @anthropic-ai/claude-code" /></span>}
            {has("install_help") && <Button size="sm" onClick={() => setHelp(!help)}>How to install</Button>}
            {(has("set_key") || has("test")) && ["claude", "openai", "gemini"].includes(it.id) && <>
              <input type="password" autoComplete="off" aria-label="Anthropic API key" placeholder={it.status === "ok" ? "Enter a new key to replace" : "sk-ant-..."} value={key} onChange={(e) => setKey(e.target.value)} className={`${inputCls} !w-full sm:!w-60`} />
              <Button size="sm" variant={key ? "primary" : "outline"} disabled={busy || !key} onClick={test}>{busy ? <Spinner className="!h-3.5 !w-3.5" /> : null} Test &amp; save</Button></>}
          </div>
        )}
        {help && (
          <div className="space-y-2 rounded-lg border border-line bg-bg p-3 text-sm">
            <p>Install with Homebrew:</p><p className="flex items-center gap-2"><code className="rounded bg-surface2 px-2 py-1">brew install ollama</code><CopyButton label="Copy" text="brew install ollama" /></p>
            <p>or download the app: <a className="inline-flex items-center gap-1 text-accent underline" href="https://ollama.com/download" target="_blank" rel="noreferrer">ollama.com/download <ExternalLink size={12} /></a></p>
            <Button size="sm" onClick={onChanged}><RefreshCw size={14} /> Check again</Button>
          </div>
        )}
      </div>
    </li>
  );
}
