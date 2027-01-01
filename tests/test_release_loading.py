"""Run the release instructions in an empty download directory using only Python."""

import json
import re
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from benchmarks import dataset, distribution

DOCS = Path(dataset.__file__).parent
BASE = f"https://github.com/lamp-agent/DaymarkBench/releases/download/v{dataset.VERSION}"


def snippets(document):
    return re.findall(r"^```python\n(.*?)^```$", document, flags=re.MULTILINE | re.DOTALL)


def run_python(directory, code):
    return subprocess.run(
        [sys.executable, "-I", "-S", "-B", "-c", code],
        cwd=directory,
        capture_output=True,
        check=False,
        encoding="utf-8",
        timeout=30,
    )


class ReleaseLoading(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scratch = TemporaryDirectory()
        cls.addClassCleanup(scratch.cleanup)
        cls.directory = Path(scratch.name)
        cls.download = cls.directory / "download"
        cls.download.mkdir()
        cls.export = cls.directory / "export"
        dataset.export(cls.export)
        dataset.verify(cls.export)
        distribution._archive(cls.export, cls.download / distribution.PUBLIC)
        cls.card = (cls.export / "README.md").read_text(encoding="utf-8")

    def test_both_guides_and_the_distributed_card_read_both_splits_in_place(self):
        documents = {
            name: (DOCS / name).read_text(encoding="utf-8")
            for name in ("README.md", "README.zh-CN.md")
        }
        documents["bundled README.md"] = self.card
        expected = {
            split: [
                json.loads(line)
                for path in sorted(self.export.glob(f"data/*/{split}.jsonl"))
                for line in path.read_bytes().splitlines()
            ]
            for split in ("validation", "test")
        }
        self.assertEqual([len(group) for group in expected.values()], [58, 116])
        for name, document in documents.items():
            with self.subTest(document=name):
                self.assertIn(f"]({BASE}/{distribution.PUBLIC})", document)
                self.assertIn(f"]({BASE}/DaymarkBench-{dataset.VERSION}-SHA256SUMS.txt)", document)
                example = snippets(document)[0]
                run = run_python(self.download, example + "\nprint(json.dumps(rows))")
                self.assertEqual(run.returncode, 0, run.stderr)
                summary, payload = run.stdout.splitlines()
                self.assertEqual(summary, "{'validation': 58, 'test': 116}")
                self.assertEqual(json.loads(payload), expected)
                self.assertEqual(
                    list(self.download.iterdir()), [self.download / distribution.PUBLIC]
                )

    def test_rejects_a_different_release_before_reading_data(self):
        other = self.directory / "other"
        other.mkdir()
        with ZipFile(other / distribution.PUBLIC, "x") as archive:
            archive.writestr("manifest.json", json.dumps({"version": "1.9.0"}))
        run = run_python(other, snippets(self.card)[0])
        self.assertNotEqual(run.returncode, 0)
        self.assertIn(f"Expected DaymarkBench {dataset.VERSION}", run.stderr)

    def test_extracted_json_lines_and_manifest_examples(self):
        for example in snippets(self.card)[1:]:
            if "from datasets import" in example:
                continue
            run = run_python(self.export, example)
            self.assertEqual(run.returncode, 0, run.stderr)
