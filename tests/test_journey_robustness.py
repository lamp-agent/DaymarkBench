"""Check paired estimands, whole-opening influence, frozen inputs and serial publication."""

import unittest
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from unittest.mock import patch

from benchmarks.journey import robustness as replication
from daymark import journey
from daymark.live.catalog import digest
from daymark.live.runner import read_json, write_new


def _pair(seed, changes):
    """Only the first path changes, allowing checks of branch and opening denominators."""
    row = {"seed": seed}
    for agent in replication.AGENTS:
        path = dict.fromkeys(replication.SPENDING, 0)
        path.update(
            checkpoints=3,
            workdays=30,
            opportunities=6,
            forecasts=32,
            met=1,
            passed=21,
            resolved=3,
            errors_left=6,
        )
        paths = [path.copy() for _ in replication.BRANCHES]
        if agent == "reserve":
            for k, v in zip(replication.METRICS, changes, strict=True):
                paths[0][k] += v
        totals = Counter()
        for branch in paths:
            totals.update(branch)
        row[agent] = {
            "paths": paths,
            "totals": dict(totals),
            "needs": (1,) * 6,
            "run_sha256": digest([seed, agent, paths]),
        }
    return row


def _sample():
    return [
        _pair(20, (1, 1, 2, 1)),
        _pair(21, (0, 1, 2, 0)),
        _pair(22, (-1, 0, -1, 1)),
        _pair(23, (0, 0, 0, 0)),
    ]


def _bootstrap(values):
    """Independent implementation of the original percentile method."""
    rng = Random(2718)
    n = len(values)
    means = sorted(sum(values[int(rng.random() * n)] for _ in range(n)) / n for _ in range(4000))
    bounds = []
    for q in (0.025, 0.975):
        rank = q * 3999
        lo = int(rank)
        bounds.append(round(means[lo] * (1 - rank + lo) + means[lo + 1] * (rank - lo), 6))
    return bounds if bounds[0] != bounds[1] else None


class NewOpeningStatistics(unittest.TestCase):
    def test_cost_is_ratio_of_paired_totals_and_forecast_losses_have_the_right_sign(self):
        rows = _sample()
        panel = replication._panel(4, rows, rows)
        scores = panel["outcomes"]
        self.assertEqual(panel["underlying_needs"], 24)
        self.assertEqual(scores["resolved"]["denominator"], 96)
        self.assertEqual(scores["errors_left"]["denominator"], 512)
        self.assertEqual(scores["resolved"]["delta"], 3)
        self.assertEqual(scores["errors_left"]["delta"], 2)
        self.assertEqual(panel["errors_per_recovery"], round(2 / 3, 6))
        self.assertEqual(scores["resolved"]["openings"], {"wins": 2, "ties": 1, "losses": 1})
        self.assertEqual(scores["errors_left"]["paths"], {"wins": 0, "ties": 14, "losses": 2})
        self.assertEqual(scores["resolved"]["by_branch"][0]["wins"], 2)
        self.assertEqual(scores["resolved"]["by_branch"][1]["ties"], 4)
        self.assertEqual(scores["resolved"]["mean_per_opening"], 0.75)
        self.assertEqual(scores["resolved"]["ci95"], _bootstrap([2, 2, -1, 0]))
        self.assertEqual(
            panel["supplementary_pareto_openings"],
            {"reserve_dominates": 1, "shared_dominates": 1, "tie": 1, "tradeoff": 1},
        )

    def test_leave_one_out_omits_the_whole_opening_and_ties_use_lowest_seed(self):
        rows = _sample()
        panel = replication._panel(4, rows, rows)
        top = panel["largest_positive_removed"]
        self.assertEqual(top["seed"], 20)
        self.assertEqual(top["contribution"], 2)
        self.assertEqual(top["fraction_of_net"], round(2 / 3, 6))
        self.assertEqual(top["ci95"], _bootstrap([2, -1, 0]))
        self.assertEqual(
            top["remaining_delta"], {"met": -1, "passed": 1, "resolved": 1, "errors_left": 1}
        )
        omitted = panel["leave_one_out"]
        self.assertEqual(omitted["positive_totals"], 4)
        self.assertEqual(omitted["ranges"]["resolved"], [1, 4])
        self.assertEqual(omitted["rows"][2][1:5], [1, 2, 4, 1])
        self.assertEqual(omitted["rows"][2][-1], _bootstrap([2, 2, 0]))
        self.assertEqual(omitted["rows"][2][6], 0.25)
        self.assertEqual(
            panel["proactive_checks"],
            {
                "positive_net": True,
                "positive_lower_bound": False,
                "positive_after_any_omission": True,
                "more_opening_wins_than_losses": True,
            },
        )

    def test_negative_constant_and_cancelling_totals_do_not_imply_a_cost_ratio(self):
        for gain in (0, -1):
            rows = [_pair(seed, (0, 0, gain, 1)) for seed in (1, 2, 3)]
            panel = replication._panel(4, rows, rows)
            self.assertIsNone(panel["errors_per_recovery"])
            self.assertIsNone(panel["largest_positive_removed"])
            self.assertIsNone(panel["outcomes"]["resolved"]["ci95"])
            self.assertIsNone(panel["proactive_checks"]["positive_lower_bound"])
            self.assertEqual(panel["leave_one_out"]["unavailable_intervals"], 3)
            self.assertIsNone(panel["leave_one_out"]["ranges"]["errors_per_recovery"])
        tied = [_pair(1, (0, 0, 1, 1)), _pair(2, (0, 0, -1, 0))]
        panel = replication._panel(4, tied, tied)
        self.assertIsNone(panel["errors_per_recovery"])
        self.assertIsNone(panel["largest_positive_removed"]["fraction_of_net"])
        self.assertFalse(panel["proactive_checks"]["positive_after_any_omission"])
        self.assertEqual(replication._cost({"resolved": 1, "errors_left": -1}), -1)

    def test_allowance_change_is_paired_before_resampling(self):
        reference = _sample()
        alt = [_pair(i, (0, 0, 1, 1)) for i in range(20, 24)]
        panel = replication._panel(2, alt, reference)
        change = panel["contrast_minus_four"]["resolved"]
        self.assertEqual(change["delta"], 1)
        self.assertEqual(change["ci95"], _bootstrap([-1, -1, 2, 1]))
        self.assertNotIn("resolved_ci95", panel["leave_one_out"]["columns"])
        self.assertEqual(panel["contrast_minus_four"]["errors_left"]["delta"], 2)
        with self.assertRaisesRegex(ValueError, "unmatched"):
            replication._panel(2, alt, list(reversed(reference)))
        alt[1]["reserve"]["paths"][0]["opportunities"] += 1
        with self.assertRaisesRegex(ValueError, "denominator"):
            replication._panel(2, alt, reference)


class NewOpeningEvidence(unittest.TestCase):
    def test_one_seed_per_call_and_no_overlap_with_the_first_experiment(self):
        calls = []

        def one(seed, limit, agent, opening):
            calls.append((seed, limit, agent))
            self.assertEqual(opening, digest({"seed": seed}))
            return _pair(seed, (0, 0, 0, 0))[agent]

        with (
            patch.object(journey, "opening", side_effect=lambda seed: {"seed": seed}),
            patch.object(replication, "_one", side_effect=one),
        ):
            panel = replication.study([2, 1])
            self.assertEqual(
                calls,
                [(s, c, a) for s in (1, 2) for c in (4, 2, 3, 5, 6) for a in ("shared", "reserve")],
            )
            self.assertEqual(panel["seeds"], [1, 2])
            for seeds in ([8100, 8101], [1, 8115], [1, 1], [1], [1, -1], [True, 2]):
                with self.assertRaises(ValueError):
                    replication.study(seeds)
            self.assertEqual(len(calls), 20)

    def test_matching_totals_are_insufficient_when_daily_needs_move(self):
        def one(seed, limit, agent, opening):
            data = _pair(seed, (0, 0, 0, 0))[agent]
            if limit == 5 and agent == "reserve":
                data["needs"] = (2, 0, 1, 1, 1, 1)
            return data

        with (
            patch.object(replication, "_one", side_effect=one),
            self.assertRaisesRegex(ValueError, "underlying needs"),
        ):
            replication._collect([0])

    def test_ledger_checks_run_even_if_a_corrupt_record_is_rehashed(self):
        report = journey.run("shared", seeds=[0], contacts=4, guard=True)
        opening = digest(journey.opening(0))
        with patch.object(journey, "run", return_value=report) as call:
            result = replication._one(0, 4, "shared", opening)
            self.assertEqual(len(result["paths"]), 4)
            self.assertNotIn("events", result)
            call.assert_called_once_with("shared", seeds=[0], contacts=4, guard=True)
            with self.assertRaisesRegex(ValueError, "opening"):
                replication._one(0, 4, "shared", "0" * 64)
            tape = report["tapes"][0]
            tape["events"][0]["remaining_after"] += 1
            tape["trace_sha256"] = digest(tape["events"])
            del report["sha256"]
            report["sha256"] = digest(report)
            with self.assertRaisesRegex(ValueError, "balance"):
                replication._one(0, 4, "shared", opening)

    def test_archive_counter_checks_for_all_five_limits_and_every_omission(self):
        archive = read_json(replication.ARCHIVE)
        self.assertEqual(archive["seeds"], list(range(9000, 9064)))
        self.assertEqual(
            archive["sha256"], digest({k: v for k, v in archive.items() if k != "sha256"})
        )
        self.assertEqual(archive["run_columns"], list(replication.COLUMNS))
        self.assertEqual([p["weekly_limit"] for p in archive["panels"]], [4, 2, 3, 5, 6])
        for panel in archive["panels"]:
            totals = [panel["outcomes"][k]["delta"] for k in replication.METRICS]
            inputs = panel["openings"]
            self.assertEqual([r["seed"] for r in inputs], archive["seeds"])
            self.assertEqual(sum(x["needs"] for x in inputs), panel["underlying_needs"])
            self.assertEqual(
                panel["outcomes"]["resolved"]["denominator"], 4 * panel["underlying_needs"]
            )
            for i, k in enumerate(replication.METRICS):
                for a in replication.AGENTS:
                    self.assertEqual(sum(x[a][i] for x in inputs), panel["outcomes"][k][a])
                outcome = panel["outcomes"][k]
                self.assertEqual(sum(outcome["openings"].values()), 64)
                self.assertEqual(sum(outcome["paths"].values()), 256)
                self.assertEqual(sum(b["delta"] for b in outcome["by_branch"]), outcome["delta"])
            for source, omission in zip(inputs, panel["leave_one_out"]["rows"], strict=True):
                self.assertEqual(omission[0], source["seed"])
                self.assertEqual(
                    omission[1:5],
                    [t - source["reserve"][i] + source["shared"][i] for i, t in enumerate(totals)],
                )
                self.assertEqual(omission[5], round(omission[3] / 63, 6))
                self.assertEqual(
                    omission[6], round(omission[4] / omission[3], 6) if omission[3] > 0 else None
                )
            self.assertEqual(sum(panel["supplementary_pareto_openings"].values()), 64)

    def test_primary_outlier_and_intervals_reconstructed_from_compact_counts(self):
        archive = read_json(replication.ARCHIVE)
        panel = archive["panels"][0]
        self.assertEqual(panel["weekly_limit"], 4)
        rows = panel["openings"]
        changes = [r["reserve"][2] - r["shared"][2] for r in rows]
        score = panel["outcomes"]["resolved"]
        self.assertEqual(score["ci95"], _bootstrap(changes))
        self.assertEqual((sum(changes), max(changes)), (96, 8))
        index = changes.index(max(changes))
        dropped = panel["largest_positive_removed"]
        self.assertEqual(dropped["seed"], rows[index]["seed"])
        self.assertEqual(dropped["ci95"], _bootstrap(changes[:index] + changes[index + 1 :]))
        checks = panel["leave_one_out"]
        self.assertTrue(all(r[-1][0] > 0 for r in checks["rows"]))
        self.assertEqual(checks["positive_lower_bounds"], 64)
        self.assertEqual(panel["errors_per_recovery"], round(241 / 96, 6))
        for cell in archive["panels"]:
            for agent in replication.AGENTS:
                spending = cell["operations"][agent]
                self.assertEqual(
                    sum(v for k, v in spending.items() if k.endswith("_contacts")),
                    spending["contacts"],
                )
                self.assertEqual(
                    sum(row[agent][4] for row in cell["openings"]), spending["contacts"]
                )

    def test_verify_rebuilds_and_catches_a_resigned_archive(self):
        with (
            TemporaryDirectory() as tmp,
            redirect_stdout(StringIO()),
            redirect_stderr(StringIO()),
            patch.object(
                replication, "study", return_value=read_json(replication.ARCHIVE)
            ) as rerun,
        ):
            path = Path(tmp) / "strict.json"
            replication.main(["--out", str(path)])
            replication.main(["--verify", str(path)])
            self.assertEqual(rerun.call_count, 2)
            forged = deepcopy(rerun.return_value)
            forged["panels"][0]["openings"][0]["reserve"][-1] = "0" * 64
            del forged["sha256"]
            forged["sha256"] = digest(forged)
            wrong = Path(tmp) / "wrong.json"
            write_new(wrong, forged)
            for argv in (["--out", str(path)], ["--verify", str(wrong)]):
                with self.assertRaises(SystemExit) as stop:
                    replication.main(argv)
                self.assertEqual(stop.exception.code, 2)
