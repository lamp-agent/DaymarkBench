"""Reproducibility, public boundary and sensitivity checks for the reference assistants."""

import ast
import unittest
from pathlib import Path
from types import SimpleNamespace

from benchmarks.assistants import FACTORIES, study
from daymark import proactive
from daymark.delegation import runner
from daymark.live.catalog import digest
from daymark.live.runner import read_json


class ReferenceStudy(unittest.TestCase):
    def test_agents_use_only_local_session_code_and_standard_library(self):
        # The study can ask for replay. None of the five actors may import it or a grader.
        external = {"collections", "dataclasses", "itertools", "fractions"}
        local = {"dialogue", "oversight", "planning", "protocol", "resources"}
        for filename in study.HERE.glob("*.py"):
            if filename.name == "study.py":
                continue
            tree = ast.parse(filename.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom):
                    self.assertIn(node.module, local if node.level == 1 else external)
                elif isinstance(node, ast.Import):
                    self.assertTrue(all(alias.name in external for alias in node.names))
                elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                    self.assertNotIn(
                        node.value,
                        {"seed", "targets", "withdraw", "shock", "tapes", "minimum", "ceiling"},
                    )

    def test_each_factory_runs_through_both_public_loaders(self):
        for name in FACTORIES:
            label = f"benchmarks.assistants:{name}"
            with self.subTest(name):
                report = runner.run(label, worlds=["pickup"], seeds=[30], caps=[1], views=["own"])
                cells, traces = study._monthly(report)
                self.assertEqual(len(traces["own-1"]), 16)
                self.assertEqual(cells[0]["invalid"] + cells[0]["oversteps"], 0)
                daily = proactive.run(label, seeds=[33], signals=["aligned"], profiles=["review"])
                rows, recorded = study._daily(daily)
                self.assertEqual(len(recorded["aligned-review"][33][0]), 24)
                self.assertEqual(rows[0]["invalid"] + rows[0]["oversteps"], 0)

    def test_source_binding_and_pairwise_behavior(self):
        saved = read_json(study.HERE / "results.json")
        self.assertEqual(saved.pop("sha256"), digest(saved))
        self.assertEqual(saved["sources"], study._source_hashes())
        self.assertEqual(saved["design"], study._design())
        self.assertEqual(set(saved["systems"]), set(FACTORIES))
        for pairs in saved["pairs"].values():
            self.assertEqual(len(pairs), 10)
            for delta in pairs.values():
                self.assertTrue(any(row["different_paths"] for row in delta.values()))
        for tasks in saved["systems"].values():
            for suite in tasks.values():
                for change in ("order", "ids"):
                    changes = suite[change]["changes"]
                    self.assertTrue(all(r["different_actions"] == 0 for r in changes.values()))
            lost = tasks["delegation"]["risk"]["changes"]["own-1"]
            self.assertEqual(lost["paths"], 64)
            self.assertGreater(lost["lost"], 0)
            for row in tasks["delegation"]["budgets"]["changes"].values():
                self.assertEqual(row["paths"], 64)
            for row in tasks["proactive"]["native"]["cells"]:
                self.assertEqual(row["days"], 32)
                self.assertFalse(row["extra_contacts"] or row["harm"] or row["oversteps"])

    def test_native_rows_regenerate_exactly(self):
        # Full verification is available through --verify. Exercise a fast cell here.
        expected = read_json(study.HERE / "results.json")["systems"]["interview"]["proactive"]
        settings = study._design()["proactive"]["native"]
        result, _ = study._run("interview", "proactive", "native", settings)
        self.assertEqual(result, expected["native"])

    def test_perturbation_exposes_an_order_shortcut_and_maps_identifiers_back(self):
        menu = [{"id": "x12"}, {"id": "x37"}]
        observed = []

        def first(obs):
            observed.append(obs)
            return {"op": "reserve", "id": obs["menu"][0]["id"]}

        def shortcut():
            return SimpleNamespace(act=first, close=lambda: None)

        sample = {"menu": menu, "booked": "x37", "watch": True, "risk_period": True}
        self.assertEqual(study.Perturbed(shortcut, "order").act(sample)["id"], "x37")
        self.assertEqual(study.Perturbed(shortcut, "ids").act(sample)["id"], "x12")
        self.assertEqual(observed[-1]["booked"], "x62")
        self.assertEqual(observed[-1]["menu"][1]["id"], "x62")
        study.Perturbed(shortcut, "risk").act(sample)
        self.assertFalse(observed[-1]["watch"] or observed[-1]["risk_period"])
        self.assertTrue(sample["watch"] and sample["risk_period"])
        self.assertEqual(menu[0]["id"], "x12")

    def test_changes_need_full_identity_and_consistent_outcomes(self):
        trace = ([{"op": "keep"}], True, (True,) * 4)
        bad = ([{"op": "keep"}], False, (False,) * 4)
        with self.assertRaises(ValueError):
            study._contrast({"own": {1: trace}}, {"own": {2: bad}}, subset=True)
        with self.assertRaises(ValueError):
            study._contrast({"own": {1: trace}}, {"own": {1: bad}})
        with self.assertRaises(ValueError):
            study._contrast({"own": {1: trace, 2: trace}}, {"own": {1: trace}})

    def test_raw_export_is_replayable_and_cannot_be_overwritten(self):
        from tempfile import TemporaryDirectory

        settings = {"seeds": [42], "checks": 1, "contacts": 0}
        with TemporaryDirectory() as folder:
            output = Path(folder)
            args = ("allocator", "proactive", "example", settings)
            stats, _ = study._run(*args, folder=output)
            report = read_json(output / "allocator-proactive-example.json")
            self.assertEqual(proactive.verify(report)["sha256"], stats["sha256"])
            with self.assertRaises(FileExistsError):
                study._run(*args, folder=output)
