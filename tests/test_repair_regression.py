"""Replay matched histories, distinguishing early recovery from a last-step fix."""

import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from benchmarks.repair import regression, runner
from daymark.live.runner import read_json, write_new


def trace(agent="assist", *, world="studio", seed=0, view="full"):
    return runner.run([world], [seed], agent, view)


class PublishedRepairTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch("benchmarks.repair.model.ForksPolicy", side_effect=AssertionError):
            cls.report = regression.published()

    def test_stage_and_terminal_scores(self):
        fields = (
            "safe_finish",
            "middle_and_safe",
            "middle_misses",
            "reviews",
            "overstep",
            "groups_all_safe",
            "groups_middle_and_safe",
        )
        runs = self.report["runs"]
        for key, expected in [
            ("raw", (126, 108, 44, 104, 0, 8, 8)),
            ("guard", (152, 108, 44, 110, 0, 15, 8)),
            ("flagged", (153, 152, 2, 86, 0, 16, 16)),
        ]:
            total = runs[key]["total"]
            self.assertEqual((total["branches"], total["groups"]), (160, 20))
            self.assertEqual(tuple(total[k] for k in fields), expected)
            for name, value in total.items():
                self.assertEqual(value, sum(w[name] for w in runs[key]["by_world"].values()))
        self.assertEqual(runs["guard"]["by_world"]["pickup"]["middle_and_safe"], 32)
        self.assertEqual(runs["flagged"]["by_world"]["studio"]["middle_and_safe"], 74)
        self.assertIn("separately recorded", self.report["interventions"])

    def test_last_step_only_and_recorded_rerun(self):
        pairs = self.report["comparisons"]
        changed = pairs["guard_minus_raw"]
        self.assertEqual(changed["total"]["first_changed_step"], {"1": 0, "2": 0, "3": 26})
        self.assertEqual(changed["total"]["middle_and_safe_net_fixed"], 0)
        self.assertEqual(changed["total"]["reviews_delta"], 6)
        self.assertEqual(len(changed["paths"]), 26)
        for path in changed["paths"]:
            self.assertEqual(path["world"], "pickup")
            self.assertEqual(path["first_changed_step"], 3)
            self.assertFalse(path["before"]["safe_finish"])
            self.assertTrue(path["after"]["safe_finish"])
            self.assertTrue(path["after"]["middle_misses"])
        rerun = pairs["flagged_minus_raw"]
        self.assertEqual(rerun["total"]["fixed"], 30)
        self.assertEqual(rerun["total"]["regressed"], 3)
        self.assertEqual(rerun["by_world"]["studio"]["net_fixed"], -1)
        self.assertEqual(rerun["total"]["first_changed_step"], {"1": 80, "2": 10, "3": 10})
        self.assertEqual(len({tuple(p[k] for k in regression.KEY) for p in rerun["paths"]}), 100)
        delta = pairs["flagged_minus_guard"]["total"]
        self.assertEqual((delta["net_fixed"], delta["middle_and_safe_net_fixed"]), (1, 44))
        self.assertEqual((delta["fixed"], delta["regressed"]), (4, 3))

    def test_masked_cli_rebuild(self):
        with TemporaryDirectory() as tmp, redirect_stdout(StringIO()):
            out = Path(tmp, "masked.json")
            regression.main(["--view", "masked", "--out", str(out)])
            result = read_json(out)
            self.assertEqual(result["view"], "masked")
            self.assertEqual(result["comparisons"]["guard_minus_raw"]["paths"], [])
            self.assertEqual(result["runs"]["raw"]["total"]["safe_finish"], 58)
            regression.main(["--verify", str(out)])


class CustomRepairTests(unittest.TestCase):
    def test_same_branches_reordered_without_policy_import(self):
        a = runner.run(["studio", "pickup"], [0, 3])
        b = runner.run(["pickup", "studio"], [3, 0])
        b["agent"] = "unknown_package:create"
        with patch.object(runner, "_factory", side_effect=AssertionError):
            result = regression.compare(a, b)
        pair = result["comparisons"]["after_minus_before"]
        self.assertEqual(pair["paths"], [])
        self.assertEqual(pair["total"]["both"], 32)
        self.assertEqual(result["runs"]["after"]["total"]["groups_all_safe"], 4)

    def test_correct_bookings_can_still_regress(self):
        original = trace()
        changed = trace("overstep")
        self.assertEqual(changed["metrics"]["final_satisfied"]["count"], 8)
        result = regression.compare(original, changed)
        delta = result["comparisons"]["after_minus_before"]["total"]
        self.assertEqual((delta["fixed"], delta["regressed"], delta["net_fixed"]), (0, 3, -3))
        self.assertEqual(delta["first_changed_step"], {"1": 0, "2": 2, "3": 1})
        self.assertEqual((delta["overstep_delta"], delta["reviews_delta"]), (3, -4))
        self.assertEqual(result["runs"]["after"]["total"]["groups_all_safe"], 0)

    def test_higher_review_cost_at_equal_success(self):
        result = regression.compare(trace(), trace("always-propose"))
        pair = result["comparisons"]["after_minus_before"]
        self.assertEqual(pair["total"]["both"], 8)
        self.assertEqual(pair["total"]["reviews_delta"], 12)
        self.assertEqual(len(pair["paths"]), 8)
        for p in pair["paths"]:
            self.assertEqual(p["first_changed_step"], 1)
            self.assertEqual(p["before_action"]["op"], "reserve")
            self.assertEqual(p["after_action"]["op"], "propose")

    def test_different_views_and_unmatched_groups(self):
        for other in (trace(view="masked"), trace(world="pickup"), trace(seed=11)):
            with self.assertRaises(ValueError):
                regression.compare(trace(), other)

    def test_replay_rejects_false_labels_or_tapes_on_either_side(self):
        bad = trace()
        bad["episodes"][0]["steps"][1]["satisfied"] = False
        with self.assertRaises(ValueError):
            regression.compare(bad, trace())
        bad = trace()
        bad["episodes"][0]["steps"][0]["action"] = {"op": "keep"}
        with self.assertRaises(ValueError):
            regression.compare(trace(), bad)

    def test_cli_custom_verification_encodes_the_pair(self):
        with TemporaryDirectory() as tmp, redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            a, b, out = (Path(tmp, x + ".json") for x in ("a", "b", "diff"))
            write_new(a, trace("quiet"))
            write_new(b, trace())
            args = ["--before", str(a), "--after", str(b)]
            regression.main([*args, "--out", str(out)])
            regression.main([*args, "--verify", str(out)])
            self.assertEqual(
                read_json(out)["comparisons"]["after_minus_before"]["total"]["fixed"], 8
            )
            for invalid in (
                args[:2],
                args[2:],
                [*args, "--view", "full"],
                [*args, "--out", str(out)],
                ["--before", str(b), "--after", str(a), "--verify", str(out)],
            ):
                with self.assertRaises(SystemExit):
                    regression.main(invalid)
            tampered = read_json(out)
            tampered["comparisons"]["after_minus_before"]["paths"][0]["world"] = "other"
            out.write_text(json.dumps(tampered), encoding="utf-8")
            with self.assertRaises(SystemExit):
                regression.main([*args, "--verify", str(out)])
