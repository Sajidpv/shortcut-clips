"use client";
import { useState } from "react";
import { Check, Image as ImageIcon, RefreshCw } from "lucide-react";
import { api, mediaUrl } from "@/lib/api";
import type { ThumbnailSuggestion } from "@/lib/types";
import { Button, ErrorBox, Spinner, toast } from "@/components/ui";
import { useEditorData } from "./context";

export function ThumbnailPanel() {
  const { clipId, thumbnailUrl, setThumbnailUrl } = useEditorData();
  const [suggestions, setSuggestions] = useState<ThumbnailSuggestion[]>([]);
  const [selected, setSelected] = useState<number | null>(null);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState<number | null>(null);
  const [error, setError] = useState("");

  async function generate() {
    setLoading(true);
    setError("");
    setSelected(null);
    try {
      const result = await api.thumbnailSuggestions(clipId);
      setSuggestions(result.suggestions);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  }

  async function choose(index: number) {
    setSaving(index);
    setError("");
    try {
      const clip = await api.selectThumbnail(clipId, index);
      setThumbnailUrl(clip.thumbnail_url || "");
      setSelected(index);
      toast("Thumbnail saved");
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setSaving(null);
    }
  }

  return (
    <div className="space-y-4 p-4" data-testid="thumbnail-panel">
      <div>
        <h2 className="text-sm font-semibold">Thumbnail</h2>
        <p className="mt-1 text-xs text-muted">Choose a frame from this clip for its thumbnail.</p>
      </div>
      {thumbnailUrl ? (
        <div>
          <p className="mb-2 text-xs font-medium uppercase tracking-wide text-muted">Current</p>
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={mediaUrl(thumbnailUrl) || ""} alt="Current clip thumbnail" className="aspect-video w-full rounded-lg border border-line bg-surface2 object-cover" />
        </div>
      ) : (
        <p className="text-xs text-muted">No thumbnail selected yet.</p>
      )}
      <Button onClick={() => void generate()} disabled={loading || saving !== null} data-testid="generate-thumbnails" className="w-full">
        {loading ? <Spinner /> : <RefreshCw size={14} />}
        {loading ? "Generating…" : suggestions.length ? "Regenerate suggestions" : "Generate suggestions"}
      </Button>
      {error && <ErrorBox message={error} />}
      {suggestions.length > 0 && (
        <div className="grid grid-cols-2 gap-2" data-testid="thumbnail-suggestions">
          {suggestions.map((suggestion) => (
            <button key={suggestion.index} type="button" onClick={() => void choose(suggestion.index)}
              disabled={loading || saving !== null} aria-pressed={selected === suggestion.index}
              data-testid={`thumbnail-suggestion-${suggestion.index}`}
              className={`overflow-hidden rounded-lg border text-left transition ${selected === suggestion.index ? "border-accent ring-1 ring-accent" : "border-line hover:border-muted"} disabled:opacity-60`}>
              <div className="relative aspect-[9/16] bg-surface2">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={mediaUrl(suggestion.url) || ""} alt={`Frame at ${suggestion.time_s.toFixed(1)} seconds`} className="absolute inset-0 h-full w-full object-cover" />
                {selected === suggestion.index && <span className="absolute right-2 top-2 grid h-6 w-6 place-items-center rounded-full bg-accent text-ink"><Check size={14} /></span>}
              </div>
              <span className="flex items-center justify-between gap-1 px-2 py-2 text-[11px]">
                <span className="text-muted">{suggestion.time_s.toFixed(1)}s</span>
                <span className="font-medium">{saving === suggestion.index ? "Saving…" : selected === suggestion.index ? "Selected" : "Use"}</span>
              </span>
            </button>
          ))}
        </div>
      )}
      {loading && suggestions.length === 0 && <p className="text-center text-xs text-muted">Extracting frames from the clip…</p>}
      {!loading && suggestions.length === 0 && !error && (
        <div className="flex items-center gap-2 rounded-lg border border-dashed border-line p-3 text-xs text-muted">
          <ImageIcon size={16} className="shrink-0" />
          <span>Six frames from different moments in the clip will be suggested.</span>
        </div>
      )}
    </div>
  );
}
