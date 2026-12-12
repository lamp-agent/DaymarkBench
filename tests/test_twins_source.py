"""Offline tests on invented pricing records. No survey download or DuckDB required."""

import csv
import hashlib
import io
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from benchmarks.twins import source


def _block(slots, *, earlier=False):
    """slot -> (toy product, cents, earlier yes/no, later yes/no)"""
    questions = [{"is_descriptive": True}]
    for i, (product, cents, a, b) in enumerate(slots, 1):
        yes = a if earlier else b
        questions.append(
            {
                "QuestionID": f"QID9_{i}",
                "QuestionText": (
                    f"Test category: toy. SKU category: {product}. "
                    f"Mock priced at: ${cents // 100}.{cents % 100:02}."
                ),
                "Options": ["Yes", "No"],
                "Answers": {
                    "SelectedByPosition": 1 if yes else 2,
                    "SelectedText": "Yes" if yes else "No",
                },
            }
        )
    return json.dumps([{"BlockName": "Test Price", "BlockType": "test", "Questions": questions}])


def _fixture():
    people = {
        99001: [("apple", 405, 1, 0), ("pear", 115, 0, 1)],
        99002: [("pear", 312, 1, 1), ("apple", 299, 0, 0)],
    }
    tables = {
        key: {
            pid: {n: slot[offset] for n, slot in enumerate(slots, 1)}
            for pid, slots in people.items()
        }
        for key, offset in [("earlier", 2), ("later", 3)]
    }
    for name in source.PREDICTIONS:
        tables[name] = {99001: {1: 0, 2: 1}, 99002: {1: 1, 2: None}}
    records = [(k, _block(v), _block(v, earlier=True)) for k, v in reversed(people.items())]
    return tables, records


class SourceTests(unittest.TestCase):
    def test_pinned_sources_and_excluded_mini_duplicate(self):
        files = source._manifest()
        self.assertEqual(len(files), 14)
        self.assertEqual(len(source.CHUNKS), 7)
        self.assertNotIn("mini.csv", source.PREDICTIONS.values())
        self.assertEqual(files["text_mini.csv"]["sha256"], files["mini.csv"]["sha256"])
        self.assertEqual(len({files[name]["sha256"] for name in source.PREDICTIONS.values()}), 4)
        with (
            TemporaryDirectory() as cache,
            patch.object(source, "urlopen", side_effect=AssertionError),
            self.assertRaisesRegex(ValueError, "missing"),
        ):
            source.load(Path(cache))

    def test_fetch_checks_bytes_before_caching_and_never_overwrites(self):
        data = b"synthetic bytes"
        files = {
            "example.csv": {"path": "examples/fake csv", "sha256": hashlib.sha256(data).hexdigest()}
        }
        with TemporaryDirectory() as folder, patch.object(source, "_manifest", return_value=files):
            cache = Path(folder)
            path = cache / "example.csv"
            for incoming in (b"wrong data", data):
                response = io.BytesIO(incoming)
                response.geturl = lambda: "https://example.invalid/download"
                with patch.object(source, "urlopen", return_value=response) as fetch:
                    if incoming != data:
                        with self.assertRaisesRegex(ValueError, "bad download"):
                            source._verify_files(cache, True)
                        self.assertFalse(path.exists())
                    else:
                        source._verify_files(cache, True)
                        self.assertEqual(path.read_bytes(), data)
                    self.assertIn(
                        f"/resolve/{source.REVISION}/examples/fake%20csv", fetch.call_args.args[0]
                    )
            path.write_bytes(b"changed")
            with (
                patch.object(source, "urlopen", side_effect=AssertionError),
                self.assertRaisesRegex(ValueError, "SHA-256"),
            ):
                source._verify_files(cache, True)

    def test_csv_maps_slots_by_header_and_keeps_blank_predictions_distinct(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "example.csv"
            rows = [
                ["2_Q295", "TWIN_ID", "unused", "1_Q295"],
                ["2 - toy", "TWIN_ID", "unused", "1 - toy"],
                ["2", "99001", "ignored", "1"],
                ["", "99002", "ignored", "2"],
            ]
            with path.open("w", encoding="utf-8-sig", newline="") as file:
                csv.writer(file).writerows(rows)
            with patch.object(source, "POSITIONS", range(1, 3)):
                self.assertEqual(
                    source._read_csv(path, prediction=True),
                    {99001: {1: 1, 2: 0}, 99002: {1: 0, 2: None}},
                )
                with self.assertRaisesRegex(ValueError, "missing human"):
                    source._read_csv(path)
                with path.open("a", encoding="utf-8", newline="") as file:
                    csv.writer(file).writerow(rows[2])
                with self.assertRaisesRegex(ValueError, "duplicate CSV"):
                    source._read_csv(path, prediction=True)

    def test_product_follows_description_across_reordered_slots_prices_and_people(self):
        with patch.object(source, "POSITIONS", range(1, 3)):
            rows = source._align(*_fixture())
        self.assertEqual(
            [(r["person"], r["product"], r["cents"], r["earlier"], r["later"]) for r in rows],
            [(1, 1, 405, 1, 0), (1, 2, 115, 0, 1), (2, 1, 299, 0, 0), (2, 2, 312, 1, 1)],
        )
        self.assertEqual(rows[2]["predictions"], dict.fromkeys(source.PREDICTIONS, None))
        self.assertEqual(rows[3]["predictions"], dict.fromkeys(source.PREDICTIONS, 1))
        self.assertEqual(
            set(rows[0]), {"person", "product", "cents", "earlier", "later", "predictions"}
        )

    def test_rejects_broken_matching_and_codebook_without_printing_answers(self):
        with patch.object(source, "POSITIONS", range(1, 3)):
            for old, new, reason in [
                ("3.12", "3.13", "renderings"),
                ("QID9_2", "QID9_1", "duplicate pricing"),
                ('"SelectedText": "Yes"', '"SelectedText": "No"', "inconsistent human"),
                ('"Yes", "No"', '"No", "Yes"', "renderings"),
            ]:
                tables, records = _fixture()
                pid, late, early = records[0]
                records[0] = (pid, late.replace(old, new), early)
                with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                    source._align(tables, records)
            tables, records = _fixture()
            with self.assertRaisesRegex(ValueError, "missing Parquet"):
                source._align(tables, records[:1])
            with self.assertRaisesRegex(ValueError, "duplicate Parquet"):
                source._align(tables, records + records)
            tables["earlier"][99001][1] = 0
            with self.assertRaisesRegex(ValueError, "answers differ"):
                source._align(tables, records)
            tables["later"].pop(99001)
            with self.assertRaisesRegex(ValueError, "CSV participants"):
                source._align(tables, records)
