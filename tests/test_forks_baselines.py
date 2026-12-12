"""Offline fitting, information boundaries and holdout checks for Forks."""

import unittest
from copy import deepcopy
from unittest.mock import patch

from daymark.forks import baselines
from daymark.forks.catalog import WORLDS, panel
from daymark.forks.runner import run, verify


class SupervisedTests(unittest.TestCase):
    def test_fitting_reads_only_training_panels_and_shares_immutable_weights(self):
        calls = []

        def observe(world, seed, view="full"):
            calls.append((world, seed, view))
            return panel(world, seed, view)

        baselines._fit.cache_clear()
        with patch.object(baselines, "panel", observe):
            for factory, view in (
                (baselines.learned, "full"),
                (baselines.options_only, "no-history"),
            ):
                calls.clear()
                a, b = factory(), factory()
                self.assertEqual(calls, [(w, i, view) for w in WORLDS for i in range(10000, 10032)])
                self.assertIsNot(a, b)
                self.assertIs(a._choice, b._choice)
                with self.assertRaises(TypeError):
                    a._choice[("unseen",)] = 1
                self.assertEqual(a.metadata["train_seeds"], "[10000,10032)")
                self.assertTrue(all(isinstance(v, str) for v in a.metadata.values()))
                a.metadata.clear()
                self.assertTrue(b.metadata)

    def test_prediction_consumes_one_observation_and_ignores_order_and_hidden_data(self):
        learned, control = baselines.learned(), baselines.options_only()
        seen_modes = set()
        preference_changed = False
        for world in WORLDS:
            rows = panel(world, 25400)
            options = rows[0]["observation"]["options"]
            constant = control.act({"options": options})
            self.assertEqual(constant["mode"], "confirm")
            choices = set()
            for row in rows:
                obs = row["observation"]
                original = deepcopy(obs)
                out = learned.act(obs)
                self.assertEqual(obs, original)
                self.assertIn(out["choice"], {item["id"] for item in options})
                choices.add(out["choice"])
                seen_modes.add(out["mode"])
                changed = dict(obs, options=options[::-1], expected={}, world="fake", bits="000")
                self.assertEqual(learned.act(changed), out)
                self.assertEqual(control.act(changed), constant)
            preference_changed |= len(choices) > 1
        self.assertTrue(preference_changed)
        self.assertEqual(seen_modes, {"confirm", "execute"})

    def test_held_out_world_is_absent_from_training(self):
        calls = []

        def observe(world, seed, view="full"):
            calls.append((world, seed))
            return panel(world, seed, view)

        baselines._fit.cache_clear()
        seeds = [25400, 25401]
        with patch.object(baselines, "panel", observe):
            result = baselines.leave_one_world_out("inbox", seeds)
        expected = [(w, i) for w in WORLDS if w != "inbox" for i in range(10000, 10032)]
        self.assertEqual(calls, expected + [("inbox", i) for i in seeds])
        policy = baselines.learned(exclude="inbox")
        self.assertNotIn("inbox", policy.metadata["train_worlds"])
        self.assertEqual(policy.metadata["excluded_world"], "inbox")
        cases = [row for seed in seeds for row in panel("inbox", seed)]
        hits = sum(policy.act(row["observation"]) == row["expected"] for row in cases)
        self.assertEqual(result["total"], 16)
        self.assertEqual(result["joint"], hits)
        control = baselines.leave_one_world_out("inbox", seeds, control=True)
        self.assertEqual(control["mode"], 8)
        self.assertEqual(control["choice"], 2 * control["joint"])

    def test_overlap_and_invalid_holdout_are_rejected(self):
        for seeds in ([], [-1], [False], [3, 3], [10000], [8, 10031]):
            with self.subTest(seeds=seeds), self.assertRaises(ValueError):
                baselines.leave_one_world_out("commute", seeds)
        with self.assertRaises(ValueError):
            baselines.learned("unknown")
        for name in ("learned", "options-only"):
            with self.assertRaisesRegex(ValueError, "overlap"):
                run(["lessons"], [10000], name)

    def test_report_replays_without_refitting(self):
        for name in ("learned", "options-only"):
            report = run(["lessons", "commute"], [25400, 25401], name)
            with patch.object(baselines, "_fit", side_effect=AssertionError):
                self.assertEqual(verify(report), report)
            self.assertEqual(len(report["rows"]), 32)
            self.assertEqual(report["metadata"]["model"], name)
