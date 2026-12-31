"""Fast checks for the catalog. The CLI's --verify replays the full panel."""

import io
import json
import unittest
from contextlib import redirect_stderr
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from benchmarks.coverage import __main__ as cli
from benchmarks.coverage import study
from daymark.delegation import runner
from daymark.live.catalog import digest
from daymark.live.runner import read_json


class TimelineCoverage(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.archive = Path(scratch.name) / "catalog"

    def tiny(self):
        for name, value in (("SEEDS", 2), ("WIDTH", 1)):
            setting = patch.object(study, name, value)
            setting.start()
            self.addCleanup(setting.stop)
        return study.build(self.archive)

    def test_published_index_and_first_shard_of_each_world(self):
        manifest = study.verify(smoke=True)
        counts = manifest["counts"]
        self.assertEqual(len(manifest["shards"]), 108)
        self.assertEqual(counts["openings"], 864)
        self.assertEqual(counts["paths"], 13824)
        self.assertEqual(counts["decisions"], 221184)
        self.assertEqual(counts["observation_sequences"], 13824)
        self.assertEqual(counts["deadline_and_grant_sequences"], 10368)
        self.assertEqual(counts["attribute_and_grant_sequences"], 10358)
        # Expanding from 320 to 432 seeds preserved every original path and run.
        prior = [
            [s["rows_sha256"], s["runs_sha256"]]
            for s in manifest["shards"]
            if s["seed_start"] < 50320
        ]
        self.assertEqual(len(prior), 80)
        self.assertEqual(
            digest(prior), "7b66b5bb6d6ea0f1e4168bb492a235380450b132b780ae2b1f1148fe325445db"
        )

    def test_build_replay_and_export(self):
        expected = self.tiny()
        self.assertEqual(expected["counts"]["paths"], 64)
        self.assertEqual(expected["counts"]["deadline_and_grant_sequences"], 48)
        with patch.object(study, "_opening", wraps=study._opening) as replay:
            self.assertEqual(study.verify(self.archive, smoke=True), expected)
            self.assertEqual(replay.call_count, 2)
            replay.reset_mock()
            self.assertEqual(study.verify(self.archive), expected)
            self.assertEqual(replay.call_count, 4)
        tape = self.archive / "month.json"
        study.export("studio", 50001, tape, directory=self.archive)
        episodes = runner.verify(read_json(tape))["episodes"]
        self.assertEqual(len(episodes), 16)
        self.assertTrue(all(len(e["steps"]) == 16 for e in episodes))
        with self.assertRaises(FileExistsError):
            study.build(self.archive)
        with self.assertRaises(FileExistsError):
            study.export("studio", 50001, tape, directory=self.archive)
        with self.assertRaisesRegex(ValueError, "unknown opening"):
            study.export("studio", 50002, tape, directory=self.archive)

    def test_rehashed_false_deadline_result_fails_replay(self):
        manifest = self.tiny()
        path = self.archive / "paths.tsv"
        rows = path.read_bytes().splitlines(keepends=True)
        fields = rows[1].split(b"\t")
        fields[1] = b"0000" if fields[1] != b"0000" else b"1111"
        rows[1] = b"\t".join(fields)
        path.write_bytes(b"".join(rows))
        manifest["shards"][0]["rows_sha256"] = sha256(b"".join(rows[1:17])).hexdigest()
        manifest["paths_sha256"] = sha256(path.read_bytes()).hexdigest()
        (self.archive / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "replay mismatch"):
            study.verify(self.archive)
        with self.assertRaisesRegex(ValueError, "opening differs"):
            study.export("pickup", 50000, self.archive / "month.json", directory=self.archive)

    def test_smoke_reads_the_end_of_the_index(self):
        self.tiny()
        path = self.archive / "paths.tsv"
        data = path.read_bytes()
        with path.open("ab") as f:
            f.write(b"extra\n")
        with self.assertRaisesRegex(ValueError, "extra path"):
            study.verify(self.archive, smoke=True)
        path.write_bytes(data[:-1])
        with self.assertRaisesRegex(ValueError, "studio/50001/1111"):
            study.verify(self.archive, smoke=True)

    def test_conflicting_modes_and_missing_output(self):
        for args in (["--smoke", "--verify"], ["--export", "pickup", "50000"]):
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
                cli.main(args)
            self.assertEqual(error.exception.code, 2)
