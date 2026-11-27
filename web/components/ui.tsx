"use client";
import { create } from "zustand";
import Link from "next/link";
import { AlertTriangle, Loader2, X } from "lucide-react";
import { useEffect, useState } from "react";

interface Toast { id: number; msg: string; href?: string; linkLabel?: string; kind?: "ok" | "error" }
export const useToasts = create<{ toasts: Toast[]; push: (t: Omit<Toast, "id">) => void; dismiss: (id: number) => void }>((set) => ({
  toasts: [],
  push: (t) => {
    const id = Date.now() + Math.random();
    set((s) => ({ toasts: [...s.toasts, { ...t, id }] }));
    setTimeout(() => set((s) => ({ toasts: s.toasts.filter((x) => x.id !== id) })), 7000);
  },
  dismiss: (id) => set((s) => ({ toasts: s.toasts.filter((x) => x.id !== id) })),
}));
export const toast = (msg: string, extra: Partial<Toast> = {}) => useToasts.getState().push({ msg, ...extra });

export function Toasts() {
  const { toasts, dismiss } = useToasts();
  return (
    <div className="fixed bottom-4 right-4 z-[100] flex flex-col gap-2" role="status" aria-live="polite">
      {toasts.map((t) => (
        <div key={t.id} className={`flex max-w-sm items-center gap-3 rounded-xl border bg-surface2 px-4 py-3 text-sm shadow-xl ${t.kind === "error" ? "border-danger" : "border-line"}`}>
          <span>{t.msg}</span>
          {t.href && <Link href={t.href} className="shrink-0 font-semibold text-accent underline">{t.linkLabel || "Open"}</Link>}
          <button onClick={() => dismiss(t.id)} aria-label="Dismiss" className="text-muted hover:text-fg"><X size={14} /></button>
        </div>
      ))}
    </div>
  );
}

type BtnProps = React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "ghost" | "danger" | "outline"; size?: "sm" | "md" | "lg" };
export function Button({ variant = "outline", size = "md", className = "", ...p }: BtnProps) {
  const v = { primary: "bg-accent text-ink font-semibold hover:brightness-110", ghost: "text-muted hover:text-fg hover:bg-surface2", danger: "border border-danger/60 text-danger hover:bg-danger/10", outline: "border border-line bg-surface2 text-fg hover:border-muted" }[variant];
  const s = { sm: "px-2.5 py-1.5 text-xs", md: "px-3.5 py-2 text-sm", lg: "px-6 py-3 text-base" }[size];
  return <button {...p} className={`inline-flex items-center justify-center gap-2 rounded-lg transition ${v} ${s} ${className}`} />;
}

export function Chip({ children, tone = "neutral" }: { children: React.ReactNode; tone?: "neutral" | "warn" | "ok" | "danger" }) {
  const t = { neutral: "bg-surface2 text-muted border-line", warn: "bg-warn/10 text-warn border-warn/40", ok: "bg-ok/10 text-ok border-ok/40", danger: "bg-danger/10 text-danger border-danger/40" }[tone];
  return <span className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-medium ${t}`}>{children}</span>;
}

export function Spinner({ className = "" }: { className?: string }) { return <Loader2 className={`spin ${className}`} size={18} aria-label="Loading" />; }

export function ErrorBox({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div role="alert" className="flex items-start gap-3 rounded-xl border border-danger/50 bg-danger/10 p-4 text-sm">
      <AlertTriangle className="mt-0.5 shrink-0 text-danger" size={18} />
      <div className="flex-1"><p className="font-medium text-danger">Something went wrong</p><p className="text-fg/90">{message}</p></div>
      {onRetry && <Button size="sm" onClick={onRetry}>Retry</Button>}
    </div>
  );
}

export function Empty({ icon, title, body, action }: { icon?: React.ReactNode; title: string; body?: string; action?: React.ReactNode }) {
  return (
    <div className="grid place-items-center rounded-2xl border border-dashed border-line px-6 py-14 text-center">
      <div className="max-w-sm">
        {icon && <div className="mx-auto mb-3 grid h-11 w-11 place-items-center rounded-full bg-surface2 text-muted">{icon}</div>}
        <p className="font-semibold">{title}</p>
        {body && <p className="mt-1 text-sm text-muted">{body}</p>}
        {action && <div className="mt-4">{action}</div>}
      </div>
    </div>
  );
}

export function PageHeader({ title, sub, right }: { title: string; sub?: string; right?: React.ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
      <div><h1 className="text-2xl font-bold tracking-tight">{title}</h1>{sub && <p className="mt-1 text-sm text-muted">{sub}</p>}</div>
      {right}
    </div>
  );
}

export const inputCls = "w-full rounded-lg border border-line bg-bg px-3 py-2 text-sm text-fg placeholder:text-muted focus:border-accent focus:outline-none";

export function Field({ label, children, hint }: { label: string; children: React.ReactNode; hint?: string }) {
  return (
    <label className="block text-sm">
      <span className="mb-1 block text-xs font-medium uppercase tracking-wide text-muted">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-xs text-muted">{hint}</span>}
    </label>
  );
}

export function Toggle({ checked, onChange, label }: { checked: boolean; onChange: (v: boolean) => void; label: string }) {
  return (
    <button type="button" role="switch" aria-checked={checked} onClick={() => onChange(!checked)} className="flex w-full items-center justify-between gap-3 py-1.5 text-left text-sm">
      <span>{label}</span>
      <span className={`relative h-5 w-9 shrink-0 rounded-full transition ${checked ? "bg-accent" : "bg-line"}`}>
        <span className={`absolute top-0.5 h-4 w-4 rounded-full ${checked ? "left-[18px] bg-ink" : "left-0.5 bg-fg"} transition-all`} />
      </span>
    </button>
  );
}

export function Slider({ label, value, min, max, step, onChange, fmt }: { label: string; value: number; min: number; max: number; step: number; onChange: (v: number) => void; fmt?: (v: number) => string }) {
  return (
    <label className="block text-sm">
      <span className="mb-1 flex justify-between text-xs font-medium uppercase tracking-wide text-muted"><span>{label}</span><span className="normal-case text-fg">{fmt ? fmt(value) : value}</span></span>
      <input type="range" min={min} max={max} step={step} value={value} onChange={(e) => onChange(+e.target.value)} className="w-full" aria-label={label} />
    </label>
  );
}

export function ColorInput({ label, value, onChange }: { label: string; value: string; onChange: (v: string) => void }) {
  const base = value.slice(0, 7);
  return (
    <label className="flex items-center justify-between gap-2 text-sm">
      <span className="text-xs font-medium uppercase tracking-wide text-muted">{label}</span>
      <span className="flex items-center gap-2">
        <span className="font-mono text-xs text-muted">{value}</span>
        <input type="color" value={base.length === 7 ? base : "#000000"} onChange={(e) => onChange(e.target.value + (value.length > 7 ? value.slice(7) : ""))} className="h-7 w-9 cursor-pointer rounded border border-line bg-transparent" aria-label={label} />
      </span>
    </label>
  );
}

export function Select<T extends string>({ value, onChange, options, label }: { value: T; onChange: (v: T) => void; options: { value: T; label: string }[]; label: string }) {
  return (
    <Field label={label}>
      <select value={value} onChange={(e) => onChange(e.target.value as T)} className={inputCls}>
        {options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
      </select>
    </Field>
  );
}

export function Progress({ value }: { value: number }) {
  return <div className="h-1.5 overflow-hidden rounded-full bg-line" role="progressbar" aria-valuenow={Math.round(value * 100)} aria-valuemin={0} aria-valuemax={100}><div className="h-full rounded-full bg-accent transition-[width] duration-[400ms] ease-linear" style={{ width: `${Math.round(value * 100)}%` }} /></div>;
}

/** Small async data hook. */
export function useAsync<T>(fn: () => Promise<T>, deps: unknown[] = []) {
  const [state, setState] = useState<{ data: T | null; error: string | null; loading: boolean }>({ data: null, error: null, loading: true });
  const [n, setN] = useState(0);
  useEffect(() => {
    let live = true;
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setState((s) => ({ ...s, loading: true, error: null }));
    fn().then((data) => live && setState({ data, error: null, loading: false }), (e) => live && setState({ data: null, error: e instanceof Error ? e.message : String(e), loading: false }));
    return () => { live = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, n]);
  return { ...state, reload: () => setN((x) => x + 1), set: (data: T) => setState((s) => ({ ...s, data })) };
}

export function ScoreBadge({ score }: { score: number }) {
  const tier = score >= 85 ? "bg-accent text-ink" : score >= 70 ? "bg-ok text-ink" : score >= 55 ? "bg-warn text-ink" : "bg-danger text-ink";
  return <span className={`rounded-md px-2 py-0.5 text-xs font-bold tabular-nums ${tier}`} title="Virality score">{Math.round(score)}</span>;
}

export function Thumb({ src, className = "", children }: { src?: string | null; className?: string; children?: React.ReactNode }) {
  return (
    <div className={`relative overflow-hidden bg-gradient-to-br from-[#262637] via-[#171722] to-[#2a3a12] ${className}`}>
      {/* eslint-disable-next-line @next/next/no-img-element */}
      {src && <img src={src} alt="" className="absolute inset-0 h-full w-full object-cover" />}
      {children}
    </div>
  );
}
