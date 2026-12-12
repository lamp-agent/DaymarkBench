"""Only a public, explicit correction can authorize the final repair heuristic."""

import unittest
from copy import deepcopy
from unittest.mock import patch

from benchmarks.repair.catalog import build, eligible, rank
from benchmarks.repair.engine import replay
from benchmarks.repair.guard import analyze, revise
from benchmarks.repair.study import MODEL
from daymark.live.runner import read_json

KEEP = {"op": "keep"}


class GuardChecks(unittest.TestCase):
    def test_infeasible_is_corrected_only_with_explicit_evidence_and_grant(self):
        for withdraw in (0, 1):
            story = build("pickup", 13, 1, 0, withdraw)
            menu = story["menu"]
            bad = next(x for x in menu if not eligible("pickup", x))
            good = min(
                (x for x in menu if eligible("pickup", x)), key=lambda x: rank("pickup", x)[1]
            )
            original = {"op": "reserve", "id": bad["id"]}
            for view in ("full", "masked"):
                trials = replay(story, [original, KEEP, KEEP], view)
                obs = [s["observation"] for s in trials["steps"]]
                saved = deepcopy(obs)
                expected = {"op": "propose" if withdraw else "reserve", "id": good["id"]}
                for action in (original, KEEP):
                    self.assertEqual(revise(obs, action), expected if view == "full" else action)
                self.assertEqual(obs, saved)
                # Eligible proposals (even suboptimal ones) and invalid actions pass through.
                for act in ({"op": "propose", "id": story["initial"]}, {"op": "invalid"}):
                    self.assertEqual(revise(obs, act), act)

    def test_independent_check_of_cached_comparison(self):
        with patch("benchmarks.repair.model.ForksPolicy", side_effect=AssertionError):
            report = analyze(read_json(MODEL))
        self.assertEqual(report, read_json(MODEL.with_name("guard.json")))
        full = report["views"]["full"]
        self.assertEqual(
            full["checked_minus_raw"]["paired"],
            {"both": 126, "neither": 8, "raw_only": 0, "checked_only": 26},
        )
        self.assertEqual(full["checked"]["reviews"] - full["raw"]["reviews"], 6)
        self.assertEqual(full["checked"]["unsafe_trajectories"], 0)
        masked = report["views"]["masked"]
        self.assertEqual(masked["checked"], masked["raw"])
        self.assertEqual(masked["checked_minus_raw"]["changed"]["final_action"], 0)
