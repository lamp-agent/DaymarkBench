"""Synthetic only. These tests need no survey files, network or nonstandard packages."""

import unittest
from copy import deepcopy
from hashlib import sha256
from math import exp, log
from random import Random

from benchmarks.twins import memory


def _panel():
    # For people 0 and 5, the other four folds split evenly at every offer.
    return [
        {
            "person": person,
            "product": product,
            "cents": 199 + product,
            "earlier": int(1 <= person <= 4),
            "later": product % 2,
            "predictions": {"other": person % 2},
        }
        for person in range(10)
        for product in range(40)
    ]


def _calls(panel):
    return {(row["person"], row["product"]): row["predictions"] for row in memory.predict(panel)}


def _fit(odds, history):
    # Independent oracle. Search directly for the best personal intercept.
    low, high = -40.0, 40.0
    for _ in range(70):
        offset = (low + high) / 2
        gradient = -offset
        for (yes, no), response in history:
            p = 1 / (1 + exp(-log(yes / no) - offset))
            gradient += response - p
        if gradient < 0:
            high = offset
        else:
            low = offset
    return int(log(odds[0] / odds[1]) + (low + high) / 2 >= 0)


class MemoryTests(unittest.TestCase):
    def test_preserves_rows_and_ignores_future_and_other_models(self):
        rows = _panel()
        frozen = deepcopy(rows)
        output = memory.predict(rows)
        self.assertEqual(rows, frozen)
        self.assertEqual(memory.PREDICTIONS, ("earlier_0", "earlier_4", "earlier_12", "earlier_39"))
        for old, new in zip(rows, output, strict=True):
            self.assertIsNot(old, new)
            self.assertEqual({**new, "predictions": old["predictions"]}, old)
            self.assertEqual(tuple(new["predictions"]), memory.PREDICTIONS)
            self.assertLessEqual(set(new["predictions"].values()), {0, 1})
        expected = _calls(rows)
        for row in rows:
            row["later"] ^= 1
            row["predictions"] = {"foreign": None}
        self.assertEqual(_calls(rows), expected)
        for row in rows:
            del row["later"], row["predictions"]
        self.assertEqual(_calls(rows), expected)

    def test_split_and_calls_independent_of_row_order(self):
        rows = _panel()
        for row in rows:
            row["person"] = 100 + 7 * row["person"]
        split = {100 + 7 * i: i % 5 for i in range(10)}
        expected = _calls(rows)
        Random(13).shuffle(rows)
        self.assertEqual(memory.fold_map(rows), split)
        self.assertEqual(_calls(rows), expected)
        for p in range(40):
            self.assertEqual(expected[100, p]["earlier_0"], expected[135, p]["earlier_0"])

    def test_other_people_in_held_out_fold_do_not_change_any_call(self):
        rows = _panel()
        before = _calls(rows)
        for row in rows:
            if row["person"] == 5:
                row["earlier"] = 1
        after = _calls(rows)
        for product in range(40):
            self.assertEqual(before[0, product], after[0, product])
        # A training participant can change the same offer prior.
        for row in rows:
            if row["person"] == 1:
                row["earlier"] = 0
        self.assertEqual(before[0, 0]["earlier_0"], 1)
        self.assertEqual(_calls(rows)[0, 0]["earlier_0"], 0)

    def test_target_excluded_and_history_budgets_nested(self):
        rows = _panel()
        order = sorted(
            range(40),
            key=lambda i: sha256(f"price-history-v1/0/{i}".encode()).digest(),
        )
        target, *others = order
        for product, y in zip(others, [1] * 4 + [0] * 8 + [1] * 27, strict=True):
            rows[product]["earlier"] = y
        expected = {"earlier_0": 1, "earlier_4": 1, "earlier_12": 0, "earlier_39": 1}
        self.assertEqual(_calls(rows)[0, target], expected)
        rows[target]["earlier"] = 1
        self.assertEqual(_calls(rows)[0, target], expected)
        for product in others[12:]:
            rows[product]["earlier"] = 0
        self.assertEqual(_calls(rows)[0, target], {**expected, "earlier_39": 0})

        # Put every prefix close enough to the boundary that admitting the
        # target in slot one would flip the decision for a target yes.
        positive = {0, *range(4, 8), *range(12, 26)}
        for i, product in enumerate(others):
            rows[product]["earlier"] = int(i in positive)
        for answer in (0, 1):
            rows[target]["earlier"] = answer
            self.assertEqual(list(_calls(rows)[0, target].values()), [1, 0, 0, 0])

    def test_exact_price_prior_and_unseen_fallback(self):
        rows = _panel()
        for r in rows:
            if r["product"] == 0:
                r["earlier"] = int(r["person"] != 8)
                r["cents"] = 100 if r["person"] in (0, 8) else 101
        self.assertEqual(_calls(rows)[0, 0]["earlier_0"], 0)
        rows[0]["cents"] = 102
        self.assertEqual(_calls(rows)[0, 0]["earlier_0"], 1)
        # One training no with add-one smoothing gives prior odds 1:2.
        odds = memory._training_odds(memory._project(rows), memory.fold_map(rows), 0)
        self.assertEqual(odds[0, 100], (1, 2))
        self.assertEqual(odds[0, 101], (8, 1))
        self.assertNotIn((0, 102), odds)

    def test_boundary_rule_matches_direct_intercept_fit(self):
        rng = Random(42)
        for _ in range(30):
            odds = (rng.randint(1, 30), rng.randint(31, 40))
            history = [
                ((rng.randint(1, 40), rng.randint(1, 40)), rng.randint(0, 1)) for _ in range(39)
            ]
            expected = [_fit(odds, history[:n]) for n in (0, 4, 12, 39)]
            self.assertEqual(list(memory._decisions(odds, iter(history)).values()), expected)
        # Saying yes to easy offers conveys little evidence of extra willingness.
        easy = memory._decisions((1, 2), iter([((100, 1), 1)] * 39))
        neutral = memory._decisions((1, 2), iter([((1, 1), 1)] * 39))
        self.assertEqual(easy["earlier_39"], 0)
        self.assertEqual(neutral["earlier_39"], 1)

    def test_rejects_incomplete_or_ambiguous_inputs(self):
        rows = _panel()
        with self.assertRaisesRegex(ValueError, "five people"):
            memory.predict(rows[:160])
        with self.assertRaisesRegex(ValueError, "40 distinct"):
            memory.predict(rows[:-1])
        with self.assertRaisesRegex(ValueError, "duplicate product"):
            memory.predict([*rows, {**rows[0], "cents": 555}])
        rows[0]["earlier"] = 2
        with self.assertRaisesRegex(ValueError, "binary earlier"):
            memory.predict(rows)
