"use client";
import { use, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { Check, Download, RotateCcw, X, Film } from "lucide-react";
import { useSmoothed } from "@/lib/useSmoothed";
import { confirmAction } from "@/components/Confirm";
import { plural } from "@/lib/format";
import { api, mediaUrl, watchProject } from "@/lib/api";
import { Chip } from "@/components/ui";
import { RepickMenu } from "@/components/RepickMenu";
import { Button, Empty, ErrorBox, inputCls, Progress, Spinner, Thumb, toast, useAsync } from "@/components/ui";
import { ClipCard } from "@/components/ClipCard";
import { providerMeta, canon, PROVIDERS } from "@/lib/providers";
import { TaskButton } from "@/components/SetupBits";
import { providerStatus } from "@/components/ProviderToggle";
import type { Health, Project, ProviderId } from "@/lib/types";

const STEPS = [["downloading", "Downloading"], ["transcribing", "Transcribing"], ["analyzing", "Finding best moments"], ["rendering", "Creating mashup"]] as const;
const SPLIT_STEPS = [["downloading", "Downloading"], ["rendering", "Creating parts"]] as const;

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
  if (project.status === "ready") return project.output_mode === "mashup"
    ? <MashupResult project={project} />
    : project.output_mode === "split" ? <SplitResult project={project} />
    : <Suggestions project={project} onRepick={(p) => { setProject(p); setGen((g) => g + 1); }} />;
  return <Processing project={project} onChange={(p) => { setProject(p); setGen((g) => g + 1); }} />;
}

const PNAME = (p: ProviderId) => providerMeta(p).label;

function fmtClock(sec: number) { const s = Math.max(0, Math.round(sec)); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`; }

function SmoothBar({ label, value, detail, active, id, bounds }: { label?: string; value: number; detail?: string | null; active: boolean; id: string; bounds?: number[] }) {
  const v = useSmoothed(value, active, id, bounds);
  return (
    <div className="space-y-1" data-testid="task-progress">
      {label && <div className="flex justify-between text-xs"><span className="font-medium">{label}</span><span className="tabular-nums text-muted">{Math.round(v * 100)}%</span></div>}
      <Progress value={v} />
      {detail && <p className="text-xs text-muted">{detail}</p>}
    </div>
  );
}

function Timer({ project }: { project: Project }) {
  const [txt, setTxt] = useState("0:00 elapsed");
  const sync = useRef({ base: 0, eta: null as number | null, at: 0, hasServer: false, t0: 0 });
  useEffect(() => {
    const t = Date.now();
    const c = sync.current;
    if (!c.t0) c.t0 = t;
    c.hasServer = project.elapsed_s !== undefined;
    if (c.hasServer) c.base = (project.elapsed_s as number) * 1000;
    c.eta = project.eta_s ?? null; c.at = t;
  }, [project.elapsed_s, project.eta_s, project.progress]);
  useEffect(() => {
    const tick = () => {
      const c = sync.current, now = Date.now();
      const elapsed = c.hasServer ? (c.base + (now - c.at)) / 1000 : (now - (c.t0 || now)) / 1000;
      const eta = c.eta !== null && c.at ? c.eta - (now - c.at) / 1000 : null;
      setTxt(`${fmtClock(elapsed)} elapsed${eta !== null && eta > 0 ? ` · about ${fmtClock(eta)} left` : ""}`);
    };
    const h = setInterval(tick, 1000);
    return () => clearInterval(h);
  }, []);
  return <p className="mt-1 text-xs tabular-nums text-muted" data-testid="elapsed">{txt}</p>;
}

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
  const retry = async (prov?: ProviderId) => {
    const body = project.output_mode === "mashup" ? "This will recreate the mashup from the selected moments." : project.output_mode === "split" ? "This will recreate the video parts." : "This replaces its clips. Any edits you made to them will be lost.";
    const replaced = project.output_mode === "mashup" ? "The mashup will be replaced" : project.output_mode === "split" ? `${project.split_count || 0} parts will be replaced` : `${plural(project.clip_count || 0, "clip")} will be replaced`;
    const sourceNote = project.output_mode === "split" ? "The downloaded video is reused" : "The downloaded video and transcript are reused";
    if (!(await confirmAction({ title: "Retry this project?", body, summary: [replaced, prov ? `AI provider: ${PNAME(prov)}` : "Same AI provider", sourceNote], confirmLabel: "Retry", destructive: true }))) return;
    setBusy(true); try { onChange(await api.retryProject(project.id, prov)); } catch (e) { toast(e instanceof Error ? e.message : String(e), { kind: "error" }); } setBusy(false); };
  const others = PROVIDERS.map((p) => p.id).filter((p) => p !== (cur ? canon(cur) : null) && providerStatus(health, p).available);
  const setupFix = project.status === "error" && (project.error_code === "model_missing" || project.error_code === "provider_not_ready" || /ollama pull/i.test(project.error || ""));
  const providerFailed = project.error_code === "provider_failed";
  const failed0 = project.status === "error" || project.status === "cancelled";
  const smooth = useSmoothed(project.progress, !failed0, project.id);
  const stepText = project.step && !/^(queued|downloading|transcribing|analyzing|error|ready)$/.test(project.step) ? project.step : null;
  const steps = project.output_mode === "split" ? SPLIT_STEPS : project.output_mode === "mashup" ? STEPS : STEPS.slice(0, 3);
  const idx = steps.findIndex(([k]) => k === project.status);
  const failed = project.status === "error" || project.status === "cancelled";
  return (
    <div className="mx-auto max-w-3xl p-4 sm:p-6 md:p-10">
      <div className="flex flex-col gap-5 rounded-2xl border border-line bg-surface p-4 sm:flex-row sm:p-5">
        <Thumb src={mediaUrl(project.thumbnail_url)} className="hidden aspect-video w-48 shrink-0 rounded-lg sm:block" />
        <div className="min-w-0 flex-1">
          <h1 className="truncate text-xl font-bold">{project.title}</h1>
          <p className="truncate text-sm text-muted">{project.youtube_url}</p>
          <div className="mt-5 flex items-center gap-2" aria-label="Progress steps">
            {steps.map(([k, label], i) => {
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
          <div className="mt-4"><Progress value={smooth} /></div>
          <p className="mt-1 text-xs text-muted tabular-nums" data-testid="pct">{Math.round(smooth * 100)}%</p>
          {!failed && <Timer project={project} />}
          {!failed && (project.tasks?.length ?? 0) > 1 && (
            <div className="mt-4 space-y-3 rounded-lg border border-line bg-bg p-3" data-testid="parallel-tasks">
              {project.tasks!.map((t) => <SmoothBar key={t.id} id={`${project.id}:${t.id}`} label={t.label} value={t.progress} detail={t.detail} active bounds={[1]} />)}
            </div>
          )}
          {stepText && !failed && <p className="mt-3 text-sm font-medium tabular-nums" data-testid="step-text">{stepText}</p>}
          {stalled && !failed && <p className="mt-1 text-xs text-muted" data-testid="still-working">Still working… large videos can take a while.</p>}
        </div>
      </div>
      {project.status === "error" && <div className="mt-4 space-y-2"><ErrorBox message={project.error || "Processing failed."} />{setupFix && ollamaModel && <div className="rounded-lg border border-line bg-surface p-3" data-testid="inline-fix"><p className="mb-2 text-sm">Fix it here:</p><TaskButton kind="ollama_pull" model={ollamaModel} label={`Download ${ollamaModel}`} testId="err-pull" /></div>}
        <p className="text-xs text-muted">{project.output_mode === "split" ? "Retrying reuses the downloaded video, so it is quick." : "Retrying reuses the downloaded video and transcript, so it is quick."}</p></div>}
      {project.status === "cancelled" && <p className="mt-4 text-sm text-muted">This project was cancelled.</p>}
      <div className="mt-4 flex gap-2">
        {!failed && <Button onClick={async () => { if (await confirmAction({ title: "Cancel processing?", body: "Work done so far will be kept where possible, and you can retry later.", confirmLabel: "Cancel processing", cancelLabel: "Keep going", destructive: true })) onChange(await api.cancelProject(project.id)); }}><X size={16} /> Cancel</Button>}
        {failed && (() => {
          const basicFirst = providerFailed && others.includes("basic");
          return (<>
            {basicFirst && <Button variant="primary" disabled={busy} onClick={() => retry("basic")} data-testid="retry-basic"><RotateCcw size={16} /> Retry with Basic (no AI)</Button>}
            <Button variant={basicFirst ? "outline" : "primary"} disabled={busy} onClick={() => retry()} data-testid="retry"><RotateCcw size={16} /> Retry</Button>
            {others.filter((p) => !(basicFirst && p === "basic")).map((p) => <Button key={p} disabled={busy} onClick={() => retry(p)}>Retry with {PNAME(p)}</Button>)}
          </>);
        })()}
        <Link href="/"><Button variant="ghost">Back</Button></Link>
      </div>
    </div>
  );
}

function MashupResult({ project }: { project: Project }) {
  const video = mediaUrl(project.mashup_url);
  return (
    <div className="mx-auto max-w-4xl p-4 sm:p-6 md:p-10">
      <div className="mb-5">
        <p className="text-sm font-medium text-accent">Mashup ready</p>
        <h1 className="mt-1 text-2xl font-bold">{project.title}</h1>
        <p className="mt-1 text-sm text-muted">{project.mashup_segments || 0} AI-selected moments · plain cuts from the original video</p>
      </div>
      {video ? (
        <>
          <video src={video} controls playsInline preload="metadata" className="max-h-[70vh] w-full rounded-xl bg-black" aria-label="Mashup preview" />
          <div className="mt-4 flex gap-2">
            <a href={video} download={`mashup-${project.id}.mp4`}><Button variant="primary"><Download size={16} /> Download mashup</Button></a>
            <Link href="/"><Button variant="ghost">Back</Button></Link>
          </div>
        </>
      ) : (
        <div className="space-y-3">
          <ErrorBox message="The mashup is marked ready, but its video file is missing." />
          <Link href="/"><Button variant="ghost">Back</Button></Link>
        </div>
      )}
    </div>
  );
}

function SplitResult({ project }: { project: Project }) {
  const parts = project.split_parts || [];
  return (
    <div className="mx-auto max-w-5xl p-4 sm:p-6 md:p-10">
      <div className="mb-6">
        <p className="text-sm font-medium text-accent">Split complete</p>
        <h1 className="mt-1 text-2xl font-bold">{project.title}</h1>
        <p className="mt-1 text-sm text-muted">{parts.length} equal-length parts · title and part number appear for the first 3 seconds</p>
      </div>
      {!parts.length ? <ErrorBox message="The split is marked complete, but no video parts were found." /> : (
        <div className="grid gap-5 md:grid-cols-2">
          {parts.map((part) => {
            const video = mediaUrl(part.output_url);
            return (
              <section key={part.index} className="space-y-3 rounded-xl border border-line bg-surface p-4">
                <div className="flex items-center justify-between gap-3">
                  <h2 className="font-semibold">Part {part.index}</h2>
                  <span className="text-xs text-muted">{fmtClock(part.duration_s)}</span>
                </div>
                {video && <video src={video} controls playsInline preload="none" className="max-h-[55vh] w-full rounded-lg bg-black" aria-label={`Part ${part.index} preview`} />}
                {video && <a href={video} download={`part-${part.index}.mp4`}><Button variant="primary"><Download size={16} /> Download Part {part.index}</Button></a>}
              </section>
            );
          })}
        </div>
      )}
      <div className="mt-5"><Link href="/"><Button variant="ghost">Back</Button></Link></div>
    </div>
  );
}

function Suggestions({ project, onRepick }: { project: Project; onRepick: (p: Project) => void }) {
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
    const tn = templates.data?.find((t) => t.id === tpl)?.name || "as suggested", kn = kits.data?.find((k) => k.id === kit)?.name || "default";
    if (!(await confirmAction({ title: `Export ${plural(sel.size, "clip")}?`, summary: [`Template: ${tn}`, `Brand kit: ${kn}`, "Renders run one after another"], confirmLabel: "Export", skipKey: "batch_export" }))) return;
    setBusy(true);
    try {
      const rs = await api.batchRender({ clip_ids: [...sel], template_id: tpl || undefined, brand_kit_id: kit || undefined });
      toast(`Started ${rs.length} export${rs.length > 1 ? "s" : ""}`, { href: "/exports", linkLabel: "Open Exports" });
      router.push("/exports");
    } catch (e) { toast(e instanceof Error ? e.message : String(e), { kind: "error" }); setBusy(false); }
  }
  const list = clips.data || [];
  return (
    <div className="p-4 pb-40 sm:p-6 sm:pb-28 md:p-10 md:pb-28">
      <div className="mb-6 flex items-center gap-4">
        <Thumb src={mediaUrl(project.thumbnail_url)} className="hidden aspect-video w-32 rounded-lg sm:block" />
        <div className="min-w-0 flex-1"><h1 className="truncate text-2xl font-bold">{project.title}</h1><p className="text-sm text-muted">{plural(list.length, "clip")} ranked by score. Click a clip to edit.</p>
          <p className="mt-1 flex flex-wrap items-center gap-2 text-xs text-muted" data-testid="picked-by">Clips picked by: <Chip>{project.ai_provider ? `${providerMeta(project.ai_provider).label}${project.ai_model ? ` · ${project.ai_model}` : ""}` : "unknown"}</Chip></p></div>
        <RepickMenu project={project} count={list.length} onRepick={onRepick} />
        {list.length > 0 && <Button onClick={() => setSel(sel.size === list.length ? new Set() : new Set(list.map((c) => c.id)))}>{sel.size === list.length ? "Clear selection" : "Select all"}</Button>}
      </div>
      {clips.loading && <div className="grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-5">{[0, 1, 2, 3, 4].map((i) => <div key={i} className="skeleton aspect-[9/20] rounded-xl" />)}</div>}
      {clips.error && <ErrorBox message={clips.error} onRetry={clips.reload} />}
      {!clips.loading && !clips.error && !list.length && <Empty icon={<Film size={20} />} title="No clips found" body="The AI did not find strong moments. Try another length or provider." action={<Link href="/"><Button variant="primary">Try again</Button></Link>} />}
      <div className="grid grid-cols-1 gap-4 min-[480px]:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5">
        {list.map((c, i) => <ClipCard key={c.id} clip={c} rank={i + 1} selected={sel.has(c.id)} onToggle={() => toggle(c.id)} onDelete={async () => { if (!(await confirmAction({ title: "Delete this clip?", body: `"${c.title}" and its exports will be removed.`, destructive: true }))) return; try { await api.deleteClip(c.id); setSel((x) => { const n = new Set(x); n.delete(c.id); return n; }); clips.reload(); } catch (e) { toast(e instanceof Error ? e.message : String(e), { kind: "error" }); } }} />)}
      </div>
      {sel.size > 0 && (
        <div className="fixed inset-x-0 bottom-0 z-40 flex flex-wrap items-center justify-center gap-3 border-t border-line bg-surface/95 p-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] backdrop-blur sm:left-16 lg:left-56" role="region" aria-label="Batch export">
          <select aria-label="Caption template" value={tpl} onChange={(e) => setTpl(e.target.value)} className={`${inputCls} !w-full sm:!w-44`}>
            <option value="">Template: as suggested</option>{templates.data?.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
          </select>
          <select aria-label="Brand kit" value={kit} onChange={(e) => setKit(e.target.value)} className={`${inputCls} !w-full sm:!w-44`}>
            <option value="">Brand kit: default</option>{kits.data?.map((k) => <option key={k.id} value={k.id}>{k.name}</option>)}
          </select>
          <Button variant="primary" onClick={exportSel} disabled={busy}>{busy ? <Spinner /> : <Download size={16} />} Export {sel.size} clip{sel.size > 1 ? "s" : ""}</Button>
        </div>
      )}
    </div>
  );
}
