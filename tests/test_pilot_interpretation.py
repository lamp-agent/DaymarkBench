"""Algebraic examples for the reporting rule. No field records are collected here."""

import unittest
from contextlib import redirect_stdout
from io import StringIO

from daymark.human.analysis import _interval, analyze, interpretation
from daymark.human.cli import _show
from daymark.human.material import FIELD, LAB, PRIOR_TEMPLATES, manifest, mark
from daymark.human.records import blind
from daymark.human.sample import demo, synthetic


def example(n=8, passed=True, interval=(0.1, 0.3), origin=FIELD):
    return {
        "origin": origin,
        "overall": {
            "n": n,
            "paired_tasks": n * 2,
            "all_pass": passed,
            "net_saved_ci95": interval,
            "net_saved_min": 0.2 if passed else None,
            "budget_delta_min": 0.2,
            "arms": {},
        },
    }


def message(row):
    stream = StringIO()
    with redirect_stdout(stream):
        _show(row)
    return stream.getvalue()


class Interpretation(unittest.TestCase):
    def test_four_people_cannot_support_a_positive_claim(self):
        self.assertIsNone(_interval([12000] * 4))
        result = example(n=4, interval=None)
        self.assertEqual(interpretation(result)["status"], "insufficient_people")
        self.assertIn("at least 8 people", message(result))
        self.assertIn("Observed paired difference", message(result))
        self.assertFalse(interpretation(example(n=4))["positive_lower_bound"])

    def test_qualification_precedes_precision(self):
        for outcome in (example(passed=False), example(n=4, passed=False, interval=None)):
            self.assertEqual(interpretation(outcome)["status"], "incomplete_quality")
            self.assertNotIn("Observed paired difference", message(outcome))
            self.assertIn("withheld", message(outcome))
        rehearsal = example(origin=LAB)
        self.assertEqual(interpretation(rehearsal)["status"], "rehearsal")
        self.assertNotIn("Observed paired difference", message(rehearsal))
        self.assertNotIn("interpretation", demo()[2])

    def test_interval_must_exclude_zero_and_site_still_reviews(self):
        for bound in (0, -0.1):
            row = example(interval=(bound, 0.4))
            self.assertEqual(interpretation(row)["status"], "interval_not_positive")
            self.assertIn("zero or below", message(row))
        row = example(interval=_interval([12000] * 8))
        result = interpretation(row)
        self.assertEqual(result["status"], "review_site_criteria")
        self.assertTrue(result["positive_lower_bound"])
        self.assertEqual(result["site_criteria"], "pending")
        self.assertIn("registered_quality_and_risk_limits", result["requires_site_review"])
        self.assertIn("95% interval in active minutes [0.2, 0.2]", message(row))
        self.assertIn("requires site review", message(row))

    def test_rehearsal_report_carries_its_assignment_and_limit(self):
        first, receipts, _ = synthetic()
        roster = manifest(**first["settings"])
        self.assertNotIn(roster["template_sha256"], PRIOR_TEMPLATES)
        packet = blind(roster, receipts, LAB)
        ballots = {
            **{k: packet[k] for k in ("origin", "protocol", "packet")},
            "independent": True,
            "scores": [
                {"key": item["key"], "votes": mark(item["task"], item["answer"])}
                for item in packet["items"]
            ],
        }
        result = analyze(roster, receipts, ballots, LAB)
        self.assertEqual(result["roster_sha256"], roster["sha256"])
        self.assertEqual(result["interpretation"]["status"], "rehearsal")
        self.assertEqual(result["interpretation"]["site_criteria"], "not_applicable")
