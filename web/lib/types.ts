// Mirrors replica/CONTRACT.md exactly (snake_case).
export type Aspect = "9:16" | "1:1" | "4:5" | "16:9";
export type LayoutMode = "auto_face" | "center" | "fit_blur" | "split";
export type CaptionAnim = "none" | "pop" | "karaoke" | "typewriter" | "bounce";
export type Platform = "youtube" | "tiktok" | "instagram" | "x" | "none";
export type TextAnim = "none" | "pop" | "fade" | "slide" | "bounce" | "typewriter" | string;

export interface CaptionsSpec {
  enabled: boolean; template_id: string; font: string; size: number; color: string;
  highlight_color: string; stroke_color: string; stroke_width: number;
  bg_box: boolean; bg_color: string; uppercase: boolean; words_per_line: number;
  x: number; y: number; animation: CaptionAnim; auto_emoji: boolean;
  keyword_highlight: boolean; word_edits: Record<string, string>;
}
export interface HookSpec {
  enabled: boolean; text: string; duration: number; style: string; y: number;
  font: string; size: number; color: string; bg_color: string;
}
export interface HandleSpec {
  enabled: boolean; text: string; platform: Platform; x: number; y: number;
  opacity: number; size: number; color: string; logo_asset_id: string | null;
}
export interface TextLayer {
  id: string; text: string; font: string; size: number; color: string; bg_color: string;
  x: number; y: number; start: number; end: number; animation: TextAnim;
}
export interface Sticker {
  id: string; emoji: string | null; asset_id: string | null; x: number; y: number;
  size: number; start: number; end: number;
}
export interface MusicSpec {
  enabled: boolean; asset_id: string | null; volume: number; duck: boolean;
  fade_in: number; fade_out: number; offset: number;
}
export interface EffectsSpec { progress_bar: boolean; progress_color: string; auto_zoom: boolean }
export interface AudioSpec { remove_silence: boolean; remove_fillers: boolean; normalize: boolean }
export interface BrollItem { asset_id: string; start: number; end: number }

export interface EditSpec {
  start: number; end: number; aspect: Aspect;
  layout: { mode: LayoutMode; bg_color: string; zoom: number };
  captions: CaptionsSpec; hook: HookSpec; handle: HandleSpec;
  texts: TextLayer[]; stickers: Sticker[]; music: MusicSpec;
  effects: EffectsSpec; audio: AudioSpec; broll: BrollItem[];
  export: { resolution: "720p" | "1080p" };
  [k: string]: unknown;
}
export type DeepPartial<T> = { [K in keyof T]?: T[K] extends (infer U)[] ? U[] : T[K] extends object ? DeepPartial<T[K]> : T[K] };

export type ProjectStatus = "queued" | "downloading" | "transcribing" | "analyzing" | "rendering" | "ready" | "error" | "cancelled";
export type OutputMode = "clips" | "mashup" | "split";
export interface SplitPart { index: number; output_url: string; duration_s: number }
export interface Project {
  id: string; youtube_url: string; title: string; thumbnail_url: string | null;
  duration_s: number; status: ProjectStatus; step: string | null; progress: number;
  error: string | null; error_code?: string | null; ai_provider?: ProviderId | null; ai_model?: string | null; elapsed_s?: number; eta_s?: number | null; tasks?: { id: string; label: string; progress: number; detail?: string | null }[]; created_at: number | string; clip_count: number;
  output_mode?: OutputMode; mashup_url?: string | null; mashup_segments?: number;
  split_parts?: SplitPart[]; split_count?: number;
}
export interface NewProjectBody {
  url: string; clip_length: "15-30" | "30-60" | "60-90" | "auto"; max_clips: number;
  language: string; ai_provider?: ProviderId; output_mode?: OutputMode;
}
export interface TranscriptWord { i: number; w: string; s: number; e: number }
export interface Transcript { language: string; words: TranscriptWord[] }
export type SeoTone = "neutral" | "hype" | "funny" | "educational";
export interface SeoTitle { style: "simple" | "hook" | "clickbait" | "question" | "number" | string; text: string }
export interface Seo { titles: SeoTitle[]; selected_title: number; description: string; hashtags: string[]; keywords: string[]; trend_sources: string[] }
export interface Clip {
  id: string; project_id: string; start_s: number; end_s: number; title: string; hook: string;
  score: number; reason: string; hashtags: string[]; description: string; thumbnail_url: string | null;
  edit_spec?: EditSpec; original?: { start_s: number; end_s: number; title: string; hook: string; seo?: Seo | null }; seo?: Seo; selected_title?: number;
}
export interface ThumbnailSuggestion { index: number; time_s: number; url: string }
export type ThumbnailProvider = "openai" | "gemini";
export interface Render {
  id: string; clip_id: string; status: "queued" | "rendering" | "done" | "error";
  progress: number; output_url: string | null; srt_url: string | null; error: string | null;
  created_at: number | string; seo?: Seo; clip_title?: string; title?: string; hashtags?: string[]; description?: string;
}
export interface Template { id: string; name: string; preview_text: string; spec: DeepPartial<CaptionsSpec> & Record<string, unknown> }
export interface BrandKit {
  id: string; name: string; handle: string; platform: Platform; logo_asset_id: string | null;
  fonts: string[]; colors: string[]; defaults: DeepPartial<EditSpec>; is_default: boolean;
}
export type AssetKind = "music" | "logo" | "broll" | "sticker" | "sfx";
export interface Asset { id: string; kind: AssetKind; name: string; url: string; duration_s: number | null; license_note: string | null }
export interface Settings {
  ai_provider: ProviderId; claude_model: string; ollama_model: string; openai_model?: string; gemini_model?: string; openai_key_set?: boolean; gemini_key_set?: boolean; whisper_model: string;
  default_template: string; default_brand_kit_id: string | null; anthropic_key_set: boolean;
  anthropic_api_key?: string;
}
export type ProviderId = "basic" | "ollama" | "claude_api" | "claude_code" | "openai" | "gemini" | "claude";
export type ProviderInfo = boolean | string | { available?: boolean; ok?: boolean; reason?: string | null };
export interface Health { ok: boolean; ffmpeg: boolean | string; whisper_models: string[]; ollama_up: boolean; anthropic_key_set: boolean; ollama_models?: string[]; ollama_model_ready?: boolean; providers_available?: Partial<Record<ProviderId, ProviderInfo>> | ProviderId[] }
export interface FontInfo { id: string; name: string }

// ---- Setup & dependency management
export interface SetupItem { id: string; label: string; status: string; detail?: string | null; actions: string[]; progress?: number }
export interface SetupState { items: SetupItem[]; ready_providers: ProviderId[]; can_start: boolean }
export type TaskKind = "ollama_pull" | "whisper_download" | "ytdlp_update" | "face_model_download" | "music_generate";
export interface SetupTask { id: string; kind: TaskKind; target: string | null; status: "running" | "done" | "error" | "cancelled"; progress: number; detail: string | null; error: string | null }
export interface OllamaModels {
  installed: { name: string; size_bytes: number; modified: string | number }[];
  recommended: { name: string; size_gb: number; ram_gb: number; note?: string }[]; system_ram_gb: number;
}
export interface WhisperModel { name: string; engine: string; size_mb: number; downloaded: boolean }

// ---- Round 6: provider state
export type ProviderStatus = "ready" | "needs_key" | "not_installed" | "not_running" | "model_missing" | "not_signed_in" | "error" | "untested";
export interface ProviderTestResult { ok: boolean; at?: number | string; latency_ms?: number; model?: string | null; error?: string | null; sample?: string | null }
export interface ProviderState {
  id: ProviderId; label: string; note: string; status: ProviderStatus; detail?: string | null; needs_key: boolean; key_set: boolean;
  model?: string | null; models_suggested?: string[]; installed_models?: string[]; version?: string | null; last_test: ProviderTestResult | null;
}
