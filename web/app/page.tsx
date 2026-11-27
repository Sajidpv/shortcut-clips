"use client";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Link2, Sparkles } from "lucide-react";
import { api, validateYouTube } from "@/lib/api";
import { Button, Field, inputCls, Spinner } from "@/components/ui";
import { ProjectGrid } from "@/components/ProjectGrid";
import Link from "next/link";
import { TaskButton, useSetupLoaded } from "@/components/SetupBits";
import { findTask } from "@/lib/setupStore";
import { ProviderToggle } from "@/components/ProviderToggle";
import type { Health, NewProjectBody, ProviderId } from "@/lib/types";

const LENGTHS: { v: NewProjectBody["clip_length"]; l: string }[] = [
  { v: "auto", l: "Auto" }, { v: "15-30", l: "15-30s" }, { v: "30-60", l: "30-60s" }, { v: "60-90", l: "60-90s" },
];
const LANGS = [["auto", "Auto-detect"], ["en", "English"], ["es", "Spanish"], ["fr", "French"], ["de", "German"], ["pt", "Portuguese"], ["it", "Italian"], ["hi", "Hindi"], ["ja", "Japanese"], ["ko", "Korean"], ["ar", "Arabic"], ["ru", "Russian"], ["vi", "Vietnamese"]];

export default function Home() {
  const router = useRouter();
  const [url, setUrl] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [length, setLength] = useState<NewProjectBody["clip_length"]>("auto");
  const [count, setCount] = useState(8);
  const [lang, setLang] = useState("auto");
  const [picked, setProvider] = useState<ProviderId | null>(null);
  const [defProvider, setDef] = useState<ProviderId>("claude");
  const provider = picked ?? defProvider;
  const [ollamaModel, setOllamaModel] = useState("");
  const [health, setHealth] = useState<Health | null>(null);
  const [busy, setBusy] = useState(false);
  const { setup, tasks } = useSetupLoaded();
  const pullsDone = tasks.filter((t) => t.status === "done").length;
  useEffect(() => { if (pullsDone) api.health().then(setHealth).catch(() => {}); }, [pullsDone]);
  const notReady = !!setup && !setup.ready_providers.includes(provider);
  const blocked = !!setup && (!setup.can_start || notReady);
  const ollamaItem = setup?.items.find((i) => i.id === "ollama");

  useEffect(() => { api.health().then(setHealth).catch(() => setHealth(null)); api.settings().then((st) => { setDef(st.ai_provider); setOllamaModel(st.ollama_model); }).catch(() => {}); }, []);


  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const v = validateYouTube(url);
    setErr(v);
    if (v) return;
    setBusy(true);
    try {
      const p = await api.createProject({ url: url.trim(), clip_length: length, max_clips: count, language: lang, ai_provider: provider });
      router.push(`/projects/${p.id}`);
    } catch (ex) { setErr(ex instanceof Error ? ex.message : String(ex)); setBusy(false); }
  }

  return (
    <div className="mx-auto max-w-5xl p-6 md:p-10">
      <section className="py-8 text-center md:py-14">
        <h1 className="text-4xl font-extrabold tracking-tight md:text-5xl">One link in. <span className="text-accent">Shorts out.</span></h1>
        <p className="mx-auto mt-3 max-w-xl text-muted">Paste a YouTube video. We find the strongest moments, caption them and get them ready to post.</p>
      </section>
      {setup && !setup.can_start && (
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-warn/40 bg-warn/10 p-4 text-sm" role="status" data-testid="setup-banner">
          <span className="text-warn">Finish setup to start: something Shortcut Clips needs is missing.</span><Link href="/setup"><Button size="sm" variant="primary">Open setup</Button></Link>
        </div>
      )}
      <form onSubmit={submit} className="rounded-2xl border border-line bg-surface p-4 md:p-6" noValidate>
        <label htmlFor="url" className="sr-only">YouTube link</label>
        <div className="flex flex-col gap-3 md:flex-row">
          <div className="relative flex-1">
            <Link2 className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted" size={18} />
            <input id="url" value={url} onChange={(e) => { setUrl(e.target.value); if (err) setErr(null); }} placeholder="https://www.youtube.com/watch?v=..." aria-invalid={!!err} aria-describedby="url-err"
              className={`${inputCls} py-3.5 pl-10 text-base ${err ? "border-danger" : ""}`} autoFocus />
          </div>
          <Button type="submit" variant="primary" size="lg" disabled={busy || blocked} data-testid="get-clips">{busy ? <Spinner /> : <Sparkles size={18} />} Get clips</Button>
        </div>
        {notReady && setup?.can_start && (
          <div className="mt-3 flex flex-wrap items-center gap-3 rounded-lg border border-line bg-bg p-3 text-sm" data-testid="provider-fix">
            <span className="text-muted">{provider === "ollama" ? "The local model is not ready." : provider === "claude" ? "Claude is not set up." : "This provider is not ready."}</span>
            {provider === "ollama" && ollamaItem?.status === "model_missing" && <TaskButton kind="ollama_pull" model={ollamaModel || ollamaItem.detail || undefined} label={`Download ${ollamaModel || ollamaItem.detail || "model"}`} testId="home-pull" />}
            {provider === "ollama" && ollamaItem?.status === "not_running" && <Link href="/setup"><Button size="sm" variant="primary">Start Ollama</Button></Link>}
            {provider === "ollama" && ollamaItem?.status === "not_installed" && <Link href="/setup"><Button size="sm">How to install</Button></Link>}
            {provider === "claude" && <Link href="/settings" className="text-accent underline">Add Claude key in Settings</Link>}
            {provider !== "basic" && <Button size="sm" onClick={() => setProvider("basic")}>Switch to Basic (no AI)</Button>}
            {findTask(tasks, "ollama_pull")?.status === "running" && null}
          </div>
        )}
        <p id="url-err" role="alert" className="mt-2 min-h-5 text-sm text-danger">{err}</p>

        <div className="mt-4 grid gap-5 md:grid-cols-4">
          <Field label="Clip length">
            <div className="grid grid-cols-2 gap-1 rounded-lg border border-line bg-bg p-1" role="radiogroup" aria-label="Clip length">
              {LENGTHS.map((o) => <button key={o.v} type="button" role="radio" aria-checked={length === o.v} onClick={() => setLength(o.v)} className={`rounded-md px-2 py-1.5 text-xs font-medium ${length === o.v ? "bg-accent text-ink" : "text-muted hover:text-fg"}`}>{o.l}</button>)}
            </div>
          </Field>
          <Field label={`Number of clips: ${count}`}>
            <input type="range" min={1} max={20} value={count} onChange={(e) => setCount(+e.target.value)} className="mt-2 w-full" aria-label="Number of clips" />
          </Field>
          <Field label="Language">
            <select value={lang} onChange={(e) => setLang(e.target.value)} className={inputCls}>{LANGS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
          </Field>
          <Field label="AI provider">
            <ProviderToggle value={provider} onChange={setProvider} health={health} ollamaModel={ollamaModel} />
          </Field>
        </div>
      </form>

      <section className="mt-12">
        <h2 className="mb-4 text-lg font-semibold">Recent projects</h2>
        <ProjectGrid limit={8} />
      </section>
    </div>
  );
}
