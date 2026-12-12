"""Small independent enumerations of matched price and participant rectangles."""

import unittest
from collections import Counter
from copy import deepcopy
from itertools import combinations, product
from math import sqrt
from random import Random
from statistics import mean

from benchmarks.twins.crossings import analyze


def _panel(matrix):
    return [
        {
            "person": i,
            "product": j,
            "cents": 100 * (j + 1),
            "earlier": 1 - value,
            "later": value,
            "predictions": {"perfect": value, "flat": 0},
        }
        for i, line in enumerate(matrix)
        for j, value in enumerate(line)
    ]


def _enumerate(rows):
    """Directly visit every unordered pair of people and every pair of products."""
    records = {(r["person"], r["product"]): r for r in rows}
    users = sorted({r["person"] for r in rows})
    items = sorted({r["product"] for r in rows})
    people, pairs, products, offers = set(), set(), set(), set()
    names = ["earlier_response", *rows[0]["predictions"]]
    results = {name: Counter() for name in names}
    count = 0
    for i, j in combinations(users, 2):
        for a, b in combinations(items, 2):
            cells = [records[k] for k in ((i, a), (i, b), (j, a), (j, b))]
            prices = [c["cents"] for c in cells]
            truth = [c["later"] for c in cells]
            if prices[:2] != prices[2:] or truth not in ([1, 0, 0, 1], [0, 1, 1, 0]):
                continue
            count += 1
            people.update((i, j))
            pairs.add((i, j))
            products.add((a, b))
            offers.add((a, b, *prices[:2]))
            for name in names:
                pred = [
                    c["earlier"] if name == "earlier_response" else c["predictions"][name]
                    for c in cells
                ]
                hit = pred == truth
                flip = all(x != y for x, y in zip(truth, pred, strict=True))
                crossing = pred in ([1, 0, 0, 1], [0, 1, 1, 0])
                results[name].update(
                    all_correct=hit, all_reversed=flip, predicted_crossings=crossing, net=hit - flip
                )
    coverage = {
        "input_rows": len(rows),
        "input_people": len(users),
        "products": len(items),
        "rectangles": count,
        "people": len(people),
        "person_pairs": len(pairs),
        "product_pairs": len(products),
        "offer_pairs": len(offers),
    }
    return coverage, results


class CrossingsTests(unittest.TestCase):
    def test_aggregates_and_whole_person_jackknife_match_enumeration(self):
        # The final respondent has unique offers. Their deletion still belongs
        # in the sampling distribution, even though it leaves all counts intact.
        rng = Random(120)
        users = range(10)
        rows = _panel([[i % 2, 1 - i % 2] + [rng.randrange(2) for _ in range(6)] for i in users])
        for r in rows:
            if r["person"] == 9:
                r["cents"] += 5
            elif r["product"] >= 2:
                r["cents"] += rng.randrange(2)
            r["earlier"] = rng.randrange(2)
            r["predictions"]["study"] = rng.randrange(2)
        rng.shuffle(rows)
        result = analyze(rows)
        self.assertEqual(result, analyze(rows[::-1]))
        coverage, expected = _enumerate(rows)
        self.assertEqual(result["coverage"], coverage)
        self.assertGreater(coverage["rectangles"], 0)
        self.assertLess(coverage["people"], coverage["input_people"])
        replicates = [_enumerate([r for r in rows if r["person"] != i]) for i in users]
        for model, counts in expected.items():
            observed = result["forecasts"][model]
            for metric, count in counts.items():
                if metric != "net":
                    self.assertEqual(observed[metric], count)
                estimate = count / coverage["rectangles"]
                leave_one = [x[model][metric] / c["rectangles"] for c, x in replicates]
                avg = mean(leave_one)
                n = len(users)
                se = sqrt((n - 1) / n * sum((v - avg) ** 2 for v in leave_one))
                score = observed["scores"][metric]
                self.assertAlmostEqual(score["estimate"], estimate, places=8)
                self.assertAlmostEqual(score["se"], se, places=8)
                if se > 0:
                    self.assertAlmostEqual(score["ci95"][0], estimate - 1.96 * se, places=8)
                    self.assertAlmostEqual(score["ci95"][1], estimate + 1.96 * se, places=8)
                else:
                    self.assertIsNone(score["ci95"])

    def test_matches_each_price_separately_and_counts_shared_people_once(self):
        rows = _panel([[1, 0, 0], [0, 1, 1], [1, 0, 0], [0, 1, 1]])
        for r in rows:
            if r["person"] >= 2 and r["product"] == 1:
                r["cents"] += 1
        result = analyze(rows)
        # The first item pairs with each other item. Item 2 splits into two prices.
        c = result["coverage"]
        self.assertEqual((c["product_pairs"], c["offer_pairs"], c["rectangles"]), (2, 3, 6))
        self.assertEqual((c["people"], c["person_pairs"]), (4, 4))
        self.assertEqual(result["forecasts"]["perfect"]["all_correct"], 6)
        self.assertEqual(result["forecasts"]["earlier_response"]["all_reversed"], 6)
        self.assertEqual(result["forecasts"]["flat"]["predicted_crossings"], 0)

    def test_additive_threshold_can_get_three_cells_but_never_crosses(self):
        rows = _panel([[1, 0], [0, 1]])
        hits = []
        for i, (p, q, x, y) in enumerate(product((-1, 0, 1), repeat=4)):
            forecast = [int(v >= 0) for v in (p + x, p + y, q + x, q + y)]
            for row, value in zip(rows, forecast, strict=True):
                row["predictions"][str(i)] = value
            hits.append(
                sum(value == row["later"] for value, row in zip(forecast, rows, strict=True))
            )
        self.assertEqual(max(hits), 3)
        forecasts = analyze(rows)["forecasts"]
        for i in range(len(hits)):
            self.assertEqual(forecasts[str(i)]["predicted_crossings"], 0)
        self.assertIsNone(forecasts["perfect"]["scores"]["all_correct"]["se"])

    def test_absent_rectangles_have_no_rate(self):
        result = analyze(_panel([[1, 0], [1, 0]]))
        self.assertEqual(result["coverage"]["rectangles"], 0)
        for forecast in result["forecasts"].values():
            for estimate in forecast["scores"].values():
                self.assertEqual(estimate, {"estimate": None, "se": None, "ci95": None})

    def test_invalid_or_incomplete_panels_are_rejected(self):
        source = _panel([[1, 0], [0, 1]])
        for damage in (
            lambda rows: rows.clear(),
            lambda rows: rows.pop(),
            lambda rows: rows.append(rows[0]),
            lambda rows: rows[0].update(cents=-1),
            lambda rows: rows[0].update(later=True),
            lambda rows: rows[0].update(earlier=None),
            lambda rows: rows[0]["predictions"].pop("flat"),
            lambda rows: rows[0]["predictions"].update(flat=None),
            lambda rows: rows[0]["predictions"].update(earlier_response=1),
        ):
            rows = deepcopy(source)
            damage(rows)
            with self.assertRaises(ValueError):
                analyze(rows)
