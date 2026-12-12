"""Hand-computed permission examples and consistency checks on published aggregates."""

import json
import unittest
from math import sqrt
from pathlib import Path
from statistics import pvariance

from benchmarks.scope import analysis


def responses(person, *labels, item="Demo, notes, titles", valid=True, start=0, domain="notes"):
    return [
        {
            "person": person,
            "valid": valid,
            "query": query,
            "domain": domain,
            "item": item,
            "label": label,
        }
        for query, label in enumerate(labels, start)
    ]


class ScopeAnalysisTests(unittest.TestCase):
    def test_both_directions_and_two_future_preferences_for_the_same_yes(self):
        result = analysis.summarize(responses(1, "ALWAYS", "YES_ASK"))
        self.assertEqual(result["match"]["unordered"], 1)
        self.assertEqual(result["match"]["directed"], 2)
        matrix = result["matrix"]
        self.assertEqual(matrix["ALWAYS"]["YES_ASK"], 1)
        self.assertEqual(matrix["YES_ASK"]["ALWAYS"], 1)
        agreement = result["agreement"]
        self.assertEqual(agreement["current"], 2)
        self.assertEqual(agreement["future"], 0)
        self.assertEqual(agreement["all_four"], 0)
        self.assertEqual(agreement["willingness_same_future_differs"], 2)
        self.assertEqual(result["bounds"]["errors_with_current_willingness"], 1)
        self.assertEqual(result["panel"]["permanent_rule_errors"], 1)
        self.assertEqual(result["from_always"]["rate"], 1)
        self.assertIsNone(result["from_never"]["rate"])

    def test_two_ask_labels_agree_only_on_future_and_both_break_the_permanent_rule(self):
        result = analysis.summarize(responses(1, "YES_ASK", "NO_ASK"))
        self.assertEqual(result["agreement"]["future"], 2)
        self.assertEqual(result["agreement"]["current"], 0)
        self.assertEqual(result["agreement"]["all_four"], 0)
        self.assertEqual(result["bounds"]["errors_ignoring_request"], 0)
        self.assertEqual(result["panel"]["permanent_rule_rate"], 1)
        self.assertIsNone(result["from_always"]["person_mean_rate"])
        self.assertIsNone(result["identity"]["mismatch"])

    def test_three_occurrences_count_as_six_directions_but_only_three_bound_rows(self):
        rows = responses(1, "ALWAYS", "ALWAYS", "YES_ASK")
        rows += responses(2, "ALWAYS", "NEVER")
        rows += responses(1, "NO_ASK", item="Unmatched")
        result = analysis.summarize(rows)
        self.assertEqual(result, analysis.summarize(rows[::-1]))
        self.assertEqual(result["panel"]["responses"], 6)
        self.assertEqual(result["match"]["directed"], 8)
        self.assertEqual(result["match"]["pair_keys"], 3)
        self.assertEqual(
            result["matrix"]["ALWAYS"],
            {
                "ALWAYS": 2,
                "YES_ASK": 2,
                "NO_ASK": 0,
                "NEVER": 1,
            },
        )
        self.assertEqual(
            result["bounds"],
            {
                "unique_responses": 5,
                "person_key_groups": 2,
                "errors_ignoring_request": 2,
                "rate_ignoring_request": 2 / 5,
                "errors_with_current_willingness": 1,
                "rate_with_current_willingness": 1 / 5,
            },
        )
        # One respondent misses two of four sources, the other misses one of one.
        self.assertEqual(
            result["from_always"],
            {
                "sources": 5,
                "mismatches": 3,
                "rate": 3 / 5,
                "people_with_sources": 2,
                "people_with_mismatch": 2,
                "person_mean_rate": 0.75,
            },
        )
        self.assertEqual(result["from_never"]["sources"], 1)
        self.assertEqual(result["from_never"]["mismatches"], 1)

    def test_other_respondents_include_non_sources_but_exclude_other_items_and_partial_pairs(self):
        rows = responses(1, "ALWAYS", "ALWAYS")
        rows += responses(2, "ALWAYS", "NEVER")
        rows += responses(3, "NEVER", "NEVER")
        rows += responses(4, "ALWAYS", "ALWAYS", item="Different key")
        rows += responses(5, "ALWAYS")
        result = analysis.summarize(rows)
        data = result["identity"]
        # The distinct key supplies two sources but its one person cannot be reassigned.
        # For the three eligible directed sources, the peer chances are 0, 1/2 and 1/2.
        self.assertEqual(data["sources"], 5)
        self.assertEqual(data["mismatch"], 1 / 5)
        self.assertEqual(data["eligible"], 3)
        self.assertEqual(data["actual_matches"], 2)
        self.assertEqual(data["expected_peer_matches"], 1)
        self.assertAlmostEqual(data["own"], 2 / 3)
        self.assertAlmostEqual(data["peer"], 1 / 3)
        self.assertAlmostEqual(data["identity_delta"], 1 / 3)
        # Omitting respondent 3 changes peer chances to 0, 1 and 1. Omitting 5 changes
        # nothing, but this nonmatching participant still belongs to the resampling frame.
        for key, estimate, deleted in (
            ("identity_delta", 1 / 3, [0, 1, 0, 1 / 3, 1 / 3]),
            ("mismatch", 1 / 5, [1 / 3, 0, 1 / 5, 1 / 3, 1 / 5]),
        ):
            interval = result["intervals"][key]
            se = sqrt((len(deleted) - 1) * pvariance(deleted))
            self.assertAlmostEqual(interval["estimate"], estimate)
            self.assertAlmostEqual(interval["se"], se)
            self.assertAlmostEqual(interval["ci95"][0], estimate - 1.96 * se)
            self.assertAlmostEqual(interval["ci95"][1], estimate + 1.96 * se)

    def test_delete_one_leaves_a_singleton_without_peer_comparison(self):
        rows = responses(1, "ALWAYS", "ALWAYS") + responses(2, "ALWAYS", "NEVER")
        result = analysis.summarize(rows)
        self.assertEqual(result["identity"]["eligible"], 3)
        self.assertEqual(result["identity"]["identity_delta"], 0)
        self.assertIsNone(result["intervals"]["identity_delta"]["ci95"])
        self.assertIsNone(result["intervals"]["identity_delta"]["se"])
        self.assertAlmostEqual(result["intervals"]["mismatch"]["se"], 0.5)
        single = analysis.summarize(rows[:2])
        self.assertEqual(single["identity"]["sources"], 2)
        self.assertEqual(single["identity"]["eligible"], 0)
        for key in ("own", "peer", "identity_delta"):
            self.assertIsNone(single["identity"][key])

    def test_fractional_peer_matches_are_pooled_per_source_across_items(self):
        rows = responses(1, "ALWAYS", "ALWAYS")
        rows += responses(2, "ALWAYS", "NEVER")
        rows += responses(3, "YES_ASK", "NO_ASK")
        rows += responses(4, "NEVER", "NEVER")
        # Two additional sources have just one possible peer, both misses.
        rows += responses(1, "ALWAYS", "ALWAYS", item="Demo, tags")
        rows += responses(2, "NEVER", "NEVER", item="Demo, tags")
        identity = analysis.summarize(rows)["identity"]
        self.assertEqual(identity["eligible"], 5)
        self.assertEqual(identity["actual_matches"], 4)
        self.assertAlmostEqual(identity["expected_peer_matches"], 0 + 1 / 3 + 1 / 3)
        self.assertAlmostEqual(identity["peer"], 2 / 15)
        self.assertAlmostEqual(identity["identity_delta"], 2 / 3)

    def test_no_matches_for_partial_or_normalized_keys(self):
        keys = ["Demo, notes, titles", "Demo, notes", "Demo,notes, titles", "demo, notes, titles"]
        rows = [responses(1, "ALWAYS", start=i, item=k)[0] for i, k in enumerate(keys)]
        result = analysis.summarize(rows)
        self.assertEqual(result["match"]["directed"], 0)
        self.assertEqual(result["bounds"]["unique_responses"], 0)
        self.assertIsNone(result["bounds"]["rate_ignoring_request"])
        self.assertIsNone(result["bounds"]["rate_with_current_willingness"])
        for key in ("current_rate", "future_rate", "all_four_rate"):
            self.assertIsNone(result["agreement"][key])
        for interval in result["intervals"].values():
            self.assertEqual(interval, {"estimate": None, "se": None, "ci95": None})

    def test_valid_and_same_domain_are_separate_slices(self):
        rows = responses(1, "ALWAYS", "ALWAYS")
        rows += responses(1, "NEVER", start=2, domain="calendar")
        rows += responses(2, "NEVER", "NO_ASK", valid=False)
        report = analysis.analyze(rows)
        self.assertEqual(report["all"]["match"]["directed"], 8)
        self.assertEqual(report["valid_only"]["match"]["directed"], 6)
        self.assertEqual(report["same_domain"]["match"]["directed"], 4)
        self.assertEqual(report["same_domain"]["panel"], report["all"]["panel"])
        self.assertEqual(report["same_domain"]["bounds"]["unique_responses"], 4)
        self.assertEqual(report["same_domain"]["from_always"]["rate"], 0)
        self.assertEqual(report["same_domain"]["from_never"]["rate"], 1)
        self.assertEqual(report["valid_only"]["from_always"]["rate"], 0.5)

    def test_conflicting_metadata_and_duplicate_identity_rejected(self):
        record = responses(1, "NEVER")[0]
        for altered in (
            {},
            {"label": "ALWAYS"},
            {"person": True},
            {"query": -1},
            {"query": 1, "valid": False},
            {"person": 2, "domain": "other"},
            {"item": ""},
            {"label": "UNKNOWN"},
        ):
            with self.subTest(altered=altered), self.assertRaises(ValueError):
                analysis.summarize([record, record | altered])
        with self.assertRaises(ValueError):
            analysis.summarize([])


class ScopeAggregateTests(unittest.TestCase):
    def test_published_counts_and_transition_identities(self):
        path = Path(analysis.__file__).with_name("results.json")
        results = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(results["plan"], "7d7630b")
        self.assertEqual(results["source_revision"], "ec777f9d81d662c0df8b75c1aba9e381680f1e77")
        self.assertEqual(results["all"]["people"], 203)
        self.assertEqual(results["valid_only"]["people"], 201)
        self.assertEqual(results["all"]["panel"]["responses"], 16512)
        self.assertEqual(results["all"]["match"]["unordered"], 1189)
        self.assertEqual(results["all"]["match"]["pair_keys"], 28)
        self.assertEqual(results["all"]["match"]["distinct_keys"], 22)
        self.assertEqual(results["all"]["panel"], results["same_domain"]["panel"])
        labels = {"ALWAYS", "YES_ASK", "NO_ASK", "NEVER"}
        for scope in ("all", "valid_only", "same_domain"):
            with self.subTest(scope=scope):
                summary = results[scope]
                panel, matrix = summary["panel"], summary["matrix"]
                self.assertEqual(set(panel["labels"]), labels)
                self.assertEqual(sum(panel["labels"].values()), panel["responses"])
                self.assertEqual(
                    panel["permanent_rule_errors"],
                    panel["labels"]["YES_ASK"] + panel["labels"]["NO_ASK"],
                )
                self.assertEqual(set(matrix), labels)
                for label in labels:
                    self.assertEqual(set(matrix[label]), labels)
                    self.assertEqual(matrix[label][label] % 2, 0)
                    for other in labels:
                        self.assertEqual(matrix[label][other], matrix[other][label])
                n = sum(sum(row.values()) for row in matrix.values())
                self.assertEqual(n, summary["match"]["directed"])
                self.assertEqual(n, 2 * summary["match"]["unordered"])
                same = sum(matrix[x][x] for x in labels)
                same_now_only = 2 * (matrix["ALWAYS"]["YES_ASK"] + matrix["NEVER"]["NO_ASK"])
                same_future_only = 2 * matrix["YES_ASK"]["NO_ASK"]
                agreement = summary["agreement"]
                self.assertEqual(agreement["all_four"], same)
                self.assertEqual(agreement["current"], same + same_now_only)
                self.assertEqual(agreement["future"], same + same_future_only)
                self.assertEqual(agreement["willingness_same_future_differs"], same_now_only)
                for label in ("ALWAYS", "NEVER"):
                    stats = summary["from_" + label.lower()]
                    sources = sum(matrix[label].values())
                    self.assertEqual(stats["sources"], sources)
                    self.assertEqual(stats["mismatches"], sources - matrix[label][label])
                    self.assertAlmostEqual(stats["rate"], stats["mismatches"] / sources)
                identity = summary["identity"]
                self.assertEqual(identity["mismatch"], summary["from_always"]["rate"])
                self.assertAlmostEqual(
                    identity["identity_delta"], identity["own"] - identity["peer"]
                )
                self.assertAlmostEqual(
                    identity["peer"], identity["expected_peer_matches"] / identity["eligible"]
                )
                bounds = summary["bounds"]
                self.assertLessEqual(bounds["unique_responses"], n)
                self.assertLessEqual(
                    bounds["errors_with_current_willingness"], bounds["errors_ignoring_request"]
                )
                for key, interval in summary["intervals"].items():
                    self.assertEqual(interval["estimate"], identity[key])
                    lower, upper = interval["ci95"]
                    self.assertAlmostEqual(lower, identity[key] - 1.96 * interval["se"])
                    self.assertAlmostEqual(upper, identity[key] + 1.96 * interval["se"])
