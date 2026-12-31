"""Check discrete percentile endpoints with exact enumeration on small synthetic panels."""

import unittest
from collections import Counter
from itertools import product

from benchmarks.twin import recount, second_opinion
from daymark.live.runner import read_json


class ReviewRecount(unittest.TestCase):
    def test_integer_probability_enclosures_agree_with_brute_force(self):
        for deltas in ([0], [1, 0], [1, -4, 3], [-3, -2, 0, 4], [0, 2, 2, -1, -2]):
            n = len(deltas)
            totals = sorted(map(sum, product(deltas, repeat=n)))
            exact = [totals[(q * len(totals) - 1) // 40] for q in (1, 39)]
            result = recount.quantiles(Counter(deltas).items())
            self.assertEqual(result["totals"], exact)
            self.assertEqual(result["per_person"], [round(x / n, 9) for x in exact])
            self.assertLess(result["mass_error_numerator"] * 10**12, result["denominator"])

    def test_illegal_counts_are_rejected(self):
        for invalid in ([], [(5, 12)], [(0, -1)], [(1, 1), (1, 2)], [(0, True)], [(0, 2059)]):
            with self.assertRaises(ValueError):
                recount.quantiles(invalid)

    def test_public_recount_has_no_survey_input(self):
        report = read_json(second_opinion.RESULT)
        result = recount.check(report)
        self.assertEqual(result["totals"], [76, 252])
        self.assertEqual(report["submissions"]["a"]["primary"]["extra_found"], 164)
        report["submissions"]["a"]["budgets"][1]["selectors"]["support"]["found"] -= 1
        with self.assertRaisesRegex(ValueError, "impossible review totals"):
            recount.check(report)
