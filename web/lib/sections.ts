import { deepMerge } from "./editSpec";
import type { EditSpec, Seo, Template } from "./types";

export type SectionKey = "captions" | "brand" | "music" | "text" | "stickers" | "layout" | "effects" | "audio" | "trim" | "seo";
export type SpecSection = Exclude<SectionKey, "seo">;

export const SPEC_KEYS: Record<SpecSection, (keyof EditSpec)[]> = {
  captions: ["captions"], brand: ["handle", "hook"], music: ["music"], text: ["texts"], stickers: ["stickers"],
  layout: ["layout", "aspect"], effects: ["effects"], audio: ["audio"], trim: ["start", "end"],
};
export const SPEC_SECTIONS = Object.keys(SPEC_KEYS) as SpecSection[];
export const SECTION_LABEL: Record<SectionKey, string> = { captions: "captions", brand: "brand", music: "music", text: "text", stickers: "stickers", layout: "layout", effects: "effects", audio: "audio", trim: "trim", seo: "SEO" };

export type Pick = Partial<EditSpec>;
export const pickSection = (spec: EditSpec, sec: SpecSection): Pick => Object.fromEntries(SPEC_KEYS[sec].map((k) => [k, spec[k]])) as Pick;
export const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);

export interface Original { start_s: number; end_s: number; title: string; hook: string; seo?: Seo | null }
export interface ResetCtx { defaults: EditSpec; original: Original; templates: Template[] }

/** The value a section resets to. */
export function sectionDefault(sec: SpecSection, spec: EditSpec, ctx: ResetCtx): Pick {
  const d = ctx.defaults;
  switch (sec) {
    case "captions": {
      const tpl = ctx.templates.find((t) => t.id === spec.captions.template_id);
      const { hook, hook_enabled, ...cap } = (tpl?.spec || {}) as Record<string, unknown>; void hook; void hook_enabled;
      return { captions: { ...deepMerge(d.captions, cap), template_id: spec.captions.template_id, word_edits: {} } };
    }
    case "brand": return { handle: d.handle, hook: d.hook };
    case "music": return { music: d.music };
    case "text": return { texts: [] };
    case "stickers": return { stickers: [] };
    case "layout": return { layout: d.layout, aspect: d.aspect };
    case "effects": return { effects: d.effects };
    case "audio": return { audio: d.audio };
    case "trim": return { start: ctx.original.start_s, end: ctx.original.end_s };
  }
}
export const isModified = (sec: SpecSection, spec: EditSpec, ctx: ResetCtx) => !same(pickSection(spec, sec), sectionDefault(sec, spec, ctx));
