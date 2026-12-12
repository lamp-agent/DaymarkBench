"""Offline archive checks using fresh synthetic decisions and no model requests."""

import hashlib
import io
import json
import os
import unittest
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from benchmarks.forks.archive import main, pack, unpack, verify
from daymark.forks.catalog import VIEWS, prepare
from daymark.forks.model import create
from daymark.forks.runner import from_answers
from daymark.forks.runner import verify as verify_report
from daymark.live.catalog import digest
from daymark.live.runner import read_json, write_new


def _fixture(view="full", provider="ollama"):
    worlds, seeds = ["rooms", "inbox"], [3, 0]
    rows, _ = prepare(worlds, seeds, view)
    with patch.dict(
        os.environ, DAYMARK_PROVIDER=provider, DAYMARK_MODEL="test-" + provider, clear=True
    ):
        meta = create().metadata
    answers = []
    for i, row in enumerate(rows):
        answers.append(
            {
                "choice": row["observation"]["options"][(i // 2) % 4]["id"],
                "mode": "confirm" if i % 2 else "execute",
            }
        )
    answers[-1] = {"invalid": True}
    usage = {
        "requests": len(rows) + 1,
        "retries": 1,
        "input_tokens": 53,
        "output_tokens": 20,
        "truncated": 1,
        "missing_usage": 2,
    }
    return from_answers(worlds, seeds, view, "model", answers, meta, usage)


def _reseal(archive):
    del archive["archive_sha256"]
    archive["archive_sha256"] = digest(archive)
    return archive


class ArchiveTests(unittest.TestCase):
    def test_round_trip_all_codes_views_and_models(self):
        reports = [_fixture(view) for view in VIEWS] + [_fixture(provider="openai")]
        originals = deepcopy(reports)
        archive = pack(iter(reports))
        self.assertEqual(reports, originals)
        for run, source in zip(archive["runs"], originals, strict=True):
            self.assertEqual(run["answers"], "01234567" * 3 + "0123456x")
            self.assertNotIn("rows", run)
            encoded = json.dumps(source, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
            self.assertEqual(run["report_sha256"], hashlib.sha256(encoded.encode()).hexdigest())
        with patch("daymark.forks.runner.factory", side_effect=AssertionError("called policy")):
            rebuilt = verify(json.loads(json.dumps(archive)))
            self.assertEqual(rebuilt, originals)
            for report in rebuilt:
                self.assertEqual(verify_report(report), report)

    def test_reject_bad_sources_and_mixed_tasks(self):
        report = _fixture()
        with self.assertRaisesRegex(ValueError, "no reports"):
            pack([])
        with self.assertRaisesRegex(ValueError, "different Forks tasks"):
            other = from_answers(["rooms"], [3], "full", "first", [{}] * 8)
            pack([report, other])
        for field, value in (
            ("metrics", {}),
            ("digest", "wrong"),
            ("usage", dict(report["usage"], requests=32)),
            ("metadata", dict(report["metadata"], prompt_sha256="0" * 64)),
            ("metadata", dict(report["metadata"], secret="never archived")),
        ):
            with self.subTest(field=field), self.assertRaises(ValueError):
                pack([{**report, field: value}])
        report["rows"][0]["observation"]["history"] = []
        with self.assertRaises(ValueError):
            pack([report])

    def test_reject_changes_even_if_outer_checksum_is_recomputed(self):
        archive = pack([_fixture()])
        for field, value in (
            ("extra", "unknown"),
            ("schema", "new"),
            ("version", 1),
            ("digest", "a" * 64),
            ("worlds", ["inbox", "rooms"]),
            ("seeds", [True, 0]),
            ("runs", []),
        ):
            with self.subTest(field=field), self.assertRaises(ValueError):
                unpack(_reseal({**archive, field: value}))
        for field, value in (
            ("view", "reverse"),
            ("view", "../unsafe"),
            ("agent", "changed"),
            ("extra", True),
            ("answers", "8" * 32),
            ("answers", "０" * 32),
            ("answers", "x" * 31),
            ("answers", "x" * 32),
            ("usage", dict(archive["runs"][0]["usage"], retries=True)),
            ("metadata", dict(archive["runs"][0]["metadata"], model="new-model")),
            ("report_sha256", "a" * 64),
        ):
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                damaged = deepcopy(archive)
                damaged["runs"][0][field] = value
                unpack(_reseal(damaged))
        with self.assertRaisesRegex(ValueError, "archive checksum"):
            verify(dict(archive, archive_sha256="a" * 64))

    def test_cli_offline_and_exclusive_writes(self):
        with (
            TemporaryDirectory() as tmp,
            redirect_stdout(io.StringIO()),
            redirect_stderr(io.StringIO()),
        ):
            root = Path(tmp)
            archive = str(root / "archive.json")
            directory = root / "reports"
            sources = [_fixture(), _fixture("no-history")]
            paths = [str(root / f"source-{i}.json") for i in range(len(sources))]
            for path, report in zip(paths, sources, strict=True):
                write_new(path, report)
            save = ["pack", *paths, "--out", archive]
            load = ["unpack", archive, "--out", str(directory)]
            main(save)
            main(["verify", archive])
            main(load)
            for command in (save, load):
                with self.assertRaises(SystemExit) as exc:
                    main(command)
                self.assertEqual(exc.exception.code, 2)
            self.assertEqual(read_json(directory / "000-full.json"), sources[0])
            self.assertEqual(read_json(directory / "001-no-history.json"), sources[1])
            self.assertEqual(read_json(archive), pack(sources))
            bad = root / "bad.json"
            bad.write_text('{"schema":1,"schema":2}', encoding="utf-8")
            out = root / "bad-output"
            with self.assertRaises(SystemExit):
                main(["unpack", str(bad), "--out", str(out)])
            self.assertFalse(out.exists())
