"use client";
import { useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { Copy, Pause, Play, Plus, Scissors, Trash2, Upload } from "lucide-react";
import { api, mediaUrl } from "@/lib/api";
import { deepMerge, fmtTime, withDefaults } from "@/lib/editSpec";
import { patch, useEditor, usePlayer, useSeo } from "@/lib/editorStore";
import { SeoEditor } from "../Seo";
import { useProviders } from "../ProviderCards";
import { usable } from "@/lib/providerStore";
import { confirmAction } from "../Confirm";
import type { AssetKind, CaptionsSpec, EditSpec, Platform, Sticker, TextLayer } from "@/lib/types";
import { Button, ColorInput, Field, inputCls, Select, Slider, toast, Toggle } from "../ui";
import { CaptionSample } from "../preview/CaptionLayer";
import { useEditorData } from "./context";

const uid = () => Math.random().toString(36).slice(2, 8);
const Sec = ({ title, children }: { title?: string; children: React.ReactNode }) => (
  <section className="space-y-3 border-b border-line px-4 py-4 last:border-0">{title && <h3 className="text-xs font-semibold uppercase tracking-wide text-muted">{title}</h3>}{children}</section>
);
const pct = (v: number) => `${(v * 100).toFixed(1)}%`;

function UploadButton({ kind, onDone, label = "Upload" }: { kind: AssetKind; onDone: (id: string) => void; label?: string }) {
  const ref = useRef<HTMLInputElement>(null);
  const { reloadAssets } = useEditorData();
  const accept = kind === "music" ? "audio/*" : "image/*";
  return (
    <>
      <input ref={ref} type="file" accept={accept} hidden data-testid={`upload-${kind}`} onChange={async (e) => {
        const f = e.target.files?.[0]; if (!f) return;
        try { const a = await api.uploadAsset(f, kind); reloadAssets(); onDone(a.id); } catch (er) { toast(er instanceof Error ? er.message : String(er), { kind: "error" }); }
        e.target.value = "";
      }} />
      <Button size="sm" onClick={() => ref.current?.click()}><Upload size={14} /> {label}</Button>
    </>
  );
}

// ---------------- Captions
export function applyTemplate(d: EditSpec, tplSpec: Record<string, unknown>, id: string): EditSpec {
  const { hook, hook_enabled, ...cap } = tplSpec as Record<string, unknown> & { hook?: object; hook_enabled?: boolean };
  let next: EditSpec = { ...d, captions: { ...d.captions, ...(cap as Partial<CaptionsSpec>), template_id: id } };
  if (hook_enabled || hook) next = { ...next, hook: { ...next.hook, ...(hook || {}), enabled: true } };
  return next;
}

export function CaptionsPanel() {
  const c = useEditor((s) => s.spec!.captions);
  const { templates, fonts } = useEditorData();
  const set = (p: Partial<CaptionsSpec>) => patch("captions", p);
  return (
    <>
      <Sec><Toggle label="Captions" checked={c.enabled} onChange={(v) => set({ enabled: v })} /></Sec>
      <Sec title="Templates">
        <div className="grid grid-cols-2 gap-2" data-testid="template-gallery">
          {templates.map((t) => {
            const merged = deepMerge(c, t.spec) as CaptionsSpec;
            const on = c.template_id === t.id;
            return (
              <button key={t.id} onClick={async () => { if (c.template_id === t.id) return; if (!(await confirmAction({ title: `Apply the ${t.name} template?`, body: "This overwrites your caption style settings (font, colours, animation). You can undo it.", confirmLabel: "Apply", skipKey: "apply_template" }))) return; useEditor.getState().update((d) => applyTemplate(d, t.spec as Record<string, unknown>, t.id), "tpl"); }} aria-pressed={on} data-testid={`template-${t.id}`}
                className={`overflow-hidden rounded-lg border text-left ${on ? "border-accent" : "border-line hover:border-muted"}`}>
                <div className="h-14 bg-gradient-to-br from-[#2b2b40] to-[#15151f]"><CaptionSample cap={merged} text={t.preview_text} /></div>
                <div className="bg-surface2 px-2 py-1 text-xs font-medium">{t.name}</div>
              </button>
            );
          })}
        </div>
      </Sec>
      <Sec title="Style">
        <Select label="Font" value={c.font} onChange={(v) => set({ font: v })} options={(fonts.includes(c.font) ? fonts : [c.font, ...fonts]).map((f) => ({ value: f, label: f.replace(/-/g, " ") }))} />
        <Slider label="Size" value={c.size} min={0.02} max={0.12} step={0.002} onChange={(v) => set({ size: v })} fmt={pct} />
        <ColorInput label="Text colour" value={c.color} onChange={(v) => set({ color: v })} />
        <ColorInput label="Highlight colour" value={c.highlight_color} onChange={(v) => set({ highlight_color: v })} />
        <ColorInput label="Stroke colour" value={c.stroke_color} onChange={(v) => set({ stroke_color: v })} />
        <Slider label="Stroke width" value={c.stroke_width} min={0} max={0.02} step={0.0005} onChange={(v) => set({ stroke_width: v })} fmt={pct} />
        <Toggle label="Background box" checked={c.bg_box} onChange={(v) => set({ bg_box: v })} />
        {c.bg_box && <ColorInput label="Box colour" value={c.bg_color} onChange={(v) => set({ bg_color: v })} />}
        <Toggle label="Uppercase" checked={c.uppercase} onChange={(v) => set({ uppercase: v })} />
        <Slider label="Words per line" value={c.words_per_line} min={1} max={8} step={1} onChange={(v) => set({ words_per_line: v })} />
      </Sec>
      <Sec title="Behaviour">
        <Select label="Animation" value={c.animation} onChange={(v) => set({ animation: v })} options={(["none", "pop", "karaoke", "typewriter", "bounce"] as const).map((v) => ({ value: v, label: v }))} />
        <Toggle label="Auto emoji" checked={c.auto_emoji} onChange={(v) => set({ auto_emoji: v })} />
        <Toggle label="Keyword highlight" checked={c.keyword_highlight} onChange={(v) => set({ keyword_highlight: v })} />
        <p className="text-xs text-muted">Drag the captions in the preview to reposition them. Edit words in the transcript (double-click).</p>
      </Sec>
    </>
  );
}

// ---------------- Brand
export function BrandPanel() {
  const h = useEditor((s) => s.spec!.handle);
  const { kits, assets, reloadKits } = useEditorData();
  const logos = assets.filter((a) => a.kind === "logo");
  const set = (p: Partial<typeof h>) => patch("handle", p);
  const [kitId, setKitId] = useState("");
  return (
    <>
      <Sec title="Brand kit">
        <Select label="Apply brand kit" value={kitId} onChange={async (id) => {
          const k = kits.find((x) => x.id === id); if (!k) return;
          if (!(await confirmAction({ title: `Apply ${k.name}?`, body: "This overwrites your handle, logo and caption defaults. You can undo it.", confirmLabel: "Apply", skipKey: "apply_kit" }))) return;
          setKitId(id);
          useEditor.getState().update((d) => withDefaults(deepMerge(d, { ...k.defaults, handle: { ...(k.defaults.handle || {}), enabled: true, text: k.handle, platform: k.platform, logo_asset_id: k.logo_asset_id } })), "kit");
          toast(`Applied ${k.name}`);
        }} options={[{ value: "", label: "Choose..." }, ...kits.map((k) => ({ value: k.id, label: k.name }))]} />
        <Button size="sm" onClick={async () => {
          const s = useEditor.getState().spec!; const name = prompt("Brand kit name", "My brand"); if (!name) return;
          await api.createBrandKit({ name, handle: s.handle.text, platform: s.handle.platform, logo_asset_id: s.handle.logo_asset_id, colors: [s.captions.highlight_color, s.captions.color], fonts: [s.captions.font],
            defaults: { captions: { template_id: s.captions.template_id, font: s.captions.font, color: s.captions.color, highlight_color: s.captions.highlight_color }, handle: { opacity: s.handle.opacity, size: s.handle.size, color: s.handle.color } } as never }).then(() => { reloadKits(); toast("Saved as brand kit", { href: "/brand", linkLabel: "Open" }); }, (e) => toast(e.message, { kind: "error" }));
        }}>Save as brand kit</Button>
      </Sec>
      <Sec title="Handle / watermark">
        <Toggle label="Show handle" checked={h.enabled} onChange={(v) => set({ enabled: v })} />
        <Field label="Handle text"><input className={inputCls} value={h.text} onChange={(e) => set({ text: e.target.value })} /></Field>
        <Select<Platform> label="Platform" value={h.platform} onChange={(v) => set({ platform: v })} options={(["youtube", "tiktok", "instagram", "x", "none"] as const).map((v) => ({ value: v, label: v }))} />
        <Slider label="Opacity" value={h.opacity} min={0.1} max={1} step={0.05} onChange={(v) => set({ opacity: v })} fmt={(v) => `${Math.round(v * 100)}%`} />
        <Slider label="Size" value={h.size} min={0.015} max={0.08} step={0.001} onChange={(v) => set({ size: v })} fmt={pct} />
        <ColorInput label="Colour" value={h.color} onChange={(v) => set({ color: v })} />
      </Sec>
      <Sec title="Logo">
        <div className="grid grid-cols-4 gap-2">
          <button onClick={() => set({ logo_asset_id: null })} aria-pressed={!h.logo_asset_id} className={`grid h-14 place-items-center rounded-lg border text-xs ${!h.logo_asset_id ? "border-accent" : "border-line"}`}>None</button>
          {logos.map((a) => (
            <button key={a.id} onClick={() => set({ logo_asset_id: a.id })} aria-pressed={h.logo_asset_id === a.id} title={a.name} className={`grid h-14 place-items-center overflow-hidden rounded-lg border bg-surface2 p-1 text-[10px] ${h.logo_asset_id === a.id ? "border-accent" : "border-line"}`}>
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={mediaUrl(a.url) || ""} alt={a.name} className="max-h-full max-w-full object-contain" onError={(e) => { e.currentTarget.style.display = "none"; }} /><span className="absolute">{""}</span>
            </button>
          ))}
        </div>
        <UploadButton kind="logo" label="Upload logo" onDone={(id) => set({ logo_asset_id: id })} />
      </Sec>
    </>
  );
}

// ---------------- Music
export function MusicPanel() {
  const m = useEditor((s) => s.spec!.music);
  const { assets } = useEditorData();
  const tracks = assets.filter((a) => a.kind === "music");
  const set = (p: Partial<typeof m>) => patch("music", p);
  const audio = useRef<HTMLAudioElement>(null);
  const [playing, setPlaying] = useState(false);
  const cur = tracks.find((a) => a.id === m.asset_id);
  return (
    <>
      <Sec><Toggle label="Background music" checked={m.enabled} onChange={(v) => set({ enabled: v })} /></Sec>
      <Sec title="Track">
        <Select value={m.asset_id || ""} label="Library" onChange={(v) => set({ asset_id: v || null, enabled: v ? true : m.enabled })} options={[{ value: "", label: tracks.length ? "Choose a track..." : "No tracks yet" }, ...tracks.map((a) => ({ value: a.id, label: a.name }))]} />
        <div className="flex items-center gap-2">
          <UploadButton kind="music" label="Upload music" onDone={(id) => set({ asset_id: id, enabled: true })} />
          {cur && <Button size="sm" onClick={() => { const a = audio.current; if (!a) return; if (playing) a.pause(); else { a.volume = Math.min(1, m.volume * 3); a.currentTime = m.offset; a.play().catch(() => toast("Preview unavailable for this track", { kind: "error" })); } }}>{playing ? <Pause size={14} /> : <Play size={14} />} Preview</Button>}
        </div>
        {cur && <audio ref={audio} src={mediaUrl(cur.url) || ""} onPlay={() => setPlaying(true)} onPause={() => setPlaying(false)} onEnded={() => setPlaying(false)} />}
      </Sec>
      <Sec title="Mix">
        <Slider label="Volume" value={m.volume} min={0} max={1} step={0.01} onChange={(v) => set({ volume: v })} fmt={(v) => `${Math.round(v * 100)}%`} />
        <Toggle label="Duck under speech" checked={m.duck} onChange={(v) => set({ duck: v })} />
        <Slider label="Fade in" value={m.fade_in} min={0} max={5} step={0.1} onChange={(v) => set({ fade_in: v })} fmt={(v) => `${v.toFixed(1)}s`} />
        <Slider label="Fade out" value={m.fade_out} min={0} max={5} step={0.1} onChange={(v) => set({ fade_out: v })} fmt={(v) => `${v.toFixed(1)}s`} />
        <Slider label="Start offset" value={m.offset} min={0} max={Math.max(30, cur?.duration_s || 30)} step={0.5} onChange={(v) => set({ offset: v })} fmt={(v) => `${v.toFixed(1)}s`} />
      </Sec>
    </>
  );
}

// ---------------- Text
const TEXT_ANIMS = ["none", "pop", "fade", "slide", "bounce", "typewriter"];
export function TextPanel() {
  const spec = useEditor((s) => s.spec!);
  const { fonts } = useEditorData();
  const dur = +(spec.end - spec.start).toFixed(1);
  const [sel, setSel] = useState<string | null>(null);
  const upd = (id: string, p: Partial<TextLayer>) => useEditor.getState().update((d) => ({ ...d, texts: d.texts.map((t) => (t.id === id ? { ...t, ...p } : t)) }), `text.${id}.${Object.keys(p)[0]}`);
  const add = () => {
    const l: TextLayer = { id: "t" + uid(), text: "NEW TEXT", font: "Bebas-Neue", size: 0.07, color: "#FFFFFF", bg_color: "#E11D48", x: 0.5, y: 0.3, start: 0, end: Math.min(3, dur), animation: "pop" };
    useEditor.getState().update((d) => ({ ...d, texts: [...d.texts, l] })); setSel(l.id);
  };
  const h = spec.hook;
  return (
    <>
      <Sec title="Hook bar">
        <Toggle label="Show hook for first seconds" checked={h.enabled} onChange={(v) => patch("hook", { enabled: v })} />
        <Field label="Hook text"><input className={inputCls} value={h.text} onChange={(e) => patch("hook", { text: e.target.value })} /></Field>
        <Slider label="Duration" value={h.duration} min={0.5} max={Math.max(1, Math.min(10, dur))} step={0.1} onChange={(v) => patch("hook", { duration: v })} fmt={(v) => `${v.toFixed(1)}s`} />
        <Slider label="Size" value={h.size} min={0.025} max={0.1} step={0.001} onChange={(v) => patch("hook", { size: v })} fmt={pct} />
        <ColorInput label="Text colour" value={h.color} onChange={(v) => patch("hook", { color: v })} />
        <ColorInput label="Bar colour" value={h.bg_color} onChange={(v) => patch("hook", { bg_color: v })} />
      </Sec>
      <Sec title="Text layers">
        <Button size="sm" onClick={add} data-testid="add-text"><Plus size={14} /> Add text</Button>
        {!spec.texts.length && <p className="text-xs text-muted">No text layers yet. Add one, then drag it in the preview.</p>}
        {spec.texts.map((l) => (
          <div key={l.id} className={`rounded-lg border ${sel === l.id ? "border-accent" : "border-line"}`}>
            <div className="flex items-center gap-2 px-3 py-2">
              <button className="min-w-0 flex-1 truncate text-left text-sm font-medium" onClick={() => setSel(sel === l.id ? null : l.id)} aria-expanded={sel === l.id}>{l.text || "(empty)"}</button>
              <button aria-label="Remove text layer" className="text-muted hover:text-danger" onClick={() => useEditor.getState().update((d) => ({ ...d, texts: d.texts.filter((t) => t.id !== l.id) }))}><Trash2 size={14} /></button>
            </div>
            {sel === l.id && (
              <div className="space-y-3 border-t border-line p-3">
                <Field label="Content"><textarea rows={2} className={inputCls} value={l.text} onChange={(e) => upd(l.id, { text: e.target.value })} aria-label="Text content" /></Field>
                <Select label="Font" value={l.font} onChange={(v) => upd(l.id, { font: v })} options={(fonts.includes(l.font) ? fonts : [l.font, ...fonts]).map((f) => ({ value: f, label: f.replace(/-/g, " ") }))} />
                <Slider label="Size" value={l.size} min={0.02} max={0.2} step={0.002} onChange={(v) => upd(l.id, { size: v })} fmt={pct} />
                <ColorInput label="Colour" value={l.color} onChange={(v) => upd(l.id, { color: v })} />
                <ColorInput label="Background" value={l.bg_color || "#000000"} onChange={(v) => upd(l.id, { bg_color: v })} />
                <Button size="sm" variant="ghost" onClick={() => upd(l.id, { bg_color: "transparent" })}>No background</Button>
                <Slider label="Start" value={l.start} min={0} max={dur} step={0.1} onChange={(v) => upd(l.id, { start: Math.min(v, l.end - 0.1) })} fmt={(v) => `${v.toFixed(1)}s`} />
                <Slider label="End" value={l.end} min={0} max={dur} step={0.1} onChange={(v) => upd(l.id, { end: Math.max(v, l.start + 0.1) })} fmt={(v) => `${v.toFixed(1)}s`} />
                <Select label="Animation" value={l.animation as string} onChange={(v) => upd(l.id, { animation: v })} options={TEXT_ANIMS.map((v) => ({ value: v, label: v }))} />
              </div>
            )}
          </div>
        ))}
      </Sec>
    </>
  );
}

// ---------------- Stickers
const EMOJI = "🔥 😂 😍 🤯 👏 💯 ❤️ 👍 🙌 😮 😎 🤔 😭 🥳 ✨ ⭐ 💥 🚀 💡 🎯 🏆 💰 📈 ⚡ 👀 🙏 💪 🎉 😱 🤩 😅 🤣 😊 👇 👉 ☝️ ✅ ❌ ⚠️ ❓ ❗ 🧠 🎬 📌 🔔 💬 🎧 🎵 🌟 🍿 🥇 🧨 🫡 🤝 🙈 💎 🌈 ☕ 🏁 🔝".split(" ");
export function StickersPanel() {
  const spec = useEditor((s) => s.spec!);
  const { assets } = useEditorData();
  const dur = +(spec.end - spec.start).toFixed(1);
  const stickers = assets.filter((a) => a.kind === "sticker");
  const add = (p: Partial<Sticker>) => useEditor.getState().update((d) => ({ ...d, stickers: [...d.stickers, { id: "s" + uid(), emoji: null, asset_id: null, x: 0.5, y: 0.45, size: 0.1, start: 0, end: Math.min(3, dur), ...p }] }));
  const upd = (id: string, p: Partial<Sticker>) => useEditor.getState().update((d) => ({ ...d, stickers: d.stickers.map((s) => (s.id === id ? { ...s, ...p } : s)) }), `st.${id}.${Object.keys(p)[0]}`);
  return (
    <>
      <Sec title="Emoji">
        <div className="grid grid-cols-8 gap-1" data-testid="emoji-grid">
          {EMOJI.map((e) => <button key={e} onClick={() => add({ emoji: e })} aria-label={`Add ${e}`} className="grid h-8 place-items-center rounded-md text-lg hover:bg-surface2">{e}</button>)}
        </div>
      </Sec>
      <Sec title="Uploaded stickers">
        <div className="grid grid-cols-4 gap-2">
          {stickers.map((a) => (
            <button key={a.id} onClick={() => add({ asset_id: a.id })} title={a.name} className="grid h-14 place-items-center overflow-hidden rounded-lg border border-line bg-surface2 p-1 text-[10px] text-muted">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={mediaUrl(a.url) || ""} alt={a.name} className="max-h-full max-w-full object-contain" />
            </button>
          ))}
        </div>
        <UploadButton kind="sticker" label="Upload sticker" onDone={(id) => add({ asset_id: id })} />
      </Sec>
      <Sec title="Placed">
        {!spec.stickers.length && <p className="text-xs text-muted">Click an emoji to place it, then drag it in the preview.</p>}
        {spec.stickers.map((s) => (
          <div key={s.id} className="space-y-2 rounded-lg border border-line p-3">
            <div className="flex items-center justify-between"><span className="text-2xl">{s.emoji || "🖼"}</span><button aria-label="Remove sticker" className="text-muted hover:text-danger" onClick={() => useEditor.getState().update((d) => ({ ...d, stickers: d.stickers.filter((o) => o.id !== s.id) }))}><Trash2 size={14} /></button></div>
            <Slider label="Size" value={s.size} min={0.03} max={0.4} step={0.005} onChange={(v) => upd(s.id, { size: v })} fmt={pct} />
            <Slider label="Start" value={s.start} min={0} max={dur} step={0.1} onChange={(v) => upd(s.id, { start: Math.min(v, s.end - 0.1) })} fmt={(v) => `${v.toFixed(1)}s`} />
            <Slider label="End" value={s.end} min={0} max={dur} step={0.1} onChange={(v) => upd(s.id, { end: Math.max(v, s.start + 0.1) })} fmt={(v) => `${v.toFixed(1)}s`} />
          </div>
        ))}
      </Sec>
    </>
  );
}

// ---------------- Layout / Effects / Audio
export function LayoutPanel() {
  const spec = useEditor((s) => s.spec!);
  const set = (p: Partial<EditSpec["layout"]>) => patch("layout", p);
  const A: EditSpec["aspect"][] = ["9:16", "1:1", "4:5", "16:9"];
  const modes: [EditSpec["layout"]["mode"], string, string][] = [["auto_face", "Auto face", "Follows whoever is speaking"], ["center", "Center crop", "Crops to the middle"], ["fit_blur", "Fit + blur", "Whole video over a blurred copy"], ["split", "Split", "Two crops stacked"]];
  return (
    <>
      <Sec title="Aspect ratio">
        <div className="grid grid-cols-4 gap-2">{A.map((a) => <button key={a} onClick={() => useEditor.getState().update((d) => ({ ...d, aspect: a }))} aria-pressed={spec.aspect === a} className={`rounded-lg border py-2 text-sm font-medium ${spec.aspect === a ? "border-accent bg-accent text-ink" : "border-line bg-surface2"}`}>{a}</button>)}</div>
      </Sec>
      <Sec title="Framing">
        <div className="space-y-2">{modes.map(([m, l, d]) => (
          <button key={m} onClick={() => set({ mode: m })} aria-pressed={spec.layout.mode === m} className={`w-full rounded-lg border px-3 py-2 text-left ${spec.layout.mode === m ? "border-accent" : "border-line hover:border-muted"}`}><span className="block text-sm font-medium">{l}</span><span className="text-xs text-muted">{d}</span></button>
        ))}</div>
        <ColorInput label="Background colour" value={spec.layout.bg_color} onChange={(v) => set({ bg_color: v })} />
        <Slider label="Zoom" value={spec.layout.zoom} min={1} max={2.5} step={0.01} onChange={(v) => set({ zoom: v })} fmt={(v) => `${v.toFixed(2)}x`} />
        <Select label="Export resolution" value={spec.export.resolution} onChange={(v) => patch("export", { resolution: v })} options={[{ value: "1080p", label: "1080p" }, { value: "720p", label: "720p" }]} />
      </Sec>
    </>
  );
}
export function EffectsPanel() {
  const e = useEditor((s) => s.spec!.effects);
  return (
    <Sec title="Effects">
      <Toggle label="Progress bar" checked={e.progress_bar} onChange={(v) => patch("effects", { progress_bar: v })} />
      <ColorInput label="Progress colour" value={e.progress_color} onChange={(v) => patch("effects", { progress_color: v })} />
      <Toggle label="Auto zoom (punch-ins)" checked={e.auto_zoom} onChange={(v) => patch("effects", { auto_zoom: v })} />
    </Sec>
  );
}
export function AudioPanel() {
  const a = useEditor((s) => s.spec!.audio);
  return (
    <Sec title="Audio clean-up">
      <Toggle label="Remove silences" checked={a.remove_silence} onChange={(v) => patch("audio", { remove_silence: v })} />
      <Toggle label="Remove filler words (um, uh)" checked={a.remove_fillers} onChange={(v) => patch("audio", { remove_fillers: v })} />
      <Toggle label="Normalise loudness" checked={a.normalize} onChange={(v) => patch("audio", { normalize: v })} />
      <p className="text-xs text-muted">Applied when exporting; the preview plays the original audio.</p>
    </Sec>
  );
}

// ---------------- Trim
export function TrimPanel() {
  const spec = useEditor((s) => s.spec!);
  const { clipId, maxEnd, setTitle } = useEditorData();
  const router = useRouter();
  const setRange = (start: number, end: number) => {
    start = Math.max(0, +start.toFixed(2)); end = Math.min(maxEnd, +end.toFixed(2));
    if (end - start < 1) return;
    useEditor.getState().update((d) => ({ ...d, start, end }), "trim");
  };
  const playhead = usePlayer((s) => s.abs);
  const tooClose = playhead - spec.start < 1 || spec.end - playhead < 1;
  const split = async () => {
    if (!(await confirmAction({ title: "Split this clip at the playhead?", body: "Creates a second clip that starts here; this clip ends here.", summary: [`Split at ${fmtTime(playhead - spec.start)} of ${fmtTime(spec.end - spec.start)}`], confirmLabel: "Split", skipKey: "split" }))) return;
    const ph = +playhead.toFixed(2), end = spec.end;
    try {
      const copy = await api.duplicateClip(clipId);
      const cur = (await api.clip(clipId)).title;
      const pm = cur.match(/^(.*) \(Part (\d+)\)$/);
      const base = pm ? pm[1] : cur, n = pm ? +pm[2] : 1;
      const t1 = `${base} (Part ${n})`, t2 = `${base} (Part ${n + 1})`;
      await api.patchClip(copy.id, { edit_spec: { start: ph, end }, title: t2 });
      await api.patchClip(clipId, { edit_spec: { end: ph }, title: t1 });
      setTitle(t1);
      useEditor.getState().update((d) => ({ ...d, end: ph }), "trim");
      toast("Clip split at playhead", { href: `/clips/${copy.id}`, linkLabel: "Open part 2" });
    } catch (e) { toast(e instanceof Error ? e.message : String(e), { kind: "error" }); }
  };
  const nudge = [-5, -0.5, 0.5, 5];
  const row = (label: string, val: number, on: (d: number) => void, set: (v: number) => void, tid: string) => (
    <div className="space-y-2">
      <Field label={label}><input type="number" step={0.1} value={val} data-testid={tid} onChange={(e) => set(+e.target.value)} className={inputCls} /></Field>
      <div className="grid grid-cols-4 gap-1">{nudge.map((n) => <Button key={n} size="sm" onClick={() => on(n)}>{n > 0 ? "+" : ""}{n}s</Button>)}</div>
    </div>
  );
  return (
    <>
      <Sec title="Trim">
        <p className="text-sm text-muted">Length <span className="font-semibold text-fg">{fmtTime(spec.end - spec.start)}</span></p>
        {row("Start (s)", spec.start, (n) => setRange(spec.start + n, spec.end), (v) => setRange(v, spec.end), "trim-start")}
        {row("End (s)", spec.end, (n) => setRange(spec.start, spec.end + n), (v) => setRange(spec.start, v), "trim-end")}
        <p className="text-xs text-muted">Tip: shift-click a transcript word to set the start, alt-click to set the end.</p>
      </Sec>
      <Sec title="Clip">
        <Button data-testid="split" disabled={tooClose} onClick={split} title={tooClose ? "Move the playhead at least 1 s from either edge" : undefined}><Scissors size={14} /> Split at playhead</Button>
        <Button onClick={async () => { try { const c = await api.duplicateClip(clipId); toast("Clip duplicated", { href: `/clips/${c.id}`, linkLabel: "Open copy" }); router.refresh(); } catch (e) { toast(e instanceof Error ? e.message : String(e), { kind: "error" }); } }}><Copy size={14} /> Duplicate clip</Button>
      </Sec>
    </>
  );
}

// ---------------- SEO
let seoTimer: ReturnType<typeof setTimeout> | null = null;
let seoLastPush = 0;
export function SeoPanel() {
  const seo = useSeo((s) => s.seo);
  const { clipId, setTitle, title } = useEditorData();
  const [busy, setBusy] = useState(false);
  const save = (next: import("@/lib/types").Seo, extra: { title?: string } = {}, now = false) => {
    const nowT = Date.now();
    if (now || nowT - seoLastPush > 1500) { useSeo.getState().push({ seo: useSeo.getState().seo, title }); seoLastPush = nowT; }
    useSeo.getState().set(next);
    if (seoTimer) clearTimeout(seoTimer);
    seoTimer = setTimeout(() => api.patchClip(clipId, { seo: next, selected_title: next.selected_title, ...extra }).catch((e) => toast(e.message, { kind: "error" })), now ? 0 : 600);
  };
  const { providers } = useProviders();
  const regen = async (tone: import("@/lib/types").SeoTone, provider?: string) => {
    if (useSeo.getState().seo && !(await confirmAction({ title: "Regenerate the SEO pack?", body: "This overwrites your edited title, description and tags.", confirmLabel: "Regenerate", destructive: true, skipKey: "seo_regen" }))) return;
    setBusy(true);
    useSeo.getState().push({ seo: useSeo.getState().seo, title });
    if (seoTimer) clearTimeout(seoTimer);
    try { const n = await api.regenSeo(clipId, { tone, ai_provider: provider }); useSeo.getState().set(n); if (n.titles[n.selected_title]) setTitle(n.titles[n.selected_title].text); toast("SEO pack regenerated"); }
    catch (e) { toast(e instanceof Error ? e.message : String(e), { kind: "error" }); }
    setBusy(false);
  };
  if (!seo) return <Sec title="SEO"><p className="text-sm text-muted">No SEO pack yet for this clip.</p><Button onClick={() => regen("neutral")} disabled={busy} data-testid="seo-regen">Generate SEO pack</Button></Sec>;
  return <SeoEditor providers={(providers || []).filter(usable).map((p) => ({ id: p.id, label: p.label }))} seo={seo} onChange={(n) => save(n)} regenerating={busy} onRegenerate={regen}
    onPickTitle={(i) => { const next = { ...seo, selected_title: i }; setTitle(seo.titles[i].text); save(next, { title: seo.titles[i].text }, true); }} />;
}
