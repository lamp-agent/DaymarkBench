"""Read a real release ZIP through the public Python API and an isolated SDK copy."""

import json
import subprocess
import sys
import unittest
from hashlib import sha256
from pathlib import Path
from shutil import copytree, ignore_patterns
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from benchmarks import dataset, distribution
from daymark.observations import describe, load


class PublicObservations(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scratch = TemporaryDirectory()
        cls.addClassCleanup(scratch.cleanup)
        cls.root = Path(scratch.name)
        cls.export = cls.root / "export"
        cls.manifest = dataset.export(cls.export)
        cls.download = cls.root / "download"
        cls.download.mkdir()
        cls.path = cls.download / distribution.PUBLIC
        distribution._archive(cls.export, cls.path)
        cls.digest = sha256(cls.path.read_bytes()).hexdigest()
        cls.client = cls.root / "client"
        copytree(
            Path(__file__).resolve().parents[1] / "daymark",
            cls.client / "daymark",
            ignore=ignore_patterns("__pycache__"),
        )

    def tearDown(self):
        self.assertEqual(list(self.download.iterdir()), [self.path])
        self.assertEqual(sha256(self.path.read_bytes()).hexdigest(), self.digest)
        self.assertEqual(list(self.client.iterdir()), [self.client / "daymark"])

    def cli(self, *args, path=None, code=0):
        python = [sys.executable, "-E", "-s", "-S", "-B", "-X", "utf8"]
        result = subprocess.run(
            [*python, "-m", "daymark", "observations", path or self.path, *args],
            cwd=self.client,
            capture_output=True,
            encoding="utf-8",
            timeout=20,
            check=False,
        )
        self.assertEqual(result.returncode, code, result.stderr)
        if code:
            self.assertTrue(result.stderr.strip())
            self.assertNotIn("Traceback", result.stderr)
        return result.stdout

    def test_all_rows_and_suite_filters_match_the_source_files(self):
        self.assertEqual(load(str(self.path)), load(self.path, split="validation"))
        for split, total in (("validation", 58), ("test", 116)):
            combined = []
            for file in sorted(self.export.glob(f"data/*/{split}.jsonl")):
                suite = file.parent.name
                with self.subTest(split=split, suite=suite):
                    expected = [
                        {
                            "example_id": row["example_id"],
                            "suite": suite,
                            "protocol": row["protocol"],
                            "split": split,
                            "context": json.loads(row["context_json"]),
                            "observation": json.loads(row["observation_json"]),
                        }
                        for row in map(json.loads, file.read_bytes().splitlines())
                    ]
                    self.assertEqual(load(self.path, split=split, suite=suite), expected)
                    combined.extend(expected)
            self.assertEqual(len(combined), total)
            self.assertEqual(load(self.path, split=split), combined)

    def test_summary_and_indexed_json_without_source_checkout_or_site_packages(self):
        info = describe(self.path)
        self.assertEqual(info["version"], "2.0.0rc1")
        self.assertEqual(info["total_rows"], 174)
        self.assertEqual(info["rows_per_split"], {"validation": 58, "test": 116})
        self.assertEqual(info["rows_per_suite"], self.manifest["rows_per_suite"])
        self.assertEqual(info["archive_sha256"], self.digest)
        self.assertEqual(json.loads(self.cli("--json")), info)
        self.assertEqual(info["data_sha256"], dataset.DATA_SHA256)
        summary = [line.split() for line in self.cli().splitlines()]
        self.assertIn(["Suite", "validation", "test"], summary)
        self.assertIn(["Total", "58", "116"], summary)
        self.assertEqual(json.loads(self.cli("--index", "0")), load(self.path)[0])
        sample = self.cli("--suite", "personal", "--split", "test", "--index", "19")
        self.assertEqual(json.loads(sample), load(self.path, split="test", suite="personal")[19])

    def test_reject_even_a_repacked_zip_with_identical_members(self):
        changed = self.root / distribution.PUBLIC
        changed.write_bytes(self.path.read_bytes())
        with ZipFile(changed, "a") as archive:
            archive.comment = b"repacked"
        for reader in (describe, load):
            with self.assertRaises(ValueError):
                reader(changed)
        self.cli(path=changed, code=2)

    def test_invalid_filters_and_out_of_range_indexes(self):
        for field, value in (("suite", "unknown"), ("split", "train")):
            with self.assertRaises(ValueError):
                load(self.path, **{field: value})
            self.cli("--" + field, value, "--index", "0", code=2)
        self.cli("--suite", "personal", code=2)
        self.cli("--split", "test", code=2)
        self.cli("--index", "-1", code=2)
        self.cli("--index", "58", code=2)
        self.cli("--index", "10", "--suite", "personal", code=2)
