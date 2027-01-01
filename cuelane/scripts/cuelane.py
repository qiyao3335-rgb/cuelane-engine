"""CueLane 0.1.0. Plan one stable text box per cue against moving rectangles."""
from __future__ import annotations

import argparse
from bisect import bisect_right
from fractions import Fraction
import json
from pathlib import Path
import sys

VERSION = "0.1.0"
MAX_INPUT = 4 * 1024 * 1024


class Invalid(ValueError):
    def __init__(self, code, **detail):
        super().__init__(code)
        self.data = {"ok": False, "code": code, **detail}


def check(value, code, **detail):
    if not value:
        raise Invalid(code, **detail)


def pairs(items):
    out = {}
    for name, value in items:
        check(name not in out, "DUPLICATE_KEY")
        out[name] = value
    return out


def reject_number(_):
    raise Invalid("INTEGER_REQUIRED")


def parse(raw):
    check(len(raw) <= MAX_INPUT, "INPUT_SIZE")
    return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=pairs,
                      parse_constant=reject_number, parse_float=reject_number)


def fields(record, required, extra=()):
    check(isinstance(record, dict) and set(required) <= record.keys() <=
          set(required).union(extra), "FIELDS")


def vector(value, length):
    check(isinstance(value, list) and len(value) == length and
          all(type(v) is int and abs(v) <= 10**12 for v in value), "INTEGER_VECTOR")
    return value


def name_in(record, names):
    n = record["id"]
    check(isinstance(n, str) and 0 < len(n) <= 96 and n.isprintable(), "ID")
    check(n not in names, "DUPLICATE_ID", id=n)
    names.add(n)
    return n


def nonnegative(n):
    check(type(n) is int and 0 <= n <= 10**9, "NONNEGATIVE_INTEGER")
    return n


def validate(job):
    fields(job, ("viewport", "cues", "tracks"), ("insets", "gap", "switch_cost"))
    w, h = vector(job["viewport"], 2)
    l, t, r, b = vector(job.get("insets", [0]*4), 4)
    check(min(l, t, r, b) >= 0 and l+r < w and t+b < h, "VIEWPORT")
    nonnegative(job.get("gap", 0))
    nonnegative(job.get("switch_cost", 0))
    cues, tracks = job["cues"], job["tracks"]
    check(isinstance(cues, list) and 0 < len(cues) <= 10000 and
          isinstance(tracks, list) and len(tracks) <= 1024, "LIMIT")
    names, total, last = set(), 0, 0
    for cue in cues:
        fields(cue, ("id", "span", "options"), ("cut",))
        label = name_in(cue, names)
        start, end = vector(cue["span"], 2)
        check(last <= start < end, "CUE_ORDER", cue=label)
        last = end
        check(type(cue.get("cut", False)) is bool, "CUT", cue=label)
        options = cue["options"]
        check(isinstance(options, list) and 1 <= len(options) <= 128, "OPTIONS", cue=label)
        total += len(options)
        check(total <= 50000, "OPTION_LIMIT")
        ids = set()
        for option in options:
            fields(option, ("id", "rect"), ("cost",))
            name_in(option, ids)
            x, y, width, height = vector(option["rect"], 4)
            check(min(width, height) > 0, "RECT", cue=label)
            nonnegative(option.get("cost", 0))
    ids, count = set(), 0
    for track in tracks:
        fields(track, ("id", "keys"))
        label = name_in(track, ids)
        keys = track["keys"]
        check(isinstance(keys, list) and len(keys) >= 2, "KEYS", track=label)
        count += len(keys)
        check(count <= 60000, "KEY_LIMIT")
        prev = -1
        for key in keys:
            n, x, y, width, height = vector(key, 5)
            check(n > prev and min(width, height) > 0, "TRACK_ORDER", track=label)
            prev = n
    return l, t, w-r, h-b


def clip(t0, t1, span, edges):
    """Return normalized rational time bounds where all edge functions are positive."""
    lo, hi = max(t0, span[0]), min(t1, span[1])
    if hi <= lo:
        return None
    d = t1 - t0
    ln, ld, hn, hd = lo-t0, d, hi-t0, d
    for f, g in edges:
        if f <= 0:
            if g <= 0:
                return None
            if -f*ld > ln*(g-f):
                ln, ld = -f, g-f
        elif g <= 0 and f*hd < hn*(f-g):
            hn, hd = f, f-g
        if ln*hd >= hn*ld:
            return None
    return ln, ld, hn, hd


def intersection(box, span, a, b, gap):
    """Positive-area overlap against a translating and resizing rectangle."""
    t0, u, v, rw, rh = a
    t1, U, V, RW, RH = b
    x, y, w, h = box
    left, right, top, bottom = x-gap, x+w+gap, y-gap, y+h+gap
    if (min(u, U) >= right or max(u+rw, U+RW) <= left or
            min(v, V) >= bottom or max(v+rh, V+RH) <= top):
        return None
    times = clip(t0, t1, span, ((right-u, right-U), (u+rw-left, U+RW-left),
                                (bottom-v, bottom-V), (v+rh-top, V+RH-top)))
    if times:
        ln, ld, hn, hd = times
        d = t1 - t0
        return t0*ld + ln*d, ld, t0*hd + hn*d, hd
    return None


def segments(tracks, span):
    for track in tracks:
        keys = track["keys"]
        if keys[0][0] >= span[1] or keys[-1][0] <= span[0]:
            continue
        k = max(0, bisect_right(keys, span[0], key=lambda row: row[0]) - 1)
        while k+1 < len(keys) and keys[k][0] < span[1]:
            yield (track["id"], keys[k], keys[k+1])
            k += 1


def forbidden_shift(box, span, a, b, gap):
    """Project a segment's collision region onto the axis of integer x shifts.

    While the y intervals overlap, each time admits a nonempty open interval
    of conflicting shifts. Its two ends vary continuously and affinely, so the
    union is open and its extrema are reached as limits at the clipped ends.
    """
    x, y, w, h = box
    t, u, v, rw, rh = a
    T, U, V, RW, RH = b
    low, high = y-gap, y+h+gap
    if min(v, V) >= high or max(v+rh, V+RH) <= low:
        return None
    times = clip(t, T, span, ((high-v, high-V), (v+rh-low, V+RH-low)))
    if not times:
        return None
    ln, ld, hn, hd = times
    # First and last integers strictly inside the projected interval.
    i, j = (ln, ld) if U >= u else (hn, hd)
    start = u + ((U-u)*i)//j - (x+w+gap) + 1
    delta = U+RW-u-rw
    i, j = (hn, hd) if delta >= 0 else (ln, ld)
    end = u+rw - ((-delta*i)//j) - (x-gap) - 1
    return start, end


def slide(job, slot, limit):
    """Find all common integer shifts for a single slot, nearest first as dx."""
    try:
        left, top, right, bottom = validate(job)
        check(type(limit) is int and 0 <= limit <= 10**12, "SLIDE_LIMIT")
        check(isinstance(slot, str) and slot, "SLIDE_SLOT")
        check(len(job["tracks"])*len(job["cues"]) <= 3_000_000, "WORK_LIMIT")
        lo, hi = -limit, limit
        forbidden = set()
        gap = job.get("gap", 0)
        for cue in job["cues"]:
            box = next((o["rect"] for o in cue["options"] if o["id"] == slot), None)
            check(box is not None, "SLIDE_SLOT", cue=cue["id"])
            x, y, w, h = box
            check(y >= top and y+h <= bottom, "NO_COMMON_SHIFT")
            lo, hi = max(lo, left-x), min(hi, right-x-w)
            check(lo <= hi, "NO_COMMON_SHIFT")
            for _, a, b in segments(job["tracks"], cue["span"]):
                bounds = forbidden_shift(box, cue["span"], a, b, gap)
                if not bounds or bounds[0] > hi or bounds[1] < lo:
                    continue
                # The common search window can only shrink. A forbidden
                # prefix or suffix never needs to be kept for the final sort.
                if bounds[0] <= lo:
                    lo = bounds[1]+1
                elif bounds[1] >= hi:
                    hi = bounds[0]-1
                else:
                    forbidden.add(bounds)
                    check(len(forbidden) <= 120000, "WORK_LIMIT")
                check(lo <= hi, "NO_COMMON_SHIFT")
        allowed = []
        for a, b in sorted(forbidden):
            if a > hi:
                break
            if a > lo:
                allowed.append([lo, a-1])
            lo = max(lo, b+1)
            if lo > hi:
                break
        if lo <= hi:
            allowed.append([lo, hi])
        check(allowed, "NO_COMMON_SHIFT")
        dx = min((max(a, min(b, 0)) for a, b in allowed), key=lambda d: (abs(d), d))
        return dict(ok=True, dx=dx, allowed=allowed)
    except Invalid as exc:
        return exc.data


def reject(option, bounds, span, active, gap, explain):
    x, y, w, h = option["rect"]
    l, t, r, b = bounds
    if x < l or y < t or x+w > r or y+h > b:
        return dict(slot=option["id"], reason="OUTSIDE")
    first = None
    obstacles = {} if explain else None
    for name, a, b_ in active:
        hit = intersection(option["rect"], span, a, b_, gap)
        if hit and explain and name not in obstacles:
            obstacles[name] = Fraction(hit[0],hit[1])
        if hit and (first is None or hit[0]*first[1] < first[0]*hit[1]):
            first, track = hit, name
    if first is not None:
        ln, ld, hn, hd = first
        info = dict(slot=option["id"], reason="OCCLUSION", track=track,
                    interval=[str(Fraction(ln, ld)), str(Fraction(hn, hd))],
                    witness=str((Fraction(ln, ld) + Fraction(hn, hd)) / 2))
        if explain:
            info.update(tracks=sorted(obstacles, key=obstacles.get)[:16], track_count=len(obstacles))
        return info
    return None


def _solve(job, explain):
    bounds = validate(job)
    gap, penalty = job.get("gap", 0), job.get("switch_cost", 0)
    previous, links, rejected = {}, [], []
    if len(job["tracks"]) * len(job["cues"]) > 3_000_000:
        raise Invalid("WORK_LIMIT")
    tests = 0
    for cue in job["cues"]:
        active = list(segments(job["tracks"], cue["span"]))
        tests += len(active) * len(cue["options"])
        check(tests <= 4_000_000, "WORK_LIMIT", cue=cue["id"])
        # A different slot pays the same transition price regardless of its
        # name. Only the cheapest prefix and the matching slot can win.
        best = min(previous, key=previous.get) if previous else None
        states, trace, blocks = {}, {}, []
        for i, opt in enumerate(cue["options"]):
            key = opt["id"]
            block = reject(opt, bounds, cue["span"], active, gap, explain)
            if block:
                blocks.append(block)
                continue
            cost, switches, rank = previous[best] if previous else (0, 0, 0)
            parent = best
            if best is not None and best != key and not cue.get("cut", False):
                cost += penalty
                switches += 1
                if key in previous and previous[key] <= (cost, switches, rank):
                    cost, switches, rank = previous[key]
                    parent = key
            states[key] = (cost+opt.get("cost", 0), switches, rank, i)
            trace[key] = (parent, i)
        if not states:
            return dict(ok=False, code="NO_SPACE", cue=cue["id"], span=cue["span"],
                        rejected=blocks)
        if explain:
            rejected.append(dict(id=cue["id"], blocked=blocks))
        order = sorted(states, key=lambda slot: states[slot][2:])
        previous = {key: (*states[key][:2], rank) for rank, key in enumerate(order)}
        links.append(trace)
    key = min(previous, key=previous.get)
    cost, switches, _ = previous[key]
    placements = []
    for cue, trace in zip(reversed(job["cues"]), reversed(links)):
        parent, i = trace[key]
        placements.append(dict(id=cue["id"], span=cue["span"], slot=key,
                               rect=cue["options"][i]["rect"]))
        key = parent
    result = dict(ok=True, cost=cost, switches=switches, placements=placements[::-1])
    if explain:
        result.update(rejected=rejected, segment_pairs=tests)
    return result


def plan(job, explain=False):
    try:
        return _solve(job, explain)
    except Invalid as exc:
        return exc.data


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("job", nargs="?", default="-", help="UTF-8 JSON or - for standard input")
    parser.add_argument("--explain", action="store_true", help="Show the first blocking segment per rejected slot")
    parser.add_argument("--slide", help="Analyze common horizontal shifts for this slot")
    parser.add_argument("--limit", type=int, help="Maximum absolute shift, in pixels")
    parser.add_argument("--version", action="version", version=VERSION)
    args = parser.parse_args()
    try:
        if args.job == "-":
            raw = sys.stdin.buffer.read(MAX_INPUT+1)
        else:
            path = Path(args.job)
            check(path.is_file(), "SOURCE")
            with path.open("rb") as handle:
                raw = handle.read(MAX_INPUT+1)
        check((args.slide is None) == (args.limit is None), "SLIDE_ARGUMENTS")
        job = parse(raw)
        result = (plan(job, explain=args.explain) if args.slide is None
                  else slide(job, args.slide, args.limit))
    except Invalid as exc:
        result = exc.data
    except OSError:
        result = dict(ok=False, code="IO")
    except (ValueError, RecursionError):
        result = dict(ok=False, code="INVALID_JSON")
    print(json.dumps(result, ensure_ascii=True, separators=(",", ":")))
    return 0 if result["ok"] else 2


if __name__ == "__main__":
    sys.exit(main())
