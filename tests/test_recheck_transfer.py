"""The new ranking needs only earlier training answers, then selected receipts."""

import unittest

from benchmarks.recheck import analysis, transfer
from daymark.live.runner import read_json


class TransferTests(unittest.TestCase):
    def test_prior_and_feedback_with_no_training_retests(self):
        # Product 1 has a smoothed yes prior of 3/4, products 2 and 3 are unseen.
        observations = [{"product": 1, "cents": 40, "earlier": 1}] * 2
        history = [{"product": j, "cents": 40, "earlier": int(j == 2)} for j in (1, 2, 3)]
        a = transfer.train_early(observations, adaptive=True)(history)
        b = transfer.train_early(observations, adaptive=False)(history)
        self.assertEqual(a.components[1], (0.3, 0.375, 3 / 7))
        self.assertEqual(a.choose([]), 1)
        self.assertEqual(b.choose([]), 1)
        flip = [{"product": 1, "later": 1}]
        same = [{"product": 1, "later": 0}]
        self.assertEqual(b.choose(flip), 2)
        self.assertEqual(b.choose(same), 2)
        self.assertEqual(a.choose(flip), 3)
        self.assertEqual(a.choose(same), 2)

    def test_training_retest_changes_never_reach_new_ranking(self):
        rows = [
            {"person": p, "product": j, "cents": 40, "earlier": (j + p) % 2, "later": p % 2}
            for p in range(10)
            for j in range(9)
        ]
        labels = {k: transfer.POLICIES[k] for k in ("surprise", "fixed", "update")}
        a = transfer.collect(rows, labels)
        for row in rows:
            if row["person"] % 5 != 0:
                row["later"] ^= 1
        b = transfer.collect(rows[::-1], labels)
        self.assertEqual(a[0], b[0])
        self.assertEqual(a[5], b[5])
        for p in a + b:
            self.assertEqual(p["paths"]["surprise"], p["paths"]["fixed"])
        summary = transfer.analyze(rows)
        self.assertEqual(summary, transfer.analyze(rows[::-1]))

    def test_followup_reproduces_first_study_controls(self):
        first = read_json(transfer.RESULT.with_name("results.json"))
        follow = read_json(transfer.RESULT)
        for k, group in follow["budgets"].items():
            scores = group["policies"]
            self.assertEqual(group["fixed_vs_surprise_paths"], 0)
            self.assertEqual(scores["fixed"], scores["surprise"])
            for name in ("surprise", "adaptive"):
                self.assertEqual(scores[name], first["budgets"][k]["policies"][name])
            for name, diff in group["update_minus"].items():
                self.assertEqual(diff["total"], scores["update"]["hits"] - scores[name]["hits"])
                self.assertEqual(diff["total"], sum(z["difference"] for z in diff["folds"]))
                self.assertLessEqual(diff["different_sets"], diff["different_paths"])
                self.assertLessEqual(diff["different_paths"], diff["changed_positions"])
        primary = follow["budgets"]["4"]["update_minus"]["surprise"]
        self.assertEqual(analysis._verdict(primary), follow["primary_update_vs_surprise"])
        self.assertEqual(primary["total"], 21)
        self.assertEqual(analysis._verdict(primary), "inconclusive")
