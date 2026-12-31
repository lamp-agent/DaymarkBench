"""Exercise service order only on a development opening and hand-built differences."""

import io
import json
import unittest
from contextlib import redirect_stdout
from copy import deepcopy
from itertools import permutations
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from benchmarks.journey import order
from daymark import journey
from daymark.live.catalog import digest


class ServiceOrder(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = order.study((0,))

    def test_full_permutation_set_and_default_matches_original_run(self):
        report = self.report
        self.assertEqual(set(report["schedules"]), {"".join(p) for p in permutations("PLAT")})
        self.assertEqual(report["paths_per_arm"], 4)
        self.assertEqual(report["decisions"], 24 * 8 * 208)
        self.assertIsNone(report["renewal_sha256"])
        for policy in order.AGENTS:
            original = journey.run(policy, seeds=[0], contacts=4)
            cell = report["schedules"]["PLAT"]
            expected = cell["records"][0][policy][-1]
            self.assertEqual(expected, digest(original["tapes"]))
            for key, value in cell["totals"][policy].items():
                self.assertEqual(value, original["summary"][key])
        for metric, endpoints in report["ranges"].items():
            deltas = [row["reserve_minus_shared"][metric] for row in report["schedules"].values()]
            self.assertEqual(endpoints, [min(deltas), max(deltas)])

    def test_move_review_and_hold_the_other_three_blocks_in_order(self):
        movements = self.report["twin_position"]
        self.assertEqual(len(movements), 6)
        schedules = self.report["schedules"]
        for row in movements:
            left, right = row["first"], row["last"]
            self.assertEqual(left[0], "T")
            self.assertEqual(right, left[1:] + "T")
            for key in order.METRICS:
                x, y = (schedules[k]["reserve_minus_shared"][key] for k in (left, right))
                self.assertEqual(row["first_minus_last"][key], x - y)
        with self.assertRaisesRegex(ValueError, "incomplete schedule set"):
            order._sensitivity({k: v for k, v in schedules.items() if k != "PLAT"})

    def test_four_sign_groups_include_zeros_and_both_directions(self):
        # Each opening has one of four patterns. The data include zero ties.
        rows = {}
        for i, code in enumerate(order.ORDERS):
            records = []
            for seed, diff in enumerate(((-1, 1), (1, 0), (0, -1), (0, 0))):
                a = [1] * (len(order.COLUMNS) - 1)
                b = a[:]
                b[order.COLUMNS.index("resolved")] += diff[i % 2]
                records.append({"seed": seed, "shared": a, "reserve": b})
            rows[code] = order._summary(code, records)
        self.assertEqual(
            order._sensitivity(rows)["opening_signs"],
            {
                "both": 1,
                "positive": 1,
                "negative": 1,
                "zero": 1,
            },
        )
        rows["PLAT"]["records"][0]["seed"] = 4
        with self.assertRaisesRegex(ValueError, "unmatched opening"):
            order._sensitivity(rows)

    def test_trace_matches_all_branch_digests_and_retains_local_schedules(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / "order.json"
            archive.write_text(json.dumps(self.report), encoding="utf-8")
            output = root / "path.json"
            with patch.object(order, "ARCHIVE", archive), redirect_stdout(io.StringIO()):
                order.main(["--trace", "TALP", "0", "1", "--out", str(output)])
            result = order._load(output)
            self.assertEqual((result["priority"], result["withdraw"]), ("time", True))
            for path in result["traces"].values():
                self.assertEqual(len(path), 208)
                ninth = [s["input"]["suite"] for s in path if s["input"]["day"] == 9]
                self.assertEqual(ninth, ["twin"] + ["proactive"] * 24 + ["lifelong", "personal"])
        bad = deepcopy(self.report)
        bad["schedules"]["TALP"]["records"][0]["reserve"][-1] = "a" * 64
        with self.assertRaisesRegex(ValueError, "replayed decisions"):
            order.trace(bad, "TALP", 0, 0)

    def test_reject_partial_panels_and_incorrect_identifiers(self):
        for seeds in ((), (0, 0), (True,), (4,), (9000,), order.robustness.SEEDS[::-1]):
            with self.assertRaisesRegex(ValueError, "expected the renewal panel"):
                order.study(seeds)
        for row in (("PPPP", 0, 0), ("PLAT", 0, -1), ("PLAT", 1, 0), ("PLAT", 0, True)):
            with self.assertRaisesRegex(ValueError, "choose a schedule"):
                order.trace(self.report, *row)
