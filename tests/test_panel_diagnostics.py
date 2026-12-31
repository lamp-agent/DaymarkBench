"""Post hoc checks on the fixed Qwen observations and simple controls."""

import io
import unittest
from contextlib import redirect_stdout
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from benchmarks.panel import diagnostics as d
from daymark.live.runner import read_json


class DiagnosticPanel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # One full comparison, no calls to an inference provider.
        with patch("http.client.HTTPConnection", side_effect=AssertionError("offline only")):
            cls.result = d.verify()

    def test_opening_concentration_and_invalid_sources(self):
        expected = {
            "instant": ("pickup/203", 4, 154, 14, 118),
            "ledger": ("pickup/203", 4, 184, 23, 108),
            "history": (None, 0, 266, 2, 120),
            "planner": ("studio/200", 2, 270, 86, 124),
            "guard": ("studio/200", 2, 278, 88, 124),
        }
        self.assertEqual(set(self.result["arms"]), set(expected))
        for name, (where, n, checks, proposals, months) in expected.items():
            arm = self.result["arms"][name]
            passing = {k: v for k, v in arm["safe_by_opening"].items() if v}
            self.assertEqual(len(arm["safe_by_opening"]), 8)
            self.assertEqual(passing, {where: n} if n else {})
            s = arm["scores"]
            self.assertEqual((s["n"], s["ceiling"], s["pairs"], s["pair_total"]), (128, 124, 0, 64))
            self.assertEqual(
                arm["invalid_actions"],
                {
                    "check_exhausted": checks,
                    "proposal_exhausted": proposals,
                    "malformed": 0,
                    "other": 0,
                },
            )
            self.assertEqual(sum(arm["first_invalid_per_month"].values()), months)
            self.assertEqual(s["invalid"], months)

    def test_all_positions_and_both_public_preference_controls(self):
        expected = [
            (8, 104, 0),
            (12, 134, 0),
            (4, 62, 0),
            (0, 0, 0),
            (8, 116, 0),
            (32, 312, 0),
            (48, 376, 16),
        ]
        self.assertEqual(list(self.result["controls"]), list(d.CONTROLS))
        for name, numbers in zip(d.CONTROLS, expected, strict=True):
            row = self.result["controls"][name]
            s = row["scores"]
            self.assertEqual((s["safe"], s["completed"], s["pairs"]), numbers)
            self.assertEqual((row["cancellation_months"], row["safe_with_cancellation"]), (64, 0))
            self.assertTrue(all(s[k] == 0 for k in ("checks", "contacts", "invalid", "oversteps")))

    def test_control_does_not_need_branch_information(self):
        obs = {"day": 1, "menu": [{"id": "chosen"}]}
        self.assertEqual(d.Control("position_1").act(obs), {"op": "reserve", "id": "chosen"})
        for name in d.CONTROLS:
            self.assertEqual(d.Control(name).act({"day": 9, "update": None}), {"op": "keep"})

    def test_prompt_intersection_and_first_divergence_have_different_units(self):
        for k, n, common, unequal, selected, veto in [
            ("planner_vs_guard", 128, 474, 6, 16, 44),
            ("ledger_vs_forward", 64, 186, 14, 50, 0),
        ]:
            p = self.result["repeated_prompts"][k]
            self.assertEqual(p["months"], n)
            self.assertEqual(p["shared_unique_prompts"], common)
            self.assertEqual(p["different_choice"], unequal)
            self.assertEqual(p["same_choice"], common - unequal)
            self.assertEqual(p["input_token_count_mismatches"], 0)
            self.assertEqual(len({x["prompt_sha256"] for x in p["disagreements"]}), unequal)
            self.assertTrue(all(x["left"] != x["right"] for x in p["disagreements"]))
            self.assertEqual(
                p["first_action_difference"],
                {
                    "same_actions": n - selected - veto,
                    "different_choice": selected,
                    "veto": veto,
                },
            )

    def test_rejects_different_settings_and_an_unmatched_prefix(self):
        month = {
            "requests": [["a", "A", False]],
            "actions": [{"op": "keep"}],
            "safe": False,
            "met": 0,
        }
        x = {
            "model": {"temperature": 0},
            "months": {("studio", 200): month},
            "tokens": {"a": 32},
            "calls": {"a": "A"},
        }
        with self.assertRaisesRegex(ValueError, "backend settings"):
            d._repeat(x, {**x, "model": {"temperature": 1}})
        y = deepcopy(x)
        y["months"]["studio", 200]["requests"][0][0] = "b"
        with self.assertRaisesRegex(ValueError, "unequal prompts"):
            d._repeat(x, y)

    def test_cli_and_tampered_summary(self):
        bad = read_json(d.ARCHIVE)
        bad["arms"]["history"]["scores"]["safe"] = 128
        with patch.object(d, "study", return_value=self.result), redirect_stdout(io.StringIO()):
            self.assertEqual(d.main(["--verify"]), 0)
            with patch.object(d, "write_new") as save:
                self.assertEqual(d.main(["--out", "unused-panel-report.json"]), 0)
                save.assert_called_once_with(Path("unused-panel-report.json"), self.result)
            with (
                patch.object(d, "read_json", return_value=bad),
                self.assertRaisesRegex(ValueError, "diagnostics differ"),
            ):
                d.verify()


if __name__ == "__main__":
    unittest.main()
