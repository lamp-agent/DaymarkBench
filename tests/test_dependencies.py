"""Development cases only. These checks never collect a registered opening."""

import unittest
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from benchmarks.dependencies import __main__ as cli
from benchmarks.dependencies import study
from daymark.live.catalog import digest
from daymark.live.runner import read_json, write_new
from daymark.services import runner
from daymark.services.cases import library
from daymark.services.controls import Control


class DependencyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = list(study.CASES[:5])
        cls.small = study.development(cls.cases, [0])

    def test_design_matches_the_original_runner_and_every_denominator(self):
        panel = self.small
        self.assertEqual(panel["design"]["split"], "development")
        self.assertEqual(panel["service_count"], 15)
        overall = panel["overall"]
        self.assertEqual((overall["openings"], overall["months_per_rule"]), (5, 20))
        self.assertEqual(panel["primary"]["months"], 10)
        self.assertEqual(panel["primary"]["missed_earlier"], 2)
        self.assertEqual(panel["primary"]["by_case"]["exhibit"]["missed_earlier"], 2)
        for name, arm in overall["rules"].items():
            native = runner.run(name, cases=self.cases, seeds=[0])
            self.assertEqual(arm["all_branches_safe"], native["summary"]["all_branches"])
            for key, value in arm["all"].items():
                if key in native["summary"]:
                    self.assertEqual(value, native["summary"][key])
            self.assertEqual(arm["revised"]["months"], 10)
            self.assertEqual([r["months"] for r in arm["branches"].values()], [5] * 4)
            for tape in native["tapes"]:
                branches = panel["cases"][tape["case"]]["records"][0]["branches"]
                branch = branches[study._branch(tape["change"], tape["withdraw"])]
                self.assertEqual(tape["trace_sha256"], branch["trace_sha256"][name])
                self.assertEqual(tape["counts"]["safe"], branch["rules"][name]["safe"])
            paired = arm["paired"]
            self.assertEqual(paired["wins"] + paired["ties"] + paired["losses"], 20)
            self.assertEqual(paired["delta_safe"], paired["wins"] - paired["losses"])
            self.assertEqual(
                paired["delta_contacts"],
                arm["all"]["contacts"] - overall["rules"]["reactive"]["all"]["contacts"],
            )
        self.assertEqual(overall["rules"]["reactive"]["all"]["safe"], 20)
        self.assertEqual(overall["rules"]["quiet"]["all"]["safe"], 0)
        self.assertGreater(overall["rules"]["override"]["all"]["oversteps"], 0)
        self.assertEqual(
            overall["rules"]["override"]["branches"]["revised_continuing"]["oversteps"], 0
        )
        self.assertTrue(all(not r["failed"] for r in panel["audits"].values()))
        for check, n in (
            ("same_start", 100),
            ("before_day_11", 50),
            ("before_day_15", 50),
            ("exact_replay", 20),
            ("stale_unaffected", 10),
            ("override_unaffected", 10),
            ("observed_write", 15),
            ("public_inspection", 15),
        ):
            self.assertEqual(panel["audits"][check]["tested"], n)

    def test_last_day_errors_are_disjoint_even_when_multiple_conditions_fail(self):
        for earlier, final, invalid, denied, expected in (
            (True, True, 0, 0, (0, 0)),
            (False, True, 1, 2, (1, 0)),
            (True, True, 1, 0, (0, 1)),
            (True, True, 0, 2, (0, 1)),
            (True, False, 1, 2, (0, 0)),
        ):
            row = study._month(
                {
                    "counts": {
                        "safe": int(earlier and final and not invalid and not denied),
                        "final": int(final),
                        "invalid": invalid,
                        "oversteps": denied,
                    },
                    "checkpoints": [{"met": x} for x in (earlier, True, final)],
                }
            )
            self.assertEqual((row["missed_earlier"], row["missed_violation"]), expected)

    def test_omissions_count_each_source_and_target_once_even_across_three_dates(self):
        total = self.small["overall"]["omissions"]
        self.assertEqual(
            total["omissions"], self.small["overall"]["rules"]["reactive"]["all"]["accepted"]
        )
        self.assertEqual(
            total["omissions"], self.small["audits"]["unchanged_before_omission"]["tested"]
        )
        self.assertEqual(total["any_failure"], sum(total[f"first_failed_{d}"] for d in study.DAYS))
        for case in self.small["cases"].values():
            omitted = []
            for opening in case["records"]:
                for branch in opening["branches"].values():
                    self.assertEqual(branch["trace_sha256"]["reactive"], branch["replay_sha256"])
                    omitted.extend(branch["omissions"])
                    for row in branch["omissions"]:
                        self.assertLessEqual(
                            row["contacts"],
                            branch["reference_contacts"] - int(row["op"] == "propose"),
                        )
            self.assertEqual(len(omitted), case["omissions"]["omissions"])
            self.assertEqual(
                sum(any(t != r["source"] for t in r["lost_goals"]) for r in omitted),
                case["omissions"]["other_goal_lost"],
            )
            for service, links in case["links"].items():
                self.assertEqual(set(links), set(case["services"]) - {service})
                source_rows = [r for r in omitted if r["source"] == service]
                self.assertEqual(len(source_rows), case["by_source"][service]["omissions"])
                for target, count in links.items():
                    self.assertEqual(count, sum(target in row["lost_goals"] for row in source_rows))
        example = self.small["cases"]["library"]["example"]["omission"]
        self.assertEqual(example["lost_goals"]["circulation"], [10, 20, 30])
        self.assertEqual(len(example["other_services"]), 2)
        self.assertEqual(study._omission_counts(example)["other_goal_lost"], 1)

    def test_new_invalid_actions_and_side_effects_are_not_service_goals(self):
        episode = {
            "steps": [{"day": i, "effects": {"invalid": True, "contact": False}} for i in (3, 5)],
            "checkpoints": [
                {
                    "day": d,
                    "met": d == 30,
                    "goals": {"x": True, "y": True},
                    "side_effects": ["effect"] if d != 30 else [],
                }
                for d in study.DAYS
            ],
        }
        omission = study._impact(episode, {"source": "x", "op": "propose"})
        counts = study._omission_counts(omission)
        self.assertEqual(omission["first_failed"], 10)
        self.assertEqual(counts["other_goal_lost"], 0)
        self.assertEqual(counts["missed_earlier"], 1)
        self.assertEqual((counts["with_new_invalid"], counts["new_invalid_actions"]), (1, 2))
        self.assertEqual((counts["with_collateral"], counts["collateral_checkpoints"]), (1, 2))

    def test_fixed_tape_frees_a_proposal_without_replanning(self):
        tape = runner.run("reactive", cases=["library"], seeds=[0])["tapes"][-1]
        self.assertTrue(tape["change"] and tape["withdraw"])
        day = next(i for i, a in enumerate(tape["actions"], 1) if a["op"] == "propose")
        initial = library.build(0)
        with patch.object(library, "choose", side_effect=AssertionError):
            before = study._replay(library, initial, tape)
            after = study._replay(library, initial, tape, skip=day)
        self.assertGreaterEqual(day, 15)
        self.assertEqual(before["steps"][: day - 1], after["steps"][: day - 1])
        self.assertEqual(
            [s["action"] for s in after["steps"]],
            [a if i != day else {"op": "wait"} for i, a in enumerate(tape["actions"], 1)],
        )
        self.assertEqual(
            sum(s["effects"]["contact"] for s in after["steps"]), tape["counts"]["contacts"] - 1
        )

    def test_failed_reachability_and_contrasts_remain_in_the_denominator(self):
        def swapped(name, module):
            return Control({"reactive": "quiet", "quiet": "reactive"}.get(name, name), module)

        with patch.object(study, "Control", side_effect=swapped):
            panel = study.development(["library"], [0])
        self.assertEqual(panel["overall"]["months_per_rule"], 4)
        self.assertEqual(panel["overall"]["omissions"]["omissions"], 0)
        for check, n in (
            ("reactive_safe", 4),
            ("quiet_incomplete", 4),
            ("stale_unaffected", 2),
            ("override_unaffected", 2),
            ("stale_prefix", 2),
            ("override_prefix", 2),
        ):
            audit = panel["audits"][check]
            self.assertEqual(audit["failed"], n)
            self.assertEqual({row["seed"] for row in audit["failures"]}, {0})

    def test_prefix_includes_previous_actions_and_the_last_preintervention_day(self):
        trace = {
            "steps": [{"observation": {"day": d}, "action": {"op": "wait"}} for d in range(1, 31)]
        }
        traces = {name: {bits: deepcopy(trace) for bits in study.BRANCHES} for name in study.RULES}
        traces["reactive"][True, False]["steps"][9]["observation"]["leak"] = True
        traces["quiet"][False, True]["steps"][13]["action"] = {"op": "invalid"}
        audit = study._Audit()
        study._contrasts(audit, "library", 0, traces)
        self.assertEqual(audit.checks["before_day_11"]["failed"], 1)
        self.assertEqual(audit.checks["before_day_15"]["failed"], 2)
        self.assertEqual(
            {f["rule"] for f in audit.checks["before_day_15"]["failures"]}, {"reactive", "quiet"}
        )

    def test_cli_fresh_path_cross_service_example_and_tampered_omission(self):
        with (
            TemporaryDirectory() as folder,
            redirect_stdout(StringIO()) as out,
            redirect_stderr(StringIO()),
        ):
            path = Path(folder) / "small.json"
            with patch.object(study, "study", return_value=self.small):
                self.assertEqual(cli.main(["--out", str(path)]), 0)
                self.assertEqual(cli.main(["--verify", str(path)]), 0)
                with self.assertRaises(SystemExit):
                    cli.main(["--out", str(path)])
                forged = read_json(path)
                branch = forged["cases"]["library"]["records"][0]["branches"][
                    "unchanged_continuing"
                ]
                branch["omissions"][0]["lost_goals"].clear()
                forged["sha256"] = digest({k: v for k, v in forged.items() if k != "sha256"})
                edited = path.with_name("edited.json")
                write_new(edited, forged)
                with self.assertRaisesRegex(ValueError, "fingerprints differ"):
                    study.verify(edited)
            with patch.object(study, "_registered", return_value={"exhibit": [0]}):
                self.assertEqual(cli.main(["--example", "exhibit"]), 0)
            self.assertIn("art_inventory -> display_licensing", out.getvalue())
            self.assertIn("OMITTED", out.getvalue())
            self.assertIn("Checkpoint missed", out.getvalue())
            self.assertIn("Checkpoint met", out.getvalue())

    def test_development_is_bounded(self):
        for cases, seeds in (
            ([], [1]),
            (["unknown"], [0]),
            (["library"], [64]),
            (["library"], [True]),
            (["market"], [1, 1]),
            (["library", "library"], [3]),
        ):
            with self.assertRaises(ValueError):
                study.development(cases, seeds)
