"use client";
import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { Check, Clapperboard, Copy, Download, FileText, RotateCcw, Trash2 } from "lucide-react";
import { api, mediaUrl } from "@/lib/api";
import { confirmAction } from "@/components/Confirm";
import { fmtDateTime } from "@/lib/format";
import { SeoCopyRow } from "@/components/Seo";
import { downloadTxt, selectedTitle } from "@/lib/seo";
import { Button, Chip, Empty, ErrorBox, PageHeader, Progress, Thumb, toast } from "@/components/ui";
import type { Render } from "@/lib/types";

export default function ExportsPage() {
  const [list, setList] = useState<Render[] | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [sel, setSel] = useState<Set<string>>(new Set());
  const [reloadN, setReloadN] = useState(0);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    let live = true;
    const load = async () => {
      try { const r = await api.renders(); if (!live) return; setList(r); setErr(null); } catch (e) { if (live) setErr(e instanceof Error ? e.message : String(e)); }
      if (live) timer.current = setTimeout(load, 1000);
    };
    load();
    return () => { live = false; if (timer.current) clearTimeout(timer.current); };
  }, [reloadN]);

  const toggle = (id: string) => setSel((x) => { const n = new Set(x); if (n.has(id)) n.delete(id); else n.add(id); return n; });
  const done = (list || []).filter((r) => r.status === "done");
  async function del(ids: string[]) {
    const running = (list || []).filter((r) => ids.includes(r.id) && (r.status === "rendering" || r.status === "queued"));
    const ok = await confirmAction({ title: ids.length === 1 ? "Delete this export?" : `Delete ${ids.length} exports?`, body: "The MP4, SRT and thumbnail files are removed permanently. This cannot be undone.", summary: running.length ? [`${running.length} still rendering and will be cancelled`] : undefined, confirmLabel: ids.length === 1 ? "Delete" : `Delete ${ids.length}`, destructive: true });
    if (!ok) return;
    try {
      if (ids.length === 1) await api.deleteRender(ids[0], running.length > 0);
      else { const r = await api.deleteRenders(ids); if (r.failed.length) toast(`${r.failed.length} could not be deleted: ${r.failed[0].reason}`, { kind: "error" }); }
      setSel(new Set()); setList((l) => (l || []).filter((x) => !ids.includes(x.id))); setReloadN((n) => n + 1);
    } catch (e) { toast(e instanceof Error ? e.message : String(e), { kind: "error" }); }
  }
  function downloadSel() {
    (list || []).filter((r) => sel.has(r.id) && r.output_url).forEach((r, i) => setTimeout(() => { const a = document.createElement("a"); a.href = mediaUrl(r.output_url)!; a.download = ""; a.click(); }, i * 400));
  }

  return (
    <div className="mx-auto max-w-5xl p-4 pb-28 sm:p-6 md:p-10">
      <PageHeader title="Exports" sub="Rendered clips, ready to post." right={list && list.length > 0 ? <Button onClick={() => setSel(sel.size === list.length ? new Set() : new Set(list.map((r) => r.id)))} data-testid="select-all">{sel.size === list.length ? "Clear selection" : "Select all"}</Button> : undefined} />
      {err && <ErrorBox message={err} />}
      {!list && !err && <div className="space-y-3">{[0, 1, 2].map((i) => <div key={i} className="skeleton h-36 rounded-xl" />)}</div>}
      {list && !list.length && <Empty icon={<Clapperboard size={20} />} title="Nothing exported yet" body="Open a clip, tweak it, and hit Export." action={<Link href="/projects"><Button variant="primary">Go to projects</Button></Link>} />}
      <ul className="space-y-3" data-testid="render-list">{list?.map((r) => <RenderRow key={r.id} r={r} selected={sel.has(r.id)} onToggle={() => toggle(r.id)} onDelete={() => del([r.id])} />)}</ul>
      {sel.size > 0 && (
        <div className="fixed inset-x-0 bottom-0 z-40 flex flex-wrap items-center justify-center gap-3 border-t border-line bg-surface/95 p-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] backdrop-blur sm:left-16 lg:left-56" role="region" aria-label="Bulk actions" data-testid="bulk-bar">
          <span className="text-sm">{sel.size} selected</span>
          <Button onClick={downloadSel} disabled={!done.some((r) => sel.has(r.id))}><Download size={14} /> Download {done.filter((r) => sel.has(r.id)).length}</Button>
          <Button variant="danger" onClick={() => del([...sel])} data-testid="bulk-delete"><Trash2 size={14} /> Delete {sel.size}</Button>
        </div>
      )}
    </div>
  );
}

function CopyBtn({ label, text }: { label: string; text: string }) {
  const [ok, setOk] = useState(false);
  return <Button size="sm" onClick={async () => { try { await navigator.clipboard.writeText(text); setOk(true); setTimeout(() => setOk(false), 1500); } catch { toast("Copy failed", { kind: "error" }); } }}>{ok ? <Check size={14} /> : <Copy size={14} />} {label}</Button>;
}

function RenderRow({ r, selected, onToggle, onDelete }: { r: Render; selected: boolean; onToggle: () => void; onDelete: () => void }) {
  const url = mediaUrl(r.output_url);
  const tags = (r.hashtags || []).join(" ");
  const [retrying, setRetrying] = useState(false);
  return (
    <li className={`flex flex-col gap-4 rounded-xl border bg-surface p-4 sm:flex-row ${selected ? "border-accent" : "border-line"}`} data-testid="render-row" data-status={r.status}>
      <div className="flex items-start gap-3 sm:block"><input type="checkbox" checked={selected} onChange={onToggle} aria-label="Select export" data-testid="select-render" className="mt-1 h-5 w-5 shrink-0 sm:mb-2" />
      <Thumb className="aspect-[9/16] w-28 shrink-0 rounded-lg sm:w-24">
        {r.status === "done" && url && <video src={url} controls playsInline preload="metadata" className="absolute inset-0 h-full w-full object-cover" />}
      </Thumb></div>
      <div className="min-w-0 flex-1 space-y-2">
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0"><h2 className="truncate font-semibold">{(r.seo && selectedTitle(r.seo)) || r.clip_title || r.title || `Clip ${r.clip_id}`}</h2><p className="text-xs text-muted">{fmtDateTime(r.created_at)}</p></div>
          <div className="flex items-center gap-2"><Chip tone={r.status === "done" ? "ok" : r.status === "error" ? "danger" : "warn"}>{r.status}</Chip><button onClick={onDelete} aria-label="Delete export" data-testid="delete-render" className="grid h-11 w-11 place-items-center rounded-lg text-muted hover:text-danger sm:h-8 sm:w-8"><Trash2 size={15} /></button></div>
        </div>
        {(r.status === "queued" || r.status === "rendering") && <div><Progress value={r.progress} /><p className="mt-1 text-xs tabular-nums text-muted">{Math.round(r.progress * 100)}%</p></div>}
        {r.status === "error" && (
          <div className="space-y-2"><p role="alert" className="text-sm text-danger">{r.error || "Render failed."}</p>
            <Button size="sm" disabled={retrying} onClick={async () => { setRetrying(true); try { await api.renderClip(r.clip_id); } catch (e) { toast(e instanceof Error ? e.message : String(e), { kind: "error" }); } setRetrying(false); }}><RotateCcw size={14} /> Retry</Button></div>
        )}
        {r.status === "done" && (
          <div className="flex flex-wrap gap-2">
            {url ? <a href={url} download><Button size="sm" variant="primary"><Download size={14} /> MP4</Button></a> : <Button size="sm" variant="primary" disabled><Download size={14} /> MP4</Button>}
            {r.srt_url && <a href={mediaUrl(r.srt_url) || "#"} download><Button size="sm"><FileText size={14} /> SRT</Button></a>}
            {!r.seo && <><CopyBtn label="Title" text={r.title || ""} /><CopyBtn label="Description" text={r.description || ""} /><CopyBtn label="Hashtags" text={tags} /></>}
          </div>
        )}
        {r.status === "done" && r.seo && (
          <div className="space-y-2 rounded-lg border border-line bg-bg p-3" data-testid="export-seo">
            <p className="text-sm font-medium">{selectedTitle(r.seo)}</p>
            <p className="line-clamp-3 whitespace-pre-line text-xs text-muted">{r.seo.description}</p>
            <p className="text-xs text-accent">{r.seo.hashtags.join(" ")}</p>
            <p className="text-xs text-muted">Tags: {r.seo.keywords.join(", ")}</p>
            <div className="flex flex-wrap gap-2"><SeoCopyRow seo={r.seo} /><Button size="sm" onClick={() => downloadTxt(selectedTitle(r.seo!), r.seo!)}><Download size={14} /> Download .txt</Button></div>
          </div>
        )}
        {r.status === "done" && !r.seo && tags && <p className="text-xs text-accent">{tags}</p>}
      </div>
    </li>
  );
}
