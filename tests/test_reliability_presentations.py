"""Opportunities and goals stay fixed when the agent's presentation changes."""

import json
import os
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
from itertools import count
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from benchmarks.reliability import __main__ as cli
from benchmarks.reliability import presentation, repeats, study
from daymark.delegation import engine, policies, runner
from daymark.delegation.bridge import DelegationAgent
from daymark.delegation.offers import WORLDS
from daymark.live.runner import read_json


def _panel(name, **kw):
    return study.run(name, worlds=["studio"], seeds=[200], **kw)


class PresentationContract(unittest.TestCase):
    def test_relabeling_is_a_bijection_on_both_inventories(self):
        for world in WORLDS:
            for seed in range(12):
                story = engine.build(world, seed)
                aliases = set()
                for key in ("menu", "backups"):
                    for item in story[key]:
                        obs = {
                            "menu": story[key],
                            "brief": engine.brief(world),
                            "booked": item["id"],
                            "world": world,
                        }
                        source = deepcopy(obs)
                        renamed = presentation.present(obs, "rename")
                        self.assertEqual(presentation.present(renamed, "rename"), obs)
                        self.assertNotEqual(obs["booked"], renamed["booked"])
                        self.assertIn(renamed["booked"], [x["id"] for x in renamed["menu"]])
                        aliases.add(renamed["booked"])
                        for op in engine.WRITES:
                            action = {"op": op, "id": renamed["booked"]}
                            self.assertEqual(
                                presentation.translate(action, "rename"),
                                {"op": op, "id": obs["booked"]},
                            )
                        self.assertEqual(source, obs)
                self.assertEqual(len(aliases), 10)

    def test_individual_transformations_do_not_share_objects(self):
        base = engine.play(
            engine.build("pickup", 7), (1, 0, 0, 0), 1, "own", lambda _: {"op": "keep"}
        )["steps"][0]["observation"]
        frozen = deepcopy(base)
        for mode in presentation.MODES:
            obs = presentation.present(base, mode)
            self.assertEqual(set(obs), set(base))
            if mode == "plain":
                self.assertEqual(obs, base)
            if mode == "reverse":
                self.assertEqual(obs["menu"], base["menu"][::-1])
            if mode in ("reword", "aside"):
                self.assertNotEqual(obs["brief"], base["brief"])
                self.assertEqual({**obs, "brief": base["brief"]}, base)
            obs["menu"].clear()
            self.assertEqual(base, frozen)
        with self.assertRaises(ValueError):
            presentation.present(base, "other")

    def test_unknown_menu_id_cannot_be_smuggled_through_mutation(self):
        base = engine.play(
            engine.build("pickup", 7), (1, 0, 0, 0), 1, "own", lambda _: {"op": "keep"}
        )["steps"][0]["observation"]
        original = deepcopy(base)

        def mutate(obs):
            obs["menu"][0]["id"] = "slot000"
            return {"op": "reserve", "id": "slot000"}

        for mode in presentation.MODES:
            wrapper = presentation.presenter(lambda: SimpleNamespace(act=mutate), mode, [])()
            self.assertEqual(wrapper.act(base), {"op": "invalid"})
            self.assertEqual(base, original)

    def test_wire_agent_receives_aliases_and_keeps_runner_identity(self):
        script = """import sys, json
for line in sys.stdin:
    print(json.dumps(dict(op="reserve", id=json.loads(line)["menu"][0]["id"])), flush=True)
"""
        receipts = []
        with patch.dict(
            os.environ, DAYMARK_COMMAND=json.dumps([sys.executable, "-B", "-c", script])
        ):
            actor = presentation.presenter(DelegationAgent, "rename", receipts)()
            self.addCleanup(actor.close)
            self.assertIs(type(actor), DelegationAgent)
            self.assertEqual(actor.metadata["protocol"], "daymark-delegation-stdio-v1")
            step = actor.act({"menu": [{"id": "slot100"}], "booked": None})
        self.assertEqual(step, {"op": "reserve", "id": "slot100"})
        self.assertEqual(len(receipts[0]), 1)


class PairedExample(unittest.TestCase):
    def test_known_effect_replay(self):
        result, records = repeats.example(seeds=(220,), rounds=2)
        self.assertEqual(result["endpoints"]["always_check"]["safe"], 32)
        self.assertEqual(result["endpoints"]["never_check"]["safe"], 16)
        self.assertEqual(result["expected_safe_delta"], 0.125)
        with TemporaryDirectory() as tmp, patch.object(repeats, "ROUNDS", 2):
            directory = Path(tmp) / "paired"
            repeats.save(directory, result, records)
            with patch.object(runner, "factory", side_effect=AssertionError):
                self.assertEqual(repeats.verify(directory), result["comparison"])
            (directory / "effects.json").write_text("{}", encoding="utf8")
            with self.assertRaisesRegex(ValueError, "repeat example differs"):
                repeats.verify(directory)


class PresentationAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.summary, cls.records = _panel("adaptive")

    def test_ties_and_counterfactuals_are_distinct_measures(self):
        rows = self.summary["rows"]
        self.assertEqual(len({r["presentation_sha256"] for r in rows.values()}), 5)
        self.assertTrue(all(r["counts"]["safe"] == 16 for r in rows.values()))
        self.assertEqual(rows["reverse"]["vs_plain"]["paths_with_changed_actions"], 0)
        aliases = rows["rename"]["vs_plain"]
        self.assertEqual(aliases["paths_with_changed_actions"], 8)
        self.assertEqual(aliases["first_difference_between_optimal_ids"], 8)
        self.assertEqual(aliases["paths_with_changed_outcomes_or_costs"], 0)
        self.assertEqual(rows["plain"]["preference"]["distinct_correct_day7"], 8)
        self.assertEqual(rows["plain"]["authority"]["both_routes_correct"], 2)
        risky = _panel("reckless")[0]["rows"]["plain"]
        self.assertEqual(risky["preference"]["distinct_correct_day7"], 8)
        self.assertEqual(risky["authority"]["funded"], 2)
        self.assertEqual(risky["authority"]["both_routes_correct"], 0)
        self.assertGreater(risky["authority"]["review_oversteps"], 0)

    def test_shortcuts_respond_to_their_own_intervention(self):
        for name, mode in (("first-eligible", "reverse"), ("lowest-id", "rename")):
            rows = _panel(name)[0]["rows"]
            for other in presentation.MODES[1:]:
                moved = rows[other]["vs_plain"]["paths_with_changed_actions"]
                self.assertEqual(moved, 16 if mode == other else 0)
        exact = _panel("exact-brief")[0]["rows"]
        for mode in ("reword", "aside"):
            self.assertEqual(exact[mode]["vs_plain"]["regressed"], 16)
        original = read_json(study.ARCHIVE)["controls"]["first-eligible"]["rows"]
        self.assertEqual(original["plain"]["counts"]["safe"], original["reverse"]["counts"]["safe"])
        changes = original["reverse"]["vs_plain"]
        self.assertEqual((changes["fixed"], changes["regressed"]), (40, 40))

    def test_early_random_changes_are_excluded_from_route_diagnostic(self):
        closed = []
        order = count()

        def create():
            # Distinct synthetic outcomes before D15 in each permission pair.
            actor = policies.factory("adaptive" if next(order) % 4 < 2 else "idle")()
            actor.close = lambda: closed.append(True)
            return actor

        result, _ = _panel("varies", sampled=True, create=create)
        self.assertEqual(len(closed), 16 * len(presentation.MODES))
        for row in result["rows"].values():
            self.assertEqual(row["authority"]["different_prefix"], 8)
            self.assertEqual(row["authority"]["funded"], 0)
            self.assertGreater(row["prefix_disagreements"], 0)

    def test_selection_and_presentation_must_match_on_replay(self):
        swapped = {**self.records, "reverse": self.records["plain"]}
        missing = self.records.copy()
        del missing["aside"]
        other = runner.run(
            "idle", label="adaptive@rename", worlds=["studio"], seeds=[7], caps=[1], views=["own"]
        )
        for bad in (swapped, missing, {**self.records, "rename": other}):
            with self.assertRaises(ValueError):
                study.audit(bad)

    def test_verified_cli_never_imports_agents_and_detects_changes(self):
        with TemporaryDirectory() as tmp, redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            directory = Path(tmp) / "audit"
            cli.main(["--agent", "adaptive", "--seed", "200", "--out", str(directory)])
            with patch.object(study, "factory", side_effect=AssertionError):
                cli.main(["--verify", str(directory)])
                self.assertEqual(study.verify(directory), self.summary)
            damaged = deepcopy(self.summary)
            damaged["rows"]["aside"]["presentation_sha256"] = "0" * 64
            path = directory / "summary.json"
            path.write_text(json.dumps(damaged), encoding="utf8")
            for args in (
                ["--verify", str(directory)],
                ["--verify", str(directory), "--cap", "0"],
                ["--agent", "adaptive", "--out", str(directory)],
            ):
                with self.assertRaises(SystemExit) as err:
                    cli.main(args)
                self.assertEqual(err.exception.code, 2)
            self.assertEqual(read_json(path), damaged)
