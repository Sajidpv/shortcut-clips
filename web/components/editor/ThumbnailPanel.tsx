"use client";
import { useState } from "react";
import Link from "next/link";
import { Check, Copy, Download, ExternalLink, FileText, Image as ImageIcon, RefreshCw, Sparkles } from "lucide-react";
import { api, mediaUrl, MOCK } from "@/lib/api";
import type { ThumbnailProvider, ThumbnailSuggestion } from "@/lib/types";
import { Button, ErrorBox, Field, inputCls, Spinner, toast, useAsync } from "@/components/ui";
import { useEditorData } from "./context";

const promptFor = (title: string) =>
  `Create a viral, clickbait YouTube Shorts thumbnail for "${title}". Use the attached selected frame as the visual reference and preserve the subject's identity. Create a bold vertical 9:16 composition with expressive emotion, dramatic lighting, strong contrast, one clear focal point, and large, highly readable title text matching the selected title exactly. Keep text within safe margins. No watermarks or unrelated text.`;

export function ThumbnailPanel() {
  const { clipId, thumbnailUrl, setThumbnailUrl, title } = useEditorData();
  const [suggestions, setSuggestions] = useState<ThumbnailSuggestion[]>([]);
  const [selected, setSelected] = useState<number | null>(null);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState<number | null>(null);
  const [generating, setGenerating] = useState(false);
  const [provider, setProvider] = useState<ThumbnailProvider>("openai");
  const [promptState, setPromptState] = useState(() => ({ title, value: promptFor(title) }));
  const [error, setError] = useState("");
  const settings = useAsync(() => api.settings());
  const prompt = promptState.title === title ? promptState.value : promptFor(title);

  const openaiReady = MOCK || !!settings.data?.openai_key_set;
  const geminiReady = MOCK || !!settings.data?.gemini_key_set;
  const activeProvider = provider === "openai" && !openaiReady && geminiReady ? "gemini" : provider;
  const canGenerate = activeProvider === "openai" ? openaiReady : geminiReady;

  async function copyPrompt() {
    try {
      await navigator.clipboard.writeText(prompt);
      toast("Prompt copied");
    } catch (e) {
      toast(e instanceof Error ? `Could not copy prompt: ${e.message}` : "Could not copy prompt", { kind: "error" });
    }
  }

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

  async function generateImage() {
    if (selected === null) return;
    setGenerating(true);
    setError("");
    try {
      const clip = await api.generateThumbnail(clipId, { index: selected, provider: activeProvider, prompt });
      setThumbnailUrl(clip.thumbnail_url || "");
      toast("AI thumbnail generated and saved");
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setGenerating(false);
    }
  }

  const selectedSuggestion = suggestions.find((suggestion) => suggestion.index === selected);
  const currentImage = mediaUrl(thumbnailUrl);
  const selectedImage = mediaUrl(selectedSuggestion?.url);

  return (
    <div className="space-y-4 p-4" data-testid="thumbnail-panel">
      <div>
        <h2 className="text-sm font-semibold">Thumbnail</h2>
        <p className="mt-1 text-xs text-muted">Choose a frame from this clip for its thumbnail.</p>
      </div>
      {thumbnailUrl ? (
        <div>
          <p className="mb-2 text-xs font-medium uppercase tracking-wide text-muted">Current thumbnail</p>
          <a href={currentImage || undefined} target="_blank" rel="noreferrer" aria-label="View current thumbnail">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={currentImage || ""} alt="Current clip thumbnail" className="aspect-video w-full rounded-lg border border-line bg-surface2 object-cover" />
          </a>
          <a href={currentImage || undefined} download={`thumbnail-${clipId}.jpg`} className="mt-2 inline-flex items-center gap-1 text-xs text-accent underline" data-testid="download-current-thumbnail">
            <Download size={13} /> Download thumbnail
          </a>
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
      {selectedSuggestion && selectedImage && (
        <div className="flex flex-wrap gap-3 text-xs">
          <a href={selectedImage} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-accent underline">
            <ExternalLink size={13} /> View selected frame
          </a>
          <a href={selectedImage} download={`thumbnail-frame-${clipId}.jpg`} className="inline-flex items-center gap-1 text-accent underline" data-testid="download-selected-frame">
            <Download size={13} /> Download selected frame
          </a>
        </div>
      )}
      <div className="space-y-3 border-t border-line pt-4" data-testid="thumbnail-prompt">
        <div>
          <h3 className="text-xs font-semibold uppercase tracking-wide text-muted">AI thumbnail prompt</h3>
          <p className="mt-1 text-xs text-muted">Uses the selected title and frame as the visual reference.</p>
        </div>
        <Field label="Prompt">
          <textarea aria-label="Thumbnail prompt" value={prompt} onChange={(e) => setPromptState({ title, value: e.target.value })}
            rows={5} className={inputCls} />
        </Field>
        <div className="grid grid-cols-2 gap-2">
          <Button size="sm" onClick={() => void copyPrompt()}><Copy size={14} /> Copy prompt</Button>
          <a href={`data:text/plain;charset=utf-8,${encodeURIComponent(prompt)}`} download={`thumbnail-prompt-${clipId}.txt`}
            className="inline-flex items-center justify-center gap-1 rounded-lg border border-line bg-surface2 px-2 py-1.5 text-xs hover:border-muted" data-testid="download-thumbnail-prompt">
            <FileText size={14} /> Download prompt
          </a>
        </div>
        <div className="grid grid-cols-2 gap-2">
          <a href="https://chatgpt.com/" target="_blank" rel="noreferrer"
            className="inline-flex items-center justify-center gap-1 rounded-lg border border-line bg-surface2 px-2 py-2 text-xs hover:border-muted" data-testid="open-chatgpt">
            Open ChatGPT <ExternalLink size={12} />
          </a>
          <a href="https://gemini.google.com/app" target="_blank" rel="noreferrer"
            className="inline-flex items-center justify-center gap-1 rounded-lg border border-line bg-surface2 px-2 py-2 text-xs hover:border-muted" data-testid="open-gemini">
            Open Gemini <ExternalLink size={12} />
          </a>
        </div>
        <p className="text-[11px] text-muted">For ChatGPT or Gemini, copy the prompt, open the service, and upload the selected frame.</p>
        <div className="space-y-2 rounded-lg border border-line bg-bg p-3">
          <Field label="Generate here with">
            <select aria-label="Image provider" value={activeProvider} onChange={(e) => setProvider(e.target.value as ThumbnailProvider)} className={inputCls}>
              <option value="openai" disabled={!openaiReady}>ChatGPT / OpenAI API{openaiReady ? "" : " (API key needed)"}</option>
              <option value="gemini" disabled={!geminiReady}>Gemini API{geminiReady ? "" : " (API key needed)"}</option>
            </select>
          </Field>
          {!settings.loading && !openaiReady && !geminiReady && (
            <p className="text-xs text-muted">Add an OpenAI or Gemini API key in <Link href={`/settings?provider=${activeProvider}`} className="text-accent underline">Settings</Link>. Image generation may incur API charges.</p>
          )}
          {settings.error && <p className="text-xs text-danger">Could not check API key settings: {settings.error}</p>}
          <Button size="sm" variant="primary" onClick={() => void generateImage()}
            disabled={selected === null || generating || saving !== null || !canGenerate}
            data-testid="generate-ai-thumbnail" className="w-full">
            {generating ? <Spinner /> : <Sparkles size={14} />}
            {generating ? "Generating…" : "Generate thumbnail here"}
          </Button>
          {selected === null && <p className="text-[11px] text-muted">Generate suggestions and use a frame first.</p>}
          {canGenerate && <p className="text-[11px] text-muted">The selected frame and prompt are sent to {activeProvider === "openai" ? "OpenAI" : "Google"}; API charges may apply.</p>}
        </div>
      </div>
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
