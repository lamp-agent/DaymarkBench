"""Independent synthetic checks for reversal direction and reporting boundaries."""

import unittest
from copy import deepcopy
from math import sqrt
from statistics import mean

from benchmarks.twins.orientation import evaluate


def sample():
    rows, scores = [], []
    for i in range(6):
        for item in range(4):
            wanted = int(i % 2 == item % 2)
            rows.append(
                {
                    "person": i,
                    "product": item,
                    "cents": 20 + item,
                    "earlier": wanted,
                    "later": wanted,
                }
            )
            scores.append(
                {
                    "person": i,
                    "product": item,
                    "fold": 0,
                    "half": item // 2,
                    "additive": item + i / 10,
                    "specific": wanted if item < 2 else 1 - wanted,
                }
            )
    return rows, scores


class ReversalDirection(unittest.TestCase):
    def test_opposing_halves(self):
        rows, scores = sample()
        result = evaluate(rows, scores)
        self.assertFalse(result["positive_by_plan"])
        self.assertEqual(result["overall"]["rectangles"], 18)
        self.assertEqual(result["target_half"]["0"]["forecasts"]["specific"]["wins"], 9)
        self.assertEqual(result["target_half"]["1"]["forecasts"]["specific"]["losses"], 9)
        self.assertEqual(result["overall"]["forecasts"]["specific"]["orientation"]["estimate"], 0.5)
        self.assertEqual(result["overall"]["forecasts"]["additive"]["ties"], 18)
        self.assertEqual(result["overall"]["forecasts"]["earlier_response"]["all_correct"], 18)

    def test_filter_by_both_prices_and_fold(self):
        rows, scores = sample()
        rows[1]["cents"] += 1
        for s in scores:
            if s["person"] == 5:
                s["fold"] = 2
        out = evaluate(rows, scores)
        self.assertEqual(out["target_half"]["0"]["rectangles"], 4)
        self.assertEqual(out["target_half"]["1"]["rectangles"], 6)
        self.assertEqual(out["overall"]["represented"], 5)
        actual = out["overall"]["forecasts"]["specific"]["orientation"]
        leave = []
        for i in range(6):
            part = evaluate(
                [r for r in rows if r["person"] != i], [s for s in scores if s["person"] != i]
            )
            leave.append(part["overall"]["forecasts"]["specific"]["orientation"]["estimate"])
        expected = sqrt(5 / 6 * sum((x - mean(leave)) ** 2 for x in leave))
        self.assertAlmostEqual(actual["se"], expected, places=8)

    def test_alignment_and_null_denominator(self):
        rows, scores = sample()
        for index, change in (
            (0, {"product": 42}),
            (3, {"half": 0}),
            (7, {"specific": float("inf")}),
        ):
            mistake = deepcopy(scores)
            mistake[index].update(change)
            with self.assertRaises(ValueError):
                evaluate(rows, mistake)
        for row in rows:
            row["later"] = 1
        result = evaluate(rows, scores)
        self.assertIsNone(result["overall"]["forecasts"]["specific"]["orientation"]["estimate"])
        self.assertFalse(result["positive_by_plan"])

    def test_ties_and_nonclipped_ranks(self):
        rows, scores = sample()
        for r, s in zip(rows, scores, strict=True):
            s["specific"] = 5 + r["later"] * 1e-10
        self.assertEqual(evaluate(rows, scores)["overall"]["forecasts"]["specific"]["ties"], 18)
        for r, s in zip(rows, scores, strict=True):
            s["specific"] = 5 + r["later"]
        result = evaluate(rows, scores)
        self.assertTrue(result["positive_by_plan"])
        self.assertEqual(result["overall"]["forecasts"]["specific"]["all_correct"], 0)
        self.assertEqual(result["overall"]["forecasts"]["specific"]["wins"], 18)
