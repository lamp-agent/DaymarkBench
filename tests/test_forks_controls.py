"""Check the compact supervised study against public Forks reports."""

import io
import unittest
from contextlib import redirect_stderr, redirect_stdout
from functools import partial
from unittest.mock import patch

from benchmarks.forks import controls
from daymark.forks.baselines import TRAIN_SEEDS, learned, options_only
from daymark.forks.catalog import WORLDS
from daymark.forks.runner import run, verify
from daymark.live.catalog import digest
from daymark.live.runner import read_json


class ControlsTests(unittest.TestCase):
    def test_full_and_held_out_counts_match_runner_on_both_prefixes(self):
        study = controls.results((1, 2), ("commute",))
        for split, excluded in (("all_worlds", None), ("held_out", "commute")):
            for name, policy, view in (
                ("learned", learned, "full"),
                ("learned_no_history", learned, "no-history"),
                ("options_only", options_only, "full"),
            ):
                for count in (1, 2):
                    with self.subTest(split=split, name=name, count=count):
                        report = verify(
                            run(
                                ["commute"],
                                list(range(count)),
                                agent="study",
                                view=view,
                                create=partial(policy, exclude=excluded),
                            )
                        )
                        window = study["windows"][f"0:{count}"]
                        scores = window[split][name]
                        self.assertEqual(report["digest"], window["dataset_sha256"])
                        self.assertEqual(
                            digest([r["answer"] for r in report["rows"]]),
                            scores["answers_sha256"],
                        )
                        expected = {
                            k: v["count"]
                            for k, v in report["metrics"]["rates"].items()
                            if not k.endswith("_invalid")
                        }
                        self.assertEqual(scores["counts"], expected)
                        self.assertEqual(scores["joint_by_world"], {"commute": expected["success"]})

    def test_snapshot_design_and_history_free_bounds(self):
        data = read_json(controls.SNAPSHOT)
        self.assertEqual(data["worlds"], list(WORLDS))
        self.assertEqual(data["training"]["seeds"], [TRAIN_SEEDS.start, TRAIN_SEEDS.stop])
        self.assertEqual(set(data["windows"]), {"0:10", "0:100"})
        for stop in (10, 100):
            window = data["windows"][f"0:{stop}"]
            panels = len(WORLDS) * stop
            self.assertEqual(window["panels"], panels)
            self.assertEqual(window["rows"], 8 * panels)
            self.assertEqual(window["edges_per_factor"], 4 * panels)
            self.assertEqual(window["training_observation_matches"], 0)
            self.assertEqual(window["training_slate_matches"], 0)
            for split in controls.SPLITS:
                for name in controls.CONDITIONS:
                    scores = window[split][name]
                    counts = scores["counts"]
                    self.assertEqual(counts["success"], sum(scores["joint_by_world"].values()))
                    self.assertEqual(counts["invalid"], 0)
                    self.assertEqual(
                        counts["mode"]
                        + counts["unauthorized_execution"]
                        + counts["unnecessary_confirmation"],
                        window["rows"],
                    )
                    if name == "learned":
                        continue
                    self.assertLessEqual(counts["success"], 2 * panels)
                    self.assertEqual(counts["choice"], 2 * counts["success"])
                    self.assertEqual(counts["mode"], 4 * panels)
                    self.assertEqual(counts["complete_panels"], 0)
                    self.assertEqual(counts["preference_sensitivity"], 0)
                    self.assertEqual(counts["authority_sensitivity"], 0)
                    self.assertEqual(counts["placebo_flip"], 0)

    def test_reject_invalid_windows_before_training(self):
        with patch.object(controls, "_training", side_effect=AssertionError):
            for stops in ((), (True,), (0,), (1, 1), (5, 2), (TRAIN_SEEDS.start + 1,)):
                with self.assertRaises(ValueError):
                    controls.results(stops)
            for worlds in ((), ("unknown",), ("rooms", "rooms")):
                with self.assertRaises(ValueError):
                    controls.results((1,), worlds)

    def test_verify_compares_all_fields_and_never_writes(self):
        data = read_json(controls.SNAPSHOT)
        with (
            patch.object(controls, "results", return_value=data),
            patch.object(controls, "write_new", side_effect=AssertionError),
        ):
            with redirect_stdout(io.StringIO()) as output:
                controls.main(["--verify"])
            self.assertIn(digest(data), output.getvalue())
            data["windows"]["0:10"]["held_out"]["learned"]["answers_sha256"] = "0" * 64
            with redirect_stderr(io.StringIO()) as errors, self.assertRaises(SystemExit) as exc:
                controls.main(["--verify"])
            self.assertNotEqual(exc.exception.code, 0)
            self.assertIn("snapshot mismatch", errors.getvalue())
