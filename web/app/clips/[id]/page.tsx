"use client";
import { use, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { ArrowLeft, Download, LayoutTemplate, Music, Palette, Redo2, Scissors, Smile, Sparkles, Type, Undo2, Volume2, Captions, Search } from "lucide-react";
import { api, watchRender } from "@/lib/api";
import { useEditor, usePlayer, seekAbs, useSeo } from "@/lib/editorStore";
import { withDefaults, FALLBACK_FONTS } from "@/lib/editSpec";
import { Button, ErrorBox, Progress, Spinner, toast, useAsync } from "@/components/ui";
import { Preview } from "@/components/preview/Preview";
import { PlayerControls, PlayerController } from "@/components/editor/PlayerControls";
import { TranscriptPanel } from "@/components/editor/TranscriptPanel";
import { EditorCtx } from "@/components/editor/context";
import { AudioPanel, BrandPanel, CaptionsPanel, EffectsPanel, LayoutPanel, MusicPanel, SeoPanel, StickersPanel, TextPanel, TrimPanel } from "@/components/editor/Panels";
import type { Render } from "@/lib/types";

const TABS = [
  ["captions", "Captions", Captions, CaptionsPanel], ["brand", "Brand", Palette, BrandPanel], ["music", "Music", Music, MusicPanel],
  ["text", "Text", Type, TextPanel], ["stickers", "Stickers", Smile, StickersPanel], ["layout", "Layout", LayoutTemplate, LayoutPanel],
  ["effects", "Effects", Sparkles, EffectsPanel], ["audio", "Audio", Volume2, AudioPanel], ["trim", "Trim", Scissors, TrimPanel], ["seo", "SEO", Search, SeoPanel],
] as const;

type Save = "saved" | "saving" | "error";

export default function EditorPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const clip = useAsync(() => api.clip(id), [id]);
  if (clip.loading) return <div className="grid h-screen place-items-center"><Spinner /></div>;
  if (clip.error || !clip.data) return <div className="p-10"><ErrorBox message={clip.error || "Clip not found"} onRetry={clip.reload} /></div>;
  return <Editor key={id} id={id} clip={clip.data} />;
}

function Editor({ id, clip }: { id: string; clip: NonNullable<ReturnType<typeof useAsync<Awaited<ReturnType<typeof api.clip>>>>["data"]> }) {
  const [tab, setTab] = useState<(typeof TABS)[number][0]>("captions");
  const [title, setTitle] = useState(clip.title);
  const [save, setSave] = useState<Save>("saved");
  const [render, setRender] = useState<Render | null>(null);
  const ready = useEditor((s) => s.spec !== null);
  const version = useEditor((s) => s.version);
  const past = useEditor((s) => s.past.length), future = useEditor((s) => s.future.length);
  const tr = useAsync(() => api.transcript(clip.project_id), [clip.project_id]);
  const templates = useAsync(() => api.templates());
  const kits = useAsync(() => api.brandKits());
  const assets = useAsync(() => api.assets());
  const fonts = useAsync(() => api.fonts());
  const titleDirty = useRef(false);

  useEffect(() => {
    useEditor.getState().init(withDefaults(clip.edit_spec));
    useSeo.getState().set(clip.seo ?? null);
    usePlayer.setState({ playing: false, videoOk: true, loop: true });
    seekAbs(clip.edit_spec?.start ?? clip.start_s);
  }, [clip]);

  // autosave (debounced 800 ms)
  const seq = useRef(0);
  useEffect(() => {
    if (version === 0 && !titleDirty.current) return;
    setSave("saving");
    const n = ++seq.current;
    const h = setTimeout(async () => {
      const s = useEditor.getState().spec!;
      try { await api.patchClip(id, { edit_spec: s, title, hook: s.hook.text }); if (n === seq.current) setSave("saved"); } catch { if (n === seq.current) setSave("error"); }
    }, 800);
    return () => clearTimeout(h);
  }, [version, title, id]);

  useEffect(() => { if (!render || render.status === "done" || render.status === "error") return; return watchRender(render.id, setRender); }, [render?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  async function doExport() {
    const s = useEditor.getState().spec!;
    try {
      const r = await api.renderClip(id, s); setRender(r);
      toast("Export started", { href: "/exports", linkLabel: "View in Exports" });
    } catch (e) { toast(e instanceof Error ? e.message : String(e), { kind: "error" }); }
  }

  const words = tr.data?.words || [];
  const Panel = TABS.find((t) => t[0] === tab)![3];
  const data = {
    clipId: id, projectId: clip.project_id, templates: templates.data || [], fonts: fonts.data?.map((f) => f.id) || FALLBACK_FONTS,
    kits: kits.data || [], assets: assets.data || [], reloadAssets: assets.reload, reloadKits: kits.reload, words, setTitle: (t: string) => { titleDirty.current = true; setTitle(t); },
    maxEnd: words.length ? words[words.length - 1].e + 1 : 1e6,
  };

  return (
    <EditorCtx.Provider value={data}>
      <div className="flex h-screen flex-col">
        <PlayerController />
        <header className="flex items-center gap-3 border-b border-line bg-surface px-4 py-2.5">
          <Link href={`/projects/${clip.project_id}`} aria-label="Back to project" className="rounded p-1.5 text-muted hover:text-fg"><ArrowLeft size={18} /></Link>
          <input value={title} onChange={(e) => { titleDirty.current = true; setTitle(e.target.value); }} aria-label="Clip title" className="min-w-0 flex-1 rounded bg-transparent px-2 py-1 text-base font-semibold hover:bg-surface2 focus:bg-surface2 focus:outline-none" />
          <span className="flex w-24 items-center gap-1 text-xs text-muted" data-testid="save-status" aria-live="polite">
            {save === "saving" && <><Spinner className="!h-3 !w-3" /> Saving</>}{save === "saved" && "Saved"}{save === "error" && <button className="text-danger underline" onClick={() => useEditor.setState((s) => ({ version: s.version + 1 }))}>Save failed, retry</button>}
          </span>
          <Button variant="ghost" size="sm" onClick={() => useEditor.getState().undo()} disabled={!past} aria-label="Undo"><Undo2 size={16} /></Button>
          <Button variant="ghost" size="sm" onClick={() => useEditor.getState().redo()} disabled={!future} aria-label="Redo"><Redo2 size={16} /></Button>
          {render && render.status !== "done" && render.status !== "error" && <div className="w-28" title="Export progress"><Progress value={render.progress} /></div>}
          {render?.status === "done" && <Link href="/exports" className="text-xs font-semibold text-accent underline">Export ready</Link>}
          {render?.status === "error" && <span className="text-xs text-danger">Export failed</span>}
          <Button variant="primary" onClick={doExport} disabled={!ready} data-testid="export"><Download size={16} /> Export</Button>
        </header>
        <div className="flex min-h-0 flex-1">
          <nav className="flex w-[68px] shrink-0 flex-col gap-0.5 border-r border-line bg-surface p-1.5" aria-label="Editor tools">
            {TABS.map(([k, l, I]) => (
              <button key={k} onClick={() => setTab(k)} aria-pressed={tab === k} data-testid={`tab-${k}`} className={`flex flex-col items-center gap-1 rounded-lg py-2 text-[11px] font-medium ${tab === k ? "bg-surface2 text-accent" : "text-muted hover:text-fg"}`}><I size={18} />{l}</button>
            ))}
          </nav>
          <div className="w-72 shrink-0 overflow-y-auto border-r border-line bg-surface" data-testid="panel">{ready && <Panel />}</div>
          <div className="flex min-w-0 flex-1 flex-col bg-bg">
            <div className="min-h-0 flex-1 p-4">{ready && <Preview pid={clip.project_id} clipId={id} allWords={words} assets={data.assets} />}</div>
            {ready && <PlayerControls />}
          </div>
          <aside className="hidden w-80 shrink-0 border-l border-line bg-surface lg:block" aria-label="Transcript">
            {tr.loading ? <div className="p-4"><div className="skeleton h-40 rounded-lg" /></div> : tr.error ? <div className="p-4"><ErrorBox message={tr.error} onRetry={tr.reload} /></div> : ready && <TranscriptPanel title={title} onTitle={(t) => { titleDirty.current = true; setTitle(t); }} />}
          </aside>
        </div>
      </div>
    </EditorCtx.Provider>
  );
}
