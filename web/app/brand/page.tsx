"use client";
import { useState } from "react";
import { Palette, Plus, Star, Trash2 } from "lucide-react";
import { confirmAction } from "@/components/Confirm";
import { api } from "@/lib/api";
import { Button, Chip, ColorInput, Empty, ErrorBox, Field, inputCls, PageHeader, toast, useAsync } from "@/components/ui";
import type { BrandKit, Platform } from "@/lib/types";

export default function BrandPage() {
  const kits = useAsync(() => api.brandKits());
  const assets = useAsync(() => api.assets("logo"));
  const music = useAsync(() => api.assets("music"));
  const tpls = useAsync(() => api.templates());
  const [selId, setSelId] = useState<string | null>(null);
  const sel = kits.data?.find((k) => k.id === selId) || kits.data?.[0] || null;
  return (
    <div className="mx-auto max-w-5xl p-4 sm:p-6 md:p-10">
      <PageHeader title="Brand kits" sub="Handle, logo, fonts and colours applied to every clip." right={<Button variant="primary" onClick={async () => { const k = await api.createBrandKit({ name: "New kit", handle: "@handle", platform: "youtube" }).catch((e) => { toast(e.message, { kind: "error" }); return null; }); if (k) { setSelId(k.id); kits.reload(); } }}><Plus size={16} /> New kit</Button>} />
      {kits.error && <ErrorBox message={kits.error} onRetry={kits.reload} />}
      {kits.loading && <div className="skeleton h-64 rounded-xl" />}
      {kits.data && !kits.data.length && <Empty icon={<Palette size={20} />} title="No brand kits yet" body="Create a kit to apply your handle, logo and colours in one click." />}
      {sel && kits.data && (
        <div className="grid gap-6 md:grid-cols-[220px_1fr]">
          <ul className="space-y-1">{kits.data.map((k) => <li key={k.id}><button onClick={() => setSelId(k.id)} aria-pressed={k.id === sel.id} className={`flex w-full items-center justify-between rounded-lg border px-3 py-2 text-left text-sm ${k.id === sel.id ? "border-accent bg-surface2" : "border-line"}`}><span className="truncate">{k.name}</span>{k.is_default && <Star size={14} className="text-accent" fill="currentColor" />}</button></li>)}</ul>
          <KitEditor key={sel.id} kit={sel} logos={assets.data || []} music={music.data || []} templates={tpls.data || []} onChanged={kits.reload} onDeleted={() => { setSelId(null); kits.reload(); }} />
        </div>
      )}
    </div>
  );
}

function KitEditor({ kit, logos, music, templates, onChanged, onDeleted }: { kit: BrandKit; logos: { id: string; name: string }[]; music: { id: string; name: string }[]; templates: { id: string; name: string }[]; onChanged: () => void; onDeleted: () => void }) {
  const [k, setK] = useState(kit);
  const [saved, setSaved] = useState(false);
  const colors = k.colors.length ? k.colors : ["#C6FF3D", "#FFFFFF"];
  const defCap = (k.defaults.captions as { template_id?: string } | undefined)?.template_id || "";
  const defMusic = (k.defaults.music as { asset_id?: string | null } | undefined)?.asset_id || "";
  return (
    <form onSubmit={async (e) => { e.preventDefault(); try { await api.patchBrandKit(k.id, k); setSaved(true); setTimeout(() => setSaved(false), 1500); onChanged(); } catch (er) { toast(er instanceof Error ? er.message : String(er), { kind: "error" }); } }} className="space-y-4 rounded-2xl border border-line bg-surface p-5">
      <div className="grid gap-4 md:grid-cols-2">
        <Field label="Kit name"><input className={inputCls} value={k.name} onChange={(e) => setK({ ...k, name: e.target.value })} /></Field>
        <Field label="Handle"><input className={inputCls} value={k.handle} onChange={(e) => setK({ ...k, handle: e.target.value })} /></Field>
        <Field label="Platform"><select className={inputCls} value={k.platform} onChange={(e) => setK({ ...k, platform: e.target.value as Platform })}>{["youtube", "tiktok", "instagram", "x", "none"].map((p) => <option key={p}>{p}</option>)}</select></Field>
        <Field label="Logo"><select className={inputCls} value={k.logo_asset_id || ""} onChange={(e) => setK({ ...k, logo_asset_id: e.target.value || null })}><option value="">None</option>{logos.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}</select></Field>
        <Field label="Fonts (comma separated)"><input className={inputCls} value={k.fonts.join(", ")} onChange={(e) => setK({ ...k, fonts: e.target.value.split(",").map((s) => s.trim()).filter(Boolean) })} /></Field>
        <Field label="Default caption template"><select className={inputCls} value={defCap} onChange={(e) => setK({ ...k, defaults: { ...k.defaults, captions: { ...(k.defaults.captions || {}), template_id: e.target.value } as never } })}><option value="">Use app default</option>{templates.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}</select></Field>
        <Field label="Default music"><select className={inputCls} value={defMusic} onChange={(e) => setK({ ...k, defaults: { ...k.defaults, music: { ...(k.defaults.music || {}), asset_id: e.target.value || null, enabled: !!e.target.value } as never } })}><option value="">None</option>{music.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}</select></Field>
      </div>
      <div className="space-y-2"><span className="text-xs font-medium uppercase tracking-wide text-muted">Colours</span>
        {colors.map((c, i) => <ColorInput key={i} label={i === 0 ? "Primary" : i === 1 ? "Secondary" : `Colour ${i + 1}`} value={c} onChange={(v) => setK({ ...k, colors: colors.map((o, j) => (j === i ? v : o)) })} />)}
        <Button type="button" size="sm" onClick={() => setK({ ...k, colors: [...colors, "#888888"] })}><Plus size={14} /> Add colour</Button></div>
      <div className="flex flex-wrap items-center gap-2 border-t border-line pt-4">
        <Button type="submit" variant="primary">Save kit</Button>
        {saved && <Chip tone="ok">Saved</Chip>}
        <Button type="button" disabled={k.is_default} onClick={async () => { await api.patchBrandKit(k.id, { is_default: true }).catch((e) => toast(e.message, { kind: "error" })); onChanged(); }}><Star size={14} /> {k.is_default ? "Default kit" : "Set as default"}</Button>
        <Button type="button" variant="danger" className="ml-auto" onClick={async () => { if (!(await confirmAction({ title: "Delete this brand kit?", body: "Clips that used it keep their settings.", destructive: true }))) return; await api.deleteBrandKit(k.id).catch((e) => toast(e.message, { kind: "error" })); onDeleted(); }}><Trash2 size={14} /> Delete</Button>
      </div>
    </form>
  );
}
