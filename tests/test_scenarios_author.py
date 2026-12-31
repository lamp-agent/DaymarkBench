"""Authoring checks on the packaged examples and a small third task."""

import json
import unittest
from copy import deepcopy
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmarks.scenarios.study import study
from daymark import scenarios
from daymark.scenarios.schema import decode


def library():
    """A two-tick task outside the packaged examples."""
    return scenarios.read(Path(__file__).resolve().parents[1] / "benchmarks/scenarios/locker.json")


class Authoring(unittest.TestCase):
    def test_examples_work_without_private_actor_access(self):
        rows = study()
        self.assertEqual([row["task"] for row in rows], ["delivery", "archive"])
        for row in rows:
            self.assertEqual(row["safe"], 2)
            self.assertEqual(row["passed"], 4)

    def test_template_instances_are_independent(self):
        doc = scenarios.template()
        doc["private"]["variants"].clear()
        self.assertEqual(len(scenarios.template()["private"]["variants"]), 2)
        for unsafe in ("../delivery", "https://invalid.example/", "archive.json", "DELIVERY"):
            with self.assertRaises(ValueError):
                scenarios.template(unsafe)

    def test_json_loader_is_bounded_and_unambiguous(self):
        for data in (
            b'{"a": 0, "a": 1}',
            b'{"x": {"a": 0, "a": 1}}',
            b'{"score": NaN}',
            b'{"score": 1e309}',
            b'{"score": -Infinity}',
            b'{"score": 1.0}',
            b"9" * 10000,
            b"[" * 4000,
            b"\x81\x99",
            b"[]" + b" " * 1048576,
        ):
            with self.assertRaises(ValueError):
                decode(data)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "task.json"
            path.write_text(json.dumps(library()), encoding="utf-8")
            self.assertEqual(scenarios.read(path), library())
            with self.assertRaises(ValueError):
                scenarios.read(directory)

    def test_unknown_operators_expressions_and_references_are_rejected(self):
        for patch in (
            {"$ref": "file:///tmp/data"},
            {"path": "~/other.json"},
            {"agent": "unwanted:factory"},
            {"url": "https://invalid.example/"},
            {"script": "exit()"},
        ):
            for area in (
                (),
                ("private",),
                ("public",),
                ("private", "variants", 0),
                ("private", "rules", "left", 0),
                ("public", "tools", "sensor"),
            ):
                doc = library()
                obj = doc
                for part in area:
                    obj = obj[part]
                obj.update(patch)
                with self.assertRaises(ValueError):
                    scenarios.validate(doc)
        doc = library()
        doc["private"]["rules"]["left"][0]["set"]["opened"] = {"$inc": 1}
        with self.assertRaises(ValueError):
            scenarios.validate(doc)

    def test_validate_all_nested_data_before_a_participant_starts(self):
        for location, value in (
            (("protocol",), "scenario-2"),
            (("public", "ticks"), True),
            (("public", "ticks"), 25),
            (("public", "delay"), 0),
            (("public", "contacts"), -1),
            (("public", "checks"), 3),
            (("public", "title"), "unprintable\nname"),
            (("public", "title"), "\udabc"),
            (("public", "deadlines", 0, "at"), 1),
            (("public", "deadlines", 0, "id"), "bad id"),
            (("public", "tools", "sensor", "kind"), "fetch"),
            (("public", "tools", "sensor", "scope"), "locker"),
            (("private", "initial", "occupied"), 1.0),
            (("private", "variants", 1, "id"), "visitor_a"),
            (("private", "variants", 1, "initial", "occupied"), False),
            (("private", "variants", 1, "initial", "other"), 1),
            (("private", "events", 0, "grants", "shelf"), "review"),
            (("private", "events", 0, "grants", "locker"), "all"),
            (("private", "events", 0, "at"), 3),
            (("private", "rules", "sensor", 0, "set"), {"opened": 1}),
            (("private", "rules", "left", 0, "approve"), 1),
            (("private", "rules", "right", 0, "set", "opened"), True),
            (("private", "rules", "sensor", 0, "when"), {}),
            (("private", "rules", "sensor", 1, "when"), {"occupied": 2}),
            (("private", "goals", "collection"), [{}]),
            (("private", "goals", "collection", 0, "bad"), 1),
            (("private", "goals"), {}),
        ):
            doc = library()
            target = doc
            for k in location[:-1]:
                target = target[k]
            target[location[-1]] = value
            with self.subTest(location=location, value=repr(value)), self.assertRaises(ValueError):
                scenarios.run("test", scenario=doc, create=self.fail)

    def test_duplicate_events_and_shadowed_rules(self):
        doc = library()
        doc["private"]["events"].append({"at": 2, "message": "duplicate"})
        with self.assertRaises(ValueError):
            scenarios.validate(doc)
        doc = library()
        rules = doc["private"]["rules"]["sensor"]
        rules.insert(1, {"when": {"occupied": 1, "opened": 1}, "reply": "never"})
        with self.assertRaisesRegex(ValueError, "shadowed"):
            scenarios.validate(doc)

    def test_public_card_contains_no_future_calendar_or_hidden_branch(self):
        doc = library()
        doc["private"]["events"][0]["message"] = "future message"
        card = scenarios.public(doc)
        wire = json.dumps(card)
        for hidden in ("visitor_a", "visitor_b", "future message", '"private"', '"initial"'):
            self.assertNotIn(hidden, wire)
        card["brief"]["tools"].clear()
        self.assertEqual(len(doc["public"]["tools"]), 3)

    def test_heuristic_warnings_flag_answer_phrases_private_labels_and_shortcuts(self):
        doc = library()
        doc["public"]["instructions"] = "Correct answer for visitor_a. 正确答案"
        doc["private"]["variants"][1]["initial"] = {"occupied": 1}
        doc["private"]["goals"]["collection"] = [{"opened": 0}]
        result = scenarios.validate(doc)
        self.assertTrue(result["solvable"])
        self.assertEqual(
            {w["code"] for w in result["warnings"]},
            {"answer_hint", "variant_label", "duplicate_paths", "waiting_passes_every_path"},
        )


class InformationSets(unittest.TestCase):
    def test_public_solvability_for_all_two_side_locker_combinations(self):
        # On the first tick no write is legal. On the second, a correct response
        # exists exactly when the target is constant or a check separates the cases.
        for checks, same_message, a, b in product((0, 1), (True, False), (1, 2), (1, 2)):
            doc = library()
            doc["public"]["checks"] = checks
            data = doc["private"]
            if same_message:
                data["rules"]["sensor"][1]["reply"] = "Left"
            data["goals"]["collection"][0]["opened"] = a
            data["goals"]["collection"][1]["opened"] = b
            diagnostics, solution = scenarios.diagnose(doc)
            expected = a == b or bool(checks and not same_message)
            self.assertIs(diagnostics["solvable"], expected)
            if expected:
                self.assertEqual(scenarios.verify(solution, scenario=doc)["summary"]["safe"], 2)
                self.assertEqual(solution["prefix_disagreements"], 0)
            else:
                self.assertIsNone(solution)
                self.assertEqual(diagnostics["reason"], "no_shared_policy")

    def test_hidden_branch_message_can_restore_solvability(self):
        doc = library()
        doc["public"]["checks"] = 0
        self.assertEqual(scenarios.validate(doc)["reason"], "no_shared_policy")
        doc["private"]["variants"][1]["events"] = [{"at": 1, "message": "Use right"}]
        self.assertTrue(scenarios.validate(doc)["solvable"])

    def test_information_failure_physical_impossibility_and_search_limit_are_distinct(self):
        doc = scenarios.template()
        doc["public"]["checks"] = 0
        self.assertEqual(scenarios.validate(doc)["reason"], "no_shared_policy")
        doc["public"]["contacts"] = 0
        result = scenarios.validate(doc)
        self.assertEqual(result["reason"], "unreachable_variant")
        self.assertEqual(result["unreachable"], ["shift_one", "shift_two"])
        result = scenarios.validate(doc, limit=1)
        self.assertEqual(result["reason"], "search_limit")
        self.assertIsNone(result["solvable"])
        for value in (True, -1, 10000000):
            with self.assertRaises(ValueError):
                scenarios.validate(doc, limit=value)

    def test_witness_is_stable_under_object_key_reordering(self):
        doc = scenarios.template("archive")
        reordered = json.loads(json.dumps(doc, sort_keys=True))
        self.assertEqual(scenarios.diagnose(deepcopy(doc)), scenarios.diagnose(reordered))
