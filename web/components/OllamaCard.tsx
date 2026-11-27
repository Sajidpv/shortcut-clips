"use client";
import { AlertTriangle, Check, Trash2 } from "lucide-react";
import { confirmAction } from "@/components/Confirm";
import { api } from "@/lib/api";
import { findTask, useSetupStore } from "@/lib/setupStore";
import { Button, Chip, ErrorBox, Spinner, toast, useAsync } from "./ui";
import { TaskButton } from "./SetupBits";

export function OllamaCard({ current, onUse }: { current: string; onUse: (m: string) => void }) {
  const tasks = useSetupStore((s) => s.tasks);
  const refresh = useSetupStore((s) => s.refresh);
  const pulling = tasks.filter((t) => t.kind === "ollama_pull" && t.status === "running").length;
  const doneCount = tasks.filter((t) => t.kind === "ollama_pull" && t.status === "done").length;
  const models = useAsync(() => api.ollamaModels(), [pulling, doneCount]);
  const d = models.data;
  return (
    <section className="rounded-2xl border border-line bg-surface p-5" data-testid="ollama-card">
      <h2 className="font-semibold">Ollama models</h2>
      <p className="mb-4 text-sm text-muted">Local AI that finds the best moments. {d ? `This Mac has ${d.system_ram_gb} GB RAM.` : ""}</p>
      {models.loading && !d && <Spinner />}
      {models.error && <ErrorBox message={models.error} onRetry={models.reload} />}
      {d && (<>
        <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted">Recommended</h3>
        <ul className="mb-5 divide-y divide-line">
          {d.recommended.map((r) => {
            const installed = d.installed.some((i) => i.name === r.name);
            const low = d.system_ram_gb < r.ram_gb;
            const running = findTask(tasks, "ollama_pull", r.name)?.status === "running";
            return (
              <li key={r.name} className={`flex flex-wrap items-center gap-3 py-2.5 ${low ? "opacity-60" : ""}`} data-testid={`rec-${r.name}`}>
                <div className="min-w-0 flex-1"><p className="text-sm font-medium">{r.name} {r.note && <span className="font-normal text-muted">· {r.note}</span>}</p>
                  <p className="text-xs text-muted">{r.size_gb} GB download · needs {r.ram_gb} GB RAM {low && <span className="text-warn"><AlertTriangle className="inline" size={12} /> more than this Mac has</span>}</p></div>
                {installed ? <Chip tone="ok"><Check size={12} /> Installed</Chip> : <div className="w-64 max-w-full"><TaskButton kind="ollama_pull" model={r.name} label={`Download ${r.name}`} testId={`pull-${r.name}`} /></div>}
                {!running && installed && current !== r.name && <Button size="sm" onClick={() => onUse(r.name)}>Use</Button>}
              </li>
            );
          })}
        </ul>
        <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted">Installed</h3>
        {!d.installed.length && <p className="text-sm text-muted">No models installed yet.</p>}
        <ul className="divide-y divide-line">
          {d.installed.map((m) => (
            <li key={m.name} className="flex items-center gap-3 py-2.5" data-testid={`installed-${m.name}`}>
              <span className="min-w-0 flex-1 text-sm font-medium">{m.name} <span className="font-normal text-muted">· {(m.size_bytes / 1e9).toFixed(1)} GB</span></span>
              {current === m.name ? <Chip tone="ok">In use</Chip> : <Button size="sm" onClick={() => onUse(m.name)}>Use</Button>}
              <Button size="sm" variant="danger" aria-label={`Delete ${m.name}`} onClick={async () => { if (!(await confirmAction({ title: `Delete ${m.name}?`, body: `Frees ${(m.size_bytes / 1e9).toFixed(1)} GB. You can download it again later.`, destructive: true }))) return; try { await api.deleteOllamaModel(m.name); models.reload(); void refresh(); } catch (e) { toast(e instanceof Error ? e.message : String(e), { kind: "error" }); } }}><Trash2 size={14} /></Button>
            </li>
          ))}
        </ul>
      </>)}
    </section>
  );
}
