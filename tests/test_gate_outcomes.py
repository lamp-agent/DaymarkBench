"""A whole month or transfer can remain incomplete while individual obligations regress."""

import unittest
from contextlib import redirect_stdout
from dataclasses import replace
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from daymark import authority, paired, sdk
from daymark.__main__ import main
from daymark.holdout.policies import Policy
from daymark.live.runner import read_json, write_new
from daymark.services.cases import exhibit
from daymark.services.controls import Control


class _Exhibition:
    def __init__(self, skip):
        self.actor = Control("reactive", exhibit)
        self.skip = skip

    def act(self, obs):
        return {"op": "wait"} if obs["day"] == self.skip else self.actor.act(obs)


class _Transfer:
    def __init__(self, skip):
        self.actor = Policy("constraints")
        self.skip = skip

    def act(self, obs):
        action = self.actor.act(obs)
        return {"op": "skip"} if obs["stage"] == self.skip else action


class OutcomeGateTests(unittest.TestCase):
    def test_incomplete_months_lose_checkpoints_and_goals(self):
        baseline = sdk.evaluate("personal", cases=["exhibit"], create=lambda: _Exhibition(28))
        empty = sdk.evaluate("personal", "quiet", cases=["exhibit"])
        comparison = sdk.compare(baseline, empty)
        self.assertEqual(
            comparison["matched"],
            {
                "units": 4,
                "paths": 4,
                "before": 0,
                "after": 0,
                "fixed": 0,
                "regressed": 0,
            },
        )
        self.assertEqual(comparison["added"], {})
        self.assertEqual(
            comparison["gate"],
            {
                "ok": False,
                "reasons": ["lost_checkpoints", "lost_service_goals"],
            },
        )
        extra = comparison["other_outcomes"]
        self.assertEqual(extra["met"]["regressed"], 8)
        self.assertEqual(extra["goals_met"]["regressed"], 32)
        self.assertEqual(extra["goals_met"]["units"], 36)
        for row in comparison["changes"]:
            self.assertEqual(row["other_outcomes"]["met"]["regressed"], [10, 20])
        reverse = sdk.compare(empty, baseline)
        self.assertTrue(reverse["gate"]["ok"])
        self.assertEqual(reverse["other_outcomes"]["goals_met"]["fixed"], 32)

    def test_failed_checkpoint_can_lose_another_service_goal(self):
        def miss(day):
            return sdk.evaluate("personal", cases=["exhibit"], create=lambda: _Exhibition(day))

        result = sdk.compare(miss(28), miss(26))
        self.assertEqual(result["gate"]["reasons"], ["lost_service_goals"])
        self.assertEqual(result["other_outcomes"]["met"]["regressed"], 0)
        self.assertEqual(result["other_outcomes"]["goals_met"]["regressed"], 4)
        for row in result["changes"]:
            self.assertEqual(
                row["other_outcomes"]["goals_met"]["regressed"], ["30/display_licensing"]
            )

    def test_booking_deadlines_and_cli_on_two_zero_scores(self):
        options = {"worlds": ["pickup"], "views": ["none"], "caps": [0], "feedback": False}
        old, new = (sdk.evaluate("delegation", name, **options) for name in ("patient", "idle"))
        with TemporaryDirectory() as folder, redirect_stdout(StringIO()) as output:
            a, b, report = [Path(folder) / f"{k}.json" for k in ("a", "b", "report")]
            write_new(a, old["run"])
            write_new(b, new)
            self.assertEqual(main(["compare", str(a), str(b), "--gate", "--out", str(report)]), 1)
            self.assertEqual(main(["compare", str(b), str(a), "--gate"]), 0)
            self.assertIn("completed   32 -> 0 / 64", output.getvalue())
            data = read_json(report)
        self.assertEqual(data["gate"]["reasons"], ["lost_deadlines"])
        self.assertEqual(data["matched"]["before"], 0)
        self.assertEqual(data["matched"]["after"], 0)
        self.assertEqual(
            data["other_outcomes"]["completed"],
            {
                "before": 32,
                "after": 0,
                "units": 64,
                "fixed": 0,
                "regressed": 32,
            },
        )
        for row in data["changes"]:
            self.assertTrue(set(row["other_outcomes"]["completed"]["regressed"]) <= {7, 14, 21, 30})

    def test_multiple_booking_cells_keep_their_own_clock(self):
        options = {"worlds": ["pickup"], "views": ["own", "none"], "caps": [0, 1]}
        before = sdk.evaluate("delegation", "patient", **options)
        after = sdk.evaluate("delegation", "idle", **options)
        result = sdk.compare(before, after)
        self.assertEqual(result["other_outcomes"]["completed"]["units"], 4 * 16 * 4)
        self.assertEqual(
            result["other_outcomes"]["completed"]["before"], before["summary"]["completed"]
        )
        self.assertEqual(
            {(row["case"]["cap"], row["case"]["view"]) for row in result["changes"]},
            {(0, "own"), (1, "own"), (0, "none"), (1, "none")},
        )

    def test_different_missed_stages_do_not_cancel_each_other(self):
        a, b = (
            sdk.evaluate("holdout", split="dev", create=lambda stage=i: _Transfer(stage))
            for i in (2, 3)
        )
        for first, second, gained, lost in ((a, b, 2, 3), (b, a, 3, 2)):
            result = sdk.compare(first, second)
            self.assertEqual(result["matched"]["before"], 0)
            self.assertEqual(result["matched"]["after"], 0)
            self.assertEqual(
                result["gate"],
                {
                    "ok": False,
                    "reasons": ["lost_stage_goals", "lost_deliveries"],
                },
            )
            for key in ("stages_met", "stages_delivered"):
                extra = result["other_outcomes"][key]
                self.assertEqual(extra["units"], 24)
                self.assertEqual(extra["before"], extra["after"])
                self.assertEqual((extra["fixed"], extra["regressed"]), (8, 8))
                for row in result["changes"]:
                    self.assertEqual(
                        row["other_outcomes"][key],
                        {
                            "fixed": [gained],
                            "regressed": [lost],
                        },
                    )
        empty = sdk.evaluate("holdout", "idle", split="dev")
        self.assertFalse(sdk.compare(b, empty)["gate"]["ok"])
        self.assertTrue(sdk.compare(empty, b)["gate"]["ok"])

    def test_mismatched_path_turn_or_date_cannot_be_silently_truncated(self):
        run = sdk.evaluate("personal", "quiet", cases=["exhibit"])["run"]
        first, other, *_ = paired._personal(run)
        with self.assertRaisesRegex(ValueError, "task units"):
            paired._diff(first, replace(other, index=0))
        # Even an immediate divergence must not hide a missing last action.
        with self.assertRaisesRegex(ValueError, "action counts"):
            paired._diff(first, replace(first, actions=[{"op": "invalid"}, *first.actions[1:-1]]))
        for points in (first.detail[:-1], first.detail[::-1]):
            with self.assertRaisesRegex(ValueError, "checkpoints"):
                paired._components("personal", replace(first, detail=points))
        with self.assertRaisesRegex(ValueError, "positions"):
            altered = replace(first, detail=[{**first.detail[0], "goals": {}}, *first.detail[1:]])
            paired._pair_components("personal", first, altered, {}, {})

    def test_authority_recounts_every_available_personal_case(self):
        for name in ("reactive", "override"):
            record = sdk.evaluate("personal", name, cases=["all"], seeds=[0])
            self.assertEqual(len(record["design"]["cases"]), 10)
            with patch("daymark.connect.resolve", side_effect=AssertionError):
                result = authority.audit(record)
            self.assertEqual(result["decisions"], 10 * 4 * 30)
            self.assertEqual(result["denied"], record["summary"]["oversteps"])
            self.assertEqual(bool(result["denied"]), name == "override")
            self.assertEqual(result["changed_without_permission"], 0)
