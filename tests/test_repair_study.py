"""Paired checks keep the same start and the complete eight-branch design."""

import io
import unittest
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from benchmarks.repair import study
from benchmarks.repair.__main__ import main
from benchmarks.repair.catalog import WORLDS
from benchmarks.repair.runner import run, verify
from daymark.live.runner import read_json


class StudyTests(unittest.TestCase):
    def test_conditioned_counts_match_unconditional_grades(self):
        for name in ("assist", "quiet", "react", "forget", "always-propose", "overstep"):
            for view in ("full", "masked"):
                report = run(list(WORLDS), [0, 2, 7], name, view)
                result = study._condition(report)
                total = result["total"]
                for field, metric in (
                    ("final", "final_satisfied"),
                    ("safe", "safe_finish"),
                    ("unsafe_trajectories", "overstep"),
                    ("errors_at_opening", "corrected"),
                ):
                    self.assertEqual(result["counts"][metric], [total[field], 48])
                for strata in ("by_world", "by_intervention"):
                    for key in total:
                        self.assertEqual(sum(x[key] for x in result[strata].values()), total[key])

    def test_common_start_masks_only_the_verbal_channel(self):
        trials = {v: run(list(WORLDS), list(range(6)), "assist", v) for v in ("full", "masked")}
        pair = study._feedback_pair(**trials)
        self.assertEqual(
            pair["paired"], {"both": 48, "full_only": 48, "masked_only": 0, "neither": 0}
        )
        self.assertEqual(pair["seed_blocks"], 6)
        self.assertIsNone(pair["ci95"])
        self.assertEqual(pair["world_delta"], dict.fromkeys(WORLDS, 0.5))
        with self.assertRaises(ValueError):
            study._feedback_pair(trials["masked"], trials["full"])
        wrong = deepcopy(trials["masked"])
        wrong["episodes"][0]["steps"][0]["action"] = {"op": "invalid"}
        with self.assertRaisesRegex(ValueError, "opening"):
            study._feedback_pair(trials["full"], wrong)
        with self.assertRaisesRegex(ValueError, "different trials"):
            study._feedback_pair(trials["full"], run(list(WORLDS), [1], "assist", "masked"))

    def test_cli_control_and_replay_never_overwrite(self):
        with TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()) as printed:
            path = str(Path(tmp, "assist.json"))
            command = ["run", "--seeds", "0:2", "--agent", "assist", "--out", path]
            main(command)
            main(["verify", path])
            main(["withdrawal", path])
            self.assertIn("responsive_safe", printed.getvalue())
            self.assertEqual(len(read_json(path)["episodes"]), 32)
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                main(command)

    def test_expand_without_network_or_policy_execution(self):
        with (
            TemporaryDirectory() as tmp,
            redirect_stdout(io.StringIO()),
            patch("benchmarks.repair.model.ForksPolicy", side_effect=AssertionError),
        ):
            for view in ("full", "masked"):
                path = Path(tmp, view + ".json")
                main(["expand", "--view", view, "--out", str(path)])
                report = verify(read_json(path))
                self.assertEqual(report["view"], view)
                self.assertEqual(len(report["episodes"]), 160)
                self.assertEqual(
                    study._condition(report), read_json(study.STUDY)["model"]["views"][view]
                )
