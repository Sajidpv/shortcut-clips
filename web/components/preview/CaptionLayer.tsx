"use client";
import type { CSSProperties } from "react";
import { activeAt, cssFont, emojiFor, hexToRgba, isKeyword, type CapGroup } from "@/lib/editSpec";
import type { CaptionsSpec } from "@/lib/types";

export function captionStyle(c: CaptionsSpec): CSSProperties {
  const f = cssFont(c.font);
  return {
    fontFamily: f.family, fontWeight: f.weight, fontSize: `${c.size * 100}cqh`, lineHeight: 1.15, textAlign: "center",
    textTransform: c.uppercase ? "uppercase" : "none", color: c.color,
    WebkitTextStroke: c.stroke_width > 0 ? `${c.stroke_width * 200}cqh ${c.stroke_color}` : undefined,
    paintOrder: "stroke fill", ...(c.bg_box ? { background: hexToRgba(c.bg_color), padding: "0.08em 0.3em", borderRadius: "0.25em" } : {}),
    textShadow: c.stroke_width > 0 ? undefined : "0 0.03em 0.08em rgba(0,0,0,.6)",
  };
}

interface Props { cap: CaptionsSpec; group: CapGroup; t: number; wordPos: number }

/** Renders one caption group at time t with the active-word animation. */
export function CaptionText({ cap, group, t, wordPos }: Props) {
  const anim = cap.animation;
  const words = group.words;
  const emoji = cap.auto_emoji ? words.map((w) => emojiFor(w.text)).find(Boolean) : null;
  return (
    <div style={captionStyle(cap)}>
      {words.map((w, i) => {
        if (anim === "typewriter" && t < w.s) return null;
        const active = i === wordPos;
        const spoken = i < wordPos;
        let color = cap.color;
        if (cap.keyword_highlight && isKeyword(w.text)) color = cap.highlight_color;
        if (anim === "karaoke" && (active || spoken)) color = cap.highlight_color;
        else if (anim !== "none" && anim !== "karaoke" && active) color = cap.highlight_color;
        const style: CSSProperties = { display: "inline-block", margin: "0 0.12em", color };
        if (active && anim === "pop") style.animation = "pop 0.22s ease-out";
        if (active && anim === "bounce") style.animation = "bounce 0.35s ease-out";
        if (active && anim === "karaoke") style.transform = "scale(1.06)";
        return <span key={w.idx} style={style}>{w.text}</span>;
      })}
      {emoji && <span style={{ marginLeft: "0.15em", WebkitTextStroke: 0 }}>{emoji}</span>}
    </div>
  );
}

export function currentGroup(groups: CapGroup[], t: number) {
  const a = activeAt(groups, t);
  if (a.group) return { ...a, ghost: false };
  const next = groups.find((g) => g.s > t) || groups[groups.length - 1] || null;
  return { group: next, wordPos: -1, ghost: true };
}

/** Compact live sample used by the template gallery. */
export function CaptionSample({ cap, text }: { cap: CaptionsSpec; text: string }) {
  const words = text.split(" ").map((w, i) => ({ idx: i, text: w, s: i, e: i + 1, hidden: false }));
  return (
    <div className="grid h-full w-full place-items-center overflow-hidden" style={{ containerType: "size" }}>
      <div style={{ fontSize: "0.9em" }}>
        <CaptionText cap={{ ...cap, size: Math.min(cap.size, 0.1) * 4, stroke_width: cap.stroke_width * 3 }} group={{ words, s: 0, e: words.length }} t={1} wordPos={Math.min(1, words.length - 1)} />
      </div>
    </div>
  );
}
