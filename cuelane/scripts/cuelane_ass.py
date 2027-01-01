"""Measure rendered plain-text SRT, plan stable positions and optionally save a new ASS."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess as sp
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cuelane import Invalid, check, fields, vector, parse, plan, slide, nonnegative, name_in, MAX_INPUT

TIME = re.compile(r"([0-9]{2}):([0-5][0-9]):([0-5][0-9]),([0-9]{3})")
BOX = re.compile(r"\bn:(\d+)\s+.*?\bcrop=(\d+):(\d+):(\d+):(\d+)")
FONT = re.compile(r"fontselect:.*? -> (.+?), \d+, (.*)")


def read_local(path, limit):
    check(path.is_file() and not path.is_symlink(), "SOURCE")
    with path.open("rb") as stream:
        data = stream.read(limit+1)
    check(0 < len(data) <= limit, "INPUT_SIZE")
    return data


def centis(s, n):
    m = TIME.fullmatch(s)
    check(m, "SRT_TIMESTAMP", cue=n)
    h, minute, sec, ms = map(int, m.groups())
    check(h < 10 and ms % 10 == 0, "ASS_PRECISION", cue=n)
    return ((h*60 + minute)*60 + sec)*100 + ms//10


def stamp(t):
    check(0 <= t < 3600000, "ASS_PRECISION")
    s, sub = divmod(t, 100)
    m, sec = divmod(s, 60)
    return f"{m//60}:{m%60:02}:{sec:02}.{sub:02}"


def captions(data):
    text = data.decode("utf-8-sig").replace("\r\n", "\n")
    check("\r" not in text, "SRT_ENCODING")
    result = []
    for i, block in enumerate(re.split(r"\n[ \t]*\n+", text.strip("\n")), 1):
        lines = block.split("\n")
        check(3 <= len(lines) <= 4 and lines[0] == str(i), "SRT_NUMBER_OR_LINES", cue=i)
        bounds = lines[1].split(" --> ")
        check(len(bounds) == 2, "SRT_TIMESTAMP", cue=i)
        a, b = [centis(s, i) for s in bounds]
        check(a < b and (not result or result[-1][1] <= a), "CUE_ORDER", cue=i)
        for line in lines[2:]:
            check(0 < len(line) <= 160 and line.strip() == line and
                  not set(line).intersection("{}\\<>") and
                  all(c.isprintable() or c == "\u3000" for c in line),
                  "PLAIN_TEXT_REQUIRED", cue=i)
        result.append((a, b, r"\N".join(lines[2:])))
    check(0 < len(result) <= 256, "CUE_LIMIT")
    return result


def document(config, lines, centers, measure=False):
    width, height = config["viewport"]
    font, size = config["font"], config["font_size"]
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 2
ScaledBorderAndShadow: yes
YCbCr Matrix: TV.709

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cue,{font},{size},&H00EFFFFF,&H00FFFFFF,&H10201911,&H67221910,0,0,0,0,100,100,2,0,1,3,1.5,5,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    rows = []
    for index, ((a, b, text), (x, y)) in enumerate(zip(lines, centers, strict=True)):
        if measure:
            a, b = index*100, (index+1)*100
        rows.append(f"Dialogue: 0,{stamp(a)},{stamp(b)},Cue,,0,0,0,,"
                    + r"{\pos(%d,%d)\an5}" % (x, y) + text)
    return (header + "\n".join(rows) + "\n").encode("utf8")


def measure(config, lines, centers, ffmpeg):
    """Render one transparent frame per subtitle. Only per-line bounds leave FFmpeg."""
    w, h = config["viewport"]
    n = len(lines)
    command = [str(ffmpeg), "-nostdin", "-hide_banner", "-v", "info", "-nostats",
               "-filter_threads", "1", "-f", "lavfi", "-i",
               f"color=c=black@0:s={w}x{h}:r=1:d={n},format=rgba", "-vf",
               "ass=measure.ass:alpha=1,alphaextract,bbox=min_val=1",
               "-frames:v", str(n), "-an", "-f", "null", "-"]
    env = os.environ.copy()
    env.pop("FFREPORT", None)
    with TemporaryDirectory(prefix="cuelane-") as d:
        Path(d, "measure.ass").write_bytes(document(config, lines, centers, True))
        p = sp.run(command, cwd=d, stdin=sp.DEVNULL, stdout=sp.DEVNULL, stderr=sp.PIPE,
                   timeout=120, env=env, creationflags=getattr(sp, "CREATE_NO_WINDOW", 0))
    log = p.stderr.decode("utf8", "replace")
    check(p.returncode == 0 and "failed to find any fallback" not in log.lower(), "RENDER_FAILED")
    fonts = sorted({(face.strip() or Path(name.strip()).name) for name, face in FONT.findall(log)})
    check(fonts, "FONT_UNCONFIRMED")
    boxes = []
    for index, width, height, left, top in BOX.findall(log):
        i, x, y, width, height = map(int, (index, left, top, width, height))
        check(i == len(boxes), "MISSING_GLYPHS", cue=len(boxes)+1)
        check(min(x, y, w-x-width, h-y-height) >= 2, "GLYPH_CLIPPED", cue=i+1)
        boxes.append([x, y, width, height])
    check(len(boxes) == n, "MISSING_GLYPHS")
    return boxes, fonts


def frame_spans(fps, lines):
    """Check a zero-origin constant-rate frame grid, using exact half-open intervals."""
    n, d = vector(fps, 2)
    check(0 < n <= 10**9 and 0 < d <= 10**9 and n <= 1000*d, "FPS")
    result = []
    for i, (a, b, _) in enumerate(lines, 1):
        start, end = [-(-t*n//(100*d)) for t in (a, b)]
        check(start < end, "NO_FRAME", cue=i)
        result.append([start, end])
    return result


def guard_canvas(lines, size):
    # The absence of pixels at a viewport border does not prove text fits:
    # a space may straddle it while a whole word disappears beyond the edge.
    count = max(len(part) for _, _, text in lines for part in text.split(r"\N"))
    w = max(512, (count+4)*(3*size+4))
    w += w % 2
    h = max(192, size*8+48)
    check(w <= 16384 and w*h <= 16_000_000 and w*h*len(lines) <= 320_000_000,
          "MEASURE_LIMIT")
    return [w, h]


def build(config, lines, ffmpeg, explain=False):
    fields(config, ("viewport", "tick_rate", "slots", "font", "font_size", "tracks"),
           ("gap", "insets", "switch_cost", "cuts", "slide", "fps", "approved_fonts"))
    w, h = vector(config["viewport"], 2)
    rate, slots = config["tick_rate"], config["slots"]
    check(64 <= w <= 8192 and 64 <= h <= 8192 and w*h <= 16_000_000
          and w*h*len(lines) <= 320_000_000, "RENDER_LIMIT")
    check(type(rate) is int and 1 <= rate <= 10**9, "TICK_RATE")
    font, size = config["font"], config["font_size"]
    check(isinstance(font, str) and 1 <= len(font) <= 80 and font == font.strip()
          and all(c.isalnum() or c in " ._-" for c in font), "FONT_NAME")
    check(type(size) is int and 6 <= size <= 500, "FONT_SIZE")
    approved = config.get("approved_fonts")
    if "approved_fonts" in config:
        check(isinstance(approved, list) and 0 < len(approved) <= 64 and
              all(isinstance(f, str) and 0 < len(f) <= 128 and f.isprintable() for f in approved),
              "FONT_LIST")
    frames = frame_spans(config["fps"], lines) if "fps" in config else None
    check(isinstance(slots, list) and 1 <= len(slots) <= 64, "SLOTS")
    cuts = config.get("cuts", [])
    check(isinstance(cuts, list) and all(type(i) is int and 1 <= i <= len(lines) for i in cuts),
          "CUTS")
    anchors, names = {}, set()
    for s in slots:
        fields(s, ("id", "at", "cost"))
        name_in(s, names)
        nonnegative(s["cost"])
        anchors[s["id"]] = vector(s["at"], 2)
    fit = config.get("slide")
    if "slide" in config:
        fields(fit, ("from", "id", "limit", "cost"))
        name_in(fit, names)
        check(isinstance(fit["from"], str) and fit["from"] in anchors, "SLIDE_SLOT")
        nonnegative(fit["cost"])
        nonnegative(fit["limit"])
    check(all(a*rate % 100 == b*rate % 100 == 0 for a, b, _ in lines), "TICK_PRECISION")
    check(ffmpeg.is_absolute() and ffmpeg.name.lower() == ("ffmpeg.exe" if os.name == "nt" else "ffmpeg")
          and ffmpeg.is_file(), "DECODER_PATH")
    canvas = guard_canvas(lines, size)
    home = (canvas[0]//2, canvas[1]//2)
    boxes, fonts = measure({**config, "viewport": canvas}, lines, [home]*len(lines), ffmpeg)
    check(approved is None or set(fonts) <= set(approved), "FONT_MISMATCH", fonts_used=fonts)
    job = {k: config[k] for k in ("viewport", "insets", "switch_cost", "tracks", "gap") if k in config}
    job["cues"] = []
    for i, ((a, b, _), (x, y, width, height)) in enumerate(zip(lines, boxes, strict=True), 1):
        options = []
        for s in slots:
            cx, cy = s["at"]
            rect = [cx+x-home[0]-2, cy+y-home[1]-2, width+4, height+4]
            options.append(dict(id=s["id"], rect=rect, cost=s["cost"]))
        job["cues"].append(dict(id=str(i), span=[a*rate//100, b*rate//100], options=options, cut=i in cuts))
    adjustment = None
    if fit:
        label = fit["from"]
        adjustment = slide(job, label, fit["limit"])
        if adjustment["ok"]:
            dx = adjustment["dx"]
            cx, cy = anchors[label]
            anchors[fit["id"]] = [cx+dx, cy]
            adjustment.update(slot=fit["id"], at=[cx+dx, cy])
            for cue in job["cues"]:
                x, y, w0, h0 = next(o["rect"] for o in cue["options"] if o["id"] == label)
                cue["options"].append(dict(id=fit["id"], rect=[x+dx,y,w0,h0], cost=fit["cost"]))
        elif adjustment.get("code") != "NO_COMMON_SHIFT":
            return adjustment, None
    result = plan(job, explain=explain)
    if adjustment:
        result["slide"] = adjustment
    if not result["ok"]:
        return result, None
    centers = [anchors[p["slot"]] for p in result["placements"]]
    final, used = measure(config, lines, centers, ffmpeg)
    check(fonts == used, "FONT_CHANGED")
    for i, (row, actual) in enumerate(zip(result["placements"], final, strict=True), 1):
        x, y, sx, sy = row["rect"]
        u, v, sw, sh = actual
        check(x <= u and y <= v and u+sw <= x+sx and v+sh <= y+sy, "GLYPH_DRIFT", cue=i)
        row["glyphs"] = actual
        row["at"] = anchors[row["slot"]]
        if frames is not None:
            row["frames"] = frames[i-1]
    data = document(config, lines, centers)
    result.update(tick_rate=rate, font_requested=font, fonts_used=fonts, cues=len(lines),
                  output_bytes=len(data), sha256=sha256(data).hexdigest(), saved=False)
    result["warnings"] = [name for name, missing in (("FONT_NOT_PINNED", approved is None),
                          ("FRAME_GRID_UNCHECKED", frames is None)) if missing]
    if frames is not None:
        result["fps"] = config["fps"]
    if explain:
        result["layout"] = job
    return result, data


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("settings", type=Path)
    parser.add_argument("srt", type=Path)
    parser.add_argument("--ffmpeg", type=Path, required=True)
    parser.add_argument("--out", type=Path, help="New .ass file. Omit to preview only.")
    parser.add_argument("--explain", action="store_true")
    args = parser.parse_args()
    try:
        if args.out is not None:
            check(args.out.suffix.lower() == ".ass" and args.out.parent.is_dir()
                  and ":" not in args.out.name and not args.out.is_reserved(), "OUTPUT_PATH")
            check(not args.out.exists() and not args.out.is_symlink(), "OUTPUT_EXISTS")
        sources = (args.settings, args.srt)
        raw = [read_local(p, MAX_INPUT) for p in sources]
        reply, data = build(parse(raw[0]), captions(raw[1]), args.ffmpeg, args.explain)
        check(raw == [read_local(p, MAX_INPUT) for p in sources], "SOURCE_CHANGED")
        if data is not None and args.out is not None:
            with args.out.open("xb") as stream:
                stream.write(data)
            check(args.out.read_bytes() == data, "OUTPUT_VERIFY")
            reply["saved"] = True
    except Invalid as exc:
        reply = exc.data
    except FileExistsError:
        reply = dict(ok=False, code="OUTPUT_EXISTS")
    except sp.TimeoutExpired:
        reply = dict(ok=False, code="RENDER_TIMEOUT")
    except (OSError, ValueError, RecursionError):
        reply = dict(ok=False, code="INPUT_OR_IO")
    print(json.dumps(reply, ensure_ascii=True, separators=(",", ":")))
    return 0 if reply["ok"] else 2


if __name__ == "__main__":
    sys.exit(main())
