"use client";
import { memo, useEffect, useMemo, useRef, useState } from "react";
import { patch, seekAbs, useEditor, usePlayer } from "@/lib/editorStore";
import { clipWords } from "@/lib/editSpec";
import { Field, inputCls } from "../ui";
import { useEditorData } from "./context";

export function TranscriptPanel({ title, onTitle }: { title: string; onTitle: (t: string) => void }) {
  const { words } = useEditorData();
  const start = useEditor((s) => s.spec!.start);
  const end = useEditor((s) => s.spec!.end);
  const edits = useEditor((s) => s.spec!.captions.word_edits);
  const hook = useEditor((s) => s.spec!.hook.text);
  const abs = usePlayer((s) => s.abs);
  const playing = usePlayer((s) => s.playing);
  const [editing, setEditing] = useState<number | null>(null);
  const curRef = useRef<HTMLSpanElement>(null);

  const inClip = useMemo(() => clipWords(words, start, end), [words, start, end]);
  const firstI = inClip[0]?.i ?? 0, lastI = inClip[inClip.length - 1]?.i ?? 0;
  const lo = Math.max(0, firstI - 120), hi = Math.min(words.length - 1, lastI + 120);
  const visible = words.slice(lo, hi + 1);
  const curW = words.find((w) => abs >= w.s && abs < w.e)?.i ?? -1;

  useEffect(() => { if (playing) curRef.current?.scrollIntoView({ block: "nearest", behavior: "smooth" }); }, [curW, playing]);

  const commit = (clipIdx: number, orig: string, val: string) => {
    useEditor.getState().update((d) => ({ ...d, captions: { ...d.captions, word_edits: { ...d.captions.word_edits, [String(clipIdx)]: val === orig ? orig : val } } }));
    setEditing(null);
  };

  return (
    <div className="flex h-full flex-col">
      <div className="space-y-3 border-b border-line p-4">
        <Field label="AI title"><input className={inputCls} value={title} onChange={(e) => onTitle(e.target.value)} aria-label="AI title" /></Field>
        <Field label="Hook title"><input className={inputCls} value={hook} onChange={(e) => patch("hook", { text: e.target.value }, "hooktext")} aria-label="Hook title" /></Field>
      </div>
      <div className="border-b border-line px-4 py-2 text-xs text-muted">
        <b className="text-fg">Click</b> seek · <b className="text-fg">Shift-click</b> set start · <b className="text-fg">Alt-click</b> set end · <b className="text-fg">Double-click</b> edit word
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto p-4 text-[15px] leading-8" data-testid="transcript">
        {!words.length && <p className="text-sm text-muted">No transcript available.</p>}
        {visible.map((w) => {
          const inside = w.e > start && w.s < end;
          const clipIdx = inside ? inClip.findIndex((x) => x.i === w.i) : -1;
          const edit = clipIdx >= 0 ? edits[String(clipIdx)] : undefined;
          const shown = edit !== undefined ? edit : w.w;
          if (editing === w.i && clipIdx >= 0) {
            return <input key={w.i} autoFocus defaultValue={shown} className="mx-0.5 w-24 rounded bg-surface2 px-1 text-sm outline outline-1 outline-accent" aria-label="Edit word"
              onBlur={(e) => commit(clipIdx, w.w, e.target.value)} onKeyDown={(e) => { if (e.key === "Enter") e.currentTarget.blur(); if (e.key === "Escape") setEditing(null); }} />;
          }
          return (
            <Word key={w.i} i={w.i} text={shown} hidden={edit === ""} edited={edit !== undefined && edit !== w.w} inside={inside} current={w.i === curW}
              refCb={w.i === curW ? curRef : undefined}
              onClick={(e) => { if (e.shiftKey) useEditor.getState().update((d) => ({ ...d, start: Math.min(+w.s.toFixed(2), d.end - 1) }), "trim"); else if (e.altKey) useEditor.getState().update((d) => ({ ...d, end: Math.max(+w.e.toFixed(2), d.start + 1) }), "trim"); else seekAbs(w.s); }}
              onDouble={() => { if (clipIdx >= 0) setEditing(w.i); }} />
          );
        })}
      </div>
    </div>
  );
}

const Word = memo(function Word({ i, text, hidden, edited, inside, current, onClick, onDouble, refCb }: { i: number; text: string; hidden: boolean; edited: boolean; inside: boolean; current: boolean; onClick: (e: React.MouseEvent) => void; onDouble: () => void; refCb?: React.RefObject<HTMLSpanElement | null> }) {
  return (
    <span ref={refCb} data-w={i} onClick={onClick} onDoubleClick={onDouble} role="button" tabIndex={-1}
      className={`cursor-pointer rounded px-0.5 ${current ? "bg-accent text-ink" : inside ? "bg-accent/15 text-fg hover:bg-accent/30" : "text-muted hover:text-fg"} ${hidden ? "line-through opacity-50" : ""} ${edited ? "underline decoration-dotted" : ""}`}>
      {hidden ? "(hidden)" : text}{" "}
    </span>
  );
});
