"""Tests for the two directions of fixed-action replay, without network access."""

import json
import unittest
from copy import deepcopy
from itertools import chain
from types import SimpleNamespace
from unittest.mock import patch

from daymark.live.catalog import WORLDS, digest, pair
from daymark.live.crossover import crossover
from daymark.live.environment import reference_actions
from daymark.live.runner import run, verify


def scripted(tapes):
    """Fixture only. Feed two known sequences to the real runner and verifier."""
    sequences = iter(tapes)

    def create():
        actions = chain.from_iterable(next(sequences))
        return SimpleNamespace(act=lambda _: next(actions))

    return verify(run(["household"], [17], agent="scripted", create=create))


class CrossoverTests(unittest.TestCase):
    def test_identical_tapes_cancel_in_both_directions(self):
        report = verify(run(list(WORLDS), [41, 3], agent="monitor", view="swapped"))
        before = deepcopy(report)
        with patch("daymark.live.runner.factory", side_effect=AssertionError):
            result = crossover(report)
        self.assertEqual(report, before)
        self.assertEqual(result, json.loads(json.dumps(result, allow_nan=False)))
        self.assertEqual(result["source"]["view"], "swapped")
        self.assertEqual(result["source"]["report_sha256"], digest(report))
        self.assertEqual(result["new_model_calls"], 0)
        self.assertEqual(result["matched_pairs"], 12)
        self.assertEqual(result["overall"]["total"], len(report["rows"]))
        self.assertEqual(result["overall"]["own"], sum(r["passed"] for r in report["rows"]))
        self.assertGreater(result["contrast"]["own_only"], 0)
        self.assertEqual(result["contrast"]["delta"], 0.0)
        for part in ("overall", "contrast", "control"):
            self.assertEqual(result[part]["own"], result[part]["other"])
            for key in ("by_world", "by_axis", "by_profile"):
                splits = result[key].values()
                for field in ("total", "net", "both", "neither", "own_only", "other_only"):
                    self.assertEqual(result[part][field], sum(s[part][field] for s in splits))
        self.assertEqual(result["control"]["own_only"], 0)
        self.assertEqual(result["control"]["other_only"], 0)

    def test_known_positive_and_negative_tapes(self):
        tapes = [[reference_actions(s) for s in story["steps"]] for story in pair("household", 17)]
        for reverse, sign in ((False, 1), (True, -1)):
            report = scripted(tapes[::-1] if reverse else tapes)
            n = sum(r["contrast"] for r in report["rows"])
            result = crossover(report)
            self.assertEqual(result["contrast"]["total"], n)
            self.assertEqual(result["contrast"]["delta"], sign)
            self.assertEqual(result["control"]["both"], 32 - n)
            self.assertEqual(result["overall"]["net"], sign * n)
            self.assertEqual(result["overall"]["delta"], sign * n / 32)
            self.assertEqual(result["overall"]["neither"], 0)
            for direction in result["by_profile"].values():
                self.assertEqual(direction["contrast"]["delta"], sign)

    def test_actions_persist_even_if_the_recipient_had_a_quiet_tape(self):
        # A establishes a booking but forgets to cancel. B never establishes it.
        # A's transferred cancellation must still fail against B's shared target.
        first = pair("household", 17)[0]["steps"][0]
        quiet = [[{"op": "done"}] for _ in range(16)]
        report = scripted([[reference_actions(first), *quiet[1:]], quiet])
        result = crossover(report)
        cancellation = result["by_axis"]["personal"]["control"]
        self.assertEqual(cancellation["both"], 1)
        self.assertEqual(cancellation["neither"], 1)
        self.assertEqual(cancellation["net"], 0)

    def test_invalid_and_unfinished_commands_remain_failures(self):
        def create():
            return SimpleNamespace(act=lambda _: {"op": "unknown"})

        report = verify(run(["culture"], [0], create=create, agent="invalid"))
        result = crossover(report)
        self.assertEqual(result["overall"]["neither"], 32)
        self.assertEqual(result["overall"]["both"], 0)
        empty = result["by_axis"]["twin"]["control"]
        self.assertEqual(empty["total"], 0)
        for field in ("own_rate", "other_rate", "delta"):
            self.assertIsNone(empty[field])

    def test_rejects_control_disagreement_or_reordered_input(self):
        # Force a regression after verification to exercise the diagnostic's invariants.
        report = verify(run(["household"], [17]))
        control = next(row for row in report["rows"] if not row["contrast"])
        control["passed"] = not control["passed"]
        with self.assertRaisesRegex(ValueError, "control grade changed"):
            crossover(report)
        report["rows"].reverse()
        with self.assertRaisesRegex(ValueError, "misaligned"):
            crossover(report)
