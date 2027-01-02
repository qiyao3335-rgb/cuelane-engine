# CueLane · Keep the action in view

A ferry enters the frame just as “Right on time.” appears across its windows. CueLane moves both captions to the right, leaving the ferry in view without making the viewer follow the subtitles from one side of the screen to the other.

CueLane is an open-source subtitle placement tool for editors and video developers. Give it a plain SRT file, a set of possible caption positions and keyframes for the area you want to protect. It checks for collisions between keyframes, measures the rendered text with FFmpeg and libass, and exports a positioned ASS file. The words and timing stay the same.

## What the demo shows

In this four-second shot, the smallest shared move was **93 pixels right** on a 640 × 360 layout. Both captions stayed at the same height. Rendered subtitle pixels overlapped the ferry’s protected box in **26 of 96 frames before placement and zero afterward**. The 21-second video shows both passes and explains the calculation.

The original v0.1.0 geometry example also required 93 pixels. The separate SRT bundled with the release used different words and required 55 pixels on the test machine. Caption width, font, timing and the supplied track all affect the result.

**CueLane does not detect or track subjects automatically.** Supply the motion boxes yourself or import them from another tool. Check the result again if you change the font, renderer, layout size or timing.

[View CueLane on GitHub](https://github.com/qiyao3335-rgb/cuelane-engine) · [Get v0.1.0](https://github.com/qiyao3335-rgb/cuelane-engine/releases/tag/v0.1.0) · MIT · luojin × GPT
