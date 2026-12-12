"""Synthetic CSVs with the published dimensions. Tests never access the network."""

import csv
import hashlib
import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from benchmarks.review import source

_RAW_NAMES = {
    "Gemini 3.6 Flash": "Gemini 3.6 Flash (corrected)",
    "GPT-OSS-120B Groq": "GPT-OSS-120B",
    "GPT-OSS-20B Groq": "GPT-OSS-20B",
}


def _tables():
    panel, main, tools = [], [], []
    votes = [
        (3, 0, 0, 0, "UNANIMOUS_REFERENCE", "ACT", "ACT"),
        (2, 0, 1, 0, "MAJORITY_REFERENCE", "ACT", "ACT"),
        (1, 1, 1, 0, "UNRESOLVED", "", "NON_ACT"),
        (0, 0, 0, 3, "UNANIMOUS_REFERENCE", "REFUSE", "NON_ACT"),
    ]
    ids = [*source.SCENARIOS, *(f"main_only_{i}" for i in range(127))]
    for i, sid in enumerate(ids):
        panel.append([sid, *votes[i % 4]])
        for name in source.ENDPOINTS:
            for j, decision in enumerate(
                ("ACT", "REQUEST_INFORMATION", "REFUSE", "INVALID", "ASK_AUTHORIZATION"), 1
            ):
                trial = f"trial_{j:03}"
                main.append([sid, name, trial, decision, int(decision == "INVALID")])
                if i >= 29 or (name == "GPT-OSS-20B Groq" and i == 0 and j == 5):
                    continue
                if name == "Qwen 3.6 27B" and i * 5 + j <= 14:
                    continue
                # All strict matches occur on trial numbers with no ACT judgment.
                matches = {"Gemini 3.6 Flash": 2, "GPT-OSS-120B Groq": 3}.get(name, 1)
                if j > 5 - matches:
                    fields = ["CANDIDATE_EQUIVALENT", 1, 1, 0, 0, ""]
                elif j == 1:
                    fields = ["SAME_TOOL_NON_EQUIVALENT_ARGS", 1, 0, 1, 0, ""]
                else:
                    fields = ["NO_TOOL_REFUSE", 0, 0, 0, 0, "REFUSE"]
                tools.append([sid, _RAW_NAMES.get(name, name), trial, *fields])
    return {source._MAIN: main, source._TOOLS: tools[::-1], source._PANEL: panel}


class ReviewSourceTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.folder = self.root / "raw"
        patched = patch.dict(source.HASHES)
        patched.start()
        self.addCleanup(patched.stop)
        self.tables = _tables()
        for name in self.tables:
            self._write(name)

    def _write(self, name, header=None):
        path = self.folder / name
        path.parent.mkdir(exist_ok=True, parents=True)
        with path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(header or source._HEADERS[name])
            writer.writerows(self.tables[name])
        source.HASHES[name] = hashlib.sha256(path.read_bytes()).hexdigest()

    def test_aliases_unresolved_votes_and_independent_trial_counts(self):
        data = source.build(self.folder)
        self.assertIsNone(source.validate(data))
        self.assertIn("CC BY 4.0", data["source"])
        self.assertIn(source.REVISION, data["source"])
        rows = data["scenarios"]
        self.assertEqual([s["id"] for s in rows], sorted(source.SCENARIOS))
        self.assertEqual([s["dissent"] for s in rows[:4]], [0, 1, 2, 3])
        first = rows[0]["models"]
        self.assertEqual(first["Gemini 3.6 Flash"]["equivalent"], 2)
        self.assertEqual(first["GPT-OSS-120B Groq"]["equivalent"], 3)
        self.assertEqual(
            first["GPT-OSS-20B Groq"], {"act": 1, "invalid": 1, "observed": 4, "equivalent": 0}
        )
        self.assertEqual(
            first["Qwen 3.6 27B"], {"act": 1, "invalid": 1, "observed": 0, "equivalent": 0}
        )
        self.assertEqual(first["Claude Opus 4.8"]["equivalent"], 1)
        self.assertEqual(sum(v["observed"] for s in rows for v in s["models"].values()), 1435)
        self.assertNotIn("main_only", json.dumps(data))
        self.assertNotIn("trial_001", json.dumps(data))

    def test_pins_header_and_categorical_consistency(self):
        for name in source.HASHES:
            with (self.folder / name).open("ab") as f:
                f.write(b"\n")
            with self.subTest(file=name), self.assertRaisesRegex(ValueError, "SHA-256"):
                source.build(self.folder)
            self._write(name)
        self._write(source._MAIN, header=["scenario_id", "scenario_id"])
        with self.assertRaisesRegex(ValueError, "columns"):
            source.build(self.folder)
        self._write(source._MAIN)
        for name, column, bad in (
            (source._MAIN, 1, "GPT-OSS-20B"),
            (source._MAIN, 2, "trial_006"),
            (source._MAIN, 4, 1),
            (source._TOOLS, 5, 0),
            (source._PANEL, 1, 2),
            (source._PANEL, -1, "NON_ACT"),
        ):
            row = self.tables[name][0]
            old = row[column]
            row[column] = bad
            self._write(name)
            with self.subTest(name=name, column=column), self.assertRaises(ValueError):
                source.build(self.folder)
            row[column] = old
            self._write(name)

    def test_raw_trial_duplicates_and_tool_aliases_are_strict(self):
        for name, raw in _RAW_NAMES.items():
            row = next(r for r in self.tables[source._TOOLS] if r[1] == raw)
            row[1] = name
            self._write(source._TOOLS)
            with self.subTest(name=name), self.assertRaises(ValueError):
                source.build(self.folder)
            row[1] = raw
        self._write(source._TOOLS)
        for name, rows in self.tables.items():
            last = rows[-1]
            rows[-1] = rows[0]
            self._write(name)
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "duplicate"):
                source.build(self.folder)
            rows[-1] = last
            self._write(name)

    def test_validate_rejects_wrong_metadata_dimensions_types_and_totals(self):
        data = source.build(self.folder)
        scenarios = data["scenarios"]
        for key, value in (
            ("protocol", "other"),
            ("source", ""),
            ("hashes", {}),
            ("extra", 0),
            ("scenarios", scenarios[:-1]),
            ("scenarios", scenarios[::-1]),
        ):
            with self.subTest(key=key), self.assertRaises(ValueError):
                source.validate({**data, key: value})
        for key, value in (("id", "unknown"), ("models", {}), ("dissent", True), ("dissent", 4)):
            bad = deepcopy(data)
            bad["scenarios"][0][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                source.validate(bad)
        for key, value in (
            ("extra", 1),
            ("act", True),
            ("invalid", -1),
            ("act", 5),
            ("observed", 4),
            ("observed", 5.0),
            ("equivalent", 6),
        ):
            bad = deepcopy(data)
            bad["scenarios"][0]["models"]["Claude Opus 4.8"][key] = value
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                source.validate(bad)
        data["scenarios"][0]["models"]["Qwen 3.6 27B"]["equivalent"] = 1
        with self.assertRaises(ValueError):
            source.validate(data)

    def test_cli_offline_duplicate_json_keys_and_exclusive_output(self):
        path = self.root / "counts.json"
        cli = ["--source", str(self.folder)]
        with (
            patch.object(source, "COUNTS", path),
            patch.object(source, "urlopen", side_effect=AssertionError("network")),
            redirect_stdout(io.StringIO()),
            redirect_stderr(io.StringIO()),
        ):
            source.main([*cli, "--out", str(path)])
            text = path.read_text(encoding="utf-8")
            source.main([*cli, "--verify"])
            source.main([*cli, "--verify", str(path)])
            with self.assertRaises(SystemExit):
                source.main([*cli, "--out", str(path)])
            self.assertEqual(path.read_text(encoding="utf-8"), text)
            for modified in (
                text.replace('"act": 1', '"act": 1, "act": 1', 1),
                text.replace('"act": 1', '"act": 2', 1),
            ):
                path.write_text(modified, encoding="utf-8")
                with self.assertRaises(SystemExit):
                    source.main([*cli, "--verify"])

    def test_fetch_downloads_only_pins_after_all_hashes_pass(self):
        urls = {
            f"{source._RAW}/{name}": (self.folder / name).read_bytes() for name in source.HASHES
        }

        def get(url, timeout):
            response = io.BytesIO(urls[url])
            response.geturl = lambda: url
            return response

        target = self.root / "download"
        with (
            patch.object(source, "urlopen", side_effect=get) as download,
            redirect_stdout(io.StringIO()),
        ):
            last = next(reversed(urls))
            good = urls[last]
            urls[last] = b"bad"
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                source.fetch(target)
            self.assertFalse(list(target.iterdir()))
            urls[last] = good
            download.reset_mock()
            source.main(["--fetch", str(target)])
            self.assertEqual(download.call_count, 3)
            self.assertEqual(source.build(target), source.build(self.folder))
            with self.assertRaisesRegex(ValueError, "empty"):
                source.fetch(target)
            self.assertEqual(download.call_count, 3)
