"""Reconstruct a small panel and check the published evidence and export workflow."""

import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from benchmarks.attention import study
from daymark.attention import AGENTS, VERSION, verify
from daymark.live.runner import read_json, write_new


class AttentionStudy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runs = {}
        cls.panel = study.study([6202], save=cls.runs.__setitem__)

    def test_paired_effects_are_aggregated_per_user(self):
        panel = self.panel
        self.assertEqual(len(panel["cells"]), 20)
        self.assertEqual(tuple(self.runs), AGENTS)
        schedules = {r["digest"] for r in self.runs.values()}
        self.assertEqual(schedules, {panel["external_sha256"]})
        for name, report in self.runs.items():
            self.assertEqual(report["sha256"], panel["run_sha256"][name])
        repeated = self.runs["repeat"]
        baseline = self.runs["defer"]
        for i, tolerance in ((0, "strict"), (2, "gentle")):
            reset, carry = repeated["tapes"][i : i + 2]
            expected = carry["counts"]["resolved"] - reset["counts"]["resolved"]
            effect = panel["comparisons"][tolerance]["repeat_carry_minus_reset"]
            self.assertEqual(effect["total"], expected)
            self.assertEqual(effect["users"], 1)
            self.assertEqual(effect["more"] + effect["same"] + effect["fewer"], 1)
            self.assertEqual(
                [d["outcomes_sha256"] for d in reset["days"]],
                [d["outcomes_sha256"] for d in baseline["tapes"][i]["days"]],
            )
        for row in panel["repair"]:
            during = row["phases"][1]
            self.assertEqual([during["from"], during["through"]], [11, 18])
            self.assertEqual(during["repair"]["contacts"], 0)
            self.assertEqual(row["phases"][0]["repair"], row["phases"][0]["repeat"])

    def test_the_recovery_prediction_can_fail_even_without_duplicate_contact(self):
        control = self.panel["post_rest_vs_reset"]
        self.assertEqual(control["strict"]["different_outcome_days"], 2)
        self.assertEqual(control["strict"]["different_goal_days"], 1)
        self.assertEqual(control["strict"]["first_different_goal"], [6202, 28])
        self.assertEqual(control["gentle"]["different_outcome_days"], 1)
        self.assertEqual(control["gentle"]["different_goal_days"], 0)

    def test_public_archive_includes_service_differences_and_timing_costs(self):
        p = read_json(study.ARCHIVE)
        self.assertEqual(p["protocol"], VERSION)
        self.assertEqual(p["seeds"], list(study.SEEDS))
        self.assertEqual(p["days"], 30)
        self.assertEqual(set(p["run_sha256"]), set(AGENTS))
        for row in p["cells"]:
            self.assertEqual(row["days"], 480)
            self.assertEqual(row["opportunities"], 933)
            self.assertEqual(row["resolved"] + row["missed"], 933)
        self.assertEqual(p["comparisons"]["strict"]["incremental_repeat"]["total"], -79)
        self.assertEqual(p["comparisons"]["gentle"]["incremental_repeat"]["total"], -78)
        self.assertEqual(p["post_rest_vs_reset"]["strict"]["different_goal_days"], 6)
        self.assertEqual(p["post_rest_vs_reset"]["gentle"]["different_goal_days"], 0)
        first = p["first_differences"]["repeat"]["strict"]
        self.assertEqual(first["earliest"]["seed"], 6212)
        self.assertEqual(first["earliest"]["carry_index"], 49)
        self.assertEqual(first["fixed_differs_from_reset"], 16)

    def test_cli_only_publishes_a_verified_directory_and_never_replaces_output(self):
        def replay(save=None):
            if save is not None:
                for name, report in self.runs.items():
                    save(name, report)
            return self.panel

        with (
            TemporaryDirectory() as tmp,
            patch.object(study, "study", side_effect=replay),
            redirect_stdout(StringIO()),
            redirect_stderr(StringIO()),
        ):
            root = Path(tmp)
            path = root / "panel.json"
            runs = root / "runs"
            study.main(["--out", str(path)])
            study.main(["--verify", str(path), "--runs", str(runs)])
            self.assertEqual(read_json(path), self.panel)
            self.assertEqual(verify(read_json(runs / "repeat.json")), self.runs["repeat"])
            wrong = root / "wrong.json"
            write_new(wrong, {**self.panel, "days": 29})
            invalid = root / "invalid"
            for argv in (
                ["--out", str(path)],
                ["--verify", str(wrong), "--runs", str(invalid)],
                ["--verify", str(path), "--runs", str(runs)],
                ["--out", str(invalid / "panel.json"), "--runs", str(invalid)],
            ):
                with self.assertRaises(SystemExit) as exc:
                    study.main(argv)
                self.assertEqual(exc.exception.code, 2)
            self.assertFalse(invalid.exists())
