"""Cross-check the four public CPU archives through a letter-only response interface."""

import unittest
from unittest.mock import patch

from benchmarks.digest import choices, cpu, layout, layout_results, models
from daymark.live.runner import read_json


class PublishedLayoutsTests(unittest.TestCase):
    def test_all_checkpoint_choices_project_without_fresh_inference(self):
        report = read_json(layout_results.RESULTS)
        a_only = choices.collect(lambda text: "A")
        with patch.object(cpu, "load", side_effect=AssertionError("unexpected inference")):
            for tag in layout.TAGS:
                data = read_json(models.DATA / f"layout-{tag}.json")
                self.assertEqual(data["tag"], tag)
                scores = report["models"][tag]
                projected = choices.verify(choices.from_archive(data))
                for key in ("conflict", "wait_effect", "stable"):
                    self.assertEqual(projected[key], scores[key])
                for name in layout.CELLS:
                    result = projected["arms"][name]
                    expected = scores["arms"][name]
                    self.assertEqual(
                        expected["same_tapes"]["letter"],
                        models.paired(a_only["arms"][name], result)["same_tape"],
                    )
                    for field in (
                        "actions",
                        "first",
                        "optimal",
                        "efficient",
                        "deadline_correct",
                        "deadline_pairs",
                        "lost",
                        "paired",
                        "calls",
                        "summary",
                    ):
                        self.assertEqual(result[field], expected[field], (tag, name, field))

    def test_overlap_is_exact_and_the_base_policy_did_not_change(self):
        counts = {}
        for tag in models.TAGS:
            current = read_json(models.DATA / f"layout-{tag}.json")
            old = read_json(models.DATA / f"{tag}.json")
            deadline = read_json(models.DATA / f"deadline-{tag}.json")
            self.assertEqual(current["metadata"], old["metadata"])
            self.assertEqual(current["metadata"], deadline["metadata"])
            self.assertEqual(current["arms"]["base"]["tapes"], old["arms"]["fixed"]["tapes"])
            combined = deadline["records"] | old["records"]
            common = combined.keys() & current["records"].keys()
            counts[tag] = len(common)
            for key in common:
                self.assertEqual(current["records"][key], combined[key])
        self.assertEqual(counts, {"smol135": 41, "smol360": 41, "qwen05": 47})
