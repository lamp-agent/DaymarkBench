"""Compare allocation scoring to explicit draws and all small hit-count changes."""

import unittest
from copy import deepcopy
from fractions import Fraction as F
from itertools import combinations, product

from benchmarks.joint.allocation import score

ARMS = ("L0", "L1", "H0", "H1")


def _cell(sizes, hits):
    return {k: [n, count] for k, n, count in zip(ARMS, sizes, hits, strict=True)}


def _round(x):
    return float(round(x, 10))


def _draws(sizes, hits):
    # Explicitly assign a fixed number of invitations to every distinct
    # subset of people. Sum expected successes rather than using a contrast.
    rates = [F(k, n) for n, k in zip(sizes, hits, strict=True)]
    population = [0] * sum(sizes[:2]) + [2] * sum(sizes[2:])

    def expectation(invited):
        return sum(rates[group + (i in invited)] for i, group in enumerate(population))

    low = range(sum(sizes[:2]))
    all_draws = [expectation(subset) for subset in combinations(range(sum(sizes)), len(low))]
    return expectation(low), sum(all_draws) / len(all_draws)


class AllocationTests(unittest.TestCase):
    def test_every_small_pair_of_tasks_and_every_feasible_change(self):
        sizes = ((1, 1, 1, 1), (1, 1, 1, 2))
        n = sum(map(sum, sizes))
        draws = [
            {hits: _draws(task, hits) for hits in product(*(range(k + 1) for k in task))}
            for task in sizes
        ]
        cases = {}
        for a, b in product(*draws):
            x, y = draws[0][a], draws[1][b]
            cases[a + b] = ((x[0] + y[0]) / n, (x[1] + y[1]) / n)

        for counts, (priority, random) in cases.items():
            report = score({"A": _cell(sizes[0], counts[:4]), "B": _cell(sizes[1], counts[4:])})
            diff = priority - random
            self.assertEqual(report["priority"], _round(priority))
            self.assertEqual(report["random"], _round(random))
            self.assertEqual(report["diff"], _round(diff))
            self.assertEqual(report["invitations"], 4)
            if not diff:
                self.assertEqual(report["flips"], {"minimum": 0, "before": 0.0, "after": 0.0})
                continue

            # Each arm can reach any other success count by exactly the absolute
            # count difference in individual flips. Search *all* alternatives,
            # including flips that push away from zero or alter several arms.
            best = {}
            sign = 1 if diff > 0 else -1
            for changed, (p, r) in cases.items():
                cost = sum(abs(a - b) for a, b in zip(counts, changed, strict=True))
                oriented = sign * (p - r)
                if cost not in best or oriented < best[cost]:
                    best[cost] = oriented
            minimum = min(k for k, value in best.items() if value <= 0)
            self.assertEqual(
                report["flips"],
                {
                    "minimum": minimum,
                    "before": _round(sign * best[minimum - 1]),
                    "after": _round(sign * best[minimum]),
                },
                counts,
            )

    def test_weighting_smoothing_and_omission(self):
        cells = {
            "A": _cell((1, 1, 3, 3), (0, 1, 3, 0)),
            "B": _cell((1, 1, 1, 1), (1, 0, 0, 1)),
        }
        before = deepcopy(cells)
        result = score(cells)
        self.assertEqual(cells, before)
        self.assertEqual(score(dict(reversed(list(cells.items())))), result)
        self.assertEqual(
            result,
            {
                "n": 12,
                "invitations": 4,
                "smallest": 1,
                "priority": _round(F(2, 3)),
                "random": _round(F(7, 12)),
                "none": _round(F(2, 3)),
                "all": _round(F(1, 3)),
                "diff": _round(F(1, 12)),
                "smoothed_diff": _round(F(11, 180)),
                "consistent": False,
                "tasks": {
                    "A": {
                        "n": 8,
                        "invitations": 2,
                        "priority": 1.0,
                        "random": 0.625,
                        "none": 0.75,
                        "all": 0.25,
                        "diff": 0.375,
                        "omitted_diff": -0.5,
                    },
                    "B": {
                        "n": 4,
                        "invitations": 2,
                        "priority": 0.0,
                        "random": 0.5,
                        "none": 0.5,
                        "all": 0.5,
                        "diff": -0.5,
                        "omitted_diff": 0.375,
                    },
                },
                "flips": {"minimum": 1, "before": _round(F(1, 12)), "after": _round(-F(1, 24))},
            },
        )

    def test_single_task_and_identical_rates(self):
        result = score({"single": _cell((3, 6, 9, 12), (1, 2, 3, 4))})
        self.assertIsNone(result["tasks"]["single"]["omitted_diff"])
        self.assertFalse(result["consistent"])
        self.assertEqual(result["smallest"], 3)
        for key in ("priority", "random", "none", "all"):
            self.assertEqual(result[key], _round(F(1, 3)))
        self.assertEqual(result["flips"], {"minimum": 0, "before": 0.0, "after": 0.0})

    def test_consistency_is_strict_on_omissions_not_individual_tasks(self):
        positive = _cell((1,) * 4, (0, 1, 1, 0))
        negative = _cell((1,) * 4, (1, 0, 0, 0))
        self.assertFalse(score({"A": positive})["consistent"])
        cells = {"A": positive, "B": positive, "C": negative}
        self.assertTrue(score(cells)["consistent"])
        cells["C"]["H1"][1] = 1
        report = score(cells)
        self.assertGreater(report["diff"], 0)
        self.assertEqual(report["tasks"]["A"]["omitted_diff"], 0)
        self.assertFalse(report["consistent"])

    def test_subdisplay_effect_and_large_counts_remain_exact(self):
        count = 10**15
        small = _cell((count,) * 4, (0, 1, 0, 0))
        result = score({"A": small, "B": small})
        self.assertEqual(result["diff"], 0.0)
        self.assertTrue(result["consistent"])
        self.assertEqual(result["flips"]["minimum"], 2)
        large = _cell((count,) * 4, (0, count, count, 0))
        self.assertEqual(score({"A": large})["flips"]["minimum"], 2 * count)

    def test_input_contract(self):
        valid = _cell((1,) * 4, (0, 1, 0, 1))
        for invalid in (None, [], {}, {"": valid}, {"   ": valid}, {0: valid}, {"A": []}):
            with self.assertRaises(ValueError):
                score(invalid)
        for label in ARMS:
            partial = valid.copy()
            del partial[label]
            with self.assertRaises(ValueError):
                score({"A": partial})
        with self.assertRaises(ValueError):
            score({"A": valid | {"extra": [1, 1]}})
        for bad in (
            None,
            {},
            [],
            (1, 1),
            [1],
            [1, 1, 0],
            [True, 1],
            [1, True],
            [2, 1.0],
            [F(2), 1],
            [0, 0],
            [-1, 0],
            [1, -1],
            [1, 2],
        ):
            with self.assertRaises(ValueError):
                score({"A": valid, "B": valid | {"L1": bad}})
