# CueLane

**Place subtitles around moving subjects without making the words jump.** CueLane checks the whole time a caption is on screen. Supply a few motion keyframes and candidate anchors. Get a position for each caption, the reasons other positions failed, or an explicit no-fit result.

**让字幕避开动作，又尽量留在原来的位置。** 输入物体的运动关键帧和字幕的显示时间。引擎会检查两帧之间的运动，在整段里选择合适的位置。没有空间时，返回放不下的那一句和受影响的对象。

[Quick start](#quick-start) · [中文说明](#中文说明) · [Input examples](cuelane/references/examples) · [MIT](LICENSE)

## Quick start

Use Python 3.12. The geometry engine uses only the standard library. Run from the repository root.

~~~sh
python -I -B cuelane/scripts/cuelane.py cuelane/references/examples/geometry.json --explain
python -I -B cuelane/scripts/cuelane.py cuelane/references/examples/geometry.json --slide bottom --limit 150
~~~

In the [example scene](cuelane/references/examples/geometry.json), a hand approaches the second caption. Both cues can stay at the top for a total cost of 2 with zero switches. To keep both at the bottom, the second command finds every feasible integer shift between −150 and +150 pixels.

~~~json
{"ok":true,"dx":93,"allowed":[[93,150]]}
~~~

The hand's right edge approaches x = 300. Add 8 pixels of clearance and subtract the second caption's original left edge at x = 215. Moving both captions right by **93 pixels** is enough. A 92-pixel shift would violate the clearance.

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

示例中，一只手会移到第二句字幕的位置。第一条命令允许换行位，两句都提前排在上方。第二条命令保留原来的高度，算出整组至少右移 93 像素。相邻关键帧之间也会检查。字幕已排好时，先看预检里的实际字体、位置和冲突原因，再决定是否另存 ASS。轨迹、边距或字幕时序有变化就重新计算。

只做几何规划时，调用单个 cuelane.py 即可。要使用助手技能，保留 cuelane 文件夹中的相对路径。配合 [CueGraph](https://github.com/qiyao3335-rgb/cuegraph-engine) 调整镜头节奏时，先确定时间，再排字幕。两个工具也可以各自独立使用。

Released under the [MIT License](LICENSE). FFmpeg, libass and fonts are external dependencies and are not bundled.
