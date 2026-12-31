"""Exercise the index checks on a shard deliberately excluded from replay."""

import json
import unittest
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from benchmarks.coverage import study


class CoverageSmoke(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.directory = Path(scratch.name) / "catalog"
        panel = patch.multiple(study, WORLDS=("pickup",), SEEDS=2, WIDTH=1)
        panel.start()
        self.addCleanup(panel.stop)
        self.manifest = study.build(self.directory)
        self.rows = (self.directory / "paths.tsv").read_bytes().splitlines(keepends=True)

    def check(self, manifest, rows=None):
        if rows is not None:
            data = b"".join(rows)
            manifest["paths_sha256"] = sha256(data).hexdigest()
            manifest["shards"][1]["rows_sha256"] = sha256(b"".join(rows[17:])).hexdigest()
            (self.directory / "paths.tsv").write_bytes(data)
        (self.directory / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        return study.verify(self.directory, smoke=True)

    def test_matching_manifest_subtotals_cannot_override_index(self):
        for key in (
            "safe",
            "completed",
            "final",
            "contacts",
            "pairs",
            "pair_total",
            "paths",
            "openings",
            "decisions",
        ):
            with self.subTest(key=key):
                saved = deepcopy(self.manifest)
                saved["shards"][1]["counts"][key] += 1
                saved["by_world"]["pickup"][key] += 1
                saved["counts"][key] += 1
                with self.assertRaisesRegex(ValueError, f"pickup/50001: indexed {key}"):
                    self.check(saved)

    def test_rehashed_rows_require_canonical_fields_and_safe_deadlines(self):
        for field, value in (
            (1, b"0111"),
            (1, b"111x"),
            (2, b"2"),
            (3, b"2"),
            (3, b"01"),
            (4, b"z" * 64),
            (4, b"0" * 63),
            (4, b"0" * 64 + b"\textra"),
            (4, b"0" * 64 + b"\r"),
        ):
            with self.subTest(field=field, value=value):
                rows = self.rows.copy()
                parts = rows[17][:-1].split(b"\t")
                parts[field] = value
                rows[17] = b"\t".join(parts) + b"\n"
                with self.assertRaisesRegex(ValueError, "pickup/50001/0000:"):
                    self.check(deepcopy(self.manifest), rows)

    def test_profile_pairs_change_even_when_all_margin_counts_match(self):
        # Swap 0000 with 0011. Their two counterparts, 1000 and 1011, stay put.
        rows = self.rows.copy()
        a, b = (rows[i].split(b"\t") for i in (17, 20))
        a[1:3], b[1:3] = b[1:3], a[1:3]
        rows[17], rows[20] = b"\t".join(a), b"\t".join(b)
        with self.assertRaisesRegex(ValueError, "indexed pairs"):
            self.check(self.manifest, rows)

    def test_repeated_trace_cannot_support_distinct_observations(self):
        rows = self.rows.copy()
        rows[17] = rows[17].rsplit(b"\t", 1)[0] + b"\t" + rows[1].rsplit(b"\t", 1)[1]
        with self.assertRaisesRegex(ValueError, "inconsistent shard counts"):
            self.check(self.manifest, rows)

    def test_missing_or_impossible_replay_fields(self):
        for key, value in (
            ("proposals", 1),
            ("checks", 17),
            ("invalid", False),
            ("min_contacts", -1),
            ("ceiling", 0),
            ("corrections", None),
        ):
            with self.subTest(key=key):
                saved = deepcopy(self.manifest)
                counts = saved["shards"][1]["counts"]
                if value is None:
                    del counts[key]
                else:
                    counts[key] = value
                with self.assertRaisesRegex(ValueError, "inconsistent shard counts"):
                    self.check(saved)

    def test_unsampled_shards_also_require_a_well_formed_run_digest(self):
        self.manifest["shards"][1]["runs_sha256"] = "bad"
        with self.assertRaisesRegex(ValueError, "pickup/50001: invalid shard"):
            self.check(self.manifest)
