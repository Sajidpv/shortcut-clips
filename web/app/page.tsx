"use client";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Link2, Sparkles } from "lucide-react";
import { api, validateVideoUrl } from "@/lib/api";
import { Button, Field, inputCls, Spinner } from "@/components/ui";
import { ProjectGrid } from "@/components/ProjectGrid";
import Link from "next/link";
import { useSetupLoaded } from "@/components/SetupBits";
import { canon } from "@/lib/providers";
import { ProviderPicker } from "@/components/ProviderPicker";
import { usable, useProviderStore } from "@/lib/providerStore";
import type { NewProjectBody, ProviderId } from "@/lib/types";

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
  const [outputMode, setOutputMode] = useState<NonNullable<NewProjectBody["output_mode"]>>("clips");
  const [lang, setLang] = useState("auto");
  const [picked, setProvider] = useState<ProviderId | null>(null);
  const [defProvider, setDef] = useState<ProviderId>("claude");
  const provider = picked ?? defProvider;
  const [busy, setBusy] = useState(false);
  const { setup, tasks } = useSetupLoaded();
  const pullsDone = tasks.filter((t) => t.status === "done").length;
  const refreshProviders = useProviderStore((x) => x.refresh);
  useEffect(() => { if (pullsDone) void refreshProviders(); }, [pullsDone, refreshProviders]);
  const provState = useProviderStore((x) => x.providers?.find((p) => p.id === canon(provider)));
  const notReady = !!provState && !usable(provState);
  const blocked = !!setup && (!setup.can_start || notReady);

  useEffect(() => { api.settings().then((st) => setDef(st.ai_provider)).catch(() => {}); }, []);


  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const v = validateVideoUrl(url);
    setErr(v);
    if (v) return;
    setBusy(true);
    try {
      const p = await api.createProject({
        url: url.trim(), clip_length: length, max_clips: count, language: lang, output_mode: outputMode,
        ...(outputMode === "split" ? {} : { ai_provider: provider }),
      });
      router.push(`/projects/${p.id}`);
    } catch (ex) { setErr(ex instanceof Error ? ex.message : String(ex)); setBusy(false); }
  }

  return (
    <div className="mx-auto max-w-5xl p-4 sm:p-6 md:p-10">
      <section className="py-8 text-center md:py-14">
        <h1 className="text-4xl font-extrabold tracking-tight md:text-5xl">One link in. <span className="text-accent">Shorts out.</span></h1>
        <p className="mx-auto mt-3 max-w-xl text-muted">{outputMode === "mashup" ? "Join the strongest AI-selected moments into one video." : outputMode === "split" ? "Divide a public video into continuous, equal-length parts." : "Paste a public video. We find the strongest moments, caption them and get them ready to post."}</p>
      </section>
      {setup && !setup.can_start && (
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-warn/40 bg-warn/10 p-4 text-sm" role="status" data-testid="setup-banner">
          <span className="text-warn">Finish setup to start: something Shortcut Clips needs is missing.</span><Link href="/setup"><Button size="sm" variant="primary">Open setup</Button></Link>
        </div>
      )}
      <form onSubmit={submit} className="rounded-2xl border border-line bg-surface p-4 md:p-6" noValidate>
        <label htmlFor="url" className="sr-only">Video link</label>
        <div className="flex flex-col gap-3 md:flex-row">
          <div className="relative flex-1">
            <Link2 className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted" size={18} />
            <input id="url" value={url} onChange={(e) => { setUrl(e.target.value); if (err) setErr(null); }} placeholder="Paste a public video link..." aria-invalid={!!err} aria-describedby="url-err"
              className={`${inputCls} py-3.5 pl-10 text-base ${err ? "border-danger" : ""}`} autoFocus />
          </div>
          {url.trim() && (
            <select aria-label="Output mode" value={outputMode} onChange={(e) => {
              const mode = e.target.value;
              setOutputMode(mode === "mashup" || mode === "split" ? mode : "clips");
            }} className={`${inputCls} md:w-36`}>
              <option value="clips">Clips</option>
              <option value="mashup">Mashup</option>
              <option value="split">Split</option>
            </select>
          )}
          <Button type="submit" variant="primary" size="lg" disabled={busy || blocked} data-testid="get-clips">{busy ? <Spinner /> : <Sparkles size={18} />} {outputMode === "mashup" ? "Create mashup" : outputMode === "split" ? "Split video" : "Get clips"}</Button>
        </div>
        <p id="url-err" role="alert" className="mt-2 min-h-5 text-sm text-danger">{err}</p>

        <div className="mt-4 grid grid-cols-2 gap-4 md:grid-cols-3">
          {outputMode !== "split" && <Field label="Clip length">
            <div className="grid grid-cols-2 gap-1 rounded-lg border border-line bg-bg p-1" role="radiogroup" aria-label="Clip length">
              {LENGTHS.map((o) => <button key={o.v} type="button" role="radio" aria-checked={length === o.v} onClick={() => setLength(o.v)} className={`rounded-md px-2 py-1.5 text-xs font-medium ${length === o.v ? "bg-accent text-ink" : "text-muted hover:text-fg"}`}>{o.l}</button>)}
            </div>
          </Field>}
          <Field label={`${outputMode === "mashup" ? "Moments to combine" : outputMode === "split" ? "Number of parts" : "Number of clips"}: ${count}`}>
            <input type="range" min={1} max={20} value={count} onChange={(e) => setCount(+e.target.value)} className="mt-2 w-full" aria-label={outputMode === "mashup" ? "Moments to combine" : outputMode === "split" ? "Number of parts" : "Number of clips"} />
          </Field>
          {outputMode !== "split" && <Field label="Language">
            <select value={lang} onChange={(e) => setLang(e.target.value)} className={inputCls}>{LANGS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
          </Field>}
        </div>
        {outputMode === "split" ? <p className="mt-4 text-xs text-muted">Each part is equal in length. The video title and part number appear on screen for the first 3 seconds.</p> : <div className="mt-5">
          <h3 className="mb-1 text-xs font-medium uppercase tracking-wide text-muted">AI provider</h3>
          <ProviderPicker value={provider} onChange={setProvider} />
        </div>}
      </form>

      <section className="mt-12">
        <h2 className="mb-4 text-lg font-semibold">Recent projects</h2>
        <ProjectGrid limit={8} />
      </section>
    </div>
  );
}
