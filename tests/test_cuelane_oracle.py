"""Exact small-instance cross-checks for CueLane. Run with Python 3.12 -B."""
from copy import deepcopy
from fractions import Fraction
from itertools import pairwise, product
from pathlib import Path
from random import Random
import sys
import unittest

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from cuelane import plan


def _crosses(box, span, keys, gap):
    """Visit the open cells between all possible changes of edge order."""
    x, y, w, h = box
    for a, b in pairwise(keys):
        t0, t1 = max(span[0], a[0]), min(span[1], b[0])
        if t0 >= t1:
            continue
        duration = b[0] - a[0]
        lo, hi = (Fraction(t - a[0], duration) for t in (t0, t1))
        events = {lo, hi}
        # Moving edge, its next key value, and the fixed edge it can hit.
        for start, end, boundary in (
            (a[1], b[1], x + w + gap),
            (a[1] + a[3], b[1] + b[3], x - gap),
            (a[2], b[2], y + h + gap),
            (a[2] + a[4], b[2] + b[4], y - gap),
        ):
            if start != end:
                crossing = Fraction(boundary - start, end - start)
                if lo < crossing < hi:
                    events.add(crossing)
        # Strict overlap at any included endpoint also holds on a neighboring
        # open interval by continuity. A corner touch by itself is allowed.
        for left, right in pairwise(sorted(events)):
            q = (left + right) / 2
            u, v, r, s = (a[i] * (1 - q) + b[i] * q for i in range(1, 5))
            if (u < x + w + gap and x - gap < u + r and
                    v < y + h + gap and y - gap < v + s):
                return True
    return False


def _free(job, cue, option):
    width, height = job["viewport"]
    left, top, right, bottom = job["insets"]
    x, y, w, h = option["rect"]
    if x < left or y < top or x + w > width - right or y + h > height - bottom:
        return False
    return not any(_crosses(option["rect"], cue["span"], t["keys"], job["gap"])
                   for t in job["tracks"])


def oracle(job):
    """Exhaust every feasible sequence. No score pruning or state merging."""
    cues, choices = job["cues"], []
    for cue in cues:
        good = [i for i, option in enumerate(cue["options"]) if _free(job, cue, option)]
        if not good:
            return {"ok": False, "code": "NO_SPACE", "cue": cue["id"]}
        choices.append(good)
    best = answer = None
    for sequence in product(*choices):
        picked = [cue["options"][i] for cue, i in zip(cues, sequence)]
        moves = sum(not cues[i]["cut"] and picked[i]["id"] != picked[i-1]["id"]
                    for i in range(1, len(cues)))
        cost = sum(o["cost"] for o in picked) + job["switch_cost"] * moves
        rank = (cost, moves, sequence)
        if best is None or rank < best:
            best = rank
            answer = {"ok": True, "cost": cost, "switches": moves, "placements": [
                {"id": cue["id"], "slot": o["id"], "rect": o["rect"]}
                for cue, o in zip(cues, picked)
            ]}
    return answer


def _job(rows, *, tracks=(), gap=0, switch=3, cuts=(), insets=(0, 0, 0, 0)):
    """One second per test cue, with ten time units per second."""
    return dict(viewport=[100, 80], gap=gap, insets=list(insets), switch_cost=switch,
                cues=[dict(id=f"c{i}", span=[10*i, 10*i+10], cut=i in cuts,
                           options=[dict(id=name, rect=list(rect), cost=cost)
                                    for name, rect, cost in row])
                      for i, row in enumerate(rows)],
                tracks=[dict(id=f"t{i}", keys=[list(key) for key in keys])
                        for i, keys in enumerate(tracks)])


def _random_job(rng):
    count = rng.randint(1, 5)
    rows = []
    slots = ["south", "west", "north", "east"]
    for _ in range(count):
        options = []
        for name in rng.sample(slots, rng.randint(1, 4)):
            w, h = rng.randint(2, 33), rng.randint(2, 15)
            if rng.randrange(4):
                x, y = rng.randint(6, 94-w), rng.randint(6, 74-h)
            else:
                x, y = rng.randint(-3, 103-w), rng.randint(-3, 83-h)
            options.append((name, [x, y, w, h], rng.randint(0, 5)))
        rows.append(options)
    tracks = []
    for _ in range(rng.randint(0, 4)):
        times = sorted(rng.sample(range(10*count+6), rng.randint(2, 6)))
        tracks.append([[t, rng.randint(-30, 115), rng.randint(-25, 95),
                        rng.randint(1, 27), rng.randint(1, 23)] for t in times])
    job = _job(rows, tracks=tracks, gap=rng.randint(0, 5), switch=rng.randint(0, 12),
               cuts={i for i in range(1, count) if rng.randrange(5) == 0},
               insets=[rng.randint(0, 6) for _ in range(4)])
    for cue in job["cues"]:
        cue["span"][1] -= rng.randint(0, 4)
    return job


class OracleTests(unittest.TestCase):
    def check(self, job, slots=None, failed=None):
        expected = oracle(job)
        if slots is not None:
            self.assertEqual([p["slot"] for p in expected["placements"]], slots)
        if failed is not None:
            self.assertEqual(expected["cue"], failed)
        actual = plan(deepcopy(job))
        for key in expected.keys() - {"placements"}:
            self.assertEqual(actual[key], expected[key], (job, actual))
        if expected["ok"]:
            self.assertIs(type(actual["cost"]), int)
            self.assertIs(type(actual["switches"]), int)
            got = [{k: p[k] for k in ("id", "slot", "rect")} for p in actual["placements"]]
            self.assertEqual(got, expected["placements"], job)
        return expected["ok"]

    def test_subframe_crossing_and_time_clipping(self):
        options = [[("near", [40, 40, 1, 1], 0), ("far", [40, 50, 1, 1], 2)]]
        # At both integer samples the object is outside the entire viewport.
        track = [[4, -1700, 40, 1, 1], [5, 8300, 40, 1, 1]]
        self.check(_job(options, tracks=[track]), ["far"])
        track = [[9, 20, 40, 1, 1], [11, 50, 40, 1, 1]]
        self.check(_job(options, tracks=[track]), ["near"])

    def test_corner_graze_and_narrow_overlap(self):
        options = [[("a", [40, 40, 10, 10], 0), ("b", [65, 65, 5, 5], 1)]]
        # X overlap ends at t=5 exactly when Y overlap begins.
        self.check(_job(options, tracks=[[[0, 45, 30, 5, 5], [10, 55, 40, 5, 5]]]), ["a"])
        self.check(_job(options, tracks=[[[0, 45, 30, 5, 5], [10, 55, 41, 5, 5]]]), ["b"])

    def test_changing_width_and_exact_clearance(self):
        options = [[("a", [40, 40, 10, 10], 0), ("b", [65, 65, 5, 5], 1)]]
        track = [[0, 20, 40, 2, 5], [4, 20, 40, 17, 5], [10, 20, 40, 3, 5]]
        self.check(_job(options, tracks=[track], gap=3), ["a"])
        self.check(_job(options, tracks=[track], gap=4), ["b"])

    def test_half_open_track_and_first_blocked_cue(self):
        options = [[("a", [10, 10, 5, 5], 0)]] * 3
        track = [[10, 10, 10, 5, 5], [30, 10, 10, 5, 5]]
        self.check(_job(options, tracks=[track]), failed="c1")
        end = _job(options, tracks=[track])
        end["cues"] = [dict(end["cues"][0], span=[30, 40])]
        self.check(end, ["a"])

    def test_insets_and_viewport_boundaries(self):
        row = [("x", [6, 1, 10, 10], 0), ("y", [84, 64, 10, 10], 0),
               ("z", [83, 64, 10, 10], 1)]
        self.check(_job([row], insets=[6, 5, 7, 6]), ["z"])

    def test_future_constraints_and_cut(self):
        a, b = ("a", [4, 10, 15, 5], 0), ("b", [4, 50, 15, 5], 2)
        rows = [[a, b], [a, b], [b]]
        self.check(_job(rows, switch=7), ["b", "b", "b"])
        self.check(_job(rows, switch=7, cuts={2}), ["a", "a", "b"])

    def test_cost_tie_prefers_fewer_changes_then_input_order(self):
        z, a = ("z", [2, 2, 8, 8], 0), ("a", [2, 40, 8, 8], 0)
        self.check(_job([[z, a], [a, z]], switch=0), ["z", "z"])
        self.check(_job([[z, a], [a, z]], switch=0, cuts={1}), ["z", "a"])
        costly = ("a", [2, 40, 8, 8], 3)
        self.check(_job([[z, costly], [a]], switch=3), ["a", "a"])

    def test_reproducible_fuzz(self):
        for seed in (231, 508, 1279, 8011):
            rng = Random(seed)
            wins = 0
            for trial in range(128):
                with self.subTest(seed=seed, trial=trial):
                    wins += int(self.check(_random_job(rng)))
            self.assertGreater(wins, 0)
            self.assertLess(wins, 128)


if __name__ == "__main__":
    unittest.main()
