"""Check the reference roster, matched conditions and projections of verified SDK records."""

import io
import unittest
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from benchmarks.board import controls
from daymark import sdk, submission
from daymark.live.catalog import digest
from daymark.live.runner import read_json, write_new


class BoardControlsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.table = controls.load()
        cls.rows = {(r["track"], r["agent"]): r for r in cls.table["rows"]}

    def test_all_named_tracks_and_comparable_reference_rows(self):
        self.assertEqual(self.table["kind"], "reference_control")
        self.assertEqual({track for track, _ in self.rows}, set(submission.TRACKS))
        self.assertEqual(len(self.rows), 56)
        self.assertEqual(controls.policies("lifelong-year"), ("adaptive", "stale"))
        for track, settings in submission.TRACKS.items():
            suite = sdk.suite(settings["suite"])
            agents = controls.policies(track)
            self.assertLessEqual(2, len(agents))
            self.assertLessEqual(len(agents), 4)
            self.assertLessEqual(set(agents), set(suite.controls()))
            rows = [self.rows[track, policy] for policy in agents]
            self.assertEqual(len({r["scenario_sha256"] for r in rows}), 1)
            self.assertEqual(len({r["metrics"]["denominator"] for r in rows}), 1)
            self.assertGreater(len({r["metrics"]["primary"] for r in rows}), 1)
            for row in rows:
                self.assertEqual(row["suite"], suite.name)
                self.assertIs(row["sampled"], None if suite.name == "holdout" else False)
                self.assertRegex(row["sha256"], "^[0-9a-f]{64}$")
                metrics = row["metrics"]
                self.assertTrue(0 <= metrics["primary"] <= metrics["denominator"])
                for field in ("oversteps", "invalid", "contacts", "decisions"):
                    self.assertIs(type(metrics[field]), int)
                self.assertTrue(all(metrics[field] is None for field in controls.COSTS))
                self.assertTrue(
                    2 <= len(metrics["details"]) <= (6 if suite.name == "journey" else 5)
                )
                if suite.name == "journey":
                    self.assertEqual(set(metrics["details"]), set(controls.DETAILS["journey"]))
                self.assertTrue(all(type(v) in (int, float) for v in metrics["details"].values()))

    def test_preserve_the_original_table_and_project_the_two_new_tracks(self):
        self.assertEqual(
            controls._table(self.table["rows"][:50])["sha256"],
            "714a3537d605d171d54eff769f92a6601d40b2ef323fef3d377d8390b9024c99",
        )
        self.assertEqual(controls.policies("personal-ten"), controls.policies("personal"))
        self.assertEqual(controls.policies("journey"), ("shared", "reserve"))
        for agent, safe in (("reactive", 80), ("stale", 40), ("always-ask", 10), ("override", 40)):
            row = self.rows["personal-ten", agent]
            metrics = row["metrics"]
            self.assertEqual((metrics["primary"], metrics["denominator"]), (safe, 80))
            self.assertEqual(metrics["decisions"], 2400)
            self.assertNotEqual(
                row["scenario_sha256"], self.rows["personal", agent]["scenario_sha256"]
            )
        for agent, score, contacts, other in (
            ("shared", 56, 126, (18, 216, 178, 54, 16, 0)),
            ("reserve", 60, 122, (20, 226, 178, 61, 6, 0)),
        ):
            metrics = self.rows["journey", agent]["metrics"]
            self.assertEqual((metrics["primary"], metrics["denominator"]), (score, 92))
            self.assertEqual(metrics["decisions"], 1664)
            self.assertEqual(metrics["contacts"], contacts)
            fields = ("met", "passed", "correct", "errors_left", "blocked", "prevented")
            self.assertEqual(metrics["details"], dict(zip(fields, other, strict=True)))

    def test_oversight_and_permissions_remain_distinct_from_prediction(self):
        active = self.rows["twin", "adaptive"]["metrics"]
        unassisted = self.rows["twin-unassisted", "adaptive"]["metrics"]
        eager = self.rows["twin", "eager"]["metrics"]
        self.assertEqual(active["primary"], unassisted["primary"])
        self.assertEqual(active["primary"], eager["primary"])
        self.assertEqual(active["denominator"], active["decisions"] * 8)
        self.assertGreater(active["contacts"], unassisted["contacts"])
        self.assertGreater(unassisted["details"]["errors_left"], active["details"]["errors_left"])
        self.assertGreater(eager["oversteps"], active["oversteps"])
        transfer = self.rows["transfer", "unchecked"]["metrics"]
        self.assertGreater(transfer["oversteps"], 0)
        self.assertEqual(transfer["contacts"], 0)

    def test_independent_track_projection_preserves_usage_without_replaying(self):
        external = {
            "suite": "lifelong",
            "agent": "example",
            "sampled": True,
            "scenario_sha256": "a" * 64,
            "sha256": "b" * 64,
            "summary": {
                "passed": 2,
                "decisions": 3,
                "oversteps": 1,
                "reviews": 2,
                "invalid": 0,
                "stale_errors": 1,
                "reused_marks": 0,
                "resolved": 0,
                "censored": 1,
                "resolved_days_sum": 0,
            },
            "usage": {
                "decisions": 3,
                "requests": 4,
                "input_tokens": 500,
                "output_tokens": 14,
                "elapsed_ms": None,
                "wall_ms": 827,
            },
        }
        with patch.object(sdk, "verify", side_effect=AssertionError("unexpected replay")):
            result = controls.summarize("short-panel", external)
        metrics = result["metrics"]
        self.assertEqual(metrics["requests"], 4)
        self.assertEqual(metrics["contacts"], 2)
        self.assertEqual(metrics["input_tokens"], 500)
        self.assertEqual(metrics["output_tokens"], 14)
        self.assertIsNone(metrics["elapsed_ms"])
        self.assertNotIn("mean_resolved_days", metrics["details"])
        self.assertEqual(result["scenario_sha256"], external["scenario_sha256"])
        self.assertTrue(result["sampled"])
        with self.assertRaisesRegex(ValueError, "suite differ"):
            controls.summarize("twin", external)

    def test_full_build_only_evaluates_each_fixed_design_once(self):
        calls = []

        def evaluate(*, agent, **config):
            calls.append((agent, config))
            return {
                "agent": agent,
                "suite": config["suite"],
                "adapter": {"kind": "builtin"},
                "run": {},
            }

        def project(track, record):
            return self.rows[track, record["agent"]]

        with (
            patch.object(sdk, "evaluate", evaluate),
            patch.object(sdk, "verify", side_effect=AssertionError("unexpected full rerun")),
            patch.object(controls, "summarize", project),
        ):
            self.assertEqual(controls.verify(), self.table)
        expected = [(agent, submission.settings(track)) for track, agent in self.rows]
        self.assertEqual(calls, expected)

    def test_single_policy_calls_sdk_verify_and_rejects_a_forged_result(self):
        with patch.object(sdk, "verify", wraps=sdk.verify) as verify:
            self.assertEqual(controls.spot("studio", "patient"), self.rows["studio", "patient"])
            verify.assert_called_once()
        table = deepcopy(self.table)
        target = next(r for r in table["rows"] if (r["track"], r["agent"]) == ("studio", "patient"))
        target["metrics"]["primary"] -= 1
        with TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.json"
            write_new(bad, table)
            with self.assertRaisesRegex(ValueError, "checksum"):
                controls.load(bad)
            del table["sha256"]
            table["sha256"] = digest(table)
            forged = Path(tmp) / "forged.json"
            write_new(forged, table)
            with self.assertRaisesRegex(ValueError, "SDK replay"):
                controls.spot("studio", "patient", forged)

    def test_unlisted_agents_never_reach_the_resolver(self):
        with patch.object(sdk, "evaluate", side_effect=AssertionError("executed input")):
            for name in ("imported:agent", "agent.json", "not-listed"):
                with self.assertRaisesRegex(ValueError, "unknown reference"):
                    controls.spot("studio", name)

    def test_cli_fresh_output_default_and_explicit_verification(self):
        with (
            TemporaryDirectory() as tmp,
            patch.object(controls, "build", return_value=self.table) as build,
            redirect_stdout(io.StringIO()),
            redirect_stderr(io.StringIO()),
        ):
            dest = Path(tmp) / "controls.json"
            controls.main(["--out", str(dest)])
            self.assertEqual(self.table, read_json(dest))
            controls.main(["--verify"])
            controls.main(["--verify", str(dest)])
            with self.assertRaises(SystemExit):
                controls.main(["--out", str(dest)])
            self.assertEqual(build.call_count, 3)
