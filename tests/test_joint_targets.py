"""Thresholds, support and replay for the limited invitation comparison."""

from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from fractions import Fraction
from io import StringIO
from unittest import TestCase
from unittest.mock import patch

from benchmarks.joint import targets
from daymark.live.runner import read_json


def example():
    return [
        {
            "task": "writing",
            "treated": a,
            "minutes": 20,
            "page": 20,
            "grade": 5,
            "baseline": g,
            "pay": "linear",
        }
        for a in (False, True)
        for g in (3, 4)
    ]


class TargetTests(TestCase):
    def test_time_grade_and_assignment_edges_are_inclusive(self):
        rows = example()
        eps = Fraction(1, 10**9)
        rows[0]["grade"] -= eps
        rows[1]["minutes"] += eps
        rows[2]["page"] += eps
        counts = targets.collect(rows)
        expected = {"L0": [1, 0], "H0": [1, 0], "L1": [1, 1], "H1": [1, 1]}
        self.assertEqual(counts["grid"]["tests"]["20:5"]["writing"], expected)
        self.assertEqual(counts["clocks"]["tests"]["both"]["writing"], expected | {"L1": [1, 0]})
        targets.verify(targets.build(counts))

    def test_one_sided_cells_and_missing_records_have_different_counts(self):
        rows = example()
        rows += [r | {"task": "other"} for r in rows[:-1]]
        rows.extend([rows[0] | {k: None} for k in ("grade", "baseline", "page", "minutes")])
        data = targets.collect(rows)
        self.assertEqual((data["grid"]["missing"], data["grid"]["unsupported"]), (3, 3))
        self.assertEqual((data["clocks"]["missing"], data["clocks"]["unsupported"]), (4, 3))
        scores = targets.summarize(data)
        self.assertEqual(scores["grid"]["20:5"]["n"], 5)
        self.assertEqual(scores["clocks"]["page"]["n"], 4)
        with self.assertRaises(ValueError):
            targets.collect(example()[:-1])

    def test_count_tampering(self):
        original = targets.collect(example())
        for name in ("time", "arm", "clock", "flow", "cohort", "both"):
            data = deepcopy(original)
            t = data["grid"]["tests"]
            s = data["clocks"]["tests"]
            if name == "time":
                t["15:5"]["writing"]["L0"][1] = 1
            elif name == "arm":
                t["15:5"]["writing"]["L0"][0] = 2
            elif name == "clock":
                s["report"]["writing"]["L0"][1] = 0
                s["both"]["writing"]["L0"][1] = 0
            elif name == "flow":
                data["clocks"]["unsupported"] = 3
            elif name == "cohort":
                del t["25:4"]
            else:
                s["both"]["writing"]["L0"][1] = 0
            with self.assertRaises(ValueError, msg=name):
                targets.summarize(data)

    def test_monotone_but_impossible_grade_histogram(self):
        counts = targets.collect(example())
        counts["grid"]["tests"]["15:4"]["writing"]["L0"][1] = 1
        with self.assertRaisesRegex(ValueError, "grade band"):
            targets.summarize(counts)

    def test_published_rules_replay_from_counts(self):
        data = read_json(targets.RESULTS)
        with (
            patch.object(targets.source, "load", side_effect=AssertionError("network disabled")),
            redirect_stdout(StringIO()),
        ):
            targets.main(["--verify"])
            table = targets.verify(data)["summary"]
        row = table["grid"]["20:5"]
        self.assertEqual((row["n"], row["invitations"], row["smallest"]), (351, 160, 1))
        self.assertEqual(row["flips"]["minimum"], 8)
        self.assertTrue(all(task["omitted_diff"] < 0 for task in row["tasks"].values()))
        self.assertTrue(all(v["diff"] < 0 for v in table["grid"].values()))
        self.assertEqual(row, table["clocks"]["report"])
        self.assertFalse(row["consistent"])
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
            targets.main(["--out", "unused"])
