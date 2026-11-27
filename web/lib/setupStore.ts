import { create } from "zustand";
import { api } from "./api";
import type { SetupState, SetupTask, TaskKind } from "./types";

interface S {
  setup: SetupState | null; tasks: SetupTask[]; error: string | null; loaded: boolean;
  refresh: () => Promise<void>;
  start: (b: { kind: TaskKind; model?: string; engine?: string }) => Promise<SetupTask | null>;
  cancel: (id: string) => Promise<void>;
}
let timer: ReturnType<typeof setTimeout> | null = null;

export const useSetupStore = create<S>((set, get) => ({
  setup: null, tasks: [], error: null, loaded: false,
  refresh: async () => {
    try {
      const [setup, tasks] = await Promise.all([api.setup(), api.setupTasks().catch(() => [] as SetupTask[])]);
      set({ setup, tasks, error: null, loaded: true });
    } catch (e) { set({ error: e instanceof Error ? e.message : String(e), loaded: true }); }
    if (timer) clearTimeout(timer);
    timer = get().tasks.some((t) => t.status === "running") ? setTimeout(() => void get().refresh(), 1000) : null;
  },
  start: async (b) => { try { const t = await api.startTask(b); await get().refresh(); return t; } catch (e) { set({ error: e instanceof Error ? e.message : String(e) }); return null; } },
  cancel: async (id) => { await api.cancelTask(id).catch(() => {}); await get().refresh(); },
}));

/** Latest task for kind (+ optional target). Running tasks win. */
export function findTask(tasks: SetupTask[], kind: TaskKind, target?: string | null): SetupTask | undefined {
  const m = tasks.filter((t) => t.kind === kind && (target == null || t.target === target));
  return m.find((t) => t.status === "running") ?? m[m.length - 1];
}
