"""Exercise the denominator and direction choices in the layout sensitivity check."""

import unittest
from collections import Counter
from itertools import product

from benchmarks.panel import matched, recovery
from daymark.live.catalog import digest
from daymark.live.runner import read_json


class MatchedDenominators(unittest.TestCase):
    def test_impossible_month_kept_only_in_the_primary_denominator(self):
        dates = [[1, 0, 1], [0, 2, 2]]
        edits = [[2, None, 4], [2, None, 9]]
        row = matched.summarize(dates, edits)
        self.assertEqual(row["all_dates"], [2, 4])
        self.assertEqual(row["feasible_dates"], [2, 2])
        self.assertEqual(row["all_contrast"], "more_edits")
        self.assertEqual(row["feasible_contrast"], "same_dates")
        self.assertEqual(row["edits"], [3, 5.5])
        self.assertEqual(
            row["paired_months"],
            {"more_edits": 1, "same_edits": 1, "fewer_edits": 0, "same_dates": 0},
        )

    def test_which_order_was_first_does_not_affect_the_sign(self):
        for a, b, x, y in product(range(3), repeat=4):
            self.assertEqual(matched.direction((a, b), (x, y)), matched.direction((b, a), (y, x)))
        self.assertEqual(matched.direction((3, 1), (1, 3)), "fewer_edits")
        self.assertEqual(matched.direction((3, 3), (3, 3)), "same_dates")

    def test_bad_counts_and_unpaired_cases_do_not_drop_out(self):
        for dates, edits in [
            ([[1], [2]], [[None], [1]]),
            ([[1], [2]], [[None], [None]]),
            ([[1], [2]], [[0], [17]]),
            ([[1], [2]], [[False], [2]]),
            ([[1], [5]], [[0], [1]]),
            ([[1], [1, 2]], [[3], [1]]),
            ([[1], [1]], [[3, 2], [1, 4]]),
            ([[1]], [[0]]),
        ]:
            with self.assertRaises(ValueError):
                matched.summarize(dates, edits)

    def test_all_registered_pairs_and_feasible_contrasts(self):
        table = read_json(matched.REPORT)
        source = read_json(recovery.REPORT)
        self.assertEqual(table.pop("sha256"), digest(table))
        self.assertEqual(table["recovery_sha256"], source["sha256"])
        self.assertEqual(table["excluded"], [19, 59])
        self.assertEqual(table["distinct_order_pairs"], 13)
        models = table["models"]
        self.assertEqual(len(models), 15)
        totals = Counter()
        for tag, row in models.items():
            directions = ("forward", "reverse")
            sides = [source["models"][tag][k]["rows"] for k in directions]
            dates = [row[k]["dates"] for k in directions]
            edits = [[r["minimum_edits"] for r in arm] for arm in sides]
            self.assertEqual([len(ds) for ds in dates], [64, 64])
            for k, val in matched.summarize(dates, edits).items():
                self.assertEqual(row[k], val)
            self.assertEqual(row["feasible"], 62)
            self.assertEqual(sum(row["paired_months"].values()), 62)
            totals.update(row["paired_months"])
        self.assertEqual(
            totals, {"more_edits": 303, "fewer_edits": 29, "same_edits": 19, "same_dates": 579}
        )
        for tag in ("danube500", "olmo2_1"):
            self.assertEqual(models[tag]["all_dates"], [12, 14])
            self.assertEqual(models[tag]["feasible_dates"], [12, 12])
            self.assertEqual([models[tag][k]["dates"][19] for k in directions], [0, 2])
        forward = models["q27"]["forward"]
        self.assertEqual(forward["early_inputs"], 5)
        self.assertEqual(forward["early_with_interim_miss"], 11)
        self.assertEqual(forward["day_3_checks"], 39)
        self.assertEqual(sorted(forward["early_by_opening"].values()), [0, 4, 7, 8])
