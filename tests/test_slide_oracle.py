"""Exhaustively check every integer shift of a common slot on small inputs."""
from copy import deepcopy
from pathlib import Path
from random import Random
import sys
import unittest

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import cuelane
from test_cuelane_oracle import _free, _job


def oracle(job, slot, limit):
    """Enumerate offsets, using rational edge crossings for each shifted box."""
    fixed = [(c, next(o for o in c["options"] if o["id"] == slot)) for c in job["cues"]]
    legal = []
    for shift in range(-limit, limit + 1):
        for cue, option in fixed:
            x, y, w, h = option["rect"]
            if not _free(job, cue, {"rect": [x + shift, y, w, h]}):
                break
        else:
            legal.append(shift)
    if not legal:
        return {"ok": False, "code": "NO_COMMON_SHIFT"}
    intervals = []
    for x in legal:
        if intervals and intervals[-1][1] + 1 == x:
            intervals[-1][1] = x
        else:
            intervals.append([x, x])
    return {"ok": True, "dx": min(legal, key=lambda x: (abs(x), x)), "allowed": intervals}


def _cases():
    for seed in (67, 518, 933, 6217):
        rng = Random(seed)
        for i in range(64):
            limit = rng.randint(1, 9)
            n = rng.randint(1, 4)
            rows = []
            for j in range(n):
                x = rng.choice([rng.randint(32, 58), rng.randint(-5, 91)])
                rect = [x, rng.randint(15, 55), rng.randint(2, 21), rng.randint(2, 14)]
                row = [("chosen", rect, rng.randint(1, 21)), ("other", [5, 6, 10, 4], 0)]
                rng.shuffle(row)
                rows.append(row)
            tracks = []
            for _ in range(rng.randint(0, 3)):
                times = sorted(rng.sample(range(10*n+4), rng.randint(2, 5)))
                tracks.append([[t, rng.randint(-20, 110), rng.randint(2, 68),
                                rng.randint(1, 31), rng.randint(1, 18)] for t in times])
            job = _job(rows, tracks=tracks, gap=rng.randint(0, 4), switch=rng.randint(0, 7),
                       cuts={j for j in range(1, n) if rng.randrange(4) == 0},
                       insets=[rng.randint(0, 8) for _ in range(4)])
            for cue in job["cues"]:
                cue["span"][1] -= rng.randint(0, 3)
            yield seed, i, job, limit
    # Broad random tracks tend to erase entire ranges. These narrow tracks
    # leave disconnected islands and test whether all of them are returned.
    rng = Random(3271)
    for i in range(64):
        rows = [[("chosen", [50, 30, rng.randint(1, 3), 5], 0)]]
        tracks = []
        for x in rng.sample(range(40, 61), rng.randint(1, 4)):
            tracks.append([[t, x + rng.randint(-1, 1), rng.randint(28, 33),
                            rng.randint(1, 3), 6] for t in (0, 3, 10)])
        yield 3271, i, _job(rows, tracks=tracks, gap=rng.randint(0, 1)), 18


class SlideOracleTests(unittest.TestCase):
    def check(self, job, limit, intervals=None, dx=None):
        expected = oracle(job, "chosen", limit)
        if intervals is not None:
            self.assertEqual(expected.get("allowed", []), intervals)
            self.assertEqual(expected.get("dx"), dx)
        sample = deepcopy(job)
        got = cuelane.slide(sample, "chosen", limit)
        self.assertEqual(job, sample, "slide must not change the input")
        for key, value in expected.items():
            self.assertEqual(got[key], value, (job, limit, got))
        if expected["ok"]:
            self.assertIs(type(got["dx"]), int)
            self.assertTrue(all(type(x) is int for pair in got["allowed"] for x in pair))
        return expected["ok"]

    def test_equal_distance_prefers_negative_and_keeps_touching_edges(self):
        rows = [[("chosen", [45, 10, 10, 6], 0)]]
        block = [[0, 49, 10, 2, 6], [10, 49, 10, 2, 6]]
        self.check(_job(rows, tracks=[block]), 12, [[-12, -6], [6, 12]], -6)
        self.check(_job(rows, tracks=[block]), 6, [[-6, -6], [6, 6]], -6)
        self.check(_job(rows, tracks=[block]), 5, [])

    def test_single_integer_at_limit_and_vertical_insets(self):
        rows = [[("chosen", [40, 10, 10, 6], 0)]]
        self.check(_job(rows, insets=(47, 10, 43, 64)), 7, [[7, 7]], 7)
        self.check(_job(rows, insets=(47, 11, 43, 63)), 7, [])

    def test_two_feasible_cues_but_no_common_shift(self):
        spare = ("other", [25, 45, 8, 6], 0)
        rows = [[spare, ("chosen", [4, 9, 10, 4], 1)], [("chosen", [86, 9, 10, 4], 1), spare]]
        inset = (5, 0, 5, 0)
        self.check(_job(rows[:1], insets=inset), 6, [[1, 6]], 1)
        self.check(_job(rows[1:], insets=inset), 6, [[-6, -1]], -1)
        self.check(_job(rows, insets=inset, cuts={1}), 6, [])

    def test_fast_crossing_between_integer_times(self):
        rows = [[("chosen", [40, 10, 10, 4], 0)]]
        track = [[4, -140, 10, 1, 1], [5, 1140, 10, 1, 1]]
        self.check(_job(rows, tracks=[track]), 18, [])

    def test_width_and_height_change_with_gap(self):
        rows = [[("chosen", [55, 10, 8, 6], 0)]]
        track = [[0, 40, 2, 1, 3], [4, 40, 2, 16, 12], [10, 40, 2, 5, 2]]
        self.check(_job(rows, tracks=[track], gap=2), 30, [[-30, -25], [3, 30]], 3)

    def test_ending_cue_and_starting_obstacle_do_not_overlap(self):
        rows = [[("chosen", [45, 10, 10, 6], 0)], [("chosen", [47, 50, 10, 6], 0)]]
        track = [[10, 0, 8, 100, 20], [20, 0, 8, 100, 20]]
        self.check(_job(rows, tracks=[track]), 5, [[-5, 5]], 0)

    def test_separated_holes_and_a_single_surviving_center(self):
        rows = [[("chosen", [50, 10, 2, 6], 0)]]
        tracks = [[[0, x, 10, 2, 6], [10, x, 10, 2, 6]] for x in (48, 52)]
        self.check(_job(rows, tracks=tracks), 6, [[-6, -4], [0, 0], [4, 6]], 0)

    def test_reproducible_cases(self):
        count = solved = 0
        for seed, i, job, limit in _cases():
            with self.subTest(seed=seed, index=i):
                solved += self.check(job, limit)
                count += 1
        self.assertEqual(count, 320)
        self.assertGreater(solved, 0)
        self.assertLess(solved, count)


if __name__ == "__main__":
    unittest.main()
