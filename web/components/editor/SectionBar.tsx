"use client";
import { Redo2, RotateCcw, Undo2 } from "lucide-react";
import { api } from "@/lib/api";
import { sectionDefault, SECTION_LABEL, SPEC_SECTIONS, type SectionKey, type SpecSection } from "@/lib/sections";
import { useEditor, useSeo } from "@/lib/editorStore";
import { confirmAction } from "../Confirm";
import { toast } from "../ui";
import { useEditorData } from "./context";

const NAME: Record<SectionKey, string> = { captions: "Captions", brand: "Brand", music: "Music", text: "Text", stickers: "Stickers", layout: "Layout", effects: "Effects", audio: "Audio", trim: "Trim", seo: "SEO" };

/** Section-scoped Undo and Reset shown above every editor panel. */
export function SectionBar({ sec }: { sec: SectionKey }) {
  const data = useEditorData();
  const specStack = useEditor((s) => (sec === "seo" ? undefined : s.sections[sec as SpecSection]));
  const seoStack = useSeo((s) => s.history);
  const seoRedo = useSeo((s) => s.redo);
  const specRedo = useEditor((s) => (sec === "seo" ? undefined : s.redoSections[sec as SpecSection]));
  const spec = useEditor((s) => s.spec);
  const seo = useSeo((s) => s.seo);
  const canUndo = sec === "seo" ? seoStack.length > 0 : !!specStack?.length;
  const canRedo = sec === "seo" ? seoRedo.length > 0 : !!specRedo?.length;
  const canReset = sec === "seo" ? !!data.original.seo : true;

  async function undo() {
    if (sec !== "seo") { useEditor.getState().sectionUndo(sec as SpecSection); return; }
    await seoStep("undo");
  }
  async function redo() {
    if (sec !== "seo") { useEditor.getState().sectionRedo(sec as SpecSection); return; }
    await seoStep("redo");
  }
  async function seoStep(dir: "undo" | "redo") {
    const cur = { seo: useSeo.getState().seo, title: data.title };
    const e = dir === "undo" ? useSeo.getState().pop(cur) : useSeo.getState().unpop(cur); if (!e) return;
    useSeo.getState().set(e.seo); data.setTitle(e.title);
    if (e.seo) await api.patchClip(data.clipId, { seo: e.seo, selected_title: e.seo.selected_title, title: e.title }).catch((er) => toast(er.message, { kind: "error" }));
  }
  async function reset() {
    const ctx = { defaults: data.defaults, original: data.original, templates: data.templates };
    if (sec === "seo") {
      if (!(await confirmAction({ title: "Reset SEO?", body: "Restores the AI's original title, description and tags. You can undo this.", confirmLabel: "Reset", destructive: true }))) return;
      useSeo.getState().push({ seo, title: data.title });
      useSeo.getState().set(data.original.seo ?? null); data.setTitle(data.original.title);
      if (data.original.seo) await api.patchClip(data.clipId, { seo: data.original.seo, selected_title: data.original.seo.selected_title, title: data.original.title }).catch((er) => toast(er.message, { kind: "error" }));
      return;
    }
    const s = sec as SpecSection;
    const tplName = data.templates.find((t) => t.id === spec?.captions.template_id)?.name;
    const title = s === "captions" ? `Reset captions to the ${tplName || "current"} template defaults?`
      : s === "text" ? "Remove all text layers?" : s === "stickers" ? "Remove all stickers?"
      : s === "trim" ? "Reset trim to the AI's original start and end?" : `Reset ${SECTION_LABEL[s]} to defaults?`;
    if (!(await confirmAction({ title, body: "You can undo this with this section's Undo or the global Undo.", confirmLabel: "Reset", destructive: true }))) return;
    const def = sectionDefault(s, useEditor.getState().spec!, ctx);
    useEditor.getState().update((d) => ({ ...d, ...def }), `reset.${s}.${Date.now()}`);
  }

  return (
    <div className="sticky top-0 z-10 flex items-center justify-between gap-2 border-b border-line bg-surface px-4 py-2" data-testid="section-bar" data-section={sec}>
      <h2 className="text-sm font-semibold">{NAME[sec]}</h2>
      <div className="flex gap-1">
        <button onClick={undo} disabled={!canUndo} aria-label={`Undo ${NAME[sec]} change`} data-testid="section-undo" title="Undo the last change in this section" className="flex min-h-11 items-center gap-1 rounded-lg border border-line bg-surface2 px-2.5 text-xs text-fg sm:min-h-8"><Undo2 size={13} /> Undo</button>
        <button onClick={redo} disabled={!canRedo} aria-label={`Redo ${NAME[sec]} change`} data-testid="section-redo" title="Redo the change you just undid in this section" className="flex min-h-11 items-center gap-1 rounded-lg border border-line bg-surface2 px-2.5 text-xs text-fg sm:min-h-8"><Redo2 size={13} /> Redo</button>
        <button onClick={reset} disabled={!canReset} aria-label={`Reset ${NAME[sec]}`} data-testid="section-reset" title="Reset this section to its defaults" className="flex min-h-11 items-center gap-1 rounded-lg border border-line bg-surface2 px-2.5 text-xs text-fg sm:min-h-8"><RotateCcw size={13} /> Reset</button>
      </div>
    </div>
  );
}

/** ⌘Z / ⇧⌘Z while focus is inside a panel act on that section only. Returns true if handled. */
export function sectionShortcut(e: React.KeyboardEvent, sec: SectionKey): boolean {
  if (!(e.metaKey || e.ctrlKey) || e.key.toLowerCase() !== "z" || sec === "seo") return false;
  e.preventDefault();
  if (e.shiftKey) useEditor.getState().sectionRedo(sec as SpecSection); else useEditor.getState().sectionUndo(sec as SpecSection);
  return true;
}

/** Reset every section at once (⋯ menu). */
export async function resetAll(data: ReturnType<typeof useEditorData>) {
  if (!(await confirmAction({ title: "Reset everything?", body: "Every section returns to its defaults and the AI's original trim and SEO. You can undo this.", summary: ["Captions, brand, music, text, stickers", "Layout, effects, audio, trim", "SEO pack and title"], confirmLabel: "Reset all", destructive: true }))) return;
  const ctx = { defaults: data.defaults, original: data.original, templates: data.templates };
  useEditor.getState().update((d) => SPEC_SECTIONS.reduce((acc, sec) => ({ ...acc, ...sectionDefault(sec, acc, ctx) }), d), `reset-all.${Date.now()}`);
  if (data.original.seo) {
    useSeo.getState().push({ seo: useSeo.getState().seo, title: data.title });
    useSeo.getState().set(data.original.seo); data.setTitle(data.original.title);
    await api.patchClip(data.clipId, { seo: data.original.seo, selected_title: data.original.seo.selected_title, title: data.original.title }).catch(() => {});
  }
  toast("Reset to defaults");
}
