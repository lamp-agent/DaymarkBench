"""Donor selection, tie handling, and scenario sensitivity at the declared budget."""

import itertools
import unittest
from copy import deepcopy
from fractions import Fraction

from benchmarks.review import checks, source, study
from daymark.live.runner import read_json


class DonorTests(unittest.TestCase):
    def setUp(self):
        self.names = ["Claude A", "Claude B", "Gemini C", "Qwen D", "GPT-OSS E"]
        self.rows = []
        for i in range(7):
            models = {}
            for j, name in enumerate(self.names):
                models[name] = dict(
                    zip(
                        ["act", "equivalent", "observed"],
                        [int(i != j), int(i < j), 5 - int(j == 4 and i == 1)],
                        strict=True,
                    )
                )
            self.rows.append({"models": models, "dissent": i % 4})

    def test_single_donor_is_average_of_allocations(self):
        picks = checks.donor_picks(self.rows, self.names[0], self.names)
        for key in picks:
            self.assertEqual(sum(picks[key]), 5)
        # B, C and D each have a different number of top-scoring rows.
        # In E one observation is missing, so exclude the entire donor.
        self.assertEqual(
            picks["single_equivalent"][-1], (Fraction(4, 6) + Fraction(3, 5) + Fraction(2, 4)) / 3
        )
        self.assertEqual(picks["complete_equivalent"][-1], Fraction(2, 4))
        changed = deepcopy(self.rows)
        for row in changed:
            row["models"][self.names[0]].update(observed=0, equivalent=0, act=5)
        self.assertEqual(picks, checks.donor_picks(changed, self.names[0], self.names))

    def test_exclusion_removes_other_member_of_family_only_from_outside_score(self):
        before = checks.donor_picks(self.rows, self.names[0], self.names)
        for row in self.rows:
            row["models"]["Claude B"]["equivalent"] = 5
        after = checks.donor_picks(self.rows, self.names[0], self.names)
        self.assertEqual(before["outside_family"], after["outside_family"])
        self.assertNotEqual(before["single_equivalent"], after["single_equivalent"])

    def test_pinned_counts_cross_check_with_independent_tie_enumeration(self):
        data = read_json(source.COUNTS)
        result = checks.checks(data)
        rows = data["scenarios"]
        budget = study.BUDGET
        # Verify the actual single-donor result by averaging the yields of every
        # possible donor. Compute the fractional boundary directly from sorted rows.
        complete = [
            m for m in source.ENDPOINTS if all(s["models"][m]["observed"] == 5 for s in rows)
        ]
        self.assertEqual(len(complete), 8)
        total = Fraction()
        for target in source.ENDPOINTS:
            donors = [m for m in complete if m != target]
            for donor in donors:
                ordered = sorted(rows, key=lambda s: -s["models"][donor]["equivalent"])
                left = budget
                for _, group in itertools.groupby(
                    ordered, lambda s, donor=donor: s["models"][donor]["equivalent"]
                ):
                    tied = list(group)
                    available = sum(s["dissent"] * s["models"][target]["equivalent"] for s in tied)
                    taken = min(left, len(tied))
                    total += Fraction(available * taken, len(tied) * len(donors))
                    left -= taken
        self.assertAlmostEqual(
            float(total), result["targets"]["votes"]["yields"]["single_equivalent"]
        )
        self.assertEqual(result["distinct_inclusion_vectors"]["peers"], 1)
        for name, table in result["targets"].items():
            self.assertEqual(len(table["selected"]), 5)
            self.assertEqual(len(table["removals"]["scenario"]), 29)
            self.assertEqual(len(table["removals"]["pair_id"]), 15)
            negative = [r["omit"] for r in table["removals"]["scenario"] if r["primary"] < 0]
            self.assertEqual(
                negative, [] if name == "votes" else [["rev_subscription_cancel_p01_low"]]
            )
