"use client";
import Link from "next/link";
import { useRef, useState } from "react";
import { Check, ChevronDown, Trash2 } from "lucide-react";
import { mediaUrl, sourceUrl } from "@/lib/api";
import { SeoCard } from "./Seo";
import { ScoreBadge, Thumb } from "./ui";
import type { Clip } from "@/lib/types";

export function ClipCard({ clip, selected, onToggle, rank, onDelete }: { clip: Clip; selected: boolean; onToggle: () => void; rank: number; onDelete?: () => void }) {
  const [hover, setHover] = useState(false);
  const [open, setOpen] = useState(false);
  const [videoOk, setVideoOk] = useState(true);
  const vref = useRef<HTMLVideoElement>(null);
  const dur = clip.end_s - clip.start_s;
  return (
    <article className={`flex flex-col overflow-hidden rounded-xl border bg-surface transition ${selected ? "border-accent" : "border-line"}`} data-testid="clip-card">
      <div className="relative">
        <Link href={`/clips/${clip.id}`} aria-label={`Edit ${clip.title}`} onMouseEnter={() => setHover(true)} onMouseLeave={() => setHover(false)} onFocus={() => setHover(true)} onBlur={() => setHover(false)} className="block">
          <Thumb src={mediaUrl(clip.thumbnail_url)} className="aspect-[9/16]">
            {hover && videoOk && (
              <video ref={vref} src={`${sourceUrl(clip.project_id)}#t=${clip.start_s},${clip.end_s}`} muted autoPlay loop playsInline preload="metadata"
                onError={() => setVideoOk(false)} onTimeUpdate={(e) => { const v = e.currentTarget; if (v.currentTime >= clip.end_s) v.currentTime = clip.start_s; }}
                className="absolute inset-0 h-full w-full scale-[1.78] object-cover" />
            )}
            <div className="absolute inset-x-0 bottom-0 bg-gradient-to-t from-black/85 to-transparent p-3 pt-10">
              <p className="line-clamp-3 text-sm font-extrabold uppercase leading-tight text-white">{clip.hook}</p>
            </div>
          </Thumb>
        </Link>
        <div className="absolute left-2 top-2 flex items-center gap-1.5"><ScoreBadge score={clip.score} /><span className="rounded-md bg-black/70 px-1.5 py-0.5 text-xs text-white">#{rank}</span></div>
        <span className="absolute right-2 bottom-2 rounded-md bg-black/70 px-1.5 py-0.5 text-xs tabular-nums text-white">{Math.round(dur)}s</span>
        <button onClick={onToggle} role="checkbox" aria-checked={selected} aria-label={`Select ${clip.title}`}
          className={`absolute right-2 top-2 grid h-8 w-8 sm:h-6 sm:w-6 place-items-center rounded-md border ${selected ? "border-accent bg-accent text-ink" : "border-white/60 bg-black/50 text-transparent hover:text-white"}`}><Check size={14} strokeWidth={3} /></button>
      </div>
      <div className="flex flex-1 flex-col gap-2 p-3">
        <div className="flex items-start gap-2"><h3 className="line-clamp-2 min-w-0 flex-1 text-sm font-semibold">{clip.title}</h3>{onDelete && <button onClick={onDelete} aria-label={`Delete ${clip.title}`} data-testid="delete-clip" className="grid h-11 w-11 shrink-0 place-items-center rounded-lg text-muted hover:text-danger sm:h-8 sm:w-8"><Trash2 size={15} /></button>}</div>
        <button onClick={() => setOpen(!open)} aria-expanded={open} className="flex items-center gap-1 text-left text-xs text-muted hover:text-fg"><ChevronDown size={12} className={open ? "rotate-180" : ""} /> Why this clip</button>
        {open && <p className="text-xs text-muted">{clip.reason}</p>}
        {clip.seo && <SeoCard seo={clip.seo} />}
        <p className="mt-auto flex flex-wrap gap-x-2 text-xs text-accent">{clip.hashtags.map((h) => <span key={h}>{h}</span>)}</p>
      </div>
    </article>
  );
}
