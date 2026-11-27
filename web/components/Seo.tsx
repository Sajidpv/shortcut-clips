"use client";
import { useState } from "react";
import { Check, Copy, Download, RefreshCw, X } from "lucide-react";
import { allText, downloadTxt, hashtagsText, selectedTitle, tagsText, wordCount } from "@/lib/seo";
import type { Seo, SeoTone } from "@/lib/types";
import { Button, inputCls, Spinner, toast } from "./ui";

export function CopyButton({ label, text, testId }: { label: string; text: string; testId?: string }) {
  const [ok, setOk] = useState(false);
  return (
    <Button size="sm" data-testid={testId} onClick={async () => {
      try { await navigator.clipboard.writeText(text); } catch { /* clipboard may be blocked; fall back */
        const ta = document.createElement("textarea"); ta.value = text; document.body.appendChild(ta); ta.select(); try { document.execCommand("copy"); } catch {} ta.remove();
      }
      setOk(true); toast(`Copied ${label.toLowerCase()}`); setTimeout(() => setOk(false), 1500);
    }}>{ok ? <Check size={14} /> : <Copy size={14} />} {label}</Button>
  );
}

export function SeoCopyRow({ seo }: { seo: Seo }) {
  return (
    <div className="flex flex-wrap gap-2">
      <CopyButton label="Title" text={selectedTitle(seo)} />
      <CopyButton label="Description" text={seo.description} />
      <CopyButton label="Hashtags" text={hashtagsText(seo)} />
      <CopyButton label="Tags" text={tagsText(seo)} />
      <CopyButton label="Copy all" text={allText(seo)} testId="copy-all" />
    </div>
  );
}

/** Compact card for suggestion cards (S03). */
export function SeoCard({ seo }: { seo: Seo }) {
  const t = selectedTitle(seo);
  return (
    <div className="space-y-1.5 rounded-lg border border-line bg-bg p-2" data-testid="seo-card">
      <p className="text-[10px] font-semibold uppercase tracking-wide text-muted">SEO</p>
      <p className="line-clamp-2 text-xs font-medium">{t}</p>
      <p className="line-clamp-1 text-[11px] text-accent">{seo.hashtags.slice(0, 4).join(" ")}</p>
      <div className="flex gap-1">
        <CopyButton label="Title" text={t} />
        <CopyButton label="All" text={allText(seo)} />
      </div>
    </div>
  );
}

function Chips({ label, items, max, onChange, prefix = "" }: { label: string; items: string[]; max: number; onChange: (v: string[]) => void; prefix?: string }) {
  const [v, setV] = useState("");
  const add = () => {
    let x = v.trim(); if (!x) return;
    if (prefix && !x.startsWith(prefix)) x = prefix + x.replace(/\s+/g, "").toLowerCase();
    if (!items.includes(x)) onChange([...items, x]);
    setV("");
  };
  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between"><h4 className="text-xs font-semibold uppercase tracking-wide text-muted">{label}</h4><span className={`text-xs tabular-nums ${items.length === max ? "text-ok" : "text-warn"}`} data-testid={`${label}-count`}>{items.length}/{max}</span></div>
      <div className="flex flex-wrap gap-1.5">
        {items.map((k) => <span key={k} className="inline-flex items-center gap-1 rounded-full border border-line bg-surface2 py-0.5 pl-2.5 pr-1 text-xs">{k}<button aria-label={`Remove ${k}`} onClick={() => onChange(items.filter((o) => o !== k))} className="rounded-full p-0.5 text-muted hover:text-danger"><X size={12} /></button></span>)}
      </div>
      <input className={inputCls} value={v} placeholder={`Add and press Enter`} onChange={(e) => setV(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); add(); } }} aria-label={`Add ${label}`} />
    </div>
  );
}

const TONES: SeoTone[] = ["neutral", "hype", "funny", "educational"];

export function SeoEditor({ seo, onChange, onRegenerate, regenerating, onPickTitle, providers = [] }: { seo: Seo; onChange: (s: Seo) => void; onRegenerate: (tone: SeoTone, provider?: string) => void; providers?: { id: string; label: string }[]; regenerating: boolean; onPickTitle: (i: number) => void }) {
  const [tone, setTone] = useState<SeoTone>("neutral");
  const [prov, setProv] = useState("");
  return (
    <div className="space-y-5 p-4">
      <div className="flex flex-wrap items-center gap-2">
        {providers.length > 0 && <select aria-label="Provider" data-testid="seo-provider" value={prov} onChange={(e) => setProv(e.target.value)} className={`${inputCls} !w-auto min-w-0 flex-1`}><option value="">Provider: default</option>{providers.map((p) => <option key={p.id} value={p.id}>{p.label}</option>)}</select>}
        <select aria-label="Tone" value={tone} onChange={(e) => setTone(e.target.value as SeoTone)} className={`${inputCls} !w-auto min-w-0 flex-1`}>{TONES.map((t) => <option key={t} value={t}>Tone: {t}</option>)}</select>
        <Button size="sm" className="shrink-0" onClick={() => onRegenerate(tone, prov || undefined)} disabled={regenerating} data-testid="seo-regen">{regenerating ? <Spinner className="!h-3.5 !w-3.5" /> : <RefreshCw size={14} />} Regenerate</Button>
      </div>

      <div role="radiogroup" aria-label="Title options" className="space-y-2">
        {seo.titles.map((t, i) => {
          const on = seo.selected_title === i, n = t.text.length;
          return (
            <button key={i} role="radio" aria-checked={on} onClick={() => onPickTitle(i)} data-testid={`seo-title-${i}`} className={`w-full rounded-lg border p-2.5 text-left ${on ? "border-accent bg-surface2" : "border-line hover:border-muted"}`}>
              <span className="flex items-center justify-between text-[10px] font-semibold uppercase tracking-wide text-muted"><span>{t.style}</span><span className={`tabular-nums ${n > 70 ? "text-danger" : ""}`}>{n}/70</span></span>
              <span className="mt-1 block text-sm">{t.text}</span>
            </button>
          );
        })}
      </div>

      <div className="space-y-2">
        <div className="flex items-center justify-between"><h4 className="text-xs font-semibold uppercase tracking-wide text-muted">Description</h4><span className="text-xs tabular-nums text-muted" data-testid="desc-words">{wordCount(seo.description)} words</span></div>
        <textarea rows={10} className={inputCls} value={seo.description} onChange={(e) => onChange({ ...seo, description: e.target.value })} aria-label="Description" />
      </div>
      <Chips label="Hashtags" items={seo.hashtags} max={10} prefix="#" onChange={(hashtags) => onChange({ ...seo, hashtags })} />
      <Chips label="Keywords" items={seo.keywords} max={10} onChange={(keywords) => onChange({ ...seo, keywords })} />
      {seo.trend_sources.length > 0 && <p className="text-xs text-muted">Grounded in: {seo.trend_sources.join("; ")}</p>}
      <div className="space-y-2 border-t border-line pt-4"><SeoCopyRow seo={seo} />
        <Button size="sm" onClick={() => downloadTxt(selectedTitle(seo), seo)}><Download size={14} /> Download .txt</Button></div>
    </div>
  );
}
