from __future__ import annotations

import unittest
from collections import Counter
from itertools import combinations, permutations, product

from benchmarks.signals import review, ties
from daymark.live.catalog import digest
from daymark.live.runner import read_json


class DisplayOrderTest(unittest.TestCase):
    def test_equal_distance_from_both_sides(self):
        self.assertEqual(ties._candidates([10000, 400000, 600000, 650000]), (1, 2))
        self.assertEqual(ties._candidates([500001, 499999, 500000]), (2,))

    def test_two_winners_must_come_from_one_order(self):
        # Independent permutations for the two selectors could spuriously
        # create a difference even when the candidate sets are identical.
        self.assertEqual(ties._bounds([0, 1], [0, 1], [0, 1]), (0, 0))
        sets = [s for k in range(1, 4) for s in combinations(range(3), k)]
        for old, new, wrong in product(sets, sets, product((0, 1), repeat=3)):
            effects = []
            for order in permutations(range(3)):
                i = next(x for x in order if x in old)
                j = next(x for x in order if x in new)
                effects.append(wrong[j] - wrong[i])
            self.assertEqual(ties._bounds(old, new, wrong), (min(effects), max(effects)))

    def test_global_order_can_have_a_smaller_range(self):
        # Two review dates switch between two tie sets with opposite outcomes.
        # A shared order must make the same choice each time.
        dates = [((0, 1), (1, 2), (0, 1, 1)), ((0, 1), (1, 2), (1, 0, 0))]
        groups = {}
        for a, b, wrong in dates:
            for sign, options in ((-1, a), (1, b)):
                payoffs = groups.setdefault(options, Counter())
                for j in options:
                    payoffs[j] += sign * wrong[j]
        self.assertEqual(ties._distribution(groups, 3)["histogram"], [[0, 6]])
        self.assertEqual(sum(ties._bounds(*d)[0] for d in dates), -1)
        self.assertEqual(sum(ties._bounds(*d)[1] for d in dates), 1)
        groups[(1, 2)][2] += 1
        self.assertEqual(ties._distribution(groups, 3)["histogram"], [[0, 3], [1, 3]])

    def test_published_counts_and_input_provenance(self):
        source = read_json(review.RESULT)
        report = ties.study(source)
        self.assertEqual(report, read_json(ties.REPORT))
        self.assertEqual(report["reviewed"], 976)
        for forecast, expected in (("P", [45, 38, 62, 14, 85]), ("I", [57, 48, 72, 22, 93])):
            row = report["selector_gains"][forecast]
            common = row["common_permutations"]
            separate = row["separate_order_per_menu"]
            self.assertEqual(common["ahead"], 40320)
            self.assertEqual(
                [
                    common["original"],
                    common["smallest"],
                    common["largest"],
                    separate["smallest"],
                    separate["largest"],
                ],
                expected,
            )
            self.assertEqual(sum(n for _, _, n in separate["bounds_counts"]), report["reviewed"])
        source["fit_sha256"] = "0" * 64
        source["sha256"] = digest({k: v for k, v in source.items() if k != "sha256"})
        with self.assertRaises(ValueError):
            ties.study(source)
        source["openings"].pop()
        with self.assertRaises(ValueError):
            ties.study(source)
