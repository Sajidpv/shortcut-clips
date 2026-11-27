---
title: Shortcut Clips
emoji: 🎬
colorFrom: purple
colorTo: pink
sdk: docker
app_port: 7860
pinned: false
---

# Shortcut Clips

Turn a YouTube link into ready-to-post vertical Shorts, entirely on your own Mac.

Paste a link. Shortcut Clips downloads the video, transcribes it, asks an AI (or a built-in rule set) to find the best
moments, and gives you a grid of ranked clips. Open any clip in the editor to tweak captions, framing, music and
branding, then export a 9:16 MP4 with burned-in captions plus an SRT file, and a title, description, hashtags and tags
that are ready to paste.

Nothing is uploaded anywhere except, if you choose a cloud AI provider, the transcript text sent to that provider. The
video files, your edits and your exports stay on your machine.

![Clip suggestions](docs/screens/suggestions.png)

**New here? Start with [GETTING_STARTED.md](GETTING_STARTED.md)** (a step-by-step guide for non-developers), or just run:

```bash
./run.sh
```

(or double-click `Shortcut Clips.command`). That one command installs what is missing, starts the app and opens
http://localhost:3000.

## Features

**Clipping**
- Paste a `youtube.com/watch`, `youtu.be`, `/shorts` or `/live` link (videos up to 3 hours).
- Choose a clip length (15-30 s, 30-60 s, 60-90 s or auto = 20-60 s), how many clips (1-20) and the language.
- Live progress with two parallel bars (download and transcription), cancel and retry.
- Word-level transcription on the Apple GPU (mlx-whisper) with a CPU fallback (faster-whisper).
- Moment picking: ranked clips with a score, a reason, a title and hashtags. Clips snap to sentence boundaries and
  never come out shorter than the chosen minimum. Gameplay or music-heavy videos with little speech are picked by audio
  energy and scene changes.
- Re-pick a project with a different AI provider, length or count; exports you already made are kept.

**AI providers** (pick one per project, set a default in Settings)
- Basic (no AI), Ollama (local), Claude plan (Claude Code CLI, no API key), Claude API, OpenAI, Gemini.
- Per-provider status, model choice, key management and a "Test connection" button. See [AI providers](#ai-providers).

**Editor**
- Live preview that matches the render, transcript with click-to-seek, set in/out points and edit or hide words.
- Aspect ratios 9:16, 1:1, 4:5, 16:9; layouts: auto face tracking, centre crop, fit over blurred background, split
  screen for two speakers.
- Face tracking follows the active speaker with hard cuts when the speaker changes.
- Trim by transcript, remove silences and "um/uh" fillers, loudness normalisation, auto zoom punch-ins, progress bar.
- Previous/next clip switcher, per-section undo/redo/reset (reset always confirms), global undo/redo, duplicate and
  split clip, confirmation dialogs for every destructive action.
- Responsive layout for phone, tablet and desktop.

**Captions and brand**
- 8 caption templates (Bold Pop, Karaoke, Minimal, Boxed, Neon, Typewriter, Two Tone, Big Hook), animations
  (pop, karaoke, typewriter, bounce), font, size, colours, stroke, background box, position, words per line.
- Keyword highlighting, auto emoji, hook title overlay, text layers, emoji/image stickers.
- Handle with platform icon, logo, and saved brand kits that apply by default.
- Background music (3 generated loops included, upload your own) with fade and auto-ducking under speech.

**SEO pack** (per clip)
- 5 title styles (simple, hook, clickbait, question, number) each at most 70 characters with 2 hashtags, a 150-300 word
  description, 10 hashtags, 10 keywords. Grounded with YouTube autocomplete suggestions when reachable.
- Regenerate with any provider and tone; copy buttons for title, description, hashtags, tags or everything.

**Exports**
- 720p or 1080p MP4 (H.264 + AAC, hardware encoder on Apple Silicon), SRT download, batch export of many clips.
- Exports library with copy buttons for the title, description, hashtags and tags, plus single and bulk delete.

**Setup page**
- One checklist for everything the app depends on: ffmpeg, yt-dlp, speech model, face model, every AI provider, music.
- Download models with live progress, start Ollama, pull and delete Ollama models, update yt-dlp, test keys.

| Suggestions | Editor |
|---|---|
| ![Suggestions](docs/screens/suggestions.png) | ![Editor](docs/screens/editor.png) |
| **Settings (AI providers)** | **Setup checklist** |
| ![Settings](docs/screens/settings.png) | ![Setup](docs/screens/setup.png) |

## How it works

1. **Download** - yt-dlp fetches the audio first and the video in parallel (up to 1080p).
2. **Transcribe** - word-level timestamps with Whisper `small` (mlx on Apple Silicon, faster-whisper otherwise).
   Transcription starts as soon as the audio is down.
3. **Pick moments** - the transcript is cut into ~12 minute windows. The chosen provider returns candidate moments
   (start, end, score, reason, topic). Windows with almost no speech are scored by audio energy and scene changes
   instead. Candidates are snapped to sentence boundaries, expanded to the minimum length, merged when close, ranked
   and cut to the requested count.
4. **SEO** - one call per kept clip writes titles, description, hashtags and keywords from the clip's own transcript,
   with the video title and tags as context. Any failure falls back to the Basic generator for that clip.
5. **Edit** - an edit spec (JSON) describes everything about a clip. The web preview and the renderer both read it, so
   what you see is what you export.
6. **Render** - face detection (OpenCV YuNet) runs in a subprocess, text and stickers are drawn with Pillow into a
   transparent overlay track, and one ffmpeg command crops, composites, mixes music and encodes.

## Architecture

```mermaid
flowchart LR
  B[Browser] -->|http://localhost:3000| N[Next.js web app]
  N -->|/api/* proxy| W[FastAPI worker :8787]
  W --> DB[(SQLite data/app.db)]
  W --> FS[(data/ videos, renders, assets)]
  W --> YT[yt-dlp -> YouTube]
  W --> WH[Whisper: mlx or faster-whisper]
  W --> FF[ffmpeg + Pillow renderer]
  W --> FT[Face tracking subprocess: OpenCV YuNet]
  W --> LLM{AI provider}
  LLM --> OL[Ollama local]
  LLM --> CC[Claude Code CLI]
  LLM --> CL[Claude API]
  LLM --> OA[OpenAI API]
  LLM --> GE[Gemini API]
```

The worker runs one background thread for projects (download, transcribe, pick) and a pool of render threads
(`render_concurrency`, 1-3 by default), so exporting never blocks processing.

## Tech stack

| Layer | Technology |
|---|---|
| Web | Next.js 16 (App Router), React 19, Tailwind CSS 4, Zustand, lucide-react |
| API | Python 3.11+, FastAPI, uvicorn, SQLite (stdlib `sqlite3`) |
| Download | yt-dlp |
| Speech to text | mlx-whisper (Apple GPU), faster-whisper (CPU fallback) |
| Video | ffmpeg (libx264 / VideoToolbox), OpenCV YuNet face detection, Pillow overlays |
| AI | Ollama, Claude Code CLI, Anthropic / OpenAI / Google GenAI SDKs |
| Tests | pytest (worker), TypeScript + ESLint + Playwright (web) |

## Project layout

```
run.sh                  one command: set up and run everything (./run.sh --help)
Shortcut Clips.command  double-click launcher (opens Terminal and runs run.sh)
Makefile                make run | dev | stop | status | test | update
GETTING_STARTED.md      step-by-step guide for non-developers
worker/                 Python backend
  main.py               FastAPI app (REST + SSE)
  jobs.py               project and render queues
  settings.py db.py     settings, SQLite schema
  providers_api.py      provider status / config / tests
  setup_mgr.py          setup checklist and download tasks
  pipeline/             download, transcribe, pick, seo, providers, tracking, overlay, render ...
  templates/ fonts/ models/   caption templates, OFL fonts, YuNet face model
  tests/                pytest suite
web/                    Next.js frontend (app/, components/, lib/, e2e/)
docs/screens/           screenshots used in this README
replica/                design contract (CONTRACT.md), feature matrix, perf notes
data/                   created at runtime: app.db, projects/, renders/, assets/, thumbs/, logs/ (git-ignored)
```

## AI providers

| Provider | What it needs | Cost | Privacy |
|---|---|---|---|
| Basic (no AI) | nothing | free | fully local |
| Ollama (local) | [Ollama](https://ollama.com/download) + a model (default `qwen2.5:7b`, 4.7 GB) | free | fully local |
| Claude plan (Claude Code) | the Claude Code CLI signed in with your Claude account | counts toward your Claude plan limits | transcript sent to Anthropic |
| Claude API | `ANTHROPIC_API_KEY` | pay per use | transcript sent to Anthropic |
| OpenAI API | `OPENAI_API_KEY` (a ChatGPT Plus subscription does not include API access) | pay per use | transcript sent to OpenAI |
| Gemini API | `GEMINI_API_KEY` (free tier from Google AI Studio) | free tier / pay per use | transcript sent to Google |

Cloud providers only see text (transcript, video title, tags, description snippet), never the video. Add keys and test
them under Settings > AI providers (keys are written to `.env` and never shown again).

## Running it

```bash
./run.sh                 # production build, opens the browser
./run.sh --dev           # hot-reload web app (for development)
./run.sh --status        # what is running
./run.sh --stop          # stop it
./run.sh --update        # git pull + refresh dependencies
./run.sh --yes --no-open # unattended: answer yes to questions, don't open the browser
./run.sh --port-web 3100 --port-worker 8797   # other ports
```

Logs go to `data/logs/worker.log` and `data/logs/web.log`. `make run`, `make dev`, `make stop`, `make status`,
`make update` and `make test` do the same things.

A command-line pipeline is also available:

```bash
.venv/bin/python -m worker.cli "https://www.youtube.com/watch?v=jNQXAC9IVRw" --clips 3 --provider basic
.venv/bin/python -m worker.cli --repick <project_id> --provider claude_code
```

## Configuration

| Where | What |
|---|---|
| `.env` | `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GEMINI_API_KEY`, optional `OLLAMA_URL` (created from `.env.example`) |
| Settings page | default AI provider and per-provider model, Whisper model and engine (`auto`/`mlx`/`faster`), encoder (`auto`/`videotoolbox`/`x264`), render concurrency |
| Environment | `SC_DATA_DIR` moves the data folder; `WORKER_URL` is the worker address the web proxy uses (set by `--port-worker`) |

## Testing

```bash
make test        # pytest + tsc + eslint + Playwright e2e
.venv/bin/python -m pytest worker/tests -q    # backend only (135 tests)
```

The Playwright tests run the web app in mock mode, so they need no worker.

## Troubleshooting

| Problem | Fix |
|---|---|
| **"Ollama is running but the model qwen2.5:7b isn't downloaded"** | Open Setup (or Settings > Ollama) and press Download, or run `ollama pull qwen2.5:7b`. Or switch the project to Basic. |
| **Claude plan: "isn't signed in"** | Run `claude` once in Terminal and sign in, then press Test under Settings > AI providers. |
| **A YouTube download fails** (HTTP 403, "unable to extract") | YouTube changes often. Setup > yt-dlp > Update, or `.venv/bin/pip install -U yt-dlp`, then retry. |
| **"Port 3000 / 8787 is busy"** | `./run.sh --stop` if it is an earlier Shortcut Clips; otherwise choose other ports with `--port-web` / `--port-worker`. |
| **The first run is slow** | It installs Python and Node packages (a few minutes) and downloads the speech model (about 0.5 GB) once. Later runs start in seconds. |
| **macOS blocks `Shortcut Clips.command`** ("cannot be opened") | Right-click the file, choose Open, then Open again. Or run `xattr -d com.apple.quarantine "Shortcut Clips.command"`. |
| **Ollama analysis takes minutes** | A 7B model on a laptop writes about 20-30 tokens/s. Use `qwen2.5:3b`, the Claude plan, or Basic for long videos. |
| **The page shows an error or can't reach the worker** | `./run.sh --status`, then look at `data/logs/worker.log` and `data/logs/web.log`. Restart with `./run.sh --stop && ./run.sh`. |
| **No hardware encoder / odd export** | Settings > Encoder > x264 (slower but universal). |

## Limitations

- Built for personal use on a Mac (Apple Silicon is fastest; Intel and Linux work but are untested and slower).
- YouTube links only. Videos longer than 3 hours are rejected.
- Only clip content you have the rights to use, and follow YouTube's terms and the original creator's licence.
- There is no auto-posting: you download the MP4 and post it yourself.
- AI-generated titles and descriptions are suggestions; read them before you publish.

## Development notes

The API contract between the web app and the worker lives in [`replica/CONTRACT.md`](replica/CONTRACT.md).
Performance numbers are in [`replica/perf.md`](replica/perf.md).
