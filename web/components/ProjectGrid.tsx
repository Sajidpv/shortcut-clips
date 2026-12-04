"use client";
import Link from "next/link";
import { FolderOpen, Trash2 } from "lucide-react";
import { confirmAction } from "@/components/Confirm";
import { fmtDate, plural } from "@/lib/format";
import { api, mediaUrl } from "@/lib/api";
import { Chip, Empty, ErrorBox, Thumb, toast, useAsync, Button } from "./ui";
import type { Project } from "@/lib/types";

const TONE: Record<string, "neutral" | "ok" | "danger" | "warn"> = { ready: "ok", error: "danger", cancelled: "neutral" };

export function ProjectGrid({ limit }: { limit?: number }) {
  const { data, error, loading, reload } = useAsync(() => api.projects());
  if (loading) return <div className="grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-4">{[0, 1, 2, 3].map((i) => <div key={i} className="skeleton aspect-video rounded-xl" />)}</div>;
  if (error) return <ErrorBox message={error} onRetry={reload} />;
  const list: Project[] = (data || []).slice(0, limit);
  if (!list.length) return <Empty icon={<FolderOpen size={20} />} title="No projects yet" body="Paste a public video link above to get started." />;
  return (
    <ul className="grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-4" data-testid="project-grid">
      {list.map((p) => (
        <li key={p.id} className="group relative overflow-hidden rounded-xl border border-line bg-surface">
          <Link href={`/projects/${p.id}`} className="block">
            <Thumb src={mediaUrl(p.thumbnail_url)} className="aspect-video" />
            <div className="space-y-2 p-3">
              <p className="line-clamp-2 text-sm font-semibold">{p.title}</p>
              <div className="flex items-center gap-2 text-xs text-muted">
                <Chip tone={TONE[p.status] || "warn"}>{p.status === "ready" ? p.output_mode === "mashup" ? "Mashup" : p.output_mode === "split" ? `${p.split_parts?.length || 0} parts` : plural(p.clip_count, "clip") : p.status}</Chip>
                <span>{fmtDate(p.created_at)}</span>
              </div>
            </div>
          </Link>
          <Button variant="ghost" size="sm" className="absolute right-2 top-2 bg-bg/70 opacity-0 group-hover:opacity-100 focus:opacity-100" aria-label={`Delete ${p.title}`}
            onClick={async () => { if (!(await confirmAction({ title: "Delete this project?", body: `This also deletes its ${plural(p.clip_count, "clip")} and any exports of them.`, destructive: true }))) return; try { await api.deleteProject(p.id); reload(); } catch (e) { toast(String(e instanceof Error ? e.message : e), { kind: "error" }); } }}><Trash2 size={14} /></Button>
        </li>
      ))}
    </ul>
  );
}
