"""Synthetic participants only. No source downloads, cached rows or fitted models."""

import json
import unittest
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import Mock

from benchmarks.recheck.engine import collect, split, verify
from benchmarks.twins.memory import fold_map

PEOPLE = (1, 7, 12, 24, 29, 41, 63)
PRODUCTS = (1, 3, 6, 8, 12, 17, 25, 29, 40)


def _row(p, k):
    return {
        "person": p,
        "product": k,
        "cents": 100 * p + k,
        "earlier": (p + 3 * k) % 2,
        "later": (p + k // 3) % 2,
    }


def _rows():
    return [
        {**_row(p, k), "predictions": {"discard": [p, k]}, "extra": "never visible"}
        for p in reversed(PEOPLE)
        for k in reversed(PRODUCTS)
    ]


def _adaptive(_training):
    def create(history):
        products = [r["product"] for r in history]

        def choose(receipts):
            used = {r["product"] for r in receipts}
            remaining = [k for k in products if k not in used]
            return remaining[-1] if receipts and receipts[-1]["later"] else remaining[0]

        return SimpleNamespace(choose=choose)

    return create


class RecheckEngineTests(unittest.TestCase):
    def test_normalization_projects_exact_fields_and_sorts_both_axes(self):
        rows = _rows()
        rows[0]["cents"] = 0
        original = deepcopy(rows)
        people = split(rows)
        self.assertEqual(list(people), list(PEOPLE))
        for p, items in people.items():
            self.assertEqual([item["product"] for item in items], list(PRODUCTS))
            for item in items:
                self.assertEqual(set(item), {"person", "product", "cents", "earlier", "later"})
                self.assertEqual(item["person"], p)
        self.assertEqual(people[63][-1]["cents"], 0)
        people[63][-1]["later"] = -1
        self.assertEqual(rows, original)

    def test_reject_incomplete_panels_and_non_integer_fields(self):
        rows = _rows()
        for invalid in (
            [],
            tuple(rows),
            [None, *rows[1:]],
            [r for r in rows if r["person"] in PEOPLE[:4]],
            rows[:-1],
            [*rows, rows[0]],
            [dict(rows[0], product=125), *rows[1:]],
        ):
            with self.assertRaises(ValueError):
                split(invalid)
        for key in ("person", "product", "cents", "earlier", "later"):
            missing = rows[0].copy()
            del missing[key]
            with self.subTest(key=key), self.assertRaises(ValueError):
                split([missing, *rows[1:]])
            for value in (True, 1.0, "1", None, []):
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    split([{**rows[0], key: value}, *rows[1:]])
        for key, value in (("cents", -1), ("later", 2), ("earlier", -1)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                split([{**rows[0], key: value}, *rows[1:]])

    def test_all_training_folds_history_and_receipts_are_isolated(self):
        rows = _rows()
        original = deepcopy(rows)
        folds = fold_map(rows)
        fit_calls = []
        sessions = []

        def train(training):
            held = set(range(5)) - {folds[r["person"]] for r in training}
            self.assertEqual(len(held), 1)
            fold = held.pop()
            fit_calls.append(fold)
            expected = [_row(p, k) for p in PEOPLE if folds[p] != fold for k in PRODUCTS]
            self.assertEqual(training, expected)
            training[0].clear()
            training.clear()

            def create(history):
                person = history[0]["cents"] // 100
                self.assertEqual(folds[person], fold)
                expected = [
                    {k: _row(person, product)[k] for k in ("product", "cents", "earlier")}
                    for product in PRODUCTS
                ]
                self.assertEqual(history, expected)
                history[0].clear()
                history.clear()
                queried = []
                sessions.append((person, queried))

                def choose(receipts):
                    self.assertEqual(
                        receipts,
                        [{"product": k, "later": _row(person, k)["later"]} for k in queried],
                    )
                    if receipts:
                        receipts[0].clear()
                    receipts.append({"product": 0, "later": -1})
                    product = PRODUCTS[-1 - len(queried)]
                    queried.append(product)
                    return product

                return SimpleNamespace(choose=choose)

            return create

        paths = collect(rows, {"alpha": train, "beta": train})
        self.assertEqual(sorted(fit_calls), sorted(list(range(5)) * 2))
        self.assertEqual(sorted(p for p, _ in sessions), sorted(PEOPLE * 2))
        self.assertTrue(all(len(path) == 8 for _, path in sessions))
        self.assertEqual(rows, original)
        self.assertEqual(
            paths,
            [
                {
                    "person": p,
                    "fold": folds[p],
                    "paths": {name: list(reversed(PRODUCTS))[:8] for name in ("alpha", "beta")},
                }
                for p in PEOPLE
            ],
        )

    def test_counterfactual_is_visible_only_after_its_query(self):
        rows = _rows()
        trainers = {"adaptive": _adaptive}
        first = collect(rows, trainers, budget=2)
        # Change an answer that is never queried within the two-step budget.
        for row in rows:
            if row["product"] == 17:
                row["later"] ^= 1
        self.assertEqual(first, collect(rows, trainers, budget=2))
        for row in rows:
            if row["product"] == PRODUCTS[0]:
                row["later"] ^= 1
        second = collect(rows, trainers, budget=2)
        for a, b in zip(first, second, strict=True):
            left, right = a["paths"]["adaptive"], b["paths"]["adaptive"]
            self.assertEqual(left[0], right[0])
            self.assertEqual({left[1], right[1]}, {PRODUCTS[1], PRODUCTS[-1]})

    def test_json_replay_input_order_and_maximum_budget(self):
        rows = _rows()
        trainers = {"adaptive": _adaptive}
        n = len(PRODUCTS)
        paths = collect(rows, trainers, n)
        self.assertEqual(paths, collect(rows[::-1], trainers, n))
        restored = verify(rows[::-1], json.loads(json.dumps(paths)), trainers.keys(), n)
        self.assertEqual(restored, paths)
        for record in restored:
            self.assertEqual(sorted(record["paths"]["adaptive"]), list(PRODUCTS))
        detached = verify(rows, paths, ["adaptive"], n)
        detached[0]["paths"]["adaptive"].clear()
        self.assertEqual(paths, restored)

    def test_budget_and_policy_contract(self):
        rows = _rows()
        trainer = Mock()
        for budget in (False, True, 1.0, 0, -1, len(PRODUCTS) + 1):
            with self.subTest(budget=budget), self.assertRaises(ValueError):
                collect(rows, {"x": trainer}, budget)
            with self.assertRaises(ValueError):
                verify(rows, [], ["x"], budget)
        trainer.assert_not_called()
        for bad in (
            None,
            [],
            {},
            {"": trainer},
            {2: trainer},
            {"x": None},
            {"x": lambda _: None},
            {"x": lambda _: lambda history: object()},
        ):
            with self.assertRaises(ValueError):
                collect(rows, bad)
        for choice in (1, True, 1.0, None, "3", [], 999):
            # Returning 1 twice is invalid even though it is a real product ID.
            train = Mock(
                return_value=Mock(return_value=SimpleNamespace(choose=Mock(return_value=choice)))
            )
            with self.subTest(choice=choice), self.assertRaises(ValueError):
                collect(rows, {"bad": train}, budget=2)

    def test_verify_rejects_tampering_and_ambiguous_types(self):
        rows = _rows()
        paths = collect(rows, {"x": _adaptive}, budget=2)
        first, *tail = paths
        for names in (None, [], "x", ["x", "x"], ["y"], ["x", "y"], [1]):
            with self.subTest(names=names), self.assertRaises(ValueError):
                verify(rows, paths, names, 2)
        for records in (None, tuple(paths), tail, [*paths, first], paths[::-1], [tail[0], *tail]):
            with self.assertRaises(ValueError):
                verify(rows, records, ["x"], 2)
        for record in (
            None,
            {},
            dict(first, later=1),
            dict(first, person=True),
            dict(first, person=999),
            dict(first, fold=False),
            dict(first, fold=1),
            dict(first, paths=[]),
            dict(first, paths={}),
            dict(first, paths={"x": [1, 3], "other": [1, 3]}),
        ):
            with self.subTest(record=record), self.assertRaises(ValueError):
                verify(rows, [record, *tail], ["x"], 2)
        for path in ((1, 3), [1], [1, 3, 6], [1, 1], [1, 666], [1, []], [True, 3], [1.0, 3]):
            with self.subTest(path=path), self.assertRaises(ValueError):
                verify(rows, [dict(first, paths={"x": path}), *tail], ["x"], 2)
