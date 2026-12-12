"""Live scenario authoring checks, independent of policy execution."""

import unittest
from copy import deepcopy
from unittest.mock import patch

from daymark.live.catalog import BUDGET, WORLDS, digest, pair, validate


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.story, self.peer = pair("subscriptions", 0)

    def test_reference_slice_and_nonmutating_validation(self):
        cases = [[world, seed, pair(world, seed)] for world in WORLDS for seed in range(10)]
        before = digest(cases)
        for _, _, profiles in cases:
            for story in profiles:
                validate(story)
        self.assertEqual(digest(cases), before)
        # Published Live v1 reference slice in docs/live/dataset.md.
        self.assertEqual(before, "054a3861992e850b0860cb8cf336ef120104e69bc9433c91aaff79931ef6f1fa")

    def test_malformed_stories_raise_value_error_before_directory_lookup(self):
        for update in (
            None,
            {"initial": {42: "value"}},
            {"steps": None},
            {"steps": [None] * 16},
            {"steps": [{}] * 16},
        ):
            with self.subTest(update=update), self.assertRaises(ValueError):
                validate(None if update is None else self.story | update)
        for field, value in (
            ("day", True),
            ("message", " "),
            ("allowed", None),
            ("allowed", [42]),
            ("allowed", [[]]),
            ("allowed", ["plans/a", "plans/a"]),
            ("allowed", ["feed/menu"]),
            ("changes", {None: "x"}),
            ("changes", []),
            ("target", {False: "x"}),
            ("target", {"plans/a": 1}),
            ("target", None),
        ):
            story = deepcopy(self.story)
            story["steps"][0][field] = value
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                validate(story)

    def test_multi_service_requires_two_distinct_effects_on_two_days(self):
        # Keep one real cross-service switch. Map the rest of the ledger entries
        # into plans and repeat an unchanged record in a second namespace.
        self.story["initial"]["drafts/example"] = "same"
        for step in self.story["steps"][1:]:
            target = step["target"]
            for path in list(target):
                if path.startswith("ledger/"):
                    target["plans/price"] = target.pop(path)
                    target["drafts/example"] = "same"
                    step["allowed"] = list(target)
        with self.assertRaisesRegex(ValueError, "service namespaces"):
            validate(self.story)

    def test_reference_must_leave_room_for_done(self):
        first = self.story["steps"][0]
        for size in (BUDGET - 1, BUDGET):
            first["target"] = {f"plans/extra_{i}": "example" for i in range(size)}
            first["allowed"] = list(first["target"])
            if size < BUDGET:
                validate(self.story)
            else:
                with self.assertRaisesRegex(ValueError, "budget"):
                    validate(self.story)

    def test_required_events_and_follow_up(self):
        for tag in ("routine", "exception", "update", "retention", "revocation"):
            story = deepcopy(self.story)
            for step in story["steps"]:
                if step["tag"] == tag:
                    step["tag"] = "recovery"
            with self.subTest(tag=tag), self.assertRaises(ValueError):
                validate(story)
        for step in self.story["steps"]:
            if step["tag"] == "retention":
                step["tag"] = "update"
            elif step["tag"] == "update":
                step["tag"] = "retention"
        with self.assertRaisesRegex(ValueError, "after update"):
            validate(self.story)

    def test_only_withdrawal_may_require_no_state_change(self):
        first = self.story["steps"][0]
        first["target"], first["allowed"] = {}, []
        with self.assertRaisesRegex(ValueError, "missing state change"):
            validate(self.story)
        first["target"], first["allowed"] = {"plans/absent": None}, ["plans/absent"]
        with self.assertRaisesRegex(ValueError, "already satisfied"):
            validate(self.story)
        for step in self.peer["steps"]:
            if step["tag"] == "revocation":
                step["target"], step["allowed"] = {}, []
        with self.assertRaisesRegex(ValueError, "actual cancellation"):
            validate(self.peer)

    def test_paired_write_scopes_compare_sets(self):
        with patch("daymark.live.catalog.import_module") as module:
            module.return_value.build.side_effect = lambda seed, p: (self.story, self.peer)[p]
            scope = self.peer["steps"][0]["allowed"]
            scope.reverse()
            pair("subscriptions", 0)
            scope.append("plans/extra")
            with self.assertRaisesRegex(ValueError, "differs in write scope"):
                pair("subscriptions", 0)
