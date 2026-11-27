"use client";
import { Camera, Music2, Play, AtSign } from "lucide-react";
import { cssFont, hexToRgba } from "@/lib/editSpec";
import type { HandleSpec, HookSpec, Sticker, TextLayer } from "@/lib/types";
import { Draggable } from "./Draggable";

export function PlatformGlyph({ p, size }: { p: HandleSpec["platform"]; size: string }) {
  const s = { width: size, height: size };
  if (p === "youtube") return <Play style={s} fill="currentColor" />;
  if (p === "instagram") return <Camera style={s} />;
  if (p === "x") return <AtSign style={s} />;
  if (p === "tiktok") return <Music2 style={s} />;
  return null;
}

export function HookLayer({ hook, t, onMove }: { hook: HookSpec; t: number; onMove: (y: number) => void }) {
  if (!hook.enabled || !hook.text || t >= hook.duration || t < 0) return null;
  const f = cssFont(hook.font);
  return (
    <Draggable x={0.5} y={hook.y} lockX onMove={(_, y) => onMove(y)} testId="hook-layer" label="Hook bar" width="92%">
      <div style={{ fontFamily: f.family, fontWeight: f.weight, fontSize: `${hook.size * 100}cqh`, color: hook.color, background: hook.bg_color, lineHeight: 1.15, padding: "0.35em 0.6em", borderRadius: "0.3em", textAlign: "center", textTransform: "uppercase", animation: "slideup .3s ease-out" }}>{hook.text}</div>
    </Draggable>
  );
}

export function HandleLayer({ handle, logoUrl, onMove }: { handle: HandleSpec; logoUrl: string | null; onMove: (x: number, y: number) => void }) {
  if (!handle.enabled) return null;
  const sz = `${handle.size * 100}cqh`;
  return (
    <Draggable x={handle.x} y={handle.y} onMove={onMove} testId="handle-layer" label="Handle">
      <div className="flex items-center gap-[0.4em] whitespace-nowrap" style={{ opacity: handle.opacity, color: handle.color, fontSize: sz, fontFamily: "Inter, sans-serif", fontWeight: 700, textShadow: "0 0 .15em rgba(0,0,0,.7)" }}>
        {logoUrl && /* eslint-disable-next-line @next/next/no-img-element */ <img src={logoUrl} alt="" draggable={false} style={{ height: "1.6em", width: "auto" }} />}
        <PlatformGlyph p={handle.platform} size="1em" />
        <span>{handle.text}</span>
      </div>
    </Draggable>
  );
}

export function TextLayerView({ layer, t, onMove }: { layer: TextLayer; t: number; onMove: (x: number, y: number) => void }) {
  if (t < layer.start || t > layer.end) return null;
  const f = cssFont(layer.font);
  const anim = { pop: "pop .25s ease-out", fade: "fadein .4s", slide: "slideup .35s ease-out", bounce: "bounce .5s ease-out" }[layer.animation as string];
  const chars = layer.animation === "typewriter" ? Math.ceil(layer.text.length * Math.min(1, (t - layer.start) / 0.8)) : layer.text.length;
  return (
    <Draggable x={layer.x} y={layer.y} onMove={onMove} testId={`text-layer-${layer.id}`} label={`Text ${layer.text}`} width="max-content" style={{ maxWidth: "92%" }}>
      <div style={{ fontFamily: f.family, fontWeight: f.weight, fontSize: `${layer.size * 100}cqh`, color: layer.color, background: layer.bg_color && layer.bg_color !== "transparent" ? hexToRgba(layer.bg_color) : undefined, padding: layer.bg_color && layer.bg_color !== "transparent" ? "0.1em 0.4em" : 0, borderRadius: "0.2em", textAlign: "center", lineHeight: 1.15, animation: anim, textShadow: layer.bg_color && layer.bg_color !== "transparent" ? undefined : "0 0.04em 0.1em rgba(0,0,0,.6)", whiteSpace: "pre-wrap" }}>{layer.text.slice(0, chars)}</div>
    </Draggable>
  );
}

export function StickerView({ s, t, url, onMove }: { s: Sticker; t: number; url: string | null; onMove: (x: number, y: number) => void }) {
  if (t < s.start || t > s.end) return null;
  return (
    <Draggable x={s.x} y={s.y} onMove={onMove} testId={`sticker-${s.id}`} label="Sticker">
      <div style={{ fontSize: `${s.size * 100}cqh`, lineHeight: 1, animation: "pop .3s ease-out" }}>
        {s.emoji ? s.emoji : url ? /* eslint-disable-next-line @next/next/no-img-element */ <img src={url} alt="" draggable={false} style={{ height: "1em", width: "auto" }} /> : null}
      </div>
    </Draggable>
  );
}
