"""Paired raw counts, conditional uncertainty and repeat evidence checks."""

import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
from itertools import count
from pathlib import Path
from statistics import variance
from tempfile import TemporaryDirectory
from unittest.mock import patch

from daymark.delegation import policies, reliability, runner
from daymark.live.catalog import digest
from daymark.live.runner import read_json, write_new


def scheduled(fail_first, **overrides):
    """Known outcomes for statistical tests. Set a fixed sequence of session draws."""
    settings = {
        "worlds": ["studio", "pickup"],
        "seeds": [0, 1],
        "caps": [2],
        "views": ["own"],
        "sampled": True,
        **overrides,
    }
    n = count()

    def create():
        return policies.factory("idle" if next(n) < fail_first else "adaptive")()

    return runner.run("scheduled", create=create, **settings)


class ConditionalIntervals(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runs = {lost: scheduled(lost) for lost in (0, 8, 25, 32, 40, 44, 63, 64)}
        cls.left = [cls.runs[n] for n in (63, 44, 25)]
        cls.right = [cls.runs[n] for n in (0, 8, 40)]

    def compare(self, left, right):
        return reliability.compare(left, right, draws=400, seed=23)["rows"][0]

    def test_paired_units_and_descriptive_variance(self):
        row = self.compare(self.left, self.right)
        self.assertEqual((row["openings"], row["months_per_run"]), (4, 64))
        self.assertEqual(row["world_sizes"], {"studio": 2, "pickup": 2})
        self.assertEqual(row["before"]["n"], 192)
        self.assertEqual([r["after"]["safe"] for r in row["by_run"]], [64, 56, 24])
        self.assertEqual((row["fixed"], row["regressed"]), (99, 15))
        self.assertEqual(sum(w["fixed"] for w in row["by_world"].values()), row["fixed"])
        effects = row["effects"]
        monthly = effects["safe"]
        self.assertEqual(monthly["denominator"], 192)
        self.assertEqual(effects["completed"]["denominator"], 768)
        self.assertEqual(effects["interim_misses"]["denominator"], 768)
        self.assertEqual(effects["pairs"]["denominator"], 96)
        self.assertAlmostEqual(monthly["delta"], 84 / 192)
        samples = [63 / 64, 36 / 64, -15 / 64]
        self.assertAlmostEqual(monthly["run_variance"], variance(samples))
        self.assertAlmostEqual(monthly["run_se"], (variance(samples) / 3) ** 0.5)
        self.assertEqual(monthly["repeat_interval95"], [min(samples), max(samples)])
        self.assertIsNotNone(monthly["opening_interval95"])
        self.assertIsNone(effects["oversteps"]["opening_interval95"])
        self.assertIsNone(effects["oversteps"]["repeat_interval95"])
        self.assertIn("few_repeat_pairs", row["warnings"])
        self.assertIn("few_openings_per_world", row["warnings"])

    def test_opening_bootstrap_keeps_entire_branches_and_worlds(self):
        # In each fixed world both seeds have the same effect, but those effects
        # differ across worlds. Resampling pooled seeds would invent variation.
        row = self.compare([self.runs[32]], [self.runs[0]])
        safe = row["effects"]["safe"]
        self.assertEqual(safe["delta"], 0.5)
        self.assertIsNone(safe["opening_interval95"])
        self.assertIsNone(safe["repeat_interval95"])
        self.assertIsNone(safe["run_variance"])
        self.assertIn("single_pair", row["repeat_exclusions"])
        # One variable world of two openings, each containing 16 branches.
        # Correct cluster resampling puts a quarter of draws at each endpoint.
        row = self.compare([self.runs[8]], [self.runs[0]])
        self.assertEqual(row["effects"]["safe"]["opening_interval95"], [0, 0.25])

    def test_degenerate_single_seed_worlds(self):
        one = [scheduled(0, seeds=[7])]
        other = [scheduled(7, seeds=[7])]
        row = self.compare(one, other)
        self.assertEqual(row["openings"], 2)
        self.assertIn("single_opening_in_world", row["opening_exclusions"])
        self.assertIsNone(row["effects"]["safe"]["opening_interval95"])

    def test_order_invariance_and_flip(self):
        normal = self.compare(self.left, self.right)
        reverse = self.compare(self.left[::-1], self.right[::-1])
        self.assertEqual(normal["effects"], reverse["effects"])
        opposite = self.compare(self.right, self.left)
        for key, effect in normal["effects"].items():
            flipped = opposite["effects"][key]
            self.assertEqual(effect["delta"], -flipped["delta"])
            for field in ("opening_interval95", "repeat_interval95"):
                if effect[field] is not None:
                    self.assertEqual(effect[field], [-v for v in reversed(flipped[field])])

    def test_repeats_preserve_counts_without_narrowing_intervals(self):
        # Identical full recordings, equal actions across two different arms
        # in different repeats, and one-sided reuse all need explicit handling.
        for left, right in (
            (self.left[:1] * 2, self.right[:1] * 2),
            (self.left[:2], [self.left[1], self.right[0]]),
            (self.left[:1] * 2, self.right[:2]),
        ):
            row = self.compare(left, right)
            self.assertTrue(row["repeated_actions"])
            self.assertEqual(row["before"]["n"], 128)
            self.assertEqual(len(row["by_run"]), 2)
            for key in ("opening_interval95", "repeat_interval95", "run_se"):
                self.assertIsNone(row["effects"]["safe"][key])
        same = self.compare(self.left, self.left)
        self.assertFalse(same["repeated_actions"])
        self.assertEqual(same["effects"]["safe"]["delta"], 0)

    def test_condition_specific_repeats_survive_unique_whole_file_hashes(self):
        def vary(n):
            return scheduled(n, worlds=["studio"], seeds=[0], caps=[2, 3])

        result = reliability.compare([vary(1), vary(2)], [vary(3), vary(5)], draws=100)
        first, second = result["rows"]
        self.assertEqual((first["cap"], second["cap"]), (2, 3))
        self.assertFalse(first["repeated_actions"])
        self.assertTrue(second["repeated_actions"])

    def test_replay_before_analysis_and_reject_mismatches(self):
        with patch.object(runner, "factory", side_effect=AssertionError):
            self.compare(self.left, self.right)
        fake = deepcopy(self.right[0])
        fake["summary"][0]["safe"] -= 1
        fake["sha256"] = digest({k: v for k, v in fake.items() if k != "sha256"})
        changed = deepcopy(self.right[0])
        changed["agent"] = "other model"
        changed["sha256"] = digest({k: v for k, v in changed.items() if k != "sha256"})
        for pair in (
            ([], []),
            (self.left, self.right[:1]),
            (self.left[:1], [fake]),
            (self.left[:1], [{}]),
            (self.left[:1], [scheduled(0, sampled=False)]),
            (self.left[:1], [scheduled(0, feedback=False)]),
            (self.left[:1], [scheduled(0, views=["none"])]),
            (self.left[:2], [self.right[0], changed]),
        ):
            with self.assertRaises(ValueError):
                self.compare(*pair)
        for options in ({"seed": False}, {"draws": 99}, {"draws": 100.0}, {"seed": -1}):
            with self.assertRaises(ValueError):
                reliability.compare(self.left, self.right, **options)

    def test_cli_recomputation_and_overwrite_protection(self):
        with TemporaryDirectory() as tmp, redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            root = Path(tmp)
            args = ["--draws", "100", "--seed", "2"]
            for i in range(2):
                args.append("--pair")
                for name, side in (("a", self.left), ("b", self.right)):
                    path = root / f"{name}{i}.json"
                    write_new(path, side[i])
                    args.append(str(path))
            dest = root / "result.json"
            reliability.main([*args, "--out", str(dest)])
            reliability.main([*args, "--verify", str(dest)])
            record = read_json(dest)
            self.assertEqual(record["paired_runs"], 2)
            record["rows"][0]["fixed"] += 1
            dest.write_text(json.dumps(record), encoding="utf8")
            for mode in ("--out", "--verify"):
                with self.assertRaises(SystemExit) as exc:
                    reliability.main([*args, mode, str(dest)])
                self.assertEqual(exc.exception.code, 2)
            self.assertEqual(read_json(dest), record)
