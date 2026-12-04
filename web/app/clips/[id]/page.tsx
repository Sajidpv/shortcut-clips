"use client";
import { use, useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { ArrowLeft, Download, FileText, MoreHorizontal, LayoutTemplate, Music, Palette, Redo2, Scissors, Smile, Sparkles, Type, Undo2, Volume2, Captions, Search, Image } from "lucide-react";
import { api, watchRender } from "@/lib/api";
import { useEditor, usePlayer, seekAbs, useSeo } from "@/lib/editorStore";
import { withDefaults, FALLBACK_FONTS } from "@/lib/editSpec";
import { Button, ErrorBox, Progress, Spinner, toast, useAsync } from "@/components/ui";
import { Preview } from "@/components/preview/Preview";
import { PlayerControls, PlayerController } from "@/components/editor/PlayerControls";
import { TranscriptPanel } from "@/components/editor/TranscriptPanel";
import { EditorCtx } from "@/components/editor/context";
import { AudioPanel, BrandPanel, CaptionsPanel, EffectsPanel, LayoutPanel, MusicPanel, SeoPanel, StickersPanel, TextPanel, TrimPanel } from "@/components/editor/Panels";
import { SectionBar, resetAll, sectionShortcut } from "@/components/editor/SectionBar";
import { isModified, pickSection, same, SPEC_SECTIONS, type Original } from "@/lib/sections";
import { ClipSwitcher } from "@/components/editor/ClipSwitcher";
import { ThumbnailPanel } from "@/components/editor/ThumbnailPanel";
import { confirmAction } from "@/components/Confirm";
import type { Render } from "@/lib/types";

const TABS = [
  ["captions", "Captions", Captions, CaptionsPanel], ["brand", "Brand", Palette, BrandPanel], ["music", "Music", Music, MusicPanel],
  ["text", "Text", Type, TextPanel], ["stickers", "Stickers", Smile, StickersPanel], ["layout", "Layout", LayoutTemplate, LayoutPanel],
  ["effects", "Effects", Sparkles, EffectsPanel], ["audio", "Audio", Volume2, AudioPanel], ["trim", "Trim", Scissors, TrimPanel], ["seo", "SEO", Search, SeoPanel],
  ["thumbnail", "Thumbnail", Image, ThumbnailPanel],
] as const;

type Save = "saved" | "saving" | "error";

function usePhone() {
  return useSyncExternalStore(
    (cb) => { const m = window.matchMedia("(max-width: 639px)"); m.addEventListener("change", cb); return () => m.removeEventListener("change", cb); },
    () => window.matchMedia("(max-width: 639px)").matches, () => false);
}

export default function EditorPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const clip = useAsync(() => api.clip(id), [id]);
  if (clip.loading) return <div className="grid h-screen place-items-center"><Spinner /></div>;
  if (clip.error || !clip.data) return <div className="p-10"><ErrorBox message={clip.error || "Clip not found"} onRetry={clip.reload} /></div>;
  return <Editor key={id} id={id} clip={clip.data} />;
}

function Editor({ id, clip }: { id: string; clip: NonNullable<ReturnType<typeof useAsync<Awaited<ReturnType<typeof api.clip>>>>["data"]> }) {
  const router = useRouter();
  const phone = usePhone();
  const [tab, setTab] = useState<(typeof TABS)[number][0] | "transcript">("captions");
  const [drawer, setDrawer] = useState(false);
  const [title, setTitle] = useState(clip.title);
  const [thumbnailUrl, setThumbnailUrl] = useState(clip.thumbnail_url);
  const [save, setSave] = useState<Save>("saved");
  const [render, setRender] = useState<Render | null>(null);
  const ready = useEditor((s) => s.spec !== null);
  const version = useEditor((s) => s.version);
  const past = useEditor((s) => s.past.length), future = useEditor((s) => s.future.length);
  const tr = useAsync(() => api.transcript(clip.project_id), [clip.project_id]);
  const siblings = useAsync(() => api.clips(clip.project_id), [clip.project_id]);
  const templates = useAsync(() => api.templates());
  const kits = useAsync(() => api.brandKits());
  const assets = useAsync(() => api.assets());
  const fonts = useAsync(() => api.fonts());
  const defs = useAsync(() => api.defaults(id), [id]);
  const [menu, setMenu] = useState(false);
  const spec = useEditor((s) => s.spec);
  const seoNow = useSeo((s) => s.seo);
  const titleDirty = useRef(false);
  const titleRef = useRef(title);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  useEffect(() => { titleRef.current = title; }, [title]);

  useEffect(() => {
    useEditor.getState().init(withDefaults(clip.edit_spec));
    useSeo.getState().set(clip.seo ?? null);
    useSeo.getState().clear();
    usePlayer.setState({ playing: false, videoOk: true, loop: true });
    seekAbs(clip.edit_spec?.start ?? clip.start_s);
  }, [clip]);

  const doSave = useCallback(async () => {
    const s = useEditor.getState().spec!;
    setSave("saving");
    try { await api.patchClip(id, { edit_spec: s, title: titleRef.current, hook: s.hook.text }); setSave("saved"); return true; } catch { setSave("error"); return false; }
  }, [id]);

  // autosave (debounced 800 ms)
  useEffect(() => {
    if (version === 0 && !titleDirty.current) return;
    setSave("saving");
    timer.current = setTimeout(() => { void doSave(); }, 800);
    return () => { if (timer.current) clearTimeout(timer.current); };
  }, [version, title, doSave]);

  // beforeunload guard while changes are unsaved
  useEffect(() => {
    if (save === "saved") return;
    const h = (e: BeforeUnloadEvent) => { e.preventDefault(); e.returnValue = ""; };
    window.addEventListener("beforeunload", h);
    return () => window.removeEventListener("beforeunload", h);
  }, [save]);

  /** Flush pending autosave before navigating; confirm if saving keeps failing. */
  const guardedGo = useCallback(async (href: string) => {
    if (save !== "saved") {
      if (timer.current) clearTimeout(timer.current);
      const ok = await doSave();
      if (!ok && !(await confirmAction({ title: "Leave with unsaved changes?", body: "Your latest edits could not be saved and will be lost.", confirmLabel: "Leave anyway", cancelLabel: "Stay", destructive: true, skipKey: "leave_editor" }))) return;
    }
    router.push(href);
  }, [save, doSave, router]);

  useEffect(() => {
    const list = siblings.data;
    const onKey = (e: KeyboardEvent) => {
      const el = e.target as HTMLElement;
      if (/INPUT|TEXTAREA|SELECT/.test(el.tagName) || el.isContentEditable || e.metaKey || e.ctrlKey || e.altKey || !list) return;
      const i = list.findIndex((c) => c.id === id);
      if (e.key === "]" && i >= 0 && i < list.length - 1) { e.preventDefault(); void guardedGo(`/clips/${list[i + 1].id}`); }
      if (e.key === "[" && i > 0) { e.preventDefault(); void guardedGo(`/clips/${list[i - 1].id}`); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [siblings.data, id, guardedGo]);

  useEffect(() => { if (!render || render.status === "done" || render.status === "error") return; return watchRender(render.id, setRender); }, [render?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  async function doExport() {
    const s = useEditor.getState().spec!;
    const tpl = templates.data?.find((t) => t.id === s.captions.template_id)?.name || s.captions.template_id;
    const ok = await confirmAction({
      title: "Export this clip?",
      summary: [`Aspect ${s.aspect}, layout ${s.layout.mode.replace("_", " ")}`, `Caption template: ${tpl}`, `Resolution: ${s.export.resolution}`, `Music: ${s.music.enabled ? "on" : "off"}`, `Length: about ${Math.round(s.end - s.start)}s`],
      confirmLabel: "Export", skipKey: "export",
    });
    if (!ok) return;
    try {
      const r = await api.renderClip(id, s); setRender(r);
      toast("Export started", { href: "/exports", linkLabel: "View in Exports" });
    } catch (e) { toast(e instanceof Error ? e.message : String(e), { kind: "error" }); }
  }

  const [origin] = useState<Original>(() => clip.original ?? { start_s: clip.start_s, end_s: clip.end_s, title: clip.title, hook: clip.hook, seo: clip.seo ?? null });
  const defaultsSpec = withDefaults(defs.data ?? { start: origin.start_s, end: origin.end_s, hook: { text: origin.hook } });
  const rctx = { defaults: defaultsSpec, original: origin, templates: templates.data || [] };
  const modified: Record<string, boolean> = {};
  if (spec) for (const sec of SPEC_SECTIONS) modified[sec] = isModified(sec, spec, rctx);
  modified.seo = !!origin.seo && !!seoNow && !same(seoNow, origin.seo);
  void pickSection;
  const words = tr.data?.words || [];
  const Panel = TABS.find((t) => t[0] === tab)?.[3];
  const data = {
    clipId: id, projectId: clip.project_id, templates: templates.data || [], fonts: fonts.data?.map((f) => f.id) || FALLBACK_FONTS,
    kits: kits.data || [], assets: assets.data || [], reloadAssets: assets.reload, reloadKits: kits.reload, words, setTitle: (t: string) => { titleDirty.current = true; setTitle(t); }, title, defaults: defaultsSpec, original: origin,
    thumbnailUrl, setThumbnailUrl,
    maxEnd: words.length ? words[words.length - 1].e + 1 : 1e6,
  };
  const transcript = tr.loading ? <div className="p-4"><div className="skeleton h-40 rounded-lg" /></div> : tr.error ? <div className="p-4"><ErrorBox message={tr.error} onRetry={tr.reload} /></div> : ready && <TranscriptPanel title={title} onTitle={(t) => { titleDirty.current = true; setTitle(t); }} />;

  return (
    <EditorCtx.Provider value={data}>
      <div className="flex h-[calc(100dvh-3rem)] flex-col sm:h-dvh">
        <PlayerController />
        <header className="flex flex-wrap items-center gap-x-2 gap-y-1 border-b border-line bg-surface px-3 py-2 sm:flex-nowrap sm:gap-3 sm:px-4">
          <a href={`/projects/${clip.project_id}`} onClick={(e) => { e.preventDefault(); void guardedGo(`/projects/${clip.project_id}`); }} aria-label="Back to project" className="grid h-11 w-11 place-items-center rounded text-muted hover:text-fg sm:h-8 sm:w-8"><ArrowLeft size={18} /></a>
          <input value={title} onChange={(e) => { titleDirty.current = true; setTitle(e.target.value); }} aria-label="Clip title" className="order-1 min-w-0 flex-1 basis-32 rounded bg-transparent px-2 py-1 text-base font-semibold hover:bg-surface2 focus:bg-surface2 focus:outline-none sm:order-none" />
          <div className="relative order-2 sm:order-none">
            <Button variant="ghost" size="sm" onClick={() => setMenu(!menu)} aria-label="More actions" aria-expanded={menu} data-testid="more-menu" className="min-h-11 min-w-11 sm:min-h-0 sm:min-w-0"><MoreHorizontal size={16} /></Button>
            {menu && (<><div className="fixed inset-0 z-40" onClick={() => setMenu(false)} aria-hidden /><div className="absolute right-0 top-full z-50 mt-1 w-44 rounded-lg border border-line bg-surface p-1 shadow-xl" role="menu"><button role="menuitem" data-testid="reset-all" className="min-h-11 w-full rounded-md px-3 text-left text-sm hover:bg-surface2 sm:min-h-9" onClick={() => { setMenu(false); void resetAll(data); }}>Reset all</button></div></>)}
          </div>
          <Button variant="primary" onClick={doExport} disabled={!ready} data-testid="export" className="order-2 min-h-11 sm:order-none sm:min-h-0"><Download size={16} /> Export</Button>
          <div className="order-3 flex w-full items-center gap-1 sm:order-none sm:w-auto">
            {siblings.data && <ClipSwitcher clips={siblings.data} currentId={id} onGo={(cid) => void guardedGo(`/clips/${cid}`)} />}
            <span className="ml-auto flex min-w-16 items-center gap-1 text-xs text-muted sm:ml-0 sm:w-24" data-testid="save-status" aria-live="polite">
              {save === "saving" && <><Spinner className="!h-3 !w-3" /> Saving</>}{save === "saved" && "Saved"}{save === "error" && <button className="text-danger underline" onClick={() => void doSave()}>Save failed, retry</button>}
            </span>
            <Button variant="ghost" size="sm" onClick={() => useEditor.getState().undo()} disabled={!past} aria-label="Undo" className="min-h-11 min-w-11 sm:min-h-0 sm:min-w-0"><Undo2 size={16} /></Button>
            <Button variant="ghost" size="sm" onClick={() => useEditor.getState().redo()} disabled={!future} aria-label="Redo" className="min-h-11 min-w-11 sm:min-h-0 sm:min-w-0"><Redo2 size={16} /></Button>
            {render && render.status !== "done" && render.status !== "error" && <div className="w-20 sm:w-28" title="Export progress"><Progress value={render.progress} /></div>}
            {render?.status === "done" && <Link href="/exports" className="text-xs font-semibold text-accent underline">Export ready</Link>}
            {render?.status === "error" && <span className="text-xs text-danger">Export failed</span>}
            <Button variant="ghost" size="sm" onClick={() => setDrawer(!drawer)} aria-label="Toggle transcript" aria-pressed={drawer} data-testid="toggle-transcript" className="hidden sm:inline-flex lg:hidden"><FileText size={16} /></Button>
          </div>
        </header>
        <div className="flex min-h-0 flex-1 flex-col overflow-y-auto sm:flex-row sm:overflow-visible">
          <nav className="order-2 flex shrink-0 flex-row gap-0.5 overflow-x-auto border-b border-line bg-surface p-1.5 sm:order-1 sm:w-[68px] sm:flex-col sm:overflow-y-auto sm:border-b-0 sm:border-r" aria-label="Editor tools">
            {TABS.map(([k, l, I]) => (
              <button key={k} onClick={() => setTab(k)} aria-pressed={tab === k} data-testid={`tab-${k}`} className={`flex min-h-11 min-w-16 shrink-0 flex-col items-center gap-1 rounded-lg py-2 text-[11px] font-medium sm:min-w-0 ${tab === k ? "bg-surface2 text-accent" : "text-muted hover:text-fg"}`}><span className="relative"><I size={18} />{modified[k] && <span data-testid={`dot-${k}`} aria-label="modified" className="absolute -right-1.5 -top-1 h-2 w-2 rounded-full bg-accent" />}</span>{l}</button>
            ))}
            <button onClick={() => setTab("transcript")} aria-pressed={tab === "transcript"} data-testid="tab-transcript" className={`flex min-h-11 min-w-16 shrink-0 flex-col items-center gap-1 rounded-lg py-2 text-[11px] font-medium sm:hidden ${tab === "transcript" ? "bg-surface2 text-accent" : "text-muted"}`}><FileText size={18} />Transcript</button>
          </nav>
          <div className="order-3 w-full shrink-0 border-line bg-surface sm:order-2 sm:w-72 sm:overflow-y-auto sm:border-r" data-testid="panel" onKeyDown={(e) => { if (tab !== "transcript" && tab !== "thumbnail") sectionShortcut(e, tab as import("@/lib/sections").SectionKey); }}>
            {phone && tab === "transcript" ? <div className="h-[60vh]">{transcript}</div> : ready && Panel && <>{tab !== "thumbnail" && <SectionBar sec={tab as import("@/lib/sections").SectionKey} />}<Panel /></>}
          </div>
          <div className="sticky top-0 z-20 order-1 flex h-[55vh] min-w-0 shrink-0 flex-col bg-bg sm:static sm:order-3 sm:h-auto sm:flex-1 sm:shrink">
            <div className="min-h-0 flex-1 p-2 sm:p-4">{ready && <Preview pid={clip.project_id} clipId={id} allWords={words} assets={data.assets} />}</div>
            {ready && <PlayerControls />}
          </div>
          {!phone && (
            <aside className={`order-4 border-l border-line bg-surface ${drawer ? "fixed inset-y-0 right-0 z-40 block w-80 shadow-2xl" : "hidden"} lg:static lg:z-auto lg:block lg:w-80 lg:shrink-0 lg:shadow-none`} aria-label="Transcript">{transcript}</aside>
          )}
        </div>
      </div>
    </EditorCtx.Provider>
  );
}
