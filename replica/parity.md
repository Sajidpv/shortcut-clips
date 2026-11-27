# Shortcut Clips: parity report (2026-11-27)

**Feature parity: 97.9 / 100** (updated after face tracking + split; full breakdown in parity-score.md). 42 of 43 must-haves done; only the live Claude test remains.
**Verdict: not shippable yet.** 3 must-haves are partial, and all three are being worked on or are blocked on a key.
**Layout score:** not measured. clipsyou.com only renders in a browser, and no reference screenshots of it exist in `replica/screens/`. Parity here means doing the same job, so the feature score is the number that counts.

## Missing, in build order
| priority | feature | state | plan |
|---|---|---|---|
| must | AI moment picker with Claude | built and unit-tested, never run for real | the user adds an API key, then run a real TED-talk test |
| must | Auto face tracking reframe | Haar, frontal faces only | YuNet detector, multi-face tracks, active-speaker switching (in progress) |
| must | Live preview matching render | the auto_face preview uses a centre crop | the web uses the new `GET /clips/:id/croppath` |
| should | Split a clip in two | duplicate works, split doesn't exist | add "Split at playhead" to Trim |
| could | Caption translation | not built | translate word groups with the LLM and keep the timings |
| could | B-roll | the worker renders it, the editor has no UI | add a B-roll tab with a timeline range picker |

## Weakest areas
editor 50 · trim 80 · ai 83 · layout 83 · extras 83. Everything else is at 95–100.

## Behaviour differences (core flow)
| flow | category norm | Shortcut Clips | fix or keep |
|---|---|---|---|
| Link to clips | sign up, then paste the link, then wait | paste the link and click Get clips: 2 clicks, no account | keep (better) |
| 14-min video processing | a few minutes, done in the cloud | 235 s locally on an M4 (Whisper small) | keep; try mlx-whisper for speed |
| No-AI fallback | none | Basic mode with template titles | keep, labelled; Claude recommended |
| Credits and limits | gated per minute of video | none | keep (out of scope by user request) |
| SEO pack | usually only a title and hashtags | 5 title styles, a 150–300 word description, 10 hashtags, 10 tags, trend grounding | keep (better) |

## Next five to build
1. Run a real test of the Claude picker (needs a key).
2. Finish the YuNet face tracking and active-speaker switching (in progress).
3. Make the editor preview use the real crop path.
4. Split a clip at the playhead.
5. Faster pipeline: mlx-whisper on Apple Silicon and the VideoToolbox encoder.
