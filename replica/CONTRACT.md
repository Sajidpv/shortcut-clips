# Shortcut Clips — build contract (source of truth for worker + web)

Local-only app. No auth, no billing. Worker = Python FastAPI on **127.0.0.1:8787**. Web = Next.js 15 on **localhost:3000**; `next.config` rewrites `/api/:path*` → `http://127.0.0.1:8787/:path*`. All JSON, snake_case.

## Environment
- Repo root: `~/Documents/shortcut-clips`. Python venv at `.venv/` (already has yt-dlp, faster-whisper, fastapi, uvicorn, anthropic, opencv-python-headless, pillow, numpy, python-multipart, httpx, pytest). Run with `.venv/bin/python`.
- **ffmpeg 8.1 has NO `subtitles`/`ass`/`drawtext` filters.** Every text/image overlay (captions, handle, logo, text layers, hook title, emoji/stickers) is drawn with **Pillow** into a transparent overlay track (PNG frames per state change → concat demuxer → `.mov` with `png` codec, alpha) and composited with `overlay`. Progress bar = `color` source + `overlay` with x expression. Available: overlay, boxblur, zoompan, amix, sidechaincompress, loudnorm, crop, scale, pad.
- Fonts: `worker/fonts/` (OFL fonts downloaded from github.com/google/fonts: Montserrat ExtraBold, Bebas Neue, Anton, Poppins Bold, Inter Bold, Permanent Marker) with fallback `/System/Library/Fonts/Supplemental/Impact.ttf`, `Arial Black.ttf`. Emoji: `/System/Library/Fonts/Apple Color Emoji.ttc` (Pillow, size 160 then resize, `embedded_color=True`).
- Secrets in `.env` (`ANTHROPIC_API_KEY`, optional `OLLAMA_URL` default `http://127.0.0.1:11434`). Never return keys from the API; `GET /settings` returns `anthropic_key_set: bool` only.
- Data: `data/app.db` (SQLite), `data/projects/<id>/source.mp4`, `audio.wav`, `transcript.json`, `data/renders/<render_id>.mp4|.srt`, `data/assets/<kind>/<file>`. `data/` is gitignored.

## Coordinates
All positions in the edit spec are **normalised 0..1 of the output frame** (x,y = centre of the element). Font sizes are **fraction of output height** (e.g. 0.055). This lets the web preview (CSS, any size) match the render exactly.

## Edit spec (`clips.edit_spec`, JSON)
```json
{
  "start": 123.4, "end": 168.9,
  "aspect": "9:16",                      // 9:16 | 1:1 | 4:5 | 16:9
  "layout": {"mode": "auto_face",         // auto_face | center | fit_blur | split
             "bg_color": "#000000", "zoom": 1.0},
  "captions": {
    "enabled": true, "template_id": "bold_pop",
    "font": "Montserrat-ExtraBold", "size": 0.06, "color": "#FFFFFF",
    "highlight_color": "#FFE600", "stroke_color": "#000000", "stroke_width": 0.006,
    "bg_box": false, "bg_color": "#000000AA",
    "uppercase": true, "words_per_line": 3, "x": 0.5, "y": 0.72,
    "animation": "pop",                   // none | pop | karaoke | typewriter | bounce
    "auto_emoji": false, "keyword_highlight": true,
    "word_edits": {"17": "AMAZING"}       // index in clip word list -> replacement ("" = hide)
  },
  "hook": {"enabled": true, "text": "He didn't expect this...", "duration": 3.0,
           "style": "bar", "y": 0.12, "font": "Anton", "size": 0.05,
           "color": "#000000", "bg_color": "#FFFFFF"},
  "handle": {"enabled": true, "text": "@myhandle", "platform": "youtube", // youtube|tiktok|instagram|x|none
             "x": 0.5, "y": 0.92, "opacity": 0.85, "size": 0.03, "color": "#FFFFFF",
             "logo_asset_id": null},
  "texts": [{"id": "t1", "text": "PART 1", "font": "Bebas-Neue", "size": 0.07,
             "color": "#FFFFFF", "bg_color": "#E11D48", "x": 0.5, "y": 0.3,
             "start": 0.0, "end": 2.5, "animation": "pop"}],   // times relative to clip start
  "stickers": [{"id": "s1", "emoji": "🔥", "asset_id": null, "x": 0.8, "y": 0.2,
                "size": 0.1, "start": 1.0, "end": 3.0}],
  "music": {"enabled": false, "asset_id": null, "volume": 0.15, "duck": true,
            "fade_in": 1.0, "fade_out": 1.5, "offset": 0.0},
  "effects": {"progress_bar": false, "progress_color": "#FFE600", "auto_zoom": false},
  "audio": {"remove_silence": false, "remove_fillers": false, "normalize": true},
  "broll": [],                             // [{asset_id, start, end}] could-have
  "export": {"resolution": "1080p"}        // 720p | 1080p  (9:16 1080p = 1080x1920)
}
```
`GET /clips/:id` returns the merged spec (defaults + template + brand kit + saved edits). Unknown keys preserved.

## Caption templates — `GET /templates` → `[{id, name, preview_text, spec}]`
`spec` is a partial `captions` object. Ship 8: `bold_pop`, `karaoke`, `minimal`, `boxed`, `neon`, `typewriter`, `two_tone`, `big_hook` (also turns hook bar on). Original designs only.

## REST API
| method | path | body / result |
|---|---|---|
| GET | `/health` | `{ok, ffmpeg, whisper_models, ollama_up, anthropic_key_set}` |
| POST | `/projects` | `{url, clip_length: "15-30"\|"30-60"\|"60-90"\|"auto", max_clips: 1..20, language: "auto"\|"en"\|..., ai_provider?: "claude"\|"ollama"}` → project |
| GET | `/projects` | list, newest first |
| GET | `/projects/:id` | `{id, youtube_url, title, thumbnail_url, duration_s, status, step, progress (0..1), error, created_at, clip_count}` status: `queued\|downloading\|transcribing\|analyzing\|ready\|error\|cancelled` |
| GET | `/projects/:id/events` | SSE `data: <project json>` on every change, ends when ready/error |
| POST | `/projects/:id/cancel`, `/projects/:id/retry` | project |
| DELETE | `/projects/:id` | `{ok}` |
| GET | `/projects/:id/transcript` | `{language, words:[{i,w,s,e}]}` (absolute seconds) |
| GET | `/projects/:id/clips` | `[{id, project_id, start_s, end_s, title, hook, score, reason, hashtags:[...], description, thumbnail_url}]` sorted by score desc |
| GET/PATCH | `/clips/:id` | clip + `edit_spec`; PATCH body `{edit_spec?, title?, hook?}` (deep-merge edit_spec) |
| POST | `/clips/:id/duplicate` | new clip |
| POST | `/clips/:id/render` | `{edit_spec?}` → render `{id, clip_id, status: queued\|rendering\|done\|error, progress, output_url, srt_url, error, created_at}` |
| POST | `/renders/batch` | `{clip_ids:[...], template_id?, brand_kit_id?}` → renders[] |
| GET | `/renders` / `/renders/:id` | render(s) incl. clip title, hashtags, description |
| GET | `/renders/:id/events` | SSE progress |
| GET | `/media/projects/:id/source.mp4`, `/media/renders/:file`, `/media/assets/...`, `/media/thumbs/...` | files with HTTP Range support |
| GET/POST/PATCH/DELETE | `/brand-kits[/:id]` | `{id, name, handle, platform, logo_asset_id, fonts, colors, defaults (partial edit_spec), is_default}` |
| GET | `/assets?kind=music\|logo\|broll\|sticker\|sfx` | `[{id, kind, name, url, duration_s, license_note}]` |
| POST | `/assets` | multipart `file`, `kind` |
| DELETE | `/assets/:id` | |
| GET/PUT | `/settings` | `{ai_provider, claude_model ("claude-sonnet-5-5"), ollama_model ("qwen2.5:7b"), whisper_model ("small"), default_template, default_brand_kit_id, anthropic_key_set}`; PUT may include `anthropic_api_key` (written to .env) |

Errors: `{detail: "human message"}` with 4xx/5xx. Validation: URL must be youtube.com/watch, youtu.be, youtube.com/shorts or /live; video > 3 h rejected with clear message.

## Moment picker
Input: transcript segmented into sentences with timestamps. Output JSON list `{start, end, title (≤60 chars), hook (≤80, first-3s overlay), score 0-100, reason, hashtags[3-6], description}`. Snap boundaries to sentence start/end, enforce length range, no overlap > 30%, sort desc. Claude via Anthropic SDK tool-use (forced tool) model from settings; Ollama via `/api/chat` with `format` JSON schema. Score blended 85% LLM + 15% audio-energy heuristic. Long transcripts: chunk ~12 min windows with overlap, then merge/rerank.

## Screens (web)
S01 `/` home (paste link, options, recent projects) · S02 `/projects/[id]` processing → becomes S03 suggestions grid when ready · S04 `/clips/[id]` editor · S05 `/exports` · S06 `/settings` · S07 `/brand` brand kits · S08 `/library` media library.
Editor left tabs: Captions · Brand · Music · Text · Stickers · Layout · Effects · Audio · Trim. Centre live preview (HTML5 video of source with CSS crop + overlay layers, draggable). Right: transcript (click word = set in/out, double-click = edit word). Top: title, Save, Export.

## SEO pack (added by user request)
Every clip gets an AI-generated `seo` object, created in the same LLM call as the moment picker and regenerable on demand:
```json
"seo": {
  "titles": [                                   // 5 options, user picks one -> clip.title
    {"style": "simple",    "text": "He Quit His Job For This #shorts #money"},
    {"style": "hook",      "text": "..."},
    {"style": "clickbait", "text": "..."},
    {"style": "question",  "text": "..."},
    {"style": "number",    "text": "..."}
  ],                                            // each ≤ 70 chars INCLUDING exactly 2 trending hashtags at the end
  "selected_title": 0,
  "description": "150–300 words: hook first line, keyword-rich summary, 2–3 short paragraphs, call to action (like/subscribe/comment question), then the hashtag line. Natural language, no keyword stuffing.",
  "hashtags": ["#..."],                         // exactly 10, popular + niche mix, lowercase, no spaces
  "keywords": ["..."],                          // exactly 10 YouTube tags / search keywords, long-tail included
  "trend_sources": ["youtube autocomplete: ..."] // what grounded the keywords
}
```
Trending grounding: from the clip's topic, take 2–3 seed phrases and query YouTube search autocomplete (`https://suggestqueries.google.com/complete/search?client=firefox&ds=yt&q=<seed>`, at most 3 requests per clip, 1 s apart, cached 24 h in SQLite). Feed the suggestions to the LLM as "currently searched phrases" so keywords, hashtags and titles prefer them. If the request fails, generate without it and leave `trend_sources` empty.

API additions:
- `GET /clips/:id` and `GET /projects/:id/clips` include `seo`.
- `POST /clips/:id/seo` body `{tone?: "neutral"|"hype"|"funny"|"educational", language?}` → regenerates and returns `seo`.
- `PATCH /clips/:id` accepts `seo` (user edits) and `selected_title`.
- Renders include the clip's `seo` so Exports can copy it.

Web:
- Editor gets a **SEO** tab (and a compact SEO card on each suggestion card in S03): 5 title options as radio cards with style label and character counter (red > 70), a "Regenerate" button with tone select, editable description with word count, 10 hashtag chips and 10 keyword chips (removable, addable, counters), **Copy title / Copy description / Copy hashtags / Copy tags / Copy all** buttons.
- Exports (S05) show the selected title, description, hashtags and keywords with the same copy buttons, plus "Download .txt" (title, description, hashtags, tags).

## Worker deviations
- All `*_url` fields (thumbnail_url, output_url, srt_url, asset url) are returned as worker-root paths like `/media/renders/<id>.mp4`; the web must prefix `/api` (the rewrite) when using them in the browser.
- `GET /templates` items may carry an extra top-level `hook` object (big_hook turns the hook bar on); `spec` stays a pure partial `captions` object.
- Switching `captions.template_id` via PATCH resets the saved caption keys the new template defines (so the template actually applies); `word_edits` in a PATCH replaces the whole map. `start`/`end` live in clip columns (`start_s`/`end_s`); PATCH `edit_spec.start|end` updates them.
- `POST /projects` returns 400 up front when the chosen provider is unusable (no `ANTHROPIC_API_KEY`, Ollama not running). Provider `heuristic` exists only in `python -m worker.cli --provider heuristic` (fallback, not in Settings).
- Renders also include `clip_title`, `hashtags`, `description`, `thumbnail_url`, `seo`.
- SEO: `seo` is stored per clip; PATCH `seo` is re-normalised (5 titles, 2 trailing hashtags, <=70 chars, 10 hashtags, 10 keywords, 150-300 word description); `selected_title` also sets `clip.title`. Autocomplete cache is table `seo_cache` (24 h).
- Face detection uses OpenCV Haar cascade (frontal faces only) in a subprocess; sampled every 0.5 s.
- Video encode uses libx264 (VideoToolbox not used: no CRF control).

## Web requests
- `PATCH /clips/:id`: arrays (`texts`, `stickers`, `seo.*`) must REPLACE, objects deep-merge. The web never needs to delete keys (a reverted `word_edits` entry is written back as the original word).
- `GET /fonts` (optional): `["Montserrat-ExtraBold", ...]` or `[{id,name}]`. Web falls back to the six bundled font ids on 404.
- Text layer `animation` values the web emits: `none|pop|fade|slide|bounce|typewriter`. Template `spec` may carry `hook_enabled: true` or a partial `hook` object (web turns the hook bar on).
- Render `title` should be the clip's selected SEO title; renders must include `seo`.
- Web-only route `/projects` lists projects (no API change).
- AI providers: `ai_provider` is `claude | ollama | basic` ("Basic (no AI)": audio energy + hook-word picker, topic-phrase keyword extraction, template SEO titles/description, autocomplete grounding when reachable). POST /projects and PUT /settings accept `basic`. `GET /health` adds `providers_available` (always includes `basic`; `claude` if a key is set; `ollama` if reachable). Unset `ai_provider` defaults to claude if key set, else ollama if up, else basic. CLI alias `--provider heuristic` = basic.

## Face tracking (worker)
- Detector: OpenCV YuNet (`worker/models/face_detection_yunet_2023mar.onnx`), sampled every 0.25 s in a subprocess (`python -m worker.pipeline.facetrack`). Fallback when the model is missing: Haar frontal + profile (+ mirrored); note OpenCV 5.x (current venv) has no cascade classifier, so the fallback then returns no faces (centre crop). Tiny detections (audience) are ignored (< 20 % of the largest face, min 2.5 % of frame width).
- Tracks are associated by IoU/centre distance (1-3 people). The active speaker is the largest stable face biased by lower-face motion energy, with >= 1.5 s hysteresis; speaker changes are hard cuts, gaps up to 2 s hold the last position. `split`: top and bottom are the two most present tracks, each with its own crop; with one track the top is the face and the bottom the wide shot (fit over blur); with none, static left/right crops.
- `GET /clips/:id/croppath` -> `{fps_sample, source_w, source_h, mode, tracks, detector, path: [{t,x,y,w,h}], split?: {top: [...], bottom: [...], bottom_fit: bool}}`. Source pixels, `t` relative to clip start; `x,y,w,h` is the crop rectangle in the source frame (hard cuts show as large jumps between consecutive samples; linearly interpolate between samples otherwise). `fit_blur` and `center` return a static rectangle. Computed lazily (runs face detection, a few seconds the first time) and cached in `data/projects/<id>/crop_<clip>.json` (invalidated by layout mode/zoom/aspect/start/end changes); face samples cached in `faces_<clip>_<start>_<end>.json` and reused by renders.

## Setup & dependency management (user request: "if not downloaded, add download option in UI, handle all")
Every dependency the app needs can be checked and fixed from the UI. No terminal required.

### Worker: `GET /setup` → readiness checklist
```json
{"items": [
  {"id":"ffmpeg","label":"Video engine (ffmpeg)","status":"ok|missing|error","detail":"8.1.1","actions":[]},
  {"id":"ytdlp","label":"YouTube downloader","status":"ok|outdated","detail":"2026.11.10","actions":["update"]},
  {"id":"whisper","label":"Speech-to-text model","status":"ok|missing|downloading","detail":"small (mlx)","actions":["download"],"progress":0.4},
  {"id":"face_model","label":"Face detection model","status":"ok|missing","actions":["download"]},
  {"id":"claude","label":"Claude API","status":"ok|missing|invalid","detail":"key set","actions":["set_key","test"]},
  {"id":"ollama","label":"Ollama (local AI)","status":"ok|not_installed|not_running|model_missing|downloading","detail":"qwen2.5:7b","actions":["install_help","start","pull"],"progress":0.0},
  {"id":"music","label":"Bundled music","status":"ok|missing","actions":["generate"]}
], "ready_providers": ["basic","ollama"], "can_start": true}
```
`can_start` is true when ffmpeg is ok and at least one provider is ready. The Whisper model can download on first use, and its status says so.

### Worker: actions (all long-running ones are background tasks with progress)
| method | path | body | notes |
|---|---|---|---|
| POST | `/setup/tasks` | `{kind:"ollama_pull", model}` / `{kind:"whisper_download", model, engine}` / `{kind:"ytdlp_update"}` / `{kind:"face_model_download"}` / `{kind:"music_generate"}` | → task `{id, kind, target, status: running\|done\|error\|cancelled, progress 0..1, detail ("1.2 GB of 4.7 GB · 18 MB/s · 3:10 left"), error}`; one task per kind+target at a time (repeat POST returns the running one) |
| GET | `/setup/tasks` / `/setup/tasks/:id` | | list / one |
| GET | `/setup/tasks/:id/events` | | SSE progress |
| POST | `/setup/tasks/:id/cancel` | | |
| POST | `/setup/ollama/start` | | if installed and not running: `open -a Ollama` if the app exists, else spawn `ollama serve` detached; wait up to 10 s for it to come up |
| GET | `/setup/ollama/models` | | `{installed:[{name,size_bytes,modified}], recommended:[{name:"qwen2.5:3b",size_gb:1.9,ram_gb:8,note:"fast, lighter quality"},{name:"qwen2.5:7b",size_gb:4.7,ram_gb:16,note:"recommended"},{name:"llama3.1:8b",size_gb:4.9,ram_gb:16},{name:"qwen2.5:14b",size_gb:9.0,ram_gb:32,note:"best quality, slower"}], system_ram_gb}` |
| DELETE | `/setup/ollama/models/:name` | | remove a model (Ollama `/api/delete`) |
| GET | `/setup/whisper/models` | | `[{name, engine, size_mb, downloaded}]` |
| POST | `/setup/claude/test` | `{api_key?}` | does a tiny real request; returns `{ok, model, error}`; when the key is valid it saves the key into .env |

- Ollama pulls use Ollama's streaming `/api/pull` (`completed`/`total` per layer → overall progress).
- Whisper downloads use huggingface_hub `snapshot_download` with a tqdm progress hook.
- The yt-dlp update runs `.venv/bin/pip install -U yt-dlp` and reports the new version.
- Ollama not installed: there is **no auto-install**. `install_help` returns `{brew: "brew install ollama", url: "https://ollama.com/download"}`. The UI shows both, plus a "Check again" button.
- `POST /projects` returns 400 with `error_code` (`provider_not_ready`, `model_missing`, …) and a `fix` hint pointing at the setup item id.

### Web
- **Setup page `/setup`** (sidebar item with a red dot when anything blocking is missing): the checklist with status icons. Every item has its actions as buttons (Download / Update / Start / Test key). Downloads show live progress bars with size, speed and ETA, and a Cancel button.
- **Ollama card:** the recommended models list with size, RAM need (greyed out with a warning if the system RAM is lower) and Download buttons; installed models with Use / Delete buttons; and the current model highlighted.
- **Home:** if `can_start` is false, a banner says "Finish setup to start" and links to /setup. If the selected provider isn't ready, it shows an inline fix ("Download qwen2.5:7b (4.7 GB)" button, which starts the pull right there with a progress bar), or a suggestion to switch to Basic.
- **Processing error:** if `error_code` points at a setup item, show its fix button inline, plus "Retry with …".
- **Settings:** the Whisper model select shows a downloaded ✓ or a Download button. The Claude key field has "Test & save".
- **First run:** if any blocking item is missing, open /setup automatically once.

### Worker deviations: performance, Ollama preflight, setup (worker side)
- **Settings** (`GET/PUT /settings`): new `whisper_engine` ("auto"|"mlx"|"faster"), `encoder` ("auto"|"videotoolbox"|"x264"), `render_concurrency` (1-8, default `max(1, min(3, cpu//4))`, applied live). `whisper_model` accepts `tiny base small medium large-v3 turbo ...`; the same name maps to both engines (mlx repos `mlx-community/whisper-*-mlx`). `GET /health` adds `whisper_engines_available` (`["mlx","faster"]`), `encoders_available` (`["x264","videotoolbox"]`), `ollama_models`, `ollama_model_ready`; `providers_available` only lists `ollama` when the server is up AND the configured model is installed (exact, `:latest` or name-prefix match). mlx falls back to faster-whisper automatically; VideoToolbox falls back to libx264 if the encode errors.
- **Errors**: `POST /projects` and `POST /projects/:id/retry` 400s carry `error_code` (`provider_not_ready`, `model_missing`) and `fix: {item, action, model?, installed?}`. Projects expose `error_code`; `"provider_failed"` when the picker/LLM step fails (offer "Retry with Basic").
- `POST /projects/:id/retry` accepts optional `{ai_provider: "claude"|"ollama"|"basic"}`; it reuses source.mp4, audio.wav and transcript.json.
- **Progress**: `step` text during download is e.g. `Downloading video: 412 MB of 936 MB · 7.8 MB/s · 1:10 left`, `Downloading audio: ...`, `Transcribing (small, mlx) · video 41 MB of 67 MB ...`, `Merging audio and video…`. Audio downloads first and transcription starts while the video is still downloading. DB writes are throttled to ~2/s.
- **Sparse speech** (fewer than 40 words per requested clip, e.g. gameplay): no LLM call; clips are picked by audio energy (60 %) + scene-change density (40 %) over a time grid, SEO from the basic templates, `reason` says why.
- **Setup**: `GET /setup`, `POST/GET /setup/tasks[/:id[/events|/cancel]]`, `POST /setup/ollama/start`, `GET /setup/ollama/models`, `DELETE /setup/ollama/models/:name`, `GET /setup/whisper/models`, `POST /setup/claude/test` as specified above. Checklist items may also carry `install_help` (`{brew, url}`), `progress`, `task_id`, `task_detail`. Task `detail` strings: `1.2 GB of 4.7 GB · 18 MB/s · 3:10 left`. A valid key tested with `api_key` is saved to `.env`. Ollama is never auto-installed.

## Round 5 (user request): confirmations, export delete, clip switcher, more AI providers, responsive

### 1. Confirmations everywhere (web)
One reusable `ConfirmDialog` component: an accessible modal with focus trap, Esc to cancel, Enter to confirm, a destructive style for deletes, and an optional summary list of what will happen.
- **Always confirm** (cannot be skipped): delete project, delete clip, delete render, bulk delete renders, delete asset, delete brand kit, delete Ollama or Whisper model, cancel processing, cancel a setup download, and retry or re-pick a project (it replaces its clips; the dialog says how many clips will be replaced and that edits to them are lost).
- **Confirm with a "Don't ask again" checkbox** (stored in localStorage; Settings has a "Reset confirmations" button): start export (summary: aspect, layout, template, resolution, music on/off, est. duration), batch export N clips, regenerate SEO (it overwrites the edited title, description and tags), apply a template or brand kit (it overwrites caption/brand settings), split a clip, change the AI provider default, update yt-dlp, and leaving the editor with unsaved changes (also a `beforeunload` guard).
- Undo stays available in the editor, so small edits never prompt.

### 2. Exports: delete (worker + web)
- `DELETE /renders/:id` removes the MP4, SRT and thumbnail files plus the DB row. It returns 409 while the render is in progress, unless `?force=1`, which cancels the render first.
- `POST /renders/delete` takes `{ids:[...]}` for bulk delete and returns `{deleted:[...], failed:[{id,reason}]}`.
- Web: a delete (trash) button on each export card, checkboxes plus "Select all" and a sticky bulk bar ("Delete N" / "Download N"). It confirms every time, and an "Undo" toast is not required, because deletion is final and the dialog says so.
- Also add a delete action for projects (on the Projects list and the project page) and for single clips (on suggestion cards), using the existing `DELETE /projects/:id` and a new `DELETE /clips/:id`.

### 3. Editor: switch clip within the project (web)
- Top bar: "‹ Prev" / "Next ›" buttons and a clip picker dropdown listing every clip in the project, with thumbnail, rank, score, duration and title. The current clip is highlighted.
- Keyboard: `[` and `]` go to the previous and next clip.
- Switching flushes any pending autosave first, then navigates. If a save is still failing, it confirms.
- Mobile: the picker becomes a bottom sheet.

### 4. AI providers (worker + web)
`ai_provider` ∈ `basic | ollama | claude_api | claude_code | openai | gemini`. The value `claude` stays as an alias for `claude_api`.
| id | label | auth | notes |
|---|---|---|---|
| `claude_code` | Claude (your Claude plan, no API key) | the local Claude Code CLI login | Runs `claude -p "<prompt>" --output-format json` (add `--model sonnet` if supported) as a subprocess, with the JSON schema in the prompt; parse and validate, then retry once on bad JSON. It finds the binary in PATH, `~/.claude/local/claude`, `/opt/homebrew/bin/claude`, or the newest `~/.vscode/extensions/anthropic.claude-code-*/resources/native-binary/claude`. Timeout 240 s. Usage counts toward the user's Claude plan limits, and the Settings label says so. Setup item `claude_code`: `ok` (show version + "signed in" if a trivial `claude -p "reply OK"` works) / `not_installed` (show the install command `npm install -g @anthropic-ai/claude-code` + a docs link) / `not_signed_in` (tell the user to run `claude` once in Terminal to sign in). Never pass API keys through env to it. Run it with cwd = a temp dir and `--max-turns 1`, with tools off if the flag exists (`--allowedTools ""` or equivalent; check `claude --help`). |
| `claude_api` | Claude API | `ANTHROPIC_API_KEY` | existing |
| `openai` | ChatGPT / OpenAI API | `OPENAI_API_KEY` | `openai` Python SDK, Chat Completions with `response_format` json_schema. Default model `gpt-4.1-mini`, configurable. The label notes that a ChatGPT Plus subscription doesn't include API access. |
| `gemini` | Google Gemini API | `GEMINI_API_KEY` | `google-genai` SDK, JSON response schema. Default model `gemini-2.5-flash`, configurable. The label notes that a free key is available from Google AI Studio. |
| `ollama` | Local (Ollama) | none | existing |
| `basic` | Basic (no AI) | none | existing |
- Settings stores `<provider>_model` for each provider. Keys are written to `.env` only, and `GET /settings` returns only `<provider>_key_set`.
- `POST /setup/<provider>/test` (e.g. `/setup/openai/test`) takes `{api_key?}`, does a tiny real request, and saves the key if it works. `/setup/claude/test` stays.
- Each provider gets a setup item in `GET /setup` and an entry in `/health` `providers_available`.
- One provider interface (`pick(chunks, ctx)`, `seo(clip_ctx)`) shared by all providers, with streaming progress where the SDK supports it and token/elapsed progress otherwise.
- Web: the provider select (home + Settings) becomes a dropdown/grid of cards. Each card shows status (Ready / Needs key / Not installed), a short note ("uses your Claude plan", "free tier", "paid API", "runs on this Mac"), and an inline "Add key" / "Test" / "How to install" button.

### 5. Responsive (web)
Breakpoints: phone < 640 px, tablet 640–1024 px, desktop > 1024 px. Test viewports: 390×844, 768×1024 and 1024×768.
- **Sidebar:** a slide-in drawer with a hamburger menu on phone; an icon-only rail on tablet; full width on desktop.
- **Home:** a stacked form on phone, with the options in a 2×2 grid.
- **Suggestions grid:** 1 column on phone, 2–3 on tablet. The sticky bulk bar sits at the bottom with safe-area padding.
- **Editor:**
  - On phone: the preview sits on top (sticky, max 55vh) and the tool tabs become a horizontally scrollable icon bar under it, with the panel below. The transcript moves into a "Transcript" tab, and Export goes in the top bar.
  - On tablet: two columns (tools | preview), with the transcript as a toggleable drawer.
  - Drag-to-position must work with touch (pointer events, `touch-action: none` on draggable layers), and trim handles must have large touch targets.
- **Exports, Setup, Settings, Library and Brand:** single column on phone, with tables turned into cards.
- **Dialogs** become full-width bottom sheets on phone.
- **No horizontal page scroll** at any test viewport. Tap targets are at least 44 px.

### Worker deviations: live progress (project JSON)
- Project JSON adds `tasks: [{id: "download"|"transcribe", label, progress 0..1, detail}]` (the two parallel jobs, for two bars), `elapsed_s` and `eta_s` (null when unknown). Overall `progress` is a monotonic weighted blend: download 25 %, transcribe 35 %, analyze 25 %, SEO 13 %, thumbnails 2 %.
- `/projects/:id/events` sends an event at least once per second (heartbeat with fresh `elapsed_s`/`eta_s`); DB progress writes are throttled to 4/s. Transcription progress is interpolated between real checkpoints; Ollama/Claude calls are streamed so the step text shows e.g. `Scanning part 1 of 2 · 312 tokens · 24 tok/s`.
- `clip.title` never contains hashtags; number titles are rewritten (`5: The Most X` -> `5 Most X`); existing clips are repaired on startup.

## Round 6 (user request): per-provider settings, provider status/testing, switch provider per project

### Worker
- `GET /providers` → `[{id, label, note, status: ready|needs_key|not_installed|not_running|model_missing|error|untested, detail, needs_key: bool, key_set: bool, model, models_suggested: [..], installed_models?: [..] (ollama), version? (claude_code), last_test: {ok, at, latency_ms, model, error, sample} | null}]`
- `GET /providers/:id` → the same object for one provider, plus its full config.
- `PUT /providers/:id` takes `{model?, api_key?, options?}` and saves only that provider's config. An empty `api_key` is ignored; use `DELETE /providers/:id/key` to remove a key.
- `POST /providers/:id/test` → `{ok, latency_ms, model, sample, error}`. It runs a tiny real request through the provider's actual interface (a mini pick over a 3-sentence fixture transcript) and stores the result as `last_test`. A test that fails sets status to `error`, with a readable message (invalid key, quota, model not found, not signed in, timeout).
- `PUT /settings {ai_provider}` stays as the default provider.
- `POST /projects/:id/repick {ai_provider, clip_length?, max_clips?}` re-runs picking and SEO on the existing transcript. This replaces the project's clips; renders that already exist are kept.
- `POST /clips/:id/seo {ai_provider?, tone?}` regenerates SEO with any provider.
- Remove `<provider>_*` keys from the generic settings payload once the web is moved to /providers; keep them readable for one release.

### Web
- **Settings: AI section.**
  - A grid of provider cards shows name, short note and live status badge (Ready / Needs key / Not installed / Not running / Model missing / Error / Untested), plus the last test result ("Tested 2 min ago · 1.2 s"), and a "Default" marker on the default provider.
  - **Selecting a card shows ONLY that provider's settings panel** under the grid:
    - **model:** a select of suggested or installed models plus "Custom…"
    - **API key** (if needed): masked, with Set / Replace / Remove
    - **provider-specific extras:**
      - Ollama: an installed models list and a pull button
      - Claude plan: detected version, sign-in status and help text
      - Basic: "No settings"
    - a **Test connection** button with a spinner and the result (ok with latency and sample, or the error message)
    - **Make default** (confirm)
  - Nothing from other providers is shown in that panel. Remove the duplicate Anthropic key field and the separate per-provider model inputs.
  - The Health card lists every provider's status.
- **New clip (home):** the provider picker shows every provider with its status, the selected provider's model as a small select, and "Test" inline. Not-ready providers are disabled with a reason and a "Set up" link to Settings (focused on that provider: `/settings?provider=gemini`).
- **Project page (suggestions):** the header gets a "Clips picked by: <provider> · <model>" chip and a **"Re-pick with…"** menu listing the ready providers, plus clip length and count. It asks for confirmation ("Replaces N clips; edits to them are lost; exports are kept") and then shows live progress the same way as processing.
- **Editor SEO tab:** a provider select next to Tone for Regenerate.
- The project JSON includes `ai_provider` and `ai_model` used (worker: store these on the project at pick time).

### Round 6b (user request): undo and reset for each editor section
- **Sections:** Captions, Brand, Music, Text, Stickers, Layout, Effects, Audio, Trim and SEO. Each maps to its edit_spec subtree(s): captions; handle (+ hook); music; texts; stickers; layout + aspect; effects; audio; start/end; seo + title/hook.
- **Panel header:** each panel header gets **↶ Undo** and **⟲ Reset** buttons.
  - **Undo** reverts only the most recent change made in that section (section-scoped history; the global undo/redo stays). It's disabled when the section has no history.
  - **Reset** restores the section to its defaults. It always asks for confirmation and names the section ("Reset captions to the Bold Pop template defaults?"), and it can itself be undone with that section's Undo and the global Undo.
- **What reset means per section:**
  - Captions: the current template's defaults, with word edits cleared.
  - Brand and Music: the default brand kit, or the app defaults if there's none.
  - Text and Stickers: remove all layers.
  - Layout and Effects: the app defaults.
  - Audio: the app defaults.
  - Trim: the AI's original start and end.
  - SEO: the AI's original seo pack and selected title.
- A small dot on a section tab shows that it differs from its defaults. There's also a "Reset all" in the editor's ⋯ menu (confirm).
- **Worker:** clips keep `original: {start_s, end_s, title, hook, seo}`, captured at pick time and on repick. Existing clips get it backfilled from their current values on startup. `GET /clips/:id` returns it. `GET /defaults?clip_id=` returns the default edit_spec for that clip (app defaults + template + default brand kit), so the web knows what "reset" means without guessing.
- **Per-section Redo (user request):**
  - Each panel header has ↶ Undo, ↷ Redo and ⟲ Reset.
  - Redo re-applies the last change that section's Undo reverted. A new edit in that section clears its redo stack.
  - A Reset counts as one undoable step, so Undo brings the pre-reset state back and Redo re-applies the reset.
  - Keyboard: when focus is inside a panel, ⌘Z / ⇧⌘Z act on that section; outside panels they act globally.
  - Reset **always** shows a confirmation dialog. It can't be skipped, and there's no "don't ask again" option for it.
