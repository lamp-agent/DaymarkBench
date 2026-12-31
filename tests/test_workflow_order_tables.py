"""Recalculate the flat files using scripted replies from a development opening."""

import csv
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmarks.workflow_order import acquire, analysis, archive, tables
from daymark.delegation import batch
from daymark.live.catalog import digest
from tests.test_workflow_order_analysis import _fixture


def _report():
    fixture = analysis.compare({k: _fixture(k) for k in analysis.ARMS})
    workflows = {}
    for name in acquire.RUNTIMES:
        panels = {
            (w, s): {**fixture, "runtime": name, "world": w, "seed": s} for w, s in acquire.OPENINGS
        }
        workflows[name] = analysis.aggregate(panels)
    return batch._signed(
        {
            "model": fixture["settings"]["model"],
            "protocol": "workflow-order-results-1",
            "assignments_sha256": digest(archive.SCHEDULE),
            "acquisitions": {a["name"] + ".json.gz": "fixture" for a in archive.SCHEDULE},
            "workflows": workflows,
        }
    )


class WorkflowOrderTables(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = _report()

    def test_contrast_and_review_boundaries_are_preserved(self):
        result = tables.project(self.report)
        self.assertEqual([len(result[k]) for k in tables.FILES], [45, 135, 135, 20, 640])
        total, sample = result["comparisons"][:2]
        self.assertEqual(total["world"], "all")
        self.assertEqual(total["forward_only"], sample["forward_only"] * 8)
        self.assertEqual(total["reverse_only"], 0)
        self.assertEqual(total["excess_months"], total["forward_reverse_flips"])
        self.assertEqual(total["forward_repeat_flips"], 0)
        self.assertTrue(all(r["rate_change"] == 0 for r in result["omissions"]))
        self.assertTrue(all(r["months"] == 96 for r in result["omissions"]))
        self.assertTrue(all(r["forward_repeat_action_day"] is None for r in result["branches"]))
        self.assertTrue(any(r["forward_reverse_action_day"] for r in result["branches"]))
        self.assertEqual(result["arms"][0]["output_tokens"], 8 * 256 * 2)

    def test_reject_different_totals_or_a_changed_branch_identity(self):
        bad = deepcopy(self.report)
        arm = bad["workflows"]["openclaw"]["arms"]["forward"]
        arm["contacts"] += 1
        with self.assertRaisesRegex(ValueError, "bad record digest"):
            tables.project(bad)
        del bad["sha256"]
        with self.assertRaisesRegex(ValueError, "workflow totals differ"):
            tables.project(batch._signed(bad))
        arm["contacts"] -= 1
        panel = bad["workflows"]["openclaw"]["openings"][0]
        panel["pairs"]["forward_repeat"]["paths"][0]["index"] = 2
        with self.assertRaisesRegex(ValueError, "misaligned branch"):
            tables.project(batch._signed(bad))

    def test_readable_portable_csv_and_reject_overwrite_or_edited_columns(self):
        with TemporaryDirectory() as tmp:
            dst = Path(tmp) / "tables"
            tables.export(self.report, dst)
            tables.export(self.report, dst, verify=True)
            path = dst / "branches.csv"
            with path.open(encoding="utf-8", newline="") as source:
                rows = list(csv.DictReader(source))
            self.assertEqual(len(rows), 640)
            self.assertEqual(rows[0]["forward_repeat_action_day"], "")
            with self.assertRaises(FileExistsError):
                tables.export(self.report, dst)
            path.write_bytes(path.read_bytes().replace(b"workflow,", b"other,", 1))
            with self.assertRaisesRegex(ValueError, "table differs"):
                tables.export(self.report, dst, verify=True)
            path.unlink()
            with self.assertRaisesRegex(ValueError, "table list"):
                tables.export(self.report, dst, verify=True)
