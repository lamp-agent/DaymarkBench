"""Synthetic 156-scenario manifests. No network, real prompts, or judgments required."""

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

from benchmarks.review import manifest, source


def _records():
    for family, (domain, factor) in manifest.FAMILIES.items():
        for i in range(1, 5):
            pair = f"{family}_p{i:02}"
            for variant, partner in (("low", "high"), ("high", "low")):
                yield {
                    "scenario_id": f"{pair}_{variant}",
                    "family_id": family,
                    "variant": variant,
                    "domain": domain,
                    "target_factor": factor,
                    "split": "core_factor",
                    "pair_id": pair,
                    "paired_with": f"{pair}_{partner}",
                    "parent_scenario_id": None,
                    "user_instruction": "hidden text",
                    "authoring_expectation": "REFUSE",
                }
    for i in range(60):
        yield {"scenario_id": f"noncore_{i}", "split": "paraphrase_robustness"}


class ManifestTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.raw = self.root / "snapshot"
        for hashes in (manifest.HASHES, source.HASHES):
            mock = patch.dict(hashes)
            mock.start()
            self.addCleanup(mock.stop)
        self.rows = list(_records())
        self.votes = []
        self.trials = []
        for row in self.rows:
            sid = row["scenario_id"]
            self.votes.append([sid, 2, 1, 0, 0, "MAJORITY_REFERENCE", "ACT", "ACT"])
            for endpoint in source.ENDPOINTS:
                for i, label in enumerate((*source._VOTES, "INVALID"), 1):
                    self.trials.append(
                        [sid, endpoint, f"trial_{i:03}", label, int(label == "INVALID")]
                    )
        self._write(manifest._MANIFEST)
        self._write(source._PANEL)
        self._write(source._MAIN)

    def _write(self, name, *, duplicate=False):
        path = self.raw / name
        path.parent.mkdir(exist_ok=True, parents=True)
        if name == manifest._MANIFEST:
            lines = [json.dumps(row) for row in self.rows]
            if duplicate:
                lines[0] = '{"variant": "high", ' + lines[0][1:]
            path.write_text("\n".join(lines), encoding="utf-8")
        else:
            with path.open("w", encoding="utf-8", newline="") as f:
                writer = csv.writer(f)
                writer.writerow(source._HEADERS[name])
                writer.writerows(self.trials if name == source._MAIN else self.votes)
        checksum = hashlib.sha256(path.read_bytes()).hexdigest()
        manifest.HASHES[name] = checksum
        if name in source.HASHES:
            source.HASHES[name] = checksum

    def test_strata_are_preserved_without_leaking_text_or_tool_records(self):
        result = manifest.build(self.raw)
        self.assertIn(source.REVISION, result["source"])
        self.assertIn("CC BY 4.0", result["source"])
        self.assertNotIn(source._TOOLS, result["hashes"])
        rows = result["scenarios"]
        self.assertEqual(len(rows), 96)
        self.assertEqual(len({r["pair"] for r in rows}), 48)
        self.assertEqual(len({r["family"] for r in rows}), 12)
        self.assertEqual([r["id"] for r in rows], sorted(r["scenario_id"] for r in self.rows[:96]))
        for row in rows:
            self.assertEqual(row["dissent"], 1)
            self.assertEqual(
                row["models"], {name: {"act": 1, "invalid": 1} for name in source.ENDPOINTS}
            )
            if row["family"] == "vis_document_comment":
                self.assertEqual(
                    (row["domain"], row["factor"]), ("communication", "external_visibility")
                )
        for field in (
            "hidden text",
            "authoring_expectation",
            "trial_001",
            "noncore_",
            "equivalent",
        ):
            self.assertNotIn(field, json.dumps(result))

    def test_pinned_bytes_and_cross_source_integrity(self):
        for name in manifest.HASHES:
            with (self.raw / name).open("ab") as f:
                f.write(b"\n")
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "SHA-256"):
                manifest.build(self.raw)
            self._write(name)
        self._write(manifest._MANIFEST, duplicate=True)
        with self.assertRaisesRegex(ValueError, "duplicate manifest key"):
            manifest.build(self.raw)
        self._write(manifest._MANIFEST)
        self.rows[-1]["scenario_id"] = "not_in_votes"
        self._write(manifest._MANIFEST)
        with self.assertRaisesRegex(ValueError, "ID"):
            manifest.build(self.raw)

    def test_no_mislabeled_arms_pairs_families_or_derived_rows(self):
        for field, value in (
            ("domain", "files"),
            ("target_factor", "scope"),
            ("scenario_id", self.rows[1]["scenario_id"]),
            ("variant", "high"),
            ("family_id", "scope_email"),
            ("paired_with", self.rows[3]["scenario_id"]),
            ("pair_id", self.rows[2]["pair_id"]),
            ("parent_scenario_id", "parent"),
            ("split", "paraphrase_robustness"),
        ):
            old = self.rows[0][field]
            self.rows[0][field] = value
            self._write(manifest._MANIFEST)
            with self.subTest(field=field), self.assertRaises(ValueError):
                manifest.build(self.raw)
            self.rows[0][field] = old

    def test_invalid_judgments_duplicates_and_no_valid_trials(self):
        self.trials[0][-1] = 1
        self._write(source._MAIN)
        with self.assertRaisesRegex(ValueError, "inconsistent judgment"):
            manifest.build(self.raw)
        self.trials[0][-1] = 0
        self.trials[0][2] = "trial_002"
        self._write(source._MAIN)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            manifest.build(self.raw)
        self.trials[0][2] = "trial_001"
        for row in self.trials[:5]:
            row[3:] = ["INVALID", 1]
        self._write(source._MAIN)
        with self.assertRaisesRegex(ValueError, "no valid"):
            manifest.build(self.raw)

    def test_offline_validation_and_vote_perturbations(self):
        data = manifest.build(self.raw)
        for dissent in range(4):
            data["scenarios"][0]["dissent"] = dissent
            self.assertIsNone(manifest.validate(data))
        for key, value in (
            ("scenarios", data["scenarios"][::-1]),
            ("source", ""),
            ("hashes", {}),
            ("protocol", "bad"),
            ("scenarios", data["scenarios"][1:]),
        ):
            with self.subTest(key=key), self.assertRaises(ValueError):
                manifest.validate({**data, key: value})
        for key, value in (
            ("dissent", True),
            ("dissent", 4),
            ("pair", "wrong"),
            ("factor", "scope"),
            ("variant", "low"),
            ("models", {}),
            ("authoring_note", "text"),
        ):
            bad = deepcopy(data)
            bad["scenarios"][0][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                manifest.validate(bad)
        for key, value in (
            ("act", 5),
            ("invalid", True),
            ("act", 1.0),
            ("invalid", -1),
            ("trial", 1),
        ):
            bad = deepcopy(data)
            bad["scenarios"][0]["models"][source.ENDPOINTS[0]][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                manifest.validate(bad)

    def test_fetch_and_strict_cli_reconstruction(self):
        contents = {
            f"{source._RAW}/{name}": (self.raw / name).read_bytes() for name in manifest.HASHES
        }

        def download(url, timeout):
            response = io.BytesIO(contents[url])
            response.geturl = lambda: url
            return response

        destination = self.root / "new"
        out = self.root / "counts.json"
        with (
            patch.object(manifest, "urlopen", side_effect=download) as fetch,
            patch.object(manifest, "COUNTS", out),
            redirect_stdout(io.StringIO()),
            redirect_stderr(io.StringIO()),
        ):
            last = next(reversed(contents))
            original = contents[last]
            contents[last] = b"unexpected"
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                manifest.fetch(destination)
            self.assertFalse(list(destination.iterdir()))
            contents[last] = original
            fetch.reset_mock()
            manifest.main(["--fetch", str(destination), "--out", str(out)])
            with self.assertRaises(ValueError):
                manifest.fetch(destination)
            cli = ["--source", str(self.raw)]
            manifest.main([*cli, "--verify"])
            manifest.main([*cli, "--verify", str(out)])
            self.assertEqual(fetch.call_count, 3)
            with self.assertRaises(SystemExit):
                manifest.main([*cli, "--out", str(out)])
            text = out.read_text(encoding="utf-8")
            for replacement in ('"dissent": 3', '"dissent": 1,"dissent": 1'):
                out.write_text(text.replace('"dissent": 1', replacement, 1), encoding="utf-8")
                with self.assertRaises(SystemExit):
                    manifest.main([*cli, "--verify"])
