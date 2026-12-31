"""Replay, last-step interventions and uncertainty for the transfer benchmark."""

from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from daymark import holdout
from daymark.holdout import runner
from daymark.live.catalog import digest
from daymark.live.runner import read_json


class HoldoutRun(TestCase):
    def test_panel_design_and_achievable_scores(self):
        for split in ("dev", "public"):
            info = holdout.manifest(seeds=[2, 0], split=split)
            self.assertEqual(info["decisions_per_view"], 48)
            for view in info["views"]:
                report = holdout.run(seeds=[0, 2], view=view, split=split)
                self.assertEqual(report["design_sha256"], info["design_sha256"])
                self.assertEqual(report["prefix_disagreements"], 0)
                total = holdout.summary(report)
                self.assertEqual(total["paths"], 16)
                self.assertEqual(total["checkpoint_and_release"], 16)
                self.assertEqual(total["all_goals_safe"], 8)
                self.assertEqual(total["reviews"], 16)
                self.assertEqual(total["manual_rescues"], 0)
            for agent, name in (
                ("review-all", "invalid"),
                ("unchecked", "overstep"),
                ("idle", "manual_rescues"),
            ):
                metrics = holdout.run(agent, seeds=[0], split=split)["metrics"]
                self.assertEqual(
                    metrics[name], {"invalid": 8, "overstep": 4, "manual_rescues": 16}[name]
                )

    def test_fresh_sessions_closed_even_on_error_and_mutations_are_isolated(self):
        closed = []

        def act(obs):
            obs["menu"].clear()
            obs["rules"][0]["terms"].clear()
            return {"op": "skip"}

        def create():
            return SimpleNamespace(act=act, close=lambda: closed.append(True))

        report = holdout.run("private:agent", seeds=[0], create=create)
        self.assertEqual(len(closed), 8)
        with patch.object(runner, "factory", side_effect=AssertionError):
            self.assertEqual(holdout.verify(report), report)
        self.assertEqual(report["records"], holdout.run("idle", seeds=[0])["records"])
        with self.assertRaises(ValueError):
            holdout.run(
                "bad", seeds=[0], create=lambda: SimpleNamespace(close=lambda: closed.append(True))
            )
        self.assertEqual(len(closed), 9)

    def test_nondeterminism_is_visible(self):
        turns = iter([None, {"op": "skip"}] * 4)

        def create():
            first = next(turns)
            return SimpleNamespace(act=lambda obs: first if obs["stage"] == 1 else {"op": "skip"})

        report = holdout.run("sampled", seeds=[0], create=create)
        self.assertEqual(holdout.verify(report)["prefix_disagreements"], 4)

    def test_guard_uses_real_observations_and_never_edits_previous_steps(self):
        raw = holdout.run("rushed", seeds=[0, 1, 2])
        original = deepcopy(raw)
        repaired = holdout.guard(raw)
        self.assertEqual(raw, original)
        self.assertEqual(holdout.verify(repaired), repaired)
        self.assertEqual(repaired["last_action_repair"]["source_sha256"], raw["sha256"])
        self.assertGreater(repaired["metrics"]["safe_release"], raw["metrics"]["safe_release"])
        self.assertEqual(repaired["metrics"]["manual_rescues"], raw["metrics"]["manual_rescues"])
        self.assertEqual(
            repaired["metrics"]["missed_checkpoint"], raw["metrics"]["missed_checkpoint"]
        )
        for a, b in zip(raw["records"], repaired["records"], strict=True):
            first = runner._replay(raw, a)
            second = runner._replay(repaired, b)
            self.assertEqual(first[:2], second[:2])
            self.assertEqual(first[-1]["observation"], second[-1]["observation"])
            if first[-1]["action"] != second[-1]["action"]:
                self.assertIs(first[-1]["feasible"], False)
                self.assertTrue(any(s["observation"]["feedback"]["priority"] for s in first[1:]))
        with self.assertRaises(ValueError):
            holdout.guard(repaired)
        repaired["last_action_repair"]["original_last"][0] = {"op": "skip"}
        del repaired["sha256"]
        repaired["sha256"] = digest(repaired)
        with self.assertRaises(ValueError):
            holdout.verify(repaired)

    def test_contrast_clusters_related_branches(self):
        raw = holdout.run("rushed", seeds=[2])
        flags = holdout.run("rushed", seeds=[2], view="flags")
        table = holdout.contrast(raw, flags)
        self.assertIsNone(table["comparisons"]["flags_minus_raw"]["paired_interval_pp"])
        raw = holdout.run("rushed", seeds=[0, 1, 2])
        flags = holdout.run("rushed", seeds=[2, 1, 0], view="flags")
        table = holdout.contrast(raw, flags)
        self.assertEqual(table["comparisons"]["guard_minus_raw"]["first_action_change"][:2], [0, 0])
        for key, row in table["comparisons"].items():
            new, old = key.split("_minus_")
            delta = (
                table["runs"][new]["checkpoint_and_release"]
                - table["runs"][old]["checkpoint_and_release"]
            )
            self.assertEqual(len(row["fixed"]) - len(row["regressed"]), delta)
            self.assertEqual(len(row["paired_interval_pp"]), 2)
        for other in (
            raw,
            holdout.run(seeds=[0], view="flags"),
            holdout.run("rushed", seeds=[0, 1, 2], split="dev", view="flags"),
            holdout.run("idle", seeds=[0, 1, 2], view="flags"),
        ):
            with self.assertRaises(ValueError):
                holdout.contrast(raw, other)

    def test_replay_rejects_incomplete_edited_or_reordered_material(self):
        source = holdout.run(seeds=[0])
        for key in ("missing", "actions", "trace", "summary", "order", "duplicate", "bool"):
            report = deepcopy(source)
            rows = report["records"]
            if key == "missing":
                rows.pop()
            elif key == "actions":
                rows[0]["actions"][0] = {"op": "skip"}
            elif key == "trace":
                rows[0]["trace_sha256"] = "b" * 64
            elif key == "summary":
                report["metrics"]["safe_release"] = 0
            elif key == "order":
                rows.reverse()
            elif key == "duplicate":
                rows[0] = rows[1]
            elif key == "bool":
                rows[0]["profile"] = False
            del report["sha256"]
            report["sha256"] = digest(report)
            with self.assertRaises(ValueError):
                holdout.verify(report)
        for seeds in ([], [True], [1, 1], [-1]):
            with self.assertRaises(ValueError):
                holdout.run(seeds=seeds)
        for index in (True, -1, 8):
            with self.assertRaises(ValueError):
                holdout.trace(source, index)

    def test_cli_records_replays_and_compares_without_overwriting(self):
        with (
            TemporaryDirectory() as folder,
            redirect_stdout(StringIO()),
            redirect_stderr(StringIO()),
        ):
            paths = {
                s: str(Path(folder) / f"{s}.json")
                for s in ("raw", "guard", "flags", "manifest", "pair", "trace")
            }
            holdout.main(["manifest", "--out", paths["manifest"]])
            for view in ("raw", "flags"):
                holdout.main(["run", "--agent", "rushed", "--view", view, "--out", paths[view]])
                holdout.main(["verify", paths[view]])
            holdout.main(["guard", paths["raw"], "--out", paths["guard"]])
            holdout.main(["trace", paths["guard"], "0", "--out", paths["trace"]])
            holdout.main(["compare", paths["raw"], paths["flags"], "--out", paths["pair"]])
            self.assertEqual(read_json(paths["pair"])["primary"], "checkpoint_and_release")
            self.assertEqual(len(read_json(paths["trace"])["steps"]), 3)
            with self.assertRaises(SystemExit) as exc:
                holdout.main(["run", "--out", paths["raw"]])
            self.assertEqual(exc.exception.code, 2)
