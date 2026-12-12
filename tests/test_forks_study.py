"""No model files or network required for archive checks."""

import unittest
from copy import deepcopy

from benchmarks.forks.archive import pack
from benchmarks.forks.study import ROOT, VIEWS, study
from daymark.forks.runner import read_json, run


class ForksStudy(unittest.TestCase):
    def test_reversal_keeps_position_changes_choice(self):
        cases = [run(["rooms"], [1], view=v) for v in VIEWS]
        result = study(pack(cases))
        self.assertEqual(result["same_position"], 8)
        self.assertEqual(result["same_choice"], 0)
        self.assertEqual(result["identical_no_history_panels"], 1)
        self.assertIsNone(result["review_on_change"]["either"]["conditional_accuracy"])
        self.assertEqual(result["review_on_change"]["mode"]["retained"], 8)
        with self.assertRaisesRegex(ValueError, "in order"):
            study(pack(cases[::-1]))
        different = deepcopy(cases)
        different[1]["agent"] = "other"
        with self.assertRaisesRegex(ValueError, "settings changed"):
            study(pack(different))

    def test_archived_views_are_a_partition(self):
        r = read_json(ROOT / "qwen-study.json")
        views = r["views"]
        self.assertEqual(views["full"]["hits"]["success"], 295)
        self.assertEqual(views["no-history"]["hits"]["success"], 76)
        self.assertEqual(r["reversing_menu"]["predictions"]["changed"], 173)
        self.assertEqual(r["review_on_change"]["either"]["correct"], 226)
        for values in r["review_on_change"].values():
            self.assertEqual(values["correct"] + values["wrong"] + values["review"], 480)
