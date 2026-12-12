"""Synthetic, outcome-controlled checks of the two robustness endpoints."""

import json
import unittest
from copy import deepcopy
from fractions import Fraction
from hashlib import sha256
from itertools import combinations
from math import fsum, sqrt
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory
from unittest.mock import patch

from benchmarks.twins import orientation, robustness, source


def _order(i):
    return sha256(f"daymark-context-v1:{i}".encode("ascii")).digest()


PRODUCTS = sorted(range(1, 41), key=_order)


def _row(i, j, earlier):
    return {
        "person": i,
        "product": j,
        "earlier": earlier,
        "cents": 123,
        "later": int((i + PRODUCTS.index(j)) % 2 == 0),
    }


def _uniform():
    return [_row(i, j, i % 2) for i in range(10) for j in PRODUCTS]


def _mixed():
    # Two small target halves with different directions of disagreement.
    rows, scores = [], []
    for i in range(8):
        for j in range(4):
            yes = int((i + j) % 2 == 0)
            rows.append({"person": i, "product": j, "later": yes, "cents": 12 + j + int(i == 7)})
            scores.append(
                {
                    "person": i,
                    "product": j,
                    "fold": 0,
                    "half": j // 2,
                    "specific": yes if i not in (1, 6) else 1 - yes,
                    "restricted": yes if j < 2 and i != 0 else 1 - yes,
                }
            )
    return rows, scores


def _brute_gap(rows, scores, metric, dropped=None):
    panel = {
        (r["person"], r["product"]): (r, s)
        for r, s in zip(rows, scores, strict=True)
        if r["person"] != dropped
    }
    people = sorted({i for i, _ in panel})
    gaps = []
    for i, j in combinations(people, 2):
        for x, y in ((0, 1), (2, 3)):
            cells = [panel[k] for k in ((i, x), (i, y), (j, x), (j, y))]
            prices = [r["cents"] for r, _ in cells]
            labels = [r["later"] for r, _ in cells]
            if labels not in ([1, 0, 0, 1], [0, 1, 1, 0]) or prices[:2] != prices[2:]:
                continue
            points = []
            for name in ("specific", "restricted"):
                a, b, c, d = [s[name] for _, s in cells]
                if labels[0] == 0:
                    a, b, c, d = c, d, a, b
                if metric == "orientation":
                    points.append(1 if a + d > b + c else 0 if a + d < b + c else 0.5)
                else:
                    points.append(int(a > b and d > c) - int(a < b and d < c))
            gaps.append(points[0] - points[1])
    return mean(gaps)


class RobustnessTests(unittest.TestCase):
    def test_penalty_matches_twenty_equal_ridge_coefficients(self):
        rows = _uniform()
        scores = robustness.predictions(rows)
        # Every training fold has balanced outcomes and identical features.
        # E[m*y] = E[m*m] = 1/4, so b = (1/4)/(1/4+0.05/20).
        for r, s in zip(rows, scores, strict=True):
            self.assertEqual(s["restricted"], Fraction(201 if r["earlier"] else 1, 202))
            self.assertAlmostEqual(s["specific"], float(s["restricted"]), places=12)
        modified = deepcopy(rows)
        for r in modified:
            if r["person"] in (0, 5) and r["product"] in PRODUCTS[:20]:
                r["earlier"] ^= 1
            r.pop("later")
        other = robustness.predictions(modified)
        for x, y in zip(scores, other, strict=True):
            if x["fold"] == 0 and x["half"] == 0:
                self.assertEqual(x, y)

    def test_equal_priors_and_exact_zero_residual_mean_cannot_break_a_tie(self):
        rows = []
        for i in range(6):
            for j, p in enumerate(PRODUCTS):
                if j < 20:
                    # Both target priors equal 1/2. The first two slopes have opposite signs.
                    yes = i in ((1, 2) if j % 2 == 0 else (3, 4))
                elif j < 30:
                    yes = i in (0, 1)
                else:
                    yes = i in (1, 2, 3, 5)
                rows.append(_row(i, p, int(yes)))
        # The two context priors 1/3 and 2/3 sum to one, but naive subtraction drifts.
        self.assertNotEqual(fsum([1 - 1 / 3, -2 / 3]), 0.0)
        scores = robustness.predictions(rows)
        for s in scores:
            if s["fold"] == 0 and s["half"] == 0:
                self.assertEqual(s["restricted"], Fraction(1, 2))
        half = robustness.evaluate(rows, scores)["target_half"]["0"]
        control = half["forecasts"]["restricted"]
        self.assertEqual(half["rectangles"], 100)
        self.assertEqual(control["ordinal_ties"], 100)
        self.assertEqual(control["near_zero_order"], 0)
        self.assertEqual(control["ties"], 100)

    def test_strict_order_and_hard_outcomes_are_distinct_from_direction(self):
        rows, scores = _mixed()
        rows, scores = rows[:8], scores[:8]
        epsilon = Fraction(1, 10**30)
        for row, s in zip(rows, scores, strict=True):
            yes = row["later"]
            if s["half"] == 0:
                s["specific"] = 2 + yes * 1e-10
                s["restricted"] = Fraction(1, 2) + epsilon * (2 * yes - 1)
            else:
                s["specific"] = 1 - yes
                s["restricted"] = (4, 1, 2, 1)[s["person"] * 2 + s["product"] % 2]
        out = robustness.evaluate(rows, scores)
        early = out["target_half"]["0"]["forecasts"]
        for name in ("specific", "restricted"):
            self.assertEqual(early[name]["nonzero_direction_ties"], 1)
            self.assertEqual(early[name]["ordinal_correct"], 1)
            self.assertEqual(early[name]["near_zero_order"], 1)
            self.assertEqual(early[name]["ordinal_net"]["estimate"], 1)
        self.assertEqual(early["specific"]["all_correct"], 0)
        self.assertEqual(early["restricted"]["all_correct"], 1)
        late = out["target_half"]["1"]["forecasts"]
        self.assertEqual(late["restricted"]["same_order"], 1)
        self.assertEqual(late["restricted"]["wins"], 1)
        self.assertEqual(late["specific"]["all_reversed"], 1)
        self.assertEqual(late["specific"]["ordinal_net"]["estimate"], -1)
        self.assertIsNone(out["overall"]["specific_minus_restricted"]["orientation"]["se"])

    def test_increasing_rescale_changes_direction_but_preserves_strict_order(self):
        rows, scores = _mixed()
        rows, scores = rows[:8], scores[:8]
        for score in scores:
            who, item = score["person"], score["product"] % 2
            score["specific"] = (0.8, 0.6, 0.4, 0.2)[who * 2 + item]
        before = robustness.evaluate(rows, scores)["overall"]["forecasts"]["specific"]
        for score in scores:
            score["specific"] += max(0, score["specific"] - 0.5)
        after = robustness.evaluate(rows, scores)["overall"]["forecasts"]["specific"]
        self.assertEqual(before["ties"], 2)
        self.assertEqual(after["wins"], 2)
        for key in ("ordinal_correct", "ordinal_reversed", "ordinal_net", "same_order"):
            self.assertEqual(before[key], after[key])

    def test_paired_whole_person_deletion_matches_independent_enumeration(self):
        rows, scores = _mixed()
        out = robustness.evaluate(rows, scores)
        self.assertEqual(out["overall"]["represented"], 7)
        self.assertEqual(out["overall"]["rectangles"], 24)
        for metric in ("orientation", "ordinal_net"):
            actual = out["overall"]["specific_minus_restricted"][metric]
            values = [_brute_gap(rows, scores, metric, i) for i in range(8)]
            se = sqrt(7 / 8 * sum((x - mean(values)) ** 2 for x in values))
            point = _brute_gap(rows, scores, metric)
            self.assertAlmostEqual(actual["estimate"], point, places=8)
            self.assertAlmostEqual(actual["se"], se, places=8)
            self.assertAlmostEqual(actual["ci95"][0], point - 1.96 * se, places=8)
            self.assertAlmostEqual(actual["ci95"][1], point + 1.96 * se, places=8)

    def test_validation_and_empty_support(self):
        rows, scores = _mixed()
        for change in ({"person": 10}, {"fold": 2}, {"restricted": float("nan")}, {"half": 1}):
            invalid = deepcopy(scores)
            invalid[0].update(change)
            with self.assertRaises(ValueError):
                robustness.evaluate(rows, invalid)
        for row in rows:
            row["later"] = 1
        empty = robustness.evaluate(rows, scores)["overall"]
        self.assertEqual(empty["rectangles"], 0)
        self.assertIsNone(empty["specific_minus_restricted"]["ordinal_net"]["estimate"])

    def test_cli_recreates_original_ridge_endpoint_offline(self):
        rows = _uniform()
        original = orientation.evaluate(rows, robustness.orientation_model.predictions(rows))
        with TemporaryDirectory() as folder, patch.object(source, "load", return_value=rows):
            path = Path(folder) / "result.json"
            robustness.main(["--cache", folder, "--out", str(path)])
            report = json.loads(path.read_text(encoding="utf-8"))
            for k in ("orientation", "wins", "losses", "ties", "all_correct", "all_reversed"):
                self.assertEqual(
                    report["overall"]["forecasts"]["specific"][k],
                    original["overall"]["forecasts"]["specific"][k],
                )
            with patch.object(robustness, "RESULT", path), patch("builtins.print"):
                robustness.main(["--cache", folder, "--verify"])
                path.write_text("{}", encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "archive"):
                    robustness.main(["--cache", folder, "--verify"])
