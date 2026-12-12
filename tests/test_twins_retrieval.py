"""End-to-end scoring checks with small invented panels and artificial policies."""

import unittest
from copy import deepcopy

from benchmarks.twins.orientation_model import _halves, _panel
from benchmarks.twins.retrieval import BUDGETS, CONDITIONS, _design, evaluate


def sample():
    return [
        {"person": p, "product": j, "cents": 10 * j, "earlier": p % 2, "later": (p + j) % 2}
        for p in range(10)
        for j in range(40)
    ]


def trials(rows):
    halves = _halves(_panel(rows))
    for name in CONDITIONS:
        for budget in BUDGETS:
            adaptive = name == "adaptive" and budget >= 2
            paths = {}
            for p in range(10):
                for half in (0, 1):
                    order = list(halves[1 - half])
                    if adaptive:
                        order[1], order[-1] = order[-1], order[1]
                    paths[p, half] = tuple(order[:budget])
            # A privileged scorer fixture. Real selectors never receive these labels.
            scores = [float(r["later"]) if adaptive else 0.25 for r in rows]
            yield name, budget, scores, paths


class RetrievalScoring(unittest.TestCase):
    def test_paired_difference_by_path(self):
        rows = sample()
        result = evaluate(rows, reversed(list(trials(rows))))
        self.assertTrue(result["adaptive_advantage_at_four"])
        self.assertEqual(result["episodes_per_strategy"], 20)
        for k in BUDGETS:
            data = result["adaptive_minus_ranked"][str(k)]
            self.assertEqual(data["orientation"]["estimate"], 0.5 if k >= 2 else 0)
            self.assertEqual(data["different_paths"], 20 if k >= 2 else 0)
            self.assertEqual(data["different_sets"], data["different_paths"])
        self.assertEqual(result["strategies"]["adaptive"]["4"]["accuracy"], 1.0)
        # Raising every second person's price destroys all same-fold exact matches.
        changed = deepcopy(rows)
        for r in changed:
            r["cents"] += r["person"] % 2
        with self.assertRaises(ValueError):
            _design(changed)

    def test_reject_missing_duplicates_or_non_nested(self):
        rows = sample()
        data = list(trials(rows))
        for bad in (data[1:], data + data[-1:]):
            with self.assertRaises(ValueError):
                evaluate(rows, bad)
        for where, mutation in (
            (2, lambda order: order[::-1]),
            (4, lambda order: (order[0],) * len(order)),
            (3, lambda order: (500, *order[1:])),
        ):
            bad = deepcopy(data)
            paths = bad[where][3]
            paths[0, 1] = mutation(paths[0, 1])
            with self.assertRaises(ValueError):
                evaluate(rows, bad)

    def test_matching_first_probe_scores_required(self):
        rows = sample()
        data = list(trials(rows))
        data[-4][2][0] = 12.3
        with self.assertRaisesRegex(ValueError, "identical inputs"):
            evaluate(rows, data)
