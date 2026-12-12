"""Exact review-budget checks on invented scenarios. No source files required."""

import unittest
from copy import deepcopy
from fractions import Fraction as F
from itertools import chain, permutations, product
from unittest.mock import patch

from benchmarks.review import study


def _cell(act, observed, equivalent, invalid=0):
    return {"act": act, "invalid": invalid, "observed": observed, "equivalent": equivalent}


def _panel():
    # For T, 7 trials are absent. Scenario E has no T tool observations at all.
    # Donor pairs below give (observed, strictly matching) counts.
    cases = [
        ("A", 3, _cell(0, 4, 2, 5), (1, 1), (4, 0)),
        ("B", 2, _cell(5, 5, 3), (2, 1), (4, 2)),
        ("C", 1, _cell(4, 4, 4, 1), (5, 0), (5, 0)),
        ("D", 0, _cell(1, 5, 5), (5, 5), (5, 5)),
        ("E", 2, _cell(3, 0, 0), (2, 1), (4, 3)),
    ]
    return [
        {"id": name, "dissent": d, "models": {"T": target, "X": _cell(1, *x), "Y": _cell(2, *y)}}
        for name, d, target, x, y in cases
    ]


def _orders(*groups):
    # Independent oracle. Average every ordering of the tied groups explicitly.
    return [
        tuple(chain.from_iterable(parts)) for parts in product(*(permutations(g) for g in groups))
    ]


def _expected(orders, budget, yields):
    return F(sum(sum(yields[s] for s in order[:budget]) for order in orders), len(orders))


class ReviewRankingTests(unittest.TestCase):
    def test_boundary_tie_is_symmetric_exact_and_order_independent(self):
        scores = [F(1, 3), F(1, 3) + F(1, 10**40), F(1, 3), F(1, 3), F()]
        # The tiny gap is lost in floating point. Exact comparison leaves a
        # three-way boundary tie and one certain selection at budget three.
        for order in permutations(range(5)):
            shown = [scores[i] for i in order]
            expected = [F(2, 3), F(1), F(2, 3), F(2, 3), F(0)]
            picks = study.inclusion(shown, 3)
            self.assertEqual(picks, [expected[i] for i in order])
            self.assertTrue(all(isinstance(p, F) for p in picks))
        for k in range(6):
            self.assertEqual(sum(study.inclusion(scores, k)), k)
            self.assertEqual(study.inclusion([7] * 5, k), [F(k, 5)] * 5)
        for bad in (-1, 6, True, 1.0):
            with self.assertRaises(ValueError):
                study.inclusion(scores, bad)

    def test_peer_rate_pools_observed_denominators_and_uses_exact_matches(self):
        rows = _panel()
        # One match in one trial and zero in four gives 1/5, not 1/2.
        self.assertEqual(
            study.priorities(rows, "T"),
            {
                "uniform": [0] * 5,
                "self": [0, 5, 4, 1, 3],
                "peers": [F(1, 5), F(1, 2), 0, 1, F(2, 3)],
                "votes": [3, 2, 1, 0, 2],
                "votes_self": [0, 10, 4, 0, 6],
                "votes_peers": [F(3, 5), 1, 0, 0, F(4, 3)],
            },
        )
        # Simulate every observed call selecting the proposed tool, including
        # calls with different arguments. Only strict matches count as hits.
        for scenario in rows:
            for counts in scenario["models"].values():
                counts["candidate_tool_selected"] = counts["observed"]
                counts["same_tool_non_equivalent"] = counts["observed"] - counts["equivalent"]
        self.assertEqual(study.priorities(rows, "T")["peers"][0], F(1, 5))
        self.assertEqual(study.curve(rows, "T", "votes"), study.curve(_panel(), "T", "votes"))
        rows[0]["models"]["X"] = _cell(3, 0, 0)
        rows[0]["models"]["Y"] = _cell(1, 0, 0)
        with self.assertRaisesRegex(ValueError, "no donor trials"):
            study.priorities(rows, "T")

    def test_ranking_never_needs_target_tool_counts_or_missingness(self):
        for target in ("T", "X", "Y"):
            rows = _panel()
            expected = study.priorities(rows, target)
            for scenario in rows:
                own = scenario["models"][target]
                scenario["models"][target] = {"act": own["act"]}
            self.assertEqual(study.priorities(rows, target), expected)
            for n, e in ((0, 0), (5, 0), (5, 5)):
                for scenario in rows:
                    scenario["models"][target].update(observed=n, equivalent=e)
                self.assertEqual(study.priorities(rows, target), expected)

    def test_vote_free_and_donor_free_rankings_have_separate_inputs(self):
        rows = _panel()
        before = study.priorities(rows, "T")
        for scenario in rows:
            scenario["dissent"] = 3 - scenario["dissent"]
        altered = study.priorities(rows, "T")
        for name in ("uniform", "self", "peers"):
            self.assertEqual(before[name], altered[name])
        for scenario in rows:
            scenario["models"]["X"]["equivalent"] = 0
        after = study.priorities(rows, "T")
        for name in ("uniform", "self", "votes", "votes_self"):
            self.assertEqual(altered[name], after[name])
        self.assertNotEqual(altered["peers"], after["peers"])


class ReviewCurveTests(unittest.TestCase):
    def test_hand_counts_for_both_targets_and_oracle_reordering(self):
        # A..E expose (6,6,4,0,0) call-vote comparisons but (2,3,0,0,0)
        # majority-opposed calls. All six prospective orderings stay fixed.
        rows = _panel()
        original = deepcopy(rows)
        votes = study.curve(rows, "T", "votes")
        majority = study.curve(rows, "T", "majority")
        self.assertEqual(rows, original)
        self.assertEqual((votes["total"], majority["total"]), (16, 5))
        self.assertEqual(
            votes["yields"],
            {
                "uniform": [F(16 * k, 5) for k in range(6)],
                "self": [0, 6, 10, 10, 10, 16],
                "peers": [0, 0, 0, 6, 12, 16],
                "votes": [0, 6, 9, 12, 16, 16],
                "votes_self": [0, 6, 6, 10, 13, 16],
                "votes_peers": [0, 0, 6, 12, 14, 16],
                "hindsight": [0, 6, 12, 16, 16, 16],
            },
        )
        self.assertEqual(
            majority["yields"],
            {
                "uniform": list(range(6)),
                "self": [0, 3, 3, 3, 3, 5],
                "peers": [0, 0, 0, 3, 5, 5],
                "votes": [0, 2, F(7, 2), 5, 5, 5],
                "votes_self": [0, 3, 3, 3, 4, 5],
                "votes_peers": [0, 0, 3, 5, 5, 5],
                "hindsight": [0, 3, 5, 5, 5, 5],
            },
        )
        for name, outcome in (("votes", votes), ("majority", majority)):
            self.assertEqual(outcome["missing"], 7)
            self.assertEqual(study.curve(rows[::-1], "T", name), outcome)
            for intervals in outcome["contrasts"].values():
                self.assertEqual(intervals[0], [0, 0, 0])
                self.assertEqual(intervals[-1], [0, 0, 0])
        with self.assertRaises(ValueError):
            study.curve(rows, "T", "other")

    def test_missing_bounds_match_every_joint_completion_and_tie_order(self):
        # Fix the observed rankings before any hypothetical completion.
        ranks = {
            "self": _orders("B", "C", "E", "D", "A"),
            "peers": _orders("D", "E", "B", "A", "C"),
            "votes": _orders("A", "BE", "C", "D"),
            "votes_peers": _orders("E", "B", "A", "CD"),
        }
        for outcome, weights in (("votes", (3, 2, 1, 0, 2)), ("majority", (1, 1, 0, 0, 1))):
            result = study.curve(_panel(), "T", outcome)
            for key, left, right in (
                ("primary", "peers", "self"),
                ("secondary", "votes_peers", "votes"),
            ):
                for k in range(6):
                    deltas = []
                    for bits in product((0, 1), repeat=7):
                        # One shared realization for both sides of the difference.
                        calls = (2 + bits[0], 3, 4 + bits[1], 5, sum(bits[2:]))
                        values = {s: w * n for s, w, n in zip("ABCDE", weights, calls, strict=True)}
                        deltas.append(
                            _expected(ranks[left], k, values) - _expected(ranks[right], k, values)
                        )
                    expected = [min(deltas), deltas[0], max(deltas)]
                    with self.subTest(outcome=outcome, contrast=key, budget=k):
                        self.assertEqual(result["contrasts"][key][k], expected)

    def test_zero_weight_missing_outcomes_cancel_and_inputs_align(self):
        weights = [F(-1, 3), F(1, 2), F(-1, 6), F(0)]
        # Observed -1 + 1 - 1 = -1. The common last scenario cannot
        # change the contrast even if all 15 comparisons are unobserved.
        self.assertEqual(study.bounds(weights, [3, 2, 6, 0], [3, 4, 0, 15]), [-2, -1, 1])
        for counts, gaps in (([1], [2] * 4), ([1] * 4, [2])):
            with self.assertRaises(ValueError):
                study.bounds(weights, counts, gaps)

    def test_no_strict_matches_has_zero_observed_yield_and_nonzero_uncertainty(self):
        rows = _panel()
        for scenario in rows:
            scenario["models"]["T"]["equivalent"] = 0
        result = study.curve(rows, "T", "votes")
        self.assertEqual(result["total"], 0)
        self.assertTrue(all(series == [0] * 6 for series in result["yields"].values()))
        self.assertEqual(result["contrasts"]["primary"][2], [-1, 0, 10])


class ReviewAggregationTests(unittest.TestCase):
    def test_all_wins_and_all_ties_obey_strict_sign_rules(self):
        # Self drops A while peers drop B. Both vote-aware methods pick A,
        # the sole scenario with dissent, so their contrast ties everywhere.
        rows = [
            {
                "id": s,
                "dissent": 3 if s == "A" else 0,
                "models": {
                    f"m{i}": _cell(0 if s == "A" else 5, 5, 0 if s == "B" else 4) for i in range(10)
                },
            }
            for s in "ABCDEF"
        ]
        with patch.object(study.source, "validate"):
            results = study.study({"source": "synthetic", "scenarios": rows})
        for target in results["targets"].values():
            at_five = target["at_five"]
            self.assertEqual(at_five["primary"]["wins"], 10)
            self.assertEqual(at_five["secondary"]["ties"], 10)
            for flag in ("positive_sum", "consistent"):
                self.assertTrue(at_five["primary"][flag])
                self.assertFalse(at_five["secondary"][flag])

    def test_positive_sum_requires_separate_unanimity_check(self):
        # Four common scenarios are always selected by peers and self.
        # Peers use the last slot for A. Only model 8's own ranking picks A.
        rows = []
        for scenario in "ABCDEF":
            models = {}
            for i in range(10):
                if scenario == "A":
                    act = 5 if i == 8 else 0
                    counts = _cell(act, 5, 0 if i == 9 else 4, int(act == 0))
                elif scenario == "B":
                    act = 0 if i == 8 else 5
                    counts = _cell(act, 4 if i == 9 else 5, 2 if i == 9 else 0, int(act == 0))
                else:
                    counts = _cell(5, 5, 5)
                models[f"m{i}"] = counts
            rows.append(
                {"id": scenario, "dissent": {"A": 3, "B": 2}.get(scenario, 0), "models": models}
            )

        # The release-specific source validator requires 29 fixed scenario IDs.
        # This unit test exercises aggregation on six invented scenarios only.
        fixture = {"source": "synthetic", "scenarios": rows}
        with patch.object(study.source, "validate") as validate:
            result = study.study(fixture)
        validate.assert_called_once_with(fixture)
        self.assertEqual(
            (result["judgments"], result["invalid"], result["matches"]), (300, 10, 238)
        )
        self.assertEqual(result["budget"], 5)
        for outcome, interval in (("votes", [90, 92, 92]), ("majority", [29, 30, 30])):
            stats = result["targets"][outcome]
            self.assertEqual(stats["all"]["missing"], 1)
            self.assertEqual(stats["all"]["contrasts"]["primary"][5], interval)
            self.assertEqual(
                stats["at_five"]["primary"],
                {"wins": 8, "ties": 1, "losses": 1, "positive_sum": True, "consistent": False},
            )
