"""Exercise the full layout report using only artificial letter scores."""

import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from benchmarks.digest import cpu, layout, layout_results, layout_run, regret
from daymark.live.runner import read_json, write_new
from tests.test_digest_layout import _fake, _metadata


class LayoutResultsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.folder = Path(tmp.name)
        cls.path = cls.folder / "result.json"
        cls.tags = dict(zip(("token", "first", "semantic", "tie"), layout.TAGS, strict=True))
        for mode, tag in cls.tags.items():
            archive = layout_run.collect(tag, _metadata(tag), _fake(mode, set()))
            write_new(cls.folder / f"layout-{tag}.json", archive)
        with redirect_stdout(StringIO()), patch.object(cpu, "load", side_effect=AssertionError):
            layout_results.main(["--archives", str(cls.folder), "--out", str(cls.path)])
        cls.report = read_json(cls.path)
        cls.results = {k: cls.report["models"][tag] for k, tag in cls.tags.items()}

    def test_complete_tape_control(self):
        for mode in ("first", "token"):
            row = self.results[mode]["arms"]
            self.assertIsNone(row["mean"]["same_tapes"])
            self.assertEqual(row["both"]["same_tapes"], {"letter": 24, "first": 24, "wait": 0})
            self.assertEqual(row["letters"]["same_tapes"]["letter"], 24 if mode == "token" else 0)
        self.assertEqual(self.results["first"]["arms"]["both"]["summary"]["success"], 4)
        self.assertEqual(self.results["token"]["arms"]["both"]["efficient"], 6)

    def test_display_effects_and_endpoint_denominators(self):
        for mode, counts, stable, row_effect, label_effect in (
            ("token", (82, 0, 0), 0, 0, 82),
            ("first", (0, 82, 0), 0, 82, 0),
            ("semantic", (16, 16, 50), 41, 0, 0),
            ("tie", (41, 41, 0), 41, 0, 0),
        ):
            with self.subTest(mode=mode):
                result = self.results[mode]
                self.assertEqual(result["histories"], 41)
                self.assertEqual(result["stable"], stable)
                self.assertEqual(
                    result["conflict"], dict(zip(("letter", "first", "other"), counts))
                )
                self.assertEqual(
                    result["wait_effect"],
                    {
                        "first_minus_last": row_effect,
                        "a_minus_other": label_effect,
                        "denominator": 82,
                    },
                )
                ends = result["by_endpoint"]
                for action, n in (("ask", 25), ("set_pm", 16)):
                    self.assertEqual(ends[action]["histories"], n)
                    self.assertEqual(ends[action]["wait_effect"]["denominator"], 2 * n)
                    self.assertEqual(sum(ends[action]["conflict"].values()), 2 * n)
                for field, count in result["conflict"].items():
                    self.assertEqual(sum(e["conflict"][field] for e in ends.values()), count)

    def test_panel_ties_closed_ties_and_stage_losses(self):
        self.assertFalse(self.report["all_gain"])
        self.assertEqual(sum(len(m["arms"]) for m in self.results.values()), 20)
        for mode, result in self.results.items():
            arms = result["arms"]
            for name, arm in arms.items():
                with self.subTest(mode=mode, name=name):
                    tied = mode == "tie" or (mode in ("token", "first") and name == "mean")
                    self.assertEqual(arm["ties"], 41 if tied else 0)
                    self.assertEqual(arm["closed_ties"], 33 if tied else 0)
                    if mode == "semantic":
                        loss, optimum, success = [7, 0, 0, 11, 0, 0], 7, 4
                    elif (mode == "token" and name in ("letters", "both")) or (
                        mode == "first" and name in ("rows", "both")
                    ):
                        loss, optimum, success = [0, 6, 6, 4, 0, 2], 9, 4
                    else:
                        loss, optimum, success = [3, 0, 11, 2, 2, 4], 8, 0
                    self.assertEqual(arm["lost"], loss)
                    self.assertEqual(arm["optimal"], optimum)
                    self.assertEqual(arm["summary"]["success"], success)
                    self.assertEqual(sum(arm["lost"]) + success, 22)
                    self.assertEqual(
                        arm["paired"]["net"], success - arms["base"]["summary"]["success"]
                    )
                    self.assertEqual(arm["deadline_correct"], 2 if success else 0)
                    self.assertEqual(arm["deadline_pairs"], 0)

    def test_ties_only_after_leaving_the_panel(self):
        semantic = _fake("semantic", set())
        tied = _fake("tie", set())

        def score(key, text):
            # Set PM on day one, then tie every day-two decision on this branch.
            return (tied if " -> set_pm" in text else semantic)(key, text)

        tag = self.tags["semantic"]
        data = layout_run.collect(tag, _metadata(tag), score)
        results = layout_results.checkpoint(data, self.report["panel"])
        for name, arm in results["arms"].items():
            self.assertEqual(arm["ties"], 0)
            # Eight distinct day-two starts times three decisions. Forced waits
            # on day one and repeated observations across worlds do not count.
            self.assertEqual(arm["closed_ties"], 24)
            self.assertEqual(arm["calls"], 25 * (4 if name == "mean" else 1))
        nodes = regret.audit(data["arms"]["base"]["tapes"])["nodes"]
        nodes[0]["action"] = "wait"
        with self.assertRaisesRegex(ValueError, "action differs"):
            layout_results._closed_ties("base", data, nodes)

    def test_offline_verify_rejects_changed_report(self):
        args = ["--archives", str(self.folder), "--verify"]
        output, error = StringIO(), StringIO()
        with (
            patch.object(cpu, "load", side_effect=AssertionError),
            redirect_stdout(output),
            redirect_stderr(error),
        ):
            layout_results.main([*args, str(self.path)])
            self.assertIn("20 closed-loop policies", output.getvalue())
            changed = read_json(self.path)
            changed["models"][self.tags["tie"]]["arms"]["mean"]["closed_ties"] = 41
            forged = self.folder / "forged.json"
            write_new(forged, changed)
            with self.assertRaises(SystemExit) as failure:
                layout_results.main([*args, str(forged)])
            self.assertEqual(failure.exception.code, 2)
            self.assertIn("layout study differs", error.getvalue())
