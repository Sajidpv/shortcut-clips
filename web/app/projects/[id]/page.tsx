"use client";
import { use, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { Check, Download, RotateCcw, X, Film } from "lucide-react";
import { plural } from "@/lib/format";
import { api, mediaUrl, watchProject } from "@/lib/api";
import { Button, Empty, ErrorBox, inputCls, Progress, Spinner, Thumb, toast, useAsync } from "@/components/ui";
import { ClipCard } from "@/components/ClipCard";
import { TaskButton } from "@/components/SetupBits";
import { providerStatus } from "@/components/ProviderToggle";
import type { Health, Project, ProviderId } from "@/lib/types";

const STEPS = [["downloading", "Downloading"], ["transcribing", "Transcribing"], ["analyzing", "Finding best moments"]] as const;

export default function ProjectPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const [project, setProject] = useState<Project | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [gen, setGen] = useState(0);

  useEffect(() => {
    api.project(id).then(setProject, (e) => setErr(e.message));
    return watchProject(id, setProject);
  }, [id, gen]);

  if (err) return <div className="p-10"><ErrorBox message={err} /></div>;
  if (!project) return <div className="p-10"><div className="skeleton h-40 max-w-3xl rounded-xl" /></div>;
  if (project.status === "ready") return <Suggestions project={project} />;
  return <Processing project={project} onChange={(p) => { setProject(p); setGen((g) => g + 1); }} />;
}

const PNAME: Record<ProviderId, string> = { claude: "Claude", ollama: "Local Ollama", basic: "Basic (no AI)" };

function Processing({ project, onChange }: { project: Project; onChange: (p: Project) => void }) {
  const [health, setHealth] = useState<Health | null>(null);
  const [cur, setCur] = useState<ProviderId | null>(null);
  const [ollamaModel, setOllamaModel] = useState("");
  const [stalled, setStalled] = useState(false);
  const last = useRef({ p: project.progress, step: project.step, at: 0 });
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (!last.current.at) last.current.at = Date.now();
    if (project.progress !== last.current.p || project.step !== last.current.step) { last.current = { p: project.progress, step: project.step, at: Date.now() }; setStalled(false); }
    const h = setInterval(() => setStalled(Date.now() - last.current.at > 20000), 2000);
    return () => clearInterval(h);
  }, [project.progress, project.step]);
  useEffect(() => { if (project.status === "error") { api.health().then(setHealth).catch(() => {}); api.settings().then((st) => { setCur(st.ai_provider); setOllamaModel(st.ollama_model); }).catch(() => {}); } }, [project.status]);
  const retry = async (prov?: ProviderId) => { setBusy(true); try { onChange(await api.retryProject(project.id, prov)); } catch (e) { toast(e instanceof Error ? e.message : String(e), { kind: "error" }); } setBusy(false); };
  const others = (["claude", "ollama", "basic"] as const).filter((p) => p !== cur && providerStatus(health, p).available);
  const setupFix = project.status === "error" && (project.error_code === "model_missing" || project.error_code === "provider_not_ready" || /ollama pull/i.test(project.error || ""));
  const providerFailed = project.error_code === "provider_failed";
  const stepText = project.step && !/^(queued|downloading|transcribing|analyzing|error|ready)$/.test(project.step) ? project.step : null;
  const idx = STEPS.findIndex(([k]) => k === project.status);
  const failed = project.status === "error" || project.status === "cancelled";
  return (
    <div className="mx-auto max-w-3xl p-6 md:p-10">
      <div className="flex gap-5 rounded-2xl border border-line bg-surface p-5">
        <Thumb src={mediaUrl(project.thumbnail_url)} className="hidden aspect-video w-48 shrink-0 rounded-lg sm:block" />
        <div className="min-w-0 flex-1">
          <h1 className="truncate text-xl font-bold">{project.title}</h1>
          <p className="truncate text-sm text-muted">{project.youtube_url}</p>
          <div className="mt-5 flex items-center gap-2" aria-label="Progress steps">
            {STEPS.map(([k, label], i) => {
              const done = !failed && (idx > i);
              const cur = !failed && idx === i;
              return (
                <div key={k} className="flex flex-1 items-center gap-2">
                  <span className={`grid h-7 w-7 shrink-0 place-items-center rounded-full text-xs font-bold ${done ? "bg-accent text-ink" : cur ? "border-2 border-accent text-accent" : "border border-line text-muted"}`}>{done ? <Check size={14} /> : cur ? <Spinner className="!h-3.5 !w-3.5" /> : i + 1}</span>
                  <span className={`text-sm ${cur ? "font-semibold" : "text-muted"}`}>{label}</span>
                </div>
              );
            })}
          </div>
          <div className="mt-4"><Progress value={project.progress} /></div>
          <p className="mt-1 text-xs text-muted tabular-nums">{Math.round(project.progress * 100)}%</p>
          {stepText && !failed && <p className="mt-3 text-sm font-medium tabular-nums" data-testid="step-text">{stepText}</p>}
          {stalled && !failed && <p className="mt-1 text-xs text-muted" data-testid="still-working">Still working… large videos can take a while.</p>}
        </div>
      </div>
      {project.status === "error" && <div className="mt-4 space-y-2"><ErrorBox message={project.error || "Processing failed."} />{setupFix && ollamaModel && <div className="rounded-lg border border-line bg-surface p-3" data-testid="inline-fix"><p className="mb-2 text-sm">Fix it here:</p><TaskButton kind="ollama_pull" model={ollamaModel} label={`Download ${ollamaModel}`} testId="err-pull" /></div>}
        <p className="text-xs text-muted">Retrying reuses the downloaded video and transcript, so it is quick.</p></div>}
      {project.status === "cancelled" && <p className="mt-4 text-sm text-muted">This project was cancelled.</p>}
      <div className="mt-4 flex gap-2">
        {!failed && <Button onClick={() => api.cancelProject(project.id).then(onChange)}><X size={16} /> Cancel</Button>}
        {failed && (() => {
          const basicFirst = providerFailed && others.includes("basic");
          return (<>
            {basicFirst && <Button variant="primary" disabled={busy} onClick={() => retry("basic")} data-testid="retry-basic"><RotateCcw size={16} /> Retry with Basic (no AI)</Button>}
            <Button variant={basicFirst ? "outline" : "primary"} disabled={busy} onClick={() => retry()} data-testid="retry"><RotateCcw size={16} /> Retry</Button>
            {others.filter((p) => !(basicFirst && p === "basic")).map((p) => <Button key={p} disabled={busy} onClick={() => retry(p)}>Retry with {PNAME[p]}</Button>)}
          </>);
        })()}
        <Link href="/"><Button variant="ghost">Back</Button></Link>
      </div>
    </div>
  );
}

function Suggestions({ project }: { project: Project }) {
  const router = useRouter();
  const clips = useAsync(() => api.clips(project.id), [project.id]);
  const templates = useAsync(() => api.templates());
  const kits = useAsync(() => api.brandKits());
  const [sel, setSel] = useState<Set<string>>(new Set());
  const [tpl, setTpl] = useState("");
  const [kit, setKit] = useState("");
  const [busy, setBusy] = useState(false);

  const toggle = (cid: string) => setSel((s) => { const n = new Set(s); if (n.has(cid)) n.delete(cid); else n.add(cid); return n; });
  async function exportSel() {
    setBusy(true);
    try {
      const rs = await api.batchRender({ clip_ids: [...sel], template_id: tpl || undefined, brand_kit_id: kit || undefined });
      toast(`Started ${rs.length} export${rs.length > 1 ? "s" : ""}`, { href: "/exports", linkLabel: "Open Exports" });
      router.push("/exports");
    } catch (e) { toast(e instanceof Error ? e.message : String(e), { kind: "error" }); setBusy(false); }
  }
  const list = clips.data || [];
  return (
    <div className="p-6 pb-28 md:p-10 md:pb-28">
      <div className="mb-6 flex items-center gap-4">
        <Thumb src={mediaUrl(project.thumbnail_url)} className="hidden aspect-video w-32 rounded-lg sm:block" />
        <div className="min-w-0 flex-1"><h1 className="truncate text-2xl font-bold">{project.title}</h1><p className="text-sm text-muted">{plural(list.length, "clip")} ranked by score. Click a clip to edit.</p></div>
        {list.length > 0 && <Button onClick={() => setSel(sel.size === list.length ? new Set() : new Set(list.map((c) => c.id)))}>{sel.size === list.length ? "Clear selection" : "Select all"}</Button>}
      </div>
      {clips.loading && <div className="grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-5">{[0, 1, 2, 3, 4].map((i) => <div key={i} className="skeleton aspect-[9/20] rounded-xl" />)}</div>}
      {clips.error && <ErrorBox message={clips.error} onRetry={clips.reload} />}
      {!clips.loading && !clips.error && !list.length && <Empty icon={<Film size={20} />} title="No clips found" body="The AI did not find strong moments. Try another length or provider." action={<Link href="/"><Button variant="primary">Try again</Button></Link>} />}
      <div className="grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-5">
        {list.map((c, i) => <ClipCard key={c.id} clip={c} rank={i + 1} selected={sel.has(c.id)} onToggle={() => toggle(c.id)} />)}
      </div>
      {sel.size > 0 && (
        <div className="fixed inset-x-0 bottom-0 z-40 flex flex-wrap items-center justify-center gap-3 border-t border-line bg-surface/95 p-3 backdrop-blur md:left-56" role="region" aria-label="Batch export">
          <select aria-label="Caption template" value={tpl} onChange={(e) => setTpl(e.target.value)} className={`${inputCls} !w-44`}>
            <option value="">Template: as suggested</option>{templates.data?.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
          </select>
          <select aria-label="Brand kit" value={kit} onChange={(e) => setKit(e.target.value)} className={`${inputCls} !w-44`}>
            <option value="">Brand kit: default</option>{kits.data?.map((k) => <option key={k.id} value={k.id}>{k.name}</option>)}
          </select>
          <Button variant="primary" onClick={exportSel} disabled={busy}>{busy ? <Spinner /> : <Download size={16} />} Export {sel.size} clip{sel.size > 1 ? "s" : ""}</Button>
        </div>
      )}
    </div>
  );
}
