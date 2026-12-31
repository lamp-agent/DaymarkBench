"""Portable workflow files and the registered acquisition order, without a model."""

import gzip
import unittest
from collections import Counter
from itertools import groupby
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmarks.workflow_order import acquire, archive
from benchmarks.workflows import study
from daymark.live.runner import read_json


class OrderFiles(unittest.TestCase):
    def test_exact_rotation_and_unique_assignments(self):
        assignments = archive.SCHEDULE
        self.assertEqual(len(assignments), 120)
        self.assertEqual(len({r["name"] for r in assignments}), 120)
        self.assertEqual(assignments[0]["name"], "001-studio-701-langgraph-forward")
        self.assertEqual(assignments[-1]["name"], "120-pickup-704-openclaw-forward")
        orders = Counter()
        for _, rows in groupby(assignments, key=lambda r: (r["world"], r["seed"], r["runtime"])):
            order = tuple(r["layout"] for r in rows)
            self.assertCountEqual(order, acquire.LAYOUTS)
            orders[order] += 1
        self.assertEqual(len(orders), 6)
        self.assertCountEqual(orders.values(), [7, 7, 7, 7, 6, 6])
        for invalid in (True, 0, -1, 121):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                archive.selected(invalid)

    def test_native_pilot_survives_compact_encoding(self):
        # Check a real pilot with its original verifier. It cannot enter the order study.
        row = read_json(study.HERE / "records" / "langgraph.json")
        with TemporaryDirectory() as root:
            dest = Path(root) / "sample.json.gz"
            archive._compress(row, dest)
            archive._compress(row, dest)
            unpacked = archive._record(dest)
            self.assertEqual(study.verify(unpacked)["sha256"], row["sha256"])
            self.assertLess(dest.stat().st_size, len(archive._canonical(row)) // 2)
            with self.assertRaisesRegex(ValueError, "wrong assignment"):
                archive.read(dest, archive.selected(1))
            with self.assertRaisesRegex(ValueError, "existing archive differs"):
                archive._compress({"changed": 1}, dest)

    def test_foreign_or_incomplete_files(self):
        with TemporaryDirectory() as root:
            folder = Path(root)
            with self.assertRaisesRegex(ValueError, "missing or extra"):
                archive.summarize(folder)
            bad = folder / "bad.json.gz"
            for raw in [b'{"x":2,"x":1}\n', b'{"x": 1}', b" " * (archive.MAX_SIZE + 1)]:
                bad.write_bytes(gzip.compress(raw))
                with self.assertRaises(ValueError):
                    archive._record(bad)

    def test_acquisition_sources_and_layout_identity(self):
        self.assertEqual(acquire.sources(), read_json(acquire.HERE / "frozen.json"))
        job = archive.selected(1)
        stub = {
            "plan": {
                "runtime": job["runtime"],
                "layout": job["layout"],
                "design": {"worlds": [job["world"]], "seeds": [job["seed"]]},
            }
        }
        archive.check_assignment(stub, job)
        for number in (2, 3, 4, 16, 31):
            with self.subTest(number=number), self.assertRaises(ValueError):
                archive.check_assignment(stub, archive.selected(number))
