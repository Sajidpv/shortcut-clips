"use client";
import { useRef, useState } from "react";
import { Image as ImageIcon, Music, Trash2, Upload } from "lucide-react";
import { confirmAction } from "@/components/Confirm";
import { api, mediaUrl } from "@/lib/api";
import { Button, Empty, ErrorBox, PageHeader, toast, useAsync } from "@/components/ui";
import type { AssetKind } from "@/lib/types";

const TABS: [AssetKind, string][] = [["music", "Music"], ["logo", "Logos"], ["sticker", "Stickers"], ["broll", "B-roll"]];

export default function LibraryPage() {
  const [kind, setKind] = useState<AssetKind>("music");
  const { data, error, loading, reload } = useAsync(() => api.assets(kind), [kind]);
  const [drag, setDrag] = useState(false);
  const [busy, setBusy] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const accept = kind === "music" ? "audio/*" : kind === "broll" ? "video/*" : "image/*";

  async function upload(files: FileList | File[]) {
    setBusy(true);
    for (const f of Array.from(files)) {
      try { await api.uploadAsset(f, kind); } catch (e) { toast(`${f.name}: ${e instanceof Error ? e.message : e}`, { kind: "error" }); }
    }
    setBusy(false); reload();
  }
  return (
    <div className="mx-auto max-w-5xl p-4 sm:p-6 md:p-10">
      <PageHeader title="Library" sub="Music, logos, stickers and b-roll you can use in any clip." />
      <div className="mb-5 flex gap-1 overflow-x-auto border-b border-line" role="tablist">
        {TABS.map(([k, l]) => <button key={k} role="tab" aria-selected={kind === k} onClick={() => setKind(k)} className={`-mb-px border-b-2 px-4 py-2 text-sm font-medium ${kind === k ? "border-accent text-accent" : "border-transparent text-muted hover:text-fg"}`}>{l}</button>)}
      </div>
      <div onDragOver={(e) => { e.preventDefault(); setDrag(true); }} onDragLeave={() => setDrag(false)} onDrop={(e) => { e.preventDefault(); setDrag(false); upload(e.dataTransfer.files); }}
        className={`mb-6 flex flex-col items-center gap-2 rounded-2xl border-2 border-dashed p-8 text-center ${drag ? "border-accent bg-accent/5" : "border-line"}`}>
        <Upload className="text-muted" />
        <p className="text-sm">Drag and drop files here, or</p>
        <input ref={input} type="file" multiple accept={accept} hidden data-testid="library-file" onChange={(e) => e.target.files && upload(e.target.files)} />
        <Button onClick={() => input.current?.click()} disabled={busy}>{busy ? "Uploading..." : "Choose files"}</Button>
      </div>
      {error && <ErrorBox message={error} onRetry={reload} />}
      {loading && <div className="grid grid-cols-2 gap-3 md:grid-cols-4">{[0, 1, 2, 3].map((i) => <div key={i} className="skeleton h-32 rounded-xl" />)}</div>}
      {data && !data.length && <Empty icon={kind === "music" ? <Music size={20} /> : <ImageIcon size={20} />} title={`No ${TABS.find((t) => t[0] === kind)![1].toLowerCase()} yet`} body="Uploaded files appear here and in the editor." />}
      <ul className={kind === "music" ? "space-y-2" : "grid grid-cols-2 gap-3 md:grid-cols-4"}>
        {data?.map((a) => (
          <li key={a.id} className="rounded-xl border border-line bg-surface p-3">
            {kind === "music" ? (
              <div className="flex flex-wrap items-center gap-3"><div className="min-w-0 flex-1"><p className="truncate text-sm font-medium">{a.name}</p><p className="text-xs text-muted">{a.duration_s ? `${Math.round(a.duration_s)}s` : ""} {a.license_note}</p></div>
                {/* eslint-disable-next-line jsx-a11y/media-has-caption */}
                <audio controls preload="none" src={mediaUrl(a.url) || ""} className="h-8 w-full sm:w-56" /></div>
            ) : kind === "broll" ? (
              // eslint-disable-next-line jsx-a11y/media-has-caption
              <video src={mediaUrl(a.url) || ""} controls preload="metadata" className="h-28 w-full rounded bg-black object-cover" />
            ) : (
              <div className="grid h-28 place-items-center rounded bg-surface2">{/* eslint-disable-next-line @next/next/no-img-element */}<img src={mediaUrl(a.url) || ""} alt={a.name} className="max-h-full max-w-full object-contain" /></div>
            )}
            {kind !== "music" && <p className="mt-2 truncate text-xs text-muted">{a.name}</p>}
            <Button size="sm" variant="danger" className="mt-2" aria-label={`Delete ${a.name}`} onClick={async () => { if (!(await confirmAction({ title: `Delete ${a.name}?`, body: "Clips using this file will lose it. This cannot be undone.", destructive: true }))) return; await api.deleteAsset(a.id).catch((e) => toast(e.message, { kind: "error" })); reload(); }}><Trash2 size={14} /> Delete</Button>
          </li>
        ))}
      </ul>
    </div>
  );
}
