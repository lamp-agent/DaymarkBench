"""Portable attachments must come from the builders, never an arbitrary run directory."""

import io
import json
import unittest
import zlib
from contextlib import redirect_stderr
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import BadZipFile, ZipFile

from benchmarks import distribution as dist


class MaterialsTest(unittest.TestCase):
    def test_unreadable_input_exits_two_without_publishing(self):
        for error in (
            EOFError(),
            zlib.error("damaged stream"),
            BadZipFile("bad archive"),
            AttributeError("wrong shape"),
            IndexError("empty table"),
        ):
            with (
                self.subTest(error=error),
                TemporaryDirectory() as tmp,
                patch.object(dist, "_render", side_effect=error),
                redirect_stderr(io.StringIO()) as log,
            ):
                with self.assertRaises(SystemExit) as exc:
                    dist.main(["--out", str(Path(tmp) / "dist"), "--complete"])
                self.assertEqual(exc.exception.code, 2)
                self.assertIn(str(error) or type(error).__name__, log.getvalue())
                self.assertEqual([], list(Path(tmp).iterdir()))

    def test_malformed_index_stays_in_the_temporary_directory(self):
        def malformed(base, *, complete):
            path = self._example(base, complete=complete)
            (path / dist.INDEX).write_text(json.dumps(index), encoding="utf-8")
            return path

        for index in ([], {}, {"files": {}, "results": []}, {"files": {}, "results": {}}):
            with (
                self.subTest(index=index),
                TemporaryDirectory() as tmp,
                patch.object(dist, "_render", side_effect=malformed),
                redirect_stderr(io.StringIO()) as log,
            ):
                with self.assertRaises(SystemExit) as exc:
                    dist.main(["--out", str(Path(tmp) / "dist")])
                self.assertEqual(exc.exception.code, 2)
                self.assertIn("materials index", log.getvalue())
                self.assertEqual([], list(Path(tmp).iterdir()))

    def test_zip_has_no_platform_dates_or_local_parent(self):
        with TemporaryDirectory() as folder:
            target = Path(folder)
            root = target / "public"
            (root / "data").mkdir(parents=True)
            (root / "data" / "a.jsonl").write_bytes(b"123\n")
            (root / "README.md").write_bytes(b"start here")
            for filename in ("first.zip", "second.zip"):
                dst = target / filename
                dist._archive(root, dst)
                with ZipFile(dst) as archive:
                    self.assertEqual(["README.md", "data/a.jsonl"], archive.namelist())
                    self.assertEqual(archive.read("data/a.jsonl"), b"123\n")
                    self.assertTrue(all(i.date_time[0] == 1980 for i in archive.infolist()))
            self.assertEqual((target / "first.zip").read_bytes(), dst.read_bytes())

    @staticmethod
    def _example(base, *, complete):
        directory = base / "assets"
        directory.mkdir()
        index = {"full": complete, "files": {}, "results": {"rows": 1, "board_sha256": "a" * 64}}
        (directory / dist.INDEX).write_text(json.dumps(index), encoding="utf-8")
        (directory / dist.RESULTS).write_bytes(b"expected content")
        return directory

    def test_rejects_edits_extra_files_and_replacing_an_existing_directory(self):
        with (
            TemporaryDirectory() as folder,
            patch.object(dist, "_render", side_effect=self._example),
        ):
            result = Path(folder) / "nested" / "out"
            self.assertIs(dist.materials(result, complete=True)["full"], True)
            dist.materials(result, verify=True, complete=True)
            with self.assertRaisesRegex(ValueError, "new output"):
                dist.materials(result)
            with self.assertRaisesRegex(ValueError, "material differs"):
                dist.materials(result, verify=True)
            extra = result / "participant.json"
            extra.touch()
            with self.assertRaisesRegex(ValueError, "list differs"):
                dist.materials(result, verify=True, complete=True)
            extra.unlink()
            (result / dist.RESULTS).write_bytes(b"altered content!")
            with self.assertRaisesRegex(ValueError, dist.RESULTS):
                dist.materials(result, verify=True, complete=True)

    def test_failing_builder_does_not_publish(self):
        with (
            TemporaryDirectory() as folder,
            patch.object(dist, "_render", side_effect=ValueError("unavailable")),
        ):
            result = Path(folder) / "out"
            with self.assertRaisesRegex(ValueError, "unavailable"):
                dist.materials(result)
            self.assertEqual([], list(Path(folder).iterdir()))

    def test_only_regular_files(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)
            (path / "extra").mkdir()
            with self.assertRaisesRegex(ValueError, "ordinary"):
                dist.materials(path, verify=True)
