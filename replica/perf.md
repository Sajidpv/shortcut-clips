# Performance: before / after

Benchmark: TED project 64f6bb238ede (14 min, 1280x720), M4 Mac. Render = clip 3fe1cde310a6 (44 s), split layout + captions +
music + progress bar, 1080x1920. Numbers are wall-clock seconds. The machine was shared with Ollama, Chrome and Spotlight
indexing during parts of the run (load average up to 25), so absolute values are noisy; the stage ratios are what matter.

| Stage | Before | After | Change |
|---|---|---|---|
| Download (video + audio) | 9.1 | 8.2 / 8.3 | network-bound, `concurrent_fragment_downloads: 8` |
| Transcription, whisper small | 109.8 (faster-whisper int8 CPU, 2252 words) | 42.5 (mlx-whisper GPU, 2257 words) | 2.6x faster |
| Picking (basic) | 0.3 | 0.1 | |
| Face tracking (144 samples) | 5.7 | 2.4 | one seek, sequential grab, 640 px detect |
| Overlay PNG generation | 3.0 | 1.6 | process pool + identical-state cache + merged neighbours |
| ffmpeg encode | 8.0 (x264 crf 20, 19.3 MB) | 6.1 (VideoToolbox q65, 14.2 MB) | 1.3x; x264 stays as automatic fallback |
| Download + transcribe + pick (sequential sum) | 119 | ~55 | audio first, transcription overlaps video download |
| Full pipeline incl. 8-clip SEO, thumbnails and one render | n/a | 71.3 (single CLI run) | |

mlx vs faster-whisper accuracy: word counts 2257 vs 2252; the five spot-checked words (indexes 100-104) had identical
start and end times (delta 0.00 s).

VideoToolbox vs x264: PSNR 47.2 dB against the x264 render at q65 (48.4 dB at q75, 25 MB); frames side by side are
indistinguishable. Default quality `-q:v 65`.

## GTA gameplay (project 1e6ce55f5ada, 36 min, 364 words) with Ollama qwen2.5:7b

| | Before | After |
|---|---|---|
| Analyzing (pick + SEO) | ~11 min (live run), no sub-progress | 262 s (7 clips), "Scanning part 1 of 1...", "Writing titles & SEO n of 7..." |
| Clip lengths | 6-10 s, some touching | all >= 20 s (auto = 20-60 s), neighbours merged (< 5 s gap) |
| LLM calls | pick with full SEO for every candidate per chunk | sparse transcript: no pick call at all; one SEO call per kept clip (about 27-45 s each), 180 s timeout, Basic fallback per clip |

## Other changes
- Render queue: up to `render_concurrency` renders at once (default max(1, min(3, cpu//4)), live setting); batch export is parallel.
- Project pipeline (download/transcribe) runs on its own thread alongside renders.
- Face tracking decodes only the clip range at reduced resolution.
- `mlx-whisper` was installed without torch (`pip install --no-deps mlx-whisper`, plus mlx, scipy, numba, tiktoken, more-itertools).
