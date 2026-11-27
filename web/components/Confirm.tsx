"use client";
import { useEffect, useRef, useState } from "react";
import { create } from "zustand";

export interface ConfirmOptions {
  title: string; body?: string; summary?: string[]; confirmLabel?: string; cancelLabel?: string;
  destructive?: boolean;
  /** When set, a "Don't ask again" checkbox is shown and the choice stored in localStorage. */
  skipKey?: string;
}
interface Pending extends ConfirmOptions { resolve: (v: boolean) => void }

const PREFIX = "sc_confirm_skip_";
export const useConfirmStore = create<{ pending: Pending | null }>(() => ({ pending: null }));

const skipped = (k: string) => { try { return localStorage.getItem(PREFIX + k) === "1"; } catch { return false; } };
export function resetConfirmations() {
  try { Object.keys(localStorage).filter((k) => k.startsWith(PREFIX)).forEach((k) => localStorage.removeItem(k)); } catch {}
}

/** Resolves true when confirmed (or previously skipped). */
export function confirmAction(o: ConfirmOptions): Promise<boolean> {
  if (o.skipKey && skipped(o.skipKey)) return Promise.resolve(true);
  return new Promise((resolve) => {
    useConfirmStore.getState().pending?.resolve(false);
    useConfirmStore.setState({ pending: { ...o, resolve } });
  });
}

export function ConfirmHost() {
  const p = useConfirmStore((s) => s.pending);
  const [skip, setSkip] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const prev = useRef<HTMLElement | null>(null);

  const close = (v: boolean) => {
    if (!p) return;
    if (v && skip && p.skipKey) { try { localStorage.setItem(PREFIX + p.skipKey, "1"); } catch {} }
    useConfirmStore.setState({ pending: null });
    setSkip(false);
    p.resolve(v);
    prev.current?.focus?.();
  };

  useEffect(() => {
    if (!p) return;
    prev.current = document.activeElement as HTMLElement;
    box.current?.querySelector<HTMLElement>("[data-confirm]")?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") { e.preventDefault(); close(false); }
      else if (e.key === "Enter" && !(e.target instanceof HTMLButtonElement && e.target.dataset.cancel)) { e.preventDefault(); close(true); }
      else if (e.key === "Tab") {
        const f = box.current?.querySelectorAll<HTMLElement>("button, input");
        if (!f || !f.length) return;
        const first = f[0], last = f[f.length - 1];
        if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
        else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
      }
    };
    window.addEventListener("keydown", onKey, true);
    return () => window.removeEventListener("keydown", onKey, true);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [p, skip]);

  if (!p) return null;
  return (
    <div className="fixed inset-0 z-[200] flex items-end justify-center bg-black/70 p-0 sm:items-center sm:p-4" onMouseDown={(e) => { if (e.target === e.currentTarget) close(false); }}>
      <div ref={box} role="alertdialog" aria-modal="true" aria-labelledby="cf-title" aria-describedby="cf-body"
        className="w-full max-w-md rounded-t-2xl border border-line bg-surface p-5 pb-[max(1.25rem,env(safe-area-inset-bottom))] shadow-2xl sm:rounded-2xl">
        <h2 id="cf-title" className="text-lg font-bold">{p.title}</h2>
        {p.body && <p id="cf-body" className="mt-2 text-sm text-muted">{p.body}</p>}
        {p.summary && p.summary.length > 0 && <ul className="mt-3 space-y-1 rounded-lg border border-line bg-bg p-3 text-sm">{p.summary.map((s) => <li key={s}>{s}</li>)}</ul>}
        {p.skipKey && <label className="mt-4 flex min-h-11 items-center gap-2 text-sm text-muted"><input type="checkbox" checked={skip} onChange={(e) => setSkip(e.target.checked)} className="h-4 w-4" /> Don&apos;t ask again</label>}
        <div className="mt-5 flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
          <button data-cancel="1" onClick={() => close(false)} className="min-h-11 rounded-lg border border-line bg-surface2 px-4 py-2 text-sm hover:border-muted">{p.cancelLabel || "Cancel"}</button>
          <button data-confirm="1" onClick={() => close(true)} className={`min-h-11 rounded-lg px-4 py-2 text-sm font-semibold ${p.destructive ? "bg-danger text-ink" : "bg-accent text-ink"}`}>{p.confirmLabel || (p.destructive ? "Delete" : "Confirm")}</button>
        </div>
      </div>
    </div>
  );
}
