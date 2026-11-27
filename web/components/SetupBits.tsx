"use client";
import { useEffect } from "react";
import { Download, Loader2, X } from "lucide-react";
import { findTask, useSetupStore } from "@/lib/setupStore";
import type { SetupTask, TaskKind } from "@/lib/types";
import { Button, Progress } from "./ui";

export function useSetupLoaded() {
  const refresh = useSetupStore((s) => s.refresh);
  useEffect(() => { void refresh(); }, [refresh]);
  return useSetupStore();
}

export function TaskBar({ task }: { task: SetupTask }) {
  const cancel = useSetupStore((s) => s.cancel);
  if (task.status === "error") return <p role="alert" className="text-xs text-danger">{task.error || "Download failed."}</p>;
  if (task.status !== "running") return null;
  return (
    <div className="w-full space-y-1" data-testid="task-bar">
      <div className="flex items-center gap-2"><div className="flex-1"><Progress value={task.progress} /></div>
        <Button size="sm" variant="ghost" onClick={() => cancel(task.id)} aria-label="Cancel download"><X size={14} /> Cancel</Button></div>
      <p className="text-xs tabular-nums text-muted">{Math.round(task.progress * 100)}%{task.detail ? ` · ${task.detail}` : ""}</p>
    </div>
  );
}

/** Button that starts a setup task and shows live progress inline. */
export function TaskButton({ kind, model, engine, label, done, testId, variant = "primary" }: { variant?: "primary" | "outline"; kind: TaskKind; model?: string; engine?: string; label: string; done?: boolean; testId?: string }) {
  const { tasks, start } = useSetupStore();
  const t = findTask(tasks, kind, model ?? null) ?? (model ? undefined : findTask(tasks, kind));
  const running = t?.status === "running";
  return (
    <div className="space-y-1.5">
      {!running && !done && <Button size="sm" variant={variant} data-testid={testId} onClick={() => start({ kind, model, engine })}><Download size={14} /> {label}</Button>}
      {running && !t ? <Loader2 className="spin" size={16} /> : null}
      {t && <TaskBar task={t} />}
    </div>
  );
}
