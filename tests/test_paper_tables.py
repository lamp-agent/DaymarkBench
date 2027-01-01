"""Prove that a changed result, label or missing table fails the paper check."""

import csv
import io
import json
import unittest
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from paper import openings, tables


class ManuscriptTables(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.evidence = tables.tables()
        cls.text = tables.MANUSCRIPT.read_text("utf-8")

    def test_numbers_are_reconstructed_before_export(self):
        tables.compare(self.text, self.evidence)
        self.assertEqual((len(self.evidence), sum(len(t.rows) for t in self.evidence)), (13, 70))
        self.assertEqual(len({t.number for t in self.evidence}), len(self.evidence))
        with TemporaryDirectory() as tmp:
            folder = Path(tmp) / "recount"
            tables.export(folder, self.evidence)
            inventory = json.loads((folder / "sources.json").read_bytes())
            self.assertEqual(set(inventory), {t.number for t in self.evidence})
            for table in self.evidence:
                path = folder / f"table-{table.number}.csv"
                row = inventory[table.number]
                self.assertEqual(row["sha256"], sha256(path.read_bytes()).hexdigest())
                self.assertEqual(row["rows"], len(table.rows))
                with path.open(encoding="utf-8", newline="") as stream:
                    self.assertEqual(
                        list(map(tuple, csv.reader(stream))), [table.columns, *table.rows]
                    )
                for source, hexdigest in row["sources"].items():
                    self.assertEqual(
                        sha256((tables.HERE.parent / source).read_bytes()).hexdigest(), hexdigest
                    )
            with self.assertRaises(FileExistsError):
                tables.export(folder, self.evidence)

    def test_shared_baseline_is_one_row_per_opening_even_in_two_studies(self):
        base = tables.read("journey/robustness.json")
        orders = tables.read("journey/order.json")
        rows = list(csv.DictReader(io.StringIO(openings.export(base, orders).decode())))
        keys = {(int(r["weekly_limit"]), r["service_order"], int(r["seed"])) for r in rows}
        self.assertEqual(len(keys), len(rows))
        self.assertEqual(len(keys), 28 * 64)
        pair = [r for r in rows if r["weekly_limit"] == "4" and r["service_order"] == "PLAT"]
        self.assertEqual([int(r["seed"]) for r in pair], base["seeds"])
        self.assertEqual(sum(int(r["opportunities"]) for r in pair), 3012)
        for name, expected in {
            "met": 97,
            "passed": 101,
            "resolved": 96,
            "errors_left": 241,
        }.items():
            self.assertEqual(
                sum(int(r["reserve_" + name]) - int(r["shared_" + name]) for r in pair),
                expected,
            )
        # Keep the totals intact but misattribute contacts to another opening.
        i = base["run_columns"].index("contacts")
        first, second = base["panels"][0]["openings"][:2]
        first["shared"][i] += 1
        second["shared"][i] -= 1
        with self.assertRaisesRegex(ValueError, "different reference opening"):
            openings.export(base, orders)

    def test_paired_intervals_are_recomputed_from_openings(self):
        base = tables.read("journey/robustness.json")
        base["panels"][0]["outcomes"]["resolved"]["ci95"][0] += 0.001
        with self.assertRaisesRegex(ValueError, "interval differ"):
            openings.budgets(base)
        self.assertIsNone(openings.interval([1, 1, 1]))

    def test_changed_labels_signs_and_rounding_can_change_the_conclusion(self):
        for old, new in [
            ("| Current | 4 |", "| Planner | 4 |"),
            ("+241 |", "+240 |"),
            ("+97 |", "−97 |"),
            ("| +43 / +96 |", "| +96 / +43 |"),
            ("| F | T | R |", "| R | T | F |"),
            ("0.16800 |", "0.16799 |"),
            ("| A submitted | R submitted |", "| R submitted | A submitted |"),
            ("| 3,986 | 3,736 |", "| 3,736 | 3,986 |"),
        ]:
            with self.subTest(change=old):
                self.assertIn(old, self.text)
                with self.assertRaisesRegex(ValueError, "row"):
                    tables.compare(self.text.replace(old, new, 1), self.evidence)

    def test_no_table_can_disappear_or_reuse_a_caption(self):
        with self.assertRaisesRegex(ValueError, "duplicate table"):
            tables.compare(self.text.replace("*Table 2.", "*Table 1."), self.evidence)
        with self.assertRaisesRegex(ValueError, "inventory"):
            tables.compare(self.text, self.evidence[1:])
        with self.assertRaisesRegex(ValueError, "caption"):
            tables.extract("| example | value |\n| --- | --- |\n| a | 2 |")
