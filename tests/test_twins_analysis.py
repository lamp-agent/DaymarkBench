"""Validate matched-offer estimates by exhaustive enumeration on invented answers."""

import unittest
from itertools import combinations
from math import sqrt
from statistics import mean
from unittest.mock import patch

from benchmarks.twins.analysis import METRICS, RESULT, analyze
from daymark.live.runner import read_json

TEXT = "text_gpt41_mini"
DEMO = "demographics_gpt41_mini"


def response(person, product, cents, later, pred):
    return {
        "person": person,
        "product": product,
        "cents": cents,
        "earlier": 1 - later,
        "later": later,
        "predictions": {TEXT: pred, DEMO: 1 - pred},
    }


def sample():
    # One rare price with two people. Dropping either removes this cell.
    return [
        response(i, 1, 102 if i < 2 else 103, y, p)
        for i, (y, p) in enumerate([(0, 1), (1, 1), (1, 0), (0, 0), (1, 1)])
    ] + [
        response(i, 2, 103, y, p)
        for i, (y, p) in enumerate([(1, 1), (0, 0), (1, 0), (1, 0), (0, 1)])
    ]


def reference(rows, model):
    def same(x, y):
        return (x["product"], x["cents"]) == (y["product"], y["cents"])

    def hit(x, y):
        return x["later"] == y["predictions"][model]

    own, other, both, reversed_pair = [], [], [], []
    for x in rows:
        candidates = [y for y in rows if same(x, y) and x["person"] != y["person"]]
        if candidates:
            own.append(hit(x, x))
            other.append(mean(hit(x, y) for y in candidates))
    for x, y in combinations(rows, 2):
        if same(x, y) and x["later"] != y["later"]:
            both.append(hit(x, x) and hit(y, y))
            reversed_pair.append(hit(x, y) and hit(y, x))
    return mean(own), mean(other), mean(own) - mean(other), mean(both), mean(reversed_pair)


class MatchedOffers(unittest.TestCase):
    def test_same_offer_different_training_cohorts(self):
        rows = [response(i, 1, 99, int(i < 2), int(i < 2)) for i in range(4)]
        pooled = analyze(rows)["forecasts"][TEXT]["scores"]
        self.assertAlmostEqual(pooled["identity_lift"]["estimate"], 2 / 3)
        grouped = analyze(rows, strata={i: i // 2 for i in range(4)})
        self.assertEqual(grouped["forecasts"][TEXT]["scores"]["identity_lift"]["estimate"], 0)
        self.assertEqual(grouped["coverage"]["matched_offer_strata"], 2)

    def test_aggregate_invariants_without_downloading_data(self):
        pooled = read_json(RESULT)
        memory = read_json(RESULT.with_name("memory.json"))
        crosses = read_json(RESULT.with_name("crossings.json"))
        self.assertEqual(pooled["coverage"]["matched_rows"], 2058 * 40)
        self.assertEqual(memory["coverage"]["matched_rows"], 2058 * 40)
        self.assertEqual(memory["coverage"]["matched_offer_strata"], 440 * 5)
        zero = memory["forecasts"]["earlier_0"]["scores"]
        self.assertEqual(zero["identity_lift"]["estimate"], 0)
        self.assertEqual(zero["both_correct"]["estimate"], 0)
        for name, result in pooled["forecasts"].items():
            self.assertEqual(result["confusion"], memory["forecasts"][name]["confusion"])
        for study in [pooled, memory]:
            coverage = study["coverage"]
            for result in study["forecasts"].values():
                self.assertEqual(sum(result["confusion"].values()), coverage["input_rows"])
                self.assertAlmostEqual(
                    result["correct"] / coverage["matched_rows"],
                    result["scores"]["accuracy"]["estimate"],
                    places=8,
                )
                self.assertAlmostEqual(
                    result["both_correct_pairs"] / result["opposite_pairs"],
                    result["scores"]["both_correct"]["estimate"],
                    places=8,
                )
        self.assertEqual(crosses["coverage"]["rectangles"], 583774)
        for result in crosses["forecasts"].values():
            self.assertEqual(
                result["all_correct"] + result["all_reversed"], result["predicted_crossings"]
            )
            self.assertAlmostEqual(
                (result["all_correct"] - result["all_reversed"])
                / crosses["coverage"]["rectangles"],
                result["scores"]["net"]["estimate"],
                places=8,
            )

    def test_absolute_and_paired_uncertainty(self):
        rows = sample()
        actual = analyze(rows)
        for comparator in (None, DEMO):

            def metric(part, comparator=comparator):
                values = reference(part, TEXT)
                if comparator:
                    control = reference(part, comparator)
                    return [x - y for x, y in zip(values, control, strict=True)]
                return values

            observed = actual["forecasts"][TEXT]["scores"]
            if comparator:
                observed = actual["text_minus_demographics_gpt41_mini"]
            reps = [metric([r for r in rows if r["person"] != i]) for i in range(5)]
            for j, name in enumerate(METRICS):
                values = [rep[j] for rep in reps]
                se = sqrt(4 / 5 * sum((x - mean(values)) ** 2 for x in values))
                self.assertAlmostEqual(observed[name]["estimate"], metric(rows)[j], places=8)
                self.assertAlmostEqual(observed[name]["se"], se, places=8)
            self.assertEqual(actual, analyze(list(reversed(rows))))

    def test_no_disagreement_and_complete_cases(self):
        rows = [response(i, 1, 300, 0, 0) for i in range(4)]
        rows[1]["predictions"][DEMO] = None
        rows[2]["cents"] = 299
        result = analyze(rows)
        self.assertEqual(result["coverage"]["incomplete"], 1)
        self.assertEqual(result["coverage"]["singletons"], 1)
        self.assertEqual(result["coverage"]["matched_rows"], 2)
        scored = result["forecasts"][TEXT]["scores"]
        self.assertIsNone(scored["both_correct"]["estimate"])
        self.assertIsNone(scored["accuracy"]["se"])
        self.assertEqual(scored["identity_lift"]["estimate"], 0)
        self.assertNotIn("person", result["coverage"])

    def test_reject_duplicates_missing_columns_and_invalid_types(self):
        rows = sample()
        with self.assertRaises(ValueError):
            analyze(rows + [rows[0]])
        for mutation in ({"predictions": {}}, {"cents": -1}, {"later": False}, {"earlier": 2}):
            with patch.dict(rows[0], mutation), self.assertRaises(ValueError):
                analyze(rows)
