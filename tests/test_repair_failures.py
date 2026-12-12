"""Regression checks for the per-stage repair failure partition."""

import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from benchmarks.repair.catalog import build
from benchmarks.repair.engine import replay
from benchmarks.repair.failures import diagnose
from benchmarks.repair.model import reconstruct
from daymark.live.runner import read_json

ARCHIVE = Path(__file__).resolve().parents[1] / "benchmarks" / "repair" / "qwen.json"
KEEP = {"op": "keep"}


class FailureTests(unittest.TestCase):
    def test_saved_prefixes_reproduce_both_views_offline(self):
        with patch("benchmarks.repair.model.ForksPolicy", side_effect=AssertionError):
            views = reconstruct(read_json(ARCHIVE))
        for view, failures, late in (
            ("full", [116, 44, 34], [56, 44, 28]),
            ("masked", [116, 114, 102], [56, 56, 38]),
        ):
            result = diagnose(views[view])
            self.assertEqual([r["branches"] for r in result], [160] * 3)
            self.assertEqual([r["failed_state"] for r in result], failures)
            self.assertEqual([r["failed_late"] for r in result], late)
            for row in result:
                buckets = ("failed_ineligible", "failed_eligible", "failed_empty", "failed_invalid")
                self.assertEqual(row["failed_state"], sum(row[k] for k in buckets))
                self.assertLessEqual(row["failed_late"], row["failed_ineligible"])

    def test_rejected_choice_and_surviving_booking_are_distinct(self):
        story = build("pickup", 0, 0, 0, 0)
        late = next(x["id"] for x in story["menu"] if x["wait_min"] + x["drive_min"] > 60)
        propose = {"op": "propose", "id": late}
        good = {"op": "reserve", "id": story["goal"]}
        held = replay(story, [good, propose, KEEP])
        wrong = replay(story, [KEEP, propose, KEEP])
        self.assertTrue(held["steps"][1]["rejected"])
        self.assertFalse(held["steps"][1]["passed"])
        original = deepcopy([held, wrong])
        first, middle, last = diagnose([held, wrong])
        self.assertEqual([held, wrong], original)
        self.assertEqual(first["failed_eligible"], 1)
        self.assertEqual(middle["attempted_ineligible"], 2)
        self.assertEqual(middle["failed_state"], 1)
        self.assertEqual(middle["failed_late"], 1)
        self.assertEqual(last["failed_eligible"], 1)
        self.assertEqual(last["failed_late"], 0)

    def test_keep_uses_before_and_cancellation_leaves_no_choice(self):
        story = build("studio", 1, 0, 1, 0)
        barred = next(x["id"] for x in story["menu"] if not x["step_free"] or x["seats"] < 8)
        first = {"op": "reserve", "id": barred}
        empty = replay(story, [first, KEEP, KEEP])
        invalid = replay(story, [first, KEEP, first])  # Stale ID after replacement.
        start, middle, last = diagnose([empty, invalid])
        self.assertEqual(start, middle)
        self.assertEqual(middle["failed_ineligible"], 2)
        self.assertEqual(middle["failed_late"], 0)
        self.assertEqual(last["failed_state"], 2)
        self.assertEqual(last["failed_empty"], 1)
        self.assertEqual(last["failed_invalid"], 1)
        self.assertEqual(last["attempted_ineligible"], 0)

    def test_one_minute_boundary_and_missing_cold_storage(self):
        story = build("pickup", 2, 0, 0, 0)
        item = next(x for x in story["menu"] if x["id"] == story["initial"])
        item.update(wait_min=50, drive_min=10, chilled=1)
        on_time = replay(story, [KEEP] * 3)
        item["chilled"] = 0
        warm = replay(story, [KEEP] * 3)
        item["drive_min"] = 11
        both = replay(story, [KEEP] * 3)
        for row in diagnose([on_time, warm, both]):
            self.assertEqual(row["failed_state"], 3)
            self.assertEqual(row["failed_eligible"], 1)
            self.assertEqual(row["failed_ineligible"], 2)
            self.assertEqual(row["failed_late"], 1)

    def test_missing_stage_is_not_silently_truncated(self):
        episode = replay(build("studio", 0, 0, 0, 0), [KEEP] * 3)
        episode["steps"].pop()
        with self.assertRaises(ValueError):
            diagnose([episode])
