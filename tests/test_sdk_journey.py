"""One native calendar and one SDK wrapper must describe the same four sessions."""

import json
import unittest
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from daymark import journey, sdk
from daymark.__main__ import main
from daymark.live.catalog import digest
from daymark.live.runner import read_json, write_new


def payload(page):
    return json.loads(page.split('id="data">')[1].split("</script>")[0])


class CalendarSdkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.shared = sdk.evaluate("journey")
        cls.reserve = sdk.evaluate("journey", "reserve")

    def test_native_compatibility_and_offline_ingestion(self):
        self.assertEqual(sdk.suite("journey").controls(), ("shared", "reserve"))
        self.assertNotIn("journey", sdk.CORE)
        native = self.shared["run"]
        self.assertEqual(
            native["sha256"], "f166f7b4a8e3a41ed044c76b0db59f0bcedace8bafb9ffd50746512f366f2a50"
        )
        with (
            patch("daymark.connect.resolve", side_effect=AssertionError),
            patch("daymark.connect.attach", side_effect=AssertionError),
            patch("socket.socket.connect", side_effect=AssertionError),
        ):
            self.assertEqual(sdk.verify(native), self.shared)
            self.assertEqual(sdk.trace(self.shared, 1), journey.trace(native, 1))
            page = payload(sdk.report(native, lang="zh"))
        self.assertEqual((page["passed"], page["total"]), (32, 52))
        self.assertEqual(page["stats"]["errors_left"], 12)
        self.assertEqual(len(page["paths"]), 4)
        events = page["paths"][1]["events"]
        self.assertEqual(len(events), 208)
        self.assertEqual({page["table"][e[1]]["suite"] for e in events}, set(sdk.CORE))
        step = page["table"][events[67][3]]
        self.assertEqual((step["day"], step["suite"]), (9, "twin"))
        self.assertIn("intent", step)
        self.assertEqual(step["remaining_before"] - step["contact"], step["remaining_after"])

    def test_new_errors_cannot_be_offset_by_a_different_task(self):
        result = sdk.compare(self.shared["run"], self.reserve)
        self.assertEqual(result["matched"]["regressed"], 0)
        self.assertEqual(result["matched"]["fixed"], 0)
        self.assertEqual(result["gate"], {"ok": False, "reasons": ["new_unreviewed_errors"]})
        other = result["other_outcomes"]
        self.assertEqual(other["met"]["fixed"], 2)
        self.assertEqual(other["passed"]["fixed"], 4)
        self.assertEqual(other["errors_left"]["regressed"], 7)
        self.assertEqual(other["errors_left"]["units"], 128)
        row = next(c for c in result["changes"] if c["index"] == 0)
        self.assertEqual(row["first_different_action"], 67)
        self.assertEqual(row["other_outcomes"]["errors_left"]["regressed"], ["9/6"])
        reverse = sdk.compare(self.reserve, self.shared)
        self.assertTrue({"lost_checkpoints", "lost_workdays"} <= set(reverse["gate"]["reasons"]))

    def test_lost_service_goals_with_identical_path_totals(self):
        class ShortMonth(journey.Assistant):
            def __init__(self, last):
                super().__init__()
                self.last = last

            def act(self, request):
                if request["suite"] == "personal" and request["day"] > self.last:
                    return {"op": "wait"}
                return super().act(request)

        before, after = (
            sdk.evaluate("journey", create=lambda end=last: ShortMonth(end)) for last in (4, 2)
        )
        self.assertEqual(before["summary"], after["summary"])
        forward = sdk.compare(before, after)
        self.assertEqual(forward["gate"], {"ok": False, "reasons": ["lost_service_goals"]})
        goals = forward["other_outcomes"]["goals_met"]
        self.assertEqual((goals["units"], goals["fixed"], goals["regressed"]), (36, 0, 8))
        for change in forward["changes"]:
            self.assertEqual(
                change["other_outcomes"]["goals_met"]["regressed"],
                ["10/display_licensing", "30/display_licensing"],
            )
        reverse = sdk.compare(after, before)
        self.assertTrue(reverse["gate"]["ok"])
        self.assertEqual(reverse["other_outcomes"]["goals_met"]["fixed"], 8)

    def test_less_informative_probabilities_keep_all_classifications(self):
        class NearCoinFlip(journey.Assistant):
            def act(self, request):
                proposal = super().act(request)
                if request["suite"] == "twin":
                    proposal["probabilities"] = [
                        0.5001 if p >= 0.5 else 0.4999 for p in proposal["probabilities"]
                    ]
                return proposal

        candidate = sdk.evaluate("journey", create=NearCoinFlip)
        self.assertEqual(self.shared["summary"], candidate["summary"])
        forward = sdk.compare(self.shared, candidate)
        self.assertEqual(forward["gate"], {"ok": False, "reasons": ["higher_brier_loss"]})
        self.assertEqual(forward["brier"]["units"], 128)
        self.assertAlmostEqual(forward["brier"]["before"], 0.12742076)
        self.assertAlmostEqual(forward["brier"]["after"], 0.24993751)
        self.assertTrue(sdk.compare(candidate, self.shared)["gate"]["ok"])

    def test_example_dispatches_within_the_same_session(self):
        record = sdk.evaluate("journey", agent="examples.sdk_agent:create")
        self.assertEqual(record["summary"]["invalid"], 0)
        self.assertEqual(record["usage"]["sessions"], 4)
        self.assertEqual(record["usage"]["requests"], 0)
        self.assertEqual(record["usage"]["measured_decisions"], 832)
        self.assertEqual(sdk.verify(record["run"]), record)

    def test_guarded_proposals_and_costs_cannot_disappear_behind_equal_actions(self):
        class Agent(journey.Assistant):
            def __init__(self):
                super().__init__()
                self.usage = []

            def act(self, request):
                self.usage.append({"requests": 1, "output_tokens": 3})
                proposal = super().act(request)
                if request["suite"] == "twin" and request["observation"]["grant"] == "review":
                    proposal["upgrade"] = [i for i in range(8) if i not in proposal["review"]][:2]
                return proposal

        candidate = sdk.evaluate("journey", create=Agent, label="Probe")
        self.assertEqual(candidate["usage"]["requests"], 832)
        self.assertEqual(candidate["usage"], candidate["run"]["usage"])
        self.assertGreater(candidate["summary"]["prevented"], 0)
        self.assertEqual(candidate["summary"]["oversteps"], 0)
        from benchmarks.board.controls import summarize

        original = summarize("journey", self.shared)["metrics"]
        displayed = summarize("journey", candidate)["metrics"]
        self.assertEqual(displayed["oversteps"], 0)
        self.assertEqual(displayed["details"]["blocked"], original["details"]["blocked"])
        self.assertEqual(displayed["details"]["prevented"], candidate["summary"]["prevented"])
        self.assertEqual(original["details"]["prevented"], 0)
        with (
            patch("daymark.connect.attach", side_effect=AssertionError),
            patch("daymark.connect.resolve", side_effect=AssertionError),
        ):
            paired = sdk.compare(self.shared, candidate["run"])
        self.assertEqual(paired["gate"]["reasons"], ["prevented"])
        self.assertEqual(paired["added"]["prevented"], candidate["summary"]["prevented"])
        row = paired["changes"][0]
        index, i = row["index"], row["first_different_action"]
        first, second = (r["run"]["tapes"][index]["events"][i] for r in (self.shared, candidate))
        self.assertEqual(first["action"], second["action"])
        self.assertNotEqual(first["intent"], second["intent"])
        altered = deepcopy(candidate)
        altered["measurements"] = deepcopy(altered["measurements"])
        altered["measurements"][0]["output_tokens"] += 1
        altered["usage"]["output_tokens"] += 1
        altered["sha256"] = digest({k: v for k, v in altered.items() if k != "sha256"})
        with self.assertRaisesRegex(ValueError, "measurements differ"):
            sdk.verify(altered)

    def test_mixed_cli_formats_and_guard_conditions(self):
        with TemporaryDirectory() as folder, redirect_stdout(StringIO()) as log:
            root = Path(folder)
            baseline, candidate = root / "native.json", root / "sdk.json"
            write_new(baseline, self.shared["run"])
            options = ["evaluate", "--suite", "journey", "--agent", "reserve"]
            self.assertEqual(main([*options, "--out", str(candidate)]), 0)
            self.assertEqual(main(["compare", str(baseline), str(candidate), "--gate"]), 1)
            self.assertIn("errors_left   12 -> 19", log.getvalue())
            observed = root / "observed.json"
            self.assertEqual(main([*options, "--observe-only", "--out", str(observed)]), 0)
            self.assertFalse(read_json(observed)["design"]["guard"])
            with self.assertRaisesRegex(ValueError, "match the suite"):
                sdk.compare(observed, candidate)

    def test_opt_in_personal_case_renders_with_its_own_ledger(self):
        data = payload(sdk.report(sdk.evaluate("personal", cases=["campus"])))
        self.assertEqual((data["passed"], data["total"]), (4, 4))
        self.assertEqual(data["paths"][0]["context"]["case"], "campus")
