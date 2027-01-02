# CueLane · Subtitle placement

项目署名 · Project credits　[**luojin × GPT**](CREDITS.json)

**A hand moves into the subtitles. Can both lines stay at the bottom?** CueLane checks motion between keyframes, finds the smallest safe shift and can export positioned ASS subtitles from SRT.

一只手伸进字幕区，第二句会挡住动作。两句一起往右挪多少，能留在原来的高度，又不让字幕跳来跳去？输入主体的运动关键帧和字幕框，CueLane 会算出可用的位置。放不下时，它会指出冲突的字幕和对象。

[Download ZIP](https://github.com/qiyao3335-rgb/cuelane-engine/archive/refs/heads/main.zip) · [中文说明](#中文说明) · [Input examples](cuelane/references/examples) · [Agent guide](cuelane/SKILL.md) · [MIT](LICENSE)

**[Watch the 21-second ferry demo](https://raw.githubusercontent.com/qiyao3335-rgb/cuelane-engine/main/docs/ferry/CueLane-Demo.mp4)** · [Download subtitles and check the results](docs/ferry/README.md) · [English overview](docs/ferry/CueLane-Overview.md)

In this original shot, subtitle pixels entered the supplied ferry box in 26 of 96 frames before placement and zero afterward. Both lines moved 93 px right on the 640 × 360 layout. CueLane requires a supplied track and does not detect subjects automatically.

[![Before and after: the caption clears the ferry after a 93 px shift.](docs/ferry/comparison.png)](https://raw.githubusercontent.com/qiyao3335-rgb/cuelane-engine/main/docs/ferry/CueLane-Demo.mp4)

![The hand approaches x = 300. Adding an 8 px gap moves the caption from x = 215 to x = 308, a shift of 93 px.](docs/example-shift.svg)

**Try it offline.** Unzip, open the repository folder and run this with Python 3.12. The geometry example needs only the standard library.

~~~sh
python -I -B cuelane/scripts/cuelane.py cuelane/references/examples/geometry.json --slide bottom --limit 150
~~~

~~~json
{"ok":true,"dx":93,"allowed":[[93,150]]}
~~~

**93 px is the minimum.** Try changing `150` to `92`. The result is `NO_COMMON_SHIFT`. Set it to `93` and exactly one solution remains. The engine uses the supplied boxes and tracks. It does not detect hands in video.

把上限改成 92 像素就无解，改成 93 像素恰好够。想试自己的字幕，可从 [SRT 示例](cuelane/references/examples/sample.srt) 开始。导出 ASS 另需 FFmpeg 和字体。

### Choose a tool · 按任务选

- **Timing** · [CueGraph](https://github.com/qiyao3335-rgb/cuegraph-engine) calculates which picture and sound cues move when an action changes.
- **Captions** · Use CueLane to plan positions across a shot and check them with the actual subtitle renderer.

[Report a result or problem](https://github.com/qiyao3335-rgb/cuelane-engine/issues/new) · 欢迎反馈实际用途、预期和结果。只需提供脱敏后的最小示例。

## Quick start

To let CueLane choose between top and bottom instead, run this in the same folder.

~~~sh
python -I -B cuelane/scripts/cuelane.py cuelane/references/examples/geometry.json --explain
~~~

Both cues can stay at the top for a total cost of 2 with zero switches. To keep both at the bottom, the [example scene](cuelane/references/examples/geometry.json) requires 8 pixels of clearance. The hand’s right edge approaches x = 300 and the second caption starts at x = 215. The smallest safe shift is **300 + 8 − 215 = 93 pixels**.

### Use from an agent or editor

- Pass a UTF-8 JSON file or use a single dash for standard input. The CLI prints one JSON object. Check the exit code and the boolean field named **ok**.
- Work in one integer time unit. Rectangles contain x, y, width and height, with the origin at the top left. A key contains time followed by a rectangle. A track exists from the first key up to but excluding the last. Its edges interpolate linearly. Split discontinuous motion into separate tracks.
- Supply ordered, non-overlapping cues with half-open spans. Each candidate needs an id and a fixed rectangle. Keep an id tied to the same anchor across captions. Costs and switch penalties are non-negative integers. A cut resets the switch penalty.
- With **--explain**, an occlusion includes the first conflicting segment, a rational witness time, and up to 16 obstacle ids in order of first conflict. **NO_SPACE** identifies a blocked cue. **NO_COMMON_SHIFT** means that one shared horizontal shift cannot solve the shot. Separate positions might still work.

### Export a positioned ASS subtitle file

This optional adapter uses an existing, trusted FFmpeg with libass, alphaextract and bbox. Supply its absolute path. Install the fonts used by the job. On Windows PowerShell, a dry run looks like this.

~~~powershell
$ff = (Get-Command ffmpeg -CommandType Application).Source
python -I -B cuelane/scripts/cuelane_ass.py cuelane/references/examples/captions.json cuelane/references/examples/sample.srt --ffmpeg "$ff" --explain
~~~

Check **fonts_used**, **warnings** and **placements**. Set **approved_fonts** to a list of accepted rendered font names if font fallback would invalidate the layout. Add **--out new.ass** to create a new file. Existing files are refused. A dry run and a write using identical inputs and renderer should report the same output SHA-256.

The adapter measures glyphs, outline and shadow, then renders the chosen placements again to check the bounds. Plain UTF-8 SRT only, one or two lines per cue. ASS timestamps have centisecond precision. Finer times are rejected. Supply **fps** as a numerator and denominator to reject cues with no display frame on a zero-origin constant-rate timeline. Recheck after changing font, renderer, output resolution or timeline.

## How it works

The core intersects four linear inequalities over each overlapping time segment. Rational comparisons preserve narrow intersections and distinguish contact from overlap. For a shared horizontal move it projects each forbidden region onto the displacement axis, then finds the nearest allowed integer. For discrete anchors a dynamic program minimizes the sum of placement and switch costs, breaking ties by fewer switches and then input order.

The guarantee applies to the supplied piecewise-linear rectangles and timing model. CueLane does not identify subjects in footage or judge reading speed, contrast or style. Add a safety margin for tracking and interpolation error. It runs locally and does not need a server.

## Test

~~~sh
python -I -B check.py
~~~

The checker verifies the included skill files and runs the tests in a temporary directory. The two independent geometry oracles include 512 layout cases and 320 shift cases with fixed seeds. Rendering tests require a compatible FFmpeg on PATH and usable fonts. They are skipped if FFmpeg is absent. No footage or model download is needed.

## 中文说明

[输入格式与限制](cuelane/references/jobs.md) · [助手调用指引](cuelane/SKILL.md) · [源码](cuelane/scripts) · [独立测试](tests)

示例中，一只手会移到第二句字幕的位置。使用 `--explain` 时允许换行位，两句都提前排在上方。使用 `--slide bottom` 时保留原来的高度，整组至少右移 93 像素。相邻关键帧之间也会检查。字幕已排好时，先看预检里的实际字体、位置和冲突原因，再决定是否另存 ASS。轨迹、边距或字幕时序有变化就重新计算。

只做几何规划时，调用单个 cuelane.py 即可。要使用助手技能，保留 cuelane 文件夹中的相对路径。配合 [CueGraph](https://github.com/qiyao3335-rgb/cuegraph-engine) 调整镜头节奏时，先确定时间，再排字幕。两个工具也可以各自独立使用。

Released under the [MIT License](LICENSE). FFmpeg, libass and fonts are external dependencies and are not bundled.
