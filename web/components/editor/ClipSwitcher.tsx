"use client";
import { useState } from "react";
import { ChevronDown, ChevronLeft, ChevronRight } from "lucide-react";
import { Thumb, ScoreBadge } from "../ui";
import { mediaUrl } from "@/lib/api";
import type { Clip } from "@/lib/types";

export function ClipSwitcher({ clips, currentId, onGo }: { clips: Clip[]; currentId: string; onGo: (id: string) => void }) {
  const [open, setOpen] = useState(false);
  const i = clips.findIndex((c) => c.id === currentId);
  const prev = i > 0 ? clips[i - 1] : null, next = i >= 0 && i < clips.length - 1 ? clips[i + 1] : null;
  if (clips.length < 2) return null;
  return (
    <div className="relative flex items-center gap-1" data-testid="clip-switcher">
      <button onClick={() => prev && onGo(prev.id)} disabled={!prev} aria-label="Previous clip" data-testid="prev-clip" className="flex min-h-11 items-center rounded-lg px-1.5 text-sm text-muted hover:text-fg sm:min-h-8"><ChevronLeft size={16} /><span className="hidden lg:inline">Prev</span></button>
      <button onClick={() => setOpen(!open)} aria-expanded={open} aria-haspopup="listbox" data-testid="clip-picker" className="flex min-h-11 items-center gap-1 rounded-lg border border-line bg-surface2 px-2.5 text-xs tabular-nums sm:min-h-8">{i + 1} / {clips.length}<ChevronDown size={14} /></button>
      <button onClick={() => next && onGo(next.id)} disabled={!next} aria-label="Next clip" data-testid="next-clip" className="flex min-h-11 items-center rounded-lg px-1.5 text-sm text-muted hover:text-fg sm:min-h-8"><span className="hidden lg:inline">Next</span><ChevronRight size={16} /></button>
      {open && (
        <>
          <div className="fixed inset-0 z-40 bg-black/50 sm:bg-transparent" onClick={() => setOpen(false)} aria-hidden />
          <ul role="listbox" aria-label="Clips in this project" className="fixed inset-x-0 bottom-0 z-50 max-h-[70dvh] overflow-y-auto rounded-t-2xl border border-line bg-surface p-2 pb-[max(0.5rem,env(safe-area-inset-bottom))] shadow-2xl sm:absolute sm:inset-x-auto sm:bottom-auto sm:left-0 sm:top-full sm:mt-2 sm:max-h-[60vh] sm:w-96 sm:rounded-xl">
            {clips.map((c, n) => (
              <li key={c.id} role="option" aria-selected={c.id === currentId}>
                <button onClick={() => { setOpen(false); if (c.id !== currentId) onGo(c.id); }} className={`flex min-h-11 w-full items-center gap-3 rounded-lg p-2 text-left ${c.id === currentId ? "bg-surface2 ring-1 ring-accent" : "hover:bg-surface2"}`}>
                  <Thumb src={mediaUrl(c.thumbnail_url)} className="h-14 w-8 shrink-0 rounded" />
                  <span className="min-w-0 flex-1"><span className="line-clamp-2 text-sm font-medium">{c.title}</span><span className="text-xs text-muted">#{n + 1} · {Math.round(c.end_s - c.start_s)}s</span></span>
                  <ScoreBadge score={c.score} />
                </button>
              </li>
            ))}
          </ul>
        </>
      )}
    </div>
  );
}
