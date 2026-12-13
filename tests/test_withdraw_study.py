import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from benchmarks.withdraw import study
from daymark.live.catalog import digest
from daymark.live.runner import read_json


class WithdrawStudyTests(unittest.TestCase):
    def setUp(self):
        self.report = read_json(study.RESULTS)

    def test_offline_replay_and_reference(self):
        with patch.object(study.source, "load", side_effect=AssertionError):
            result = study.verify(self.report)
        self.assertEqual(
            result["tests"]["half"],
            {"consistent_memory": False, "consistent_personal": True, "consistent_checks": True},
        )
        self.assertEqual(
            [result["tests"][k]["consistent_memory"] for k in ("zero", "full", "all")],
            [True, False, False],
        )
        pooled = result["summary"]["half"]["pooled"]
        self.assertEqual([r["n"] for r in [pooled["rounds"][s] for s in "234"]], [601, 550, 533])
        primary = pooled["rounds"]["4"]
        self.assertEqual(
            [primary[k] for k in ("population", "absent", "empty", "items", "misses")],
            [839, 144, 162, 1314, 972],
        )
        self.assertAlmostEqual(primary["delta"], 0.0007039954, places=9)
        self.assertLess(primary["balanced"], 0)
        self.assertLess(primary["min_drop"], 0)
        match = pooled["strict"]
        self.assertEqual([match[k] for k in ("n", "groups", "pairs")], [319, 85, 805])
        self.assertAlmostEqual(match["delta"], 0.0202718731, places=9)
        self.assertAlmostEqual(match["hits"] - match["uniform"], 2.5714015152, places=9)

    def test_reject_even_with_new_digest(self):
        for key in ("tests", "summary", "revision", "arithmetic", "files"):
            with self.subTest(key=key):
                r = deepcopy(self.report)
                if key == "tests":
                    r[key]["half"]["consistent_memory"] = True
                if key == "summary":
                    r[key]["half"]["pooled"]["strict"]["hits"] = 70
                if key == "revision":
                    r[key] = "other"
                if key == "arithmetic":
                    r[key]["zero"]["pooled"]["rounds"]["3"]["extra"] = 1
                if key == "files":
                    r[key].clear()
                del r["sha256"]
                r["sha256"] = digest(r)
                with self.assertRaises(ValueError):
                    study.verify(r)

    def test_threshold_eligibility_and_missing_arm(self):
        for key in ("classes", "misses", "cold"):
            arithmetic = deepcopy(self.report["arithmetic"])
            row = arithmetic["zero"]["pooled"]["rounds"]["4"]
            row[key] = arithmetic["half"]["pooled"]["rounds"]["4"][key] + 1
            with self.assertRaises(ValueError):
                study.build(arithmetic)
        with self.assertRaises(ValueError):
            study.build({})

    def test_offline_cli_never_loads_raw_and_no_overwrite(self):
        with (
            TemporaryDirectory() as tmp,
            patch.object(study.source, "load", side_effect=AssertionError),
            patch("builtins.print"),
            patch("sys.stderr"),
        ):
            study.main(["--verify"])
            out = Path(tmp, "record.json")
            with self.assertRaises(SystemExit):
                study.main(["--out", str(out)])
            self.assertFalse(out.exists())
            out.write_text("kept", encoding="utf8")
            with self.assertRaises(SystemExit):
                study.main(["--fetch", "--out", str(out)])
            self.assertEqual(out.read_text(encoding="utf8"), "kept")
