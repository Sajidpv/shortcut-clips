"use client";
import { useState } from "react";
import { RefreshCw } from "lucide-react";
import { api } from "@/lib/api";
import { providerMeta } from "@/lib/providers";
import { usable } from "@/lib/providerStore";
import type { Project, ProviderId } from "@/lib/types";
import { confirmAction } from "./Confirm";
import { useProviders } from "./ProviderCards";
import { Button, Field, inputCls, Spinner, toast } from "./ui";

const LENGTHS = [["auto", "Auto"], ["15-30", "15-30s"], ["30-60", "30-60s"], ["60-90", "60-90s"]] as const;

export function RepickMenu({ project, count: listCount, onRepick }: { project: Project; count: number; onRepick: (p: Project) => void }) {
  const { providers } = useProviders();
  const [open, setOpen] = useState(false);
  const [prov, setProv] = useState<ProviderId | "">("");
  const [len, setLen] = useState<string>("auto");
  const [n, setN] = useState(8);
  const [busy, setBusy] = useState(false);
  const count = project.clip_count || listCount;
  const ready = (providers || []).filter(usable);
  const chosen = (prov || ready[0]?.id || "basic") as ProviderId;

  async function go() {
    const label = providerMeta(chosen).label;
    const ok = await confirmAction({ title: `Re-pick clips with ${label}?`, body: `Replaces ${count} clip${count === 1 ? "" : "s"}; edits to them are lost; exports are kept.`, summary: [`Provider: ${label}`, `Clip length: ${len}`, `Up to ${n} clips`, "The existing transcript is reused"], confirmLabel: "Re-pick", destructive: true });
    if (!ok) return;
    setBusy(true);
    try { onRepick(await api.repick(project.id, { ai_provider: chosen, clip_length: len, max_clips: n })); setOpen(false); }
    catch (e) { toast(e instanceof Error ? e.message : String(e), { kind: "error" }); }
    setBusy(false);
  }
  return (
    <div className="relative">
      <Button onClick={() => setOpen(!open)} aria-expanded={open} data-testid="repick-open"><RefreshCw size={14} /> Re-pick with…</Button>
      {open && (
        <>
          <div className="fixed inset-0 z-40 bg-black/50 sm:bg-transparent" onClick={() => setOpen(false)} aria-hidden />
          <div className="fixed inset-x-0 bottom-0 z-50 space-y-3 rounded-t-2xl border border-line bg-surface p-4 pb-[max(1rem,env(safe-area-inset-bottom))] shadow-2xl sm:absolute sm:inset-x-auto sm:bottom-auto sm:right-0 sm:top-full sm:mt-2 sm:w-80 sm:rounded-xl" role="dialog" aria-label="Re-pick clips" data-testid="repick-menu">
            <Field label="Provider"><select className={inputCls} value={chosen} onChange={(e) => setProv(e.target.value as ProviderId)} aria-label="Provider">{ready.length ? ready.map((p) => <option key={p.id} value={p.id}>{p.label}{p.model ? ` · ${p.model}` : ""}</option>) : <option value="basic">Basic (no AI)</option>}</select></Field>
            <Field label="Clip length"><select className={inputCls} value={len} onChange={(e) => setLen(e.target.value)}>{LENGTHS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></Field>
            <Field label={`Number of clips: ${n}`}><input type="range" min={1} max={20} value={n} onChange={(e) => setN(+e.target.value)} className="w-full" /></Field>
            <Button variant="primary" className="w-full" disabled={busy} onClick={go} data-testid="repick-go">{busy && <Spinner className="!h-3.5 !w-3.5" />} Re-pick clips</Button>
          </div>
        </>
      )}
    </div>
  );
}
