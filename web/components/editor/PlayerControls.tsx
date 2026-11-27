"use client";
import { useEffect } from "react";
import { Pause, Play, Repeat, Volume2, VolumeX } from "lucide-react";
import { seekAbs, setPlaying, useEditor, usePlayer, videoRef } from "@/lib/editorStore";
import { fmtTime } from "@/lib/editSpec";

/** Drives playback state from the video element (or a fallback clock) and enforces the clip range. */
export function PlayerController() {
  const start = useEditor((s) => s.spec?.start ?? 0);
  const end = useEditor((s) => s.spec?.end ?? 0);
  useEffect(() => {
    let raf = 0, last = performance.now();
    const loop = (now: number) => {
      const dt = Math.min(0.1, (now - last) / 1000); last = now;
      const p = usePlayer.getState(); const sp = useEditor.getState().spec;
      if (sp && p.playing) {
        const v = videoRef.current;
        const abs = p.videoOk && v && v.readyState >= 2 && !v.paused ? v.currentTime : p.abs + dt;
        if (abs >= sp.end) { if (p.loop) { seekAbs(sp.start); if (v && p.videoOk) v.play().catch(() => {}); } else { setPlaying(false); usePlayer.setState({ abs: sp.end }); } }
        else usePlayer.setState({ abs });
      }
      raf = requestAnimationFrame(loop);
    };
    raf = requestAnimationFrame(loop);
    return () => cancelAnimationFrame(raf);
  }, []);
  useEffect(() => { const a = usePlayer.getState().abs; if (a < start || a > end) seekAbs(start); }, [start, end]);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const el = e.target as HTMLElement;
      if (e.code === "Space" && !/INPUT|TEXTAREA|SELECT|BUTTON/.test(el.tagName) && !el.isContentEditable) { e.preventDefault(); setPlaying(!usePlayer.getState().playing); }
    };
    window.addEventListener("keydown", onKey);
    return () => { window.removeEventListener("keydown", onKey); setPlaying(false); };
  }, []);
  return null;
}

export function PlayerControls() {
  const start = useEditor((s) => s.spec!.start), end = useEditor((s) => s.spec!.end);
  const { abs, playing, muted, loop } = usePlayer();
  const set = usePlayer((s) => s.set);
  return (
    <div className="flex items-center gap-3 border-t border-line bg-surface px-4 py-3">
      <button onClick={() => setPlaying(!playing)} aria-label={playing ? "Pause" : "Play"} data-testid="play" className="grid h-9 w-9 shrink-0 place-items-center rounded-full bg-accent text-ink">{playing ? <Pause size={16} fill="currentColor" /> : <Play size={16} fill="currentColor" />}</button>
      <span className="w-24 shrink-0 text-xs tabular-nums text-muted">{fmtTime(abs - start)} / {fmtTime(end - start)}</span>
      <input type="range" min={start} max={end} step={0.01} value={Math.min(end, Math.max(start, abs))} onChange={(e) => seekAbs(+e.target.value)} className="min-w-0 flex-1" aria-label="Scrub" />
      <button onClick={() => set({ loop: !loop })} aria-pressed={loop} aria-label="Loop" className={`rounded p-1.5 ${loop ? "text-accent" : "text-muted"}`}><Repeat size={16} /></button>
      <button onClick={() => set({ muted: !muted })} aria-pressed={muted} aria-label={muted ? "Unmute" : "Mute"} className="rounded p-1.5 text-muted hover:text-fg">{muted ? <VolumeX size={16} /> : <Volume2 size={16} />}</button>
    </div>
  );
}
