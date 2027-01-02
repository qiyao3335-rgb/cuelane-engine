# CueLane · Ferry at dusk

[Watch the 21-second demo](CueLane-Demo.mp4) · [English product overview](CueLane-Overview.md) · [Clean shot](ferry-clean.mp4)

A centered subtitle covers the ferry’s windows. With the ferry’s path supplied, CueLane shifts both captions **93 px right** and keeps them at the same height. **There is no automatic subject detection.** You provide the rectangles and their motion keyframes.

| Time | On screen |
| --- | --- |
| 0–5 s | The centered English captions overlap the ferry. |
| 5–10 s | A graphic explains the smallest safe shift. Only this illustration animates the caption position. |
| 10–15 s | The same shot plays with CueLane’s positioned ASS. |
| 15–21 s | A matched close-up compares the two placements. |

The silent H.264 master is 1280 × 720 at 24 fps. All scenery and motion were created for this demo. The sample subtitles match the **four-second clean shot**, starting at zero. The edited demo already includes both subtitle passes.

## Try the shot

Load [ferry-clean.mp4](ferry-clean.mp4) with either [before.ass](before.ass) or [after.ass](after.ass). The [source SRT](ferry.srt) preserves the text and cue times. SRT alone does not specify these positions. Use Liberation Sans for playback.

The [baseline](before.json) centers the text without a track. The [fitted job](after.json) maps the release example’s 56 × 56 hand box to the ferry. Its x positions are 12, 96 and 244 at 0, 2 and 4 seconds. The y position stays at 260. The new English dialogue was chosen to reproduce the example’s 93 px shift with the measured typeface.

## Verified results

Tested against the [January 1, 2027 release (UTC)](https://github.com/qiyao3335-rgb/cuelane-engine/releases/tag/v0.1.0), [commit 4d56858](https://github.com/qiyao3335-rgb/cuelane-engine/commit/4d568583397745929e99b5f67c4ba16f8e35f6f2). Python 3.12.16, FFmpeg 7.1.6, libass 0.17.3. The integrity check and [all 28 tests](results/check.txt) passed.

| Test | Observed result |
| --- | --- |
| Release geometry, limit 92 | NO_COMMON_SHIFT, exit code 2 |
| Release geometry, limit 93 | Only +93 px is allowed |
| Release geometry, limit 150 | +93 through +150 px are allowed |
| [Release SRT and settings](results/original.json) | +55 px. Arial resolved to LiberationSans with FONT_NOT_PINNED. |
| [Ferry before](results/before.json) | Anchor (320, 283). Subtitle pixels inside the box on frames 70–95, counting from zero. |
| [Ferry after](results/after.json) | Anchor (413, 283). No switches, no warnings, 0 of 96 frames overlapping. |

The protected right edge approaches x = 300. With an 8 px gap, the second caption’s planning box must begin at x = 308. It began at x = 215, so the minimum is **300 + 8 − 215 = 93 px**. The adapter adds a 2 px guard around rendered pixels. The second cue’s visible bounds start at x = 217 before and x = 310 after.

All measurements use the 640 × 360 ASS layout. The two playback sections use libass subtitle layers rendered at that size and scaled 2× for the master. The last frame of each pass is held for a second. The frame check counts any nonzero subtitle alpha, including outlines and shadows, with a pixel center inside the supplied rectangle. It measures the subtitle layers before compositing, independently of the continuous geometry check. No image recognition is involved.

## Reproduce

Download the tagged source and this demo directory. Install Python 3.12, FFmpeg with libass, ffprobe and Liberation Sans. Run the following from the demo directory in a POSIX shell, replacing the source path. The exports use new names because the adapter protects existing files.

~~~sh
src=/path/to/cuelane-engine-0.1.0
python3 -I -B "$src/check.py"
python3 -I -B "$src/cuelane/scripts/cuelane.py" "$src/cuelane/references/examples/geometry.json" --slide bottom --limit 150
python3 -I -B "$src/cuelane/scripts/cuelane_ass.py" after.json ferry.srt --ffmpeg "$(command -v ffmpeg)" --explain --out replay.ass
python3 -I -B verify.py "$src"
~~~

[verify.py](verify.py) repeats the three geometry limits, runs preflight and export, compares ASS hashes, measures both sets of 96 frames and decodes both videos. Compare with the [recorded run](results/verification.json). The test font file was LiberationSans-Regular.ttf with SHA-256 `bade59d822652f76e6941aa87b40a87c13d1cc70db98ededb5011127efafd1d3`. Different font files or renderers may change the measurements. Recheck your own output.

CueLane · luojin × GPT · [MIT](https://github.com/qiyao3335-rgb/cuelane-engine/blob/v0.1.0/LICENSE)
