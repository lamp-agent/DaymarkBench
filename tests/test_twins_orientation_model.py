"""Synthetic orientation checks, independent of survey files and scoring code."""

import unittest
from copy import deepcopy
from fractions import Fraction
from hashlib import sha256
from random import Random

from benchmarks.twins.orientation_model import _fit, predictions

PRODUCTS = tuple(range(701, 741))
ORDER = sorted(
    PRODUCTS, key=lambda p: sha256(f"daymark-context-v1:{p}".encode("ascii")).hexdigest()
)
HALVES = ORDER[:20], ORDER[20:]


def _panel(n=10):
    rng = Random(87)
    return [
        {
            "person": p,
            "product": j,
            "cents": 200 + rng.randrange(3),
            "earlier": rng.randrange(2),
            "later": rng.randrange(2),
            "predictions": {"irrelevant": rng.randrange(2)},
        }
        for p in range(n)
        for j in PRODUCTS
    ]


def _scores(rows):
    return {(r["person"], r["product"]): r for r in predictions(rows)}


def _exact_solve(matrix, response):
    """Gauss-Jordan elimination in rational arithmetic on a tiny dual system."""
    table = [row + [y] for row, y in zip(matrix, response, strict=True)]
    for i in range(len(table)):
        pivot = table[i][i]
        table[i] = [x / pivot for x in table[i]]
        for j in range(len(table)):
            if j != i:
                multiplier = table[j][i]
                table[j] = [a - multiplier * b for a, b in zip(table[j], table[i], strict=True)]
    return [r[-1] for r in table]


def _oracle(panel, held, target, context):
    # These synthetic person IDs are consecutive from zero. Derive the split
    # independently and use the dual solution X' (XX' + n/20 I)^-1 y.
    rows = {(r["person"], r["product"]): r for r in panel}
    train = sorted({p for p, _ in rows if p % 5 != held % 5})

    def prior(p, j):
        matches = [
            rows[q, j]["earlier"] for q in train if rows[q, j]["cents"] == rows[p, j]["cents"]
        ]
        return Fraction(1 + sum(matches), 2 + len(matches))

    def residual(p, j):
        return rows[p, j]["earlier"] - prior(p, j)

    def dot(a, b):
        return sum(x * y for x, y in zip(a, b, strict=True))

    features = [[residual(p, j) for j in context] for p in train]
    response = [residual(p, target) for p in train]
    gram = [[dot(x, y) for y in features] for x in features]
    for j in range(len(train)):
        gram[j][j] += Fraction(len(train), 20)
    alpha = _exact_solve(gram, response)
    x = [residual(held, j) for j in context]
    q = prior(held, target)
    return float(q + sum(x) / 20), float(q + dot([dot(x, v) for v in features], alpha))


class OrientationModelTests(unittest.TestCase):
    def test_twenty_feature_normal_equations(self):
        # A taller, non-centered design also checks all coefficients at once.
        # Each partial derivative of the specified mean-loss objective vanishes.
        rng = Random(179)
        n = 71
        columns = {j: [rng.random() - 0.3 for _ in range(n)] for j in PRODUCTS}
        context, targets = HALVES
        for target, weights in _fit(columns, context, targets).items():
            errors = [
                sum(w * columns[j][i] for w, j in zip(weights, context, strict=True))
                - columns[target][i]
                for i in range(n)
            ]
            for weight, j in zip(weights, context, strict=True):
                slope = sum(e * columns[j][i] for i, e in enumerate(errors)) / n
                self.assertAlmostEqual(slope + 0.05 * weight, 0.0, places=13)

    def test_matches_exact_dual_solution_in_both_directions(self):
        # Seven participants give folds with unequal training sizes.
        panel = _panel(7)
        scores = _scores(panel)
        for held in (0, 2, 6):
            for half in (0, 1):
                for target in HALVES[half][:2]:
                    with self.subTest(held=held, target=target):
                        a, b = _oracle(panel, held, target, HALVES[1 - half])
                        self.assertAlmostEqual(scores[held, target]["additive"], a, places=12)
                        self.assertAlmostEqual(scores[held, target]["specific"], b, places=12)

    def test_outcome_blind_stable_and_in_input_order(self):
        rows = _panel()
        frozen = deepcopy(rows)
        expected = _scores(rows)
        self.assertEqual(rows, frozen)
        # The estimator must also work on a projection without Wave 4 outcomes,
        # prior models or any other participant information.
        projected = [{k: r[k] for k in ("person", "product", "earlier", "cents")} for r in rows]
        Random(91).shuffle(projected)
        scored = predictions(projected)
        self.assertEqual(len(scored), len(rows))
        for row, result in zip(projected, scored, strict=True):
            p, j = row["person"], row["product"]
            self.assertEqual(result, expected[p, j])
            self.assertEqual(
                set(result), {"person", "product", "fold", "half", "additive", "specific"}
            )
            self.assertEqual(result["fold"], p % 5)
            self.assertEqual(result["half"], int(j in HALVES[1]))
            self.assertIsInstance(result["specific"], float)
            self.assertIsInstance(result["additive"], float)
        for row in rows:
            row["later"] ^= 1
            row["predictions"] = {"changed": 999}
        self.assertEqual(_scores(rows), expected)

    def test_withholds_entire_person_fold_from_training(self):
        rows = _panel()
        scores = _scores(rows)
        for row in rows:
            if row["person"] == 5:
                row["earlier"] ^= 1
                row["cents"] += 400
        changed = _scores(rows)
        for j in PRODUCTS:
            self.assertEqual(scores[0, j], changed[0, j])
        # Person 5 belongs to the training population for person 1.
        self.assertTrue(any(scores[1, j] != changed[1, j] for j in PRODUCTS))

    def test_withholds_all_earlier_target_half_answers(self):
        for half in (0, 1):
            rows = _panel()
            targets, context = HALVES[half], HALVES[1 - half]
            for row in rows:
                if row["person"] == 0 and row["product"] in targets:
                    row["earlier"] = 0
            before = _scores(rows)
            for row in rows:
                if row["person"] == 0 and row["product"] in targets:
                    row["earlier"] = 1
            after = _scores(rows)
            for j in targets:
                self.assertEqual(before[0, j], after[0, j])
            # The same answers become legitimate features in the reverse split.
            for j in context:
                self.assertAlmostEqual(after[0, j]["additive"] - before[0, j]["additive"], 1)
            self.assertTrue(
                any(after[0, j]["specific"] != before[0, j]["specific"] for j in context)
            )

    def test_rank_one_design_reverses_only_with_specific_model(self):
        rows = _panel()
        first, second = HALVES[0][:2]
        for row in rows:
            row["cents"] = 99
            positive = row["person"] in (0, 1, 2, 3, 4)
            row["earlier"] = int(positive != (row["product"] == second))
        scores = _scores(rows)
        # Context columns are identical, variance 1/4. The optimal coefficients
        # for a matching target are each (1/4)/(20/4 + 1/20) = 5/101.
        for person, sign in ((0, 1), (5, -1)):
            a = scores[person, first]
            b = scores[person, second]
            self.assertEqual(a["additive"], b["additive"])
            self.assertAlmostEqual(a["specific"], 0.5 + sign * 50 / 101)
            self.assertAlmostEqual(b["specific"], 0.5 - sign * 50 / 101)

    def test_unseen_price_no_intercept_and_no_clipping(self):
        for answer, additive, specific in ((1, 1.4, 1.3), (0, -0.4, -0.3)):
            rows = _panel()
            for row in rows:
                unseen = row["person"] == 0 and row["product"] in HALVES[1]
                row.update(earlier=answer, cents=501 if unseen else 500)
            scores = _scores(rows)
            # Eight training answers yield q = 0.9 or 0.1, while unseen
            # context offers have q = 0.5. All weights are 0.01 / 0.25.
            for j in HALVES[0]:
                self.assertAlmostEqual(scores[0, j]["additive"], additive)
                self.assertAlmostEqual(scores[0, j]["specific"], specific)

    def test_additive_difference_cancels_for_matched_unequal_priors(self):
        rows = _panel()
        first, second = HALVES[1][:2]
        for row in rows:
            if row["product"] in (first, second):
                row.update(cents=350, earlier=int(row["product"] == first))
            elif row["person"] in (0, 5):
                row["earlier"] = int(row["person"] == 0)
        scores = _scores(rows)
        a = scores[0, first]["additive"] - scores[0, second]["additive"]
        b = scores[5, first]["additive"] - scores[5, second]["additive"]
        self.assertAlmostEqual(a, 0.9 - 0.1)
        self.assertLess(abs(a - b), 1e-9)

    def test_rejects_ambiguous_panels(self):
        rows = _panel()
        with self.assertRaisesRegex(ValueError, "duplicate"):
            predictions([*rows, rows[0]])
        with self.assertRaisesRegex(ValueError, "same 40"):
            predictions(rows[:-1])
        with self.assertRaisesRegex(ValueError, "same 40"):
            predictions([{**rows[0], "product": 800}, *rows[1:]])
        with self.assertRaisesRegex(ValueError, "binary"):
            predictions([{**rows[0], "earlier": 2}, *rows[1:]])
        with self.assertRaisesRegex(ValueError, "five people"):
            predictions(rows[:160])
