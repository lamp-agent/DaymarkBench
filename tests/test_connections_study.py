"""Independent arithmetic and failure checks for the development-only connection panel."""

import unittest
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from unittest.mock import patch

from benchmarks.connections import study
from daymark.live.catalog import digest
from daymark.live.runner import read_json, write_new
from daymark.proactive import connection


class PairedTripStudy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.progress = []
        cls.report = study.study(
            development=True, progress=lambda i, n: cls.progress.append((i, n))
        )

    def test_whole_opening_estimand_and_cluster_bootstrap(self):
        r = self.report
        self.assertEqual(r["panel"], "development")
        self.assertEqual([x["seed"] for x in r["openings"]], [0, 1, 2, 3])
        self.assertEqual(self.progress, [(i, 4) for i in range(1, 5)])
        self.assertEqual(tuple(study.SEEDS), tuple(range(47000, 47064)))
        high = r["summary"]["primary_slack_minus_early"]["safe_rate"]
        # Only opening 1 saves two unaffected contacts under a revised venue.
        self.assertEqual(high["difference"], 0.25 * 2 / 4 / 4)
        self.assertEqual(high["largest_gain_removed"], {"seed": 1, "difference": 0})
        self.assertEqual(high["decision"], "inconclusive")
        self.assertEqual((high["positive"], high["zero"], high["negative"]), (1, 3, 0))
        rng = Random(2718)
        means = sorted(sum(int(rng.random() * 4) == 1 for _ in range(4)) / 32 for _ in range(4000))
        bounds = []
        for q in (0.025, 0.975):
            idx = q * (len(means) - 1)
            lo = int(idx)
            bounds.append(round(means[lo] * (1 - idx + lo) + means[lo + 1] * (idx - lo), 6))
        self.assertEqual(high["ci95"], bounds)
        self.assertIsNone(study._interval([0, 0, 0, 0]))

    def test_changing_revision_mix_preserves_denominators_and_keeps_every_opening(self):
        s = self.report["summary"]
        self.assertEqual(sum(r["openings"] for r in s["first_activity"].values()), 4)
        self.assertEqual(set(s["first_activity"]), {"work", "break", "meeting"})
        self.assertEqual(set(s["timing"]), {"0", "10", "25", "50", "100"})
        for agent in study.ARMS:
            stable = s["timing"]["0"][agent]["expected_counts"]
            revised = s["timing"]["100"][agent]["expected_counts"]
            weighted = s["timing"]["25"][agent]["expected_counts"]
            for key in self.report["fields"]:
                self.assertEqual(weighted[key], 0.75 * stable[key] + 0.25 * revised[key])
            self.assertEqual(weighted["paths"], 16)
            self.assertEqual(weighted["opportunities"], 8)
            self.assertEqual(weighted["no_need"], 8)
            self.assertEqual(weighted["checks"], 32)
            self.assertEqual(weighted["resolved"] + weighted["missed"], 8)
            self.assertEqual(weighted["safe"], weighted["resolved"] + 8 - weighted["false_alerts"])
        clean = s["clean"]
        self.assertEqual(clean["both"]["counts"]["contacts"], 6)
        for view in ("calendar", "rail"):
            self.assertEqual(clean[view]["counts"]["contacts"], 6)
            self.assertEqual(clean[view]["counts"]["false_alerts"], 3)
        self.assertIsNone(study._slice([])["policies"])

    def test_original_receipt_and_schedule_recomputed_independently(self):
        base = study.opening(1)
        row = connection.run("early", seeds=[1])["tapes"][0]
        self.assertIsNotNone(study._audit_trip(base, row, "early"))
        bad = deepcopy(row)
        bad["outcome"]["actual"]["state"]["fare_charged"] = 0
        with self.assertRaisesRegex(ValueError, "settlement"):
            study._audit_trip(base, bad, "early")
        bad = deepcopy(row)
        bad["actions"][8] = {"op": "wait"}
        with self.assertRaisesRegex(ValueError, "timing rule"):
            study._audit_trip(base, bad, "early")

    def test_broken_assignment_stops_instead_of_skipping_an_opening(self):
        with (
            patch.object(study, "_opening", side_effect=ValueError("missing ticket")) as call,
            self.assertRaisesRegex(ValueError, "opening 0: missing ticket"),
        ):
            study.study(development=True)
        call.assert_called_once_with(0)

    def test_archive_rebuild_uses_the_requested_design(self):
        with TemporaryDirectory() as folder, redirect_stdout(StringIO()):
            path = Path(folder) / "dev.json"
            write_new(path, self.report)
            study.main(["--development", "--verify", str(path)])
            with patch.object(study, "study") as regenerate:
                with self.assertRaisesRegex(ValueError, "wrong panel"):
                    study.verify(path)
                regenerate.assert_not_called()
                with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                    study.main(["--development", "--out", str(path)])
                regenerate.assert_not_called()
            edited = read_json(path)
            edited["openings"][0]["runs_sha256"]["early"] = "modified"
            edited["sha256"] = digest({k: v for k, v in edited.items() if k != "sha256"})
            alternate = Path(folder) / "bad.json"
            write_new(alternate, edited)
            with patch.object(study, "study", return_value=self.report) as regenerate:
                with self.assertRaisesRegex(ValueError, "study differs"):
                    study.verify(alternate, development=True)
                regenerate.assert_called_once_with(development=True, progress=None)


if __name__ == "__main__":
    unittest.main()
