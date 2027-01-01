"""A candidate can be checked against a local build without opening submitted ZIPs."""

import io
import unittest
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

from benchmarks.publication import rebuild as release


class RebuildTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / ".git").mkdir()
        self.downloads = self.root / "all"
        self.downloads.mkdir()
        self.build = self.root / "built"
        self.build.mkdir()
        self.files = {"DaymarkBench-Z.zip": b"source", "daymarkbench-A.whl": b"wheel"}
        for name, payload in self.files.items():
            (self.build / name).write_bytes(payload)
        self.write(self.files)

    def write(self, files):
        rows = []
        for name, payload in sorted(files.items()):
            (self.downloads / name).write_bytes(payload)
            rows.append(f"{sha256(payload).hexdigest()}  {name}\n")
        (self.downloads / release.CHECKSUMS).write_bytes("".join(rows).encode())

    def test_matches_local_build_not_just_downloaded_checksums(self):
        self.assertEqual(
            release._check(self.downloads, self.build),
            [*sorted(self.files), release.CHECKSUMS],
        )
        name = next(iter(self.files))
        for data in (b"sourc", b"source+", b"edited", b""):
            with self.subTest(data=data), self.assertRaisesRegex(ValueError, name):
                self.write({**self.files, name: data})
                release._check(self.downloads, self.build)

    def test_rejects_extra_missing_and_changed_file_lists(self):
        sums = self.downloads / release.CHECKSUMS
        sums.write_bytes(sums.read_bytes()[::-1])
        with self.assertRaisesRegex(ValueError, "checksum list"):
            release._check(self.downloads, self.build)
        self.write(self.files)
        extra = self.downloads / "extra"
        extra.mkdir()
        with self.assertRaisesRegex(ValueError, "only the release"):
            release._check(self.downloads, self.build)
        extra.rmdir()
        (self.downloads / next(iter(self.files))).unlink()
        with self.assertRaisesRegex(ValueError, "missing"):
            release._check(self.downloads, self.build)

    def test_compares_whole_files_and_the_optional_website(self):
        self.downloads = self.root / "with-reports"
        self.downloads.mkdir()
        pages = self.root / "website"
        pages.mkdir()
        (pages / ".git").mkdir()
        page = pages / "review" / "path.html"
        page.parent.mkdir()
        page.write_bytes(b"a" * 1048576 + b"b")
        (pages / ".nojekyll").touch()
        archive = io.BytesIO()
        with ZipFile(archive, "w") as site:
            site.writestr("review/path.html", page.read_bytes())
            site.writestr(".nojekyll", b"")
        source = "DaymarkBench-source.zip"
        self.write(
            {
                source: b"sources",
                release.wheel.WHEEL: b"wheel",
                release.distribution.RESULTS: archive.getvalue(),
            }
        )

        def bundle(folder):
            folder.mkdir()
            (folder / source).write_bytes(b"sources")

        def assets(folder, *, complete):
            self.assertTrue(complete)
            folder.mkdir()
            (folder / release.distribution.RESULTS).write_bytes(archive.getvalue())
            return {"results": {"rows": 95}}

        with (
            patch.object(release.bundle, "ROOT", self.root),
            patch.object(release.bundle, "release", side_effect=bundle),
            patch.object(release.distribution, "materials", side_effect=assets),
            patch.object(release.wheel, "build", return_value=b"wheel"),
            redirect_stdout(io.StringIO()) as log,
        ):
            args = [str(self.downloads), "--pages", str(pages)]
            release.main(args)
            self.assertIn("4 attachments and 95", log.getvalue())
            self.assertIn("2 files listed", log.getvalue())
            page.write_bytes(b"a" * 1048576 + b"c")
            with redirect_stderr(io.StringIO()) as error, self.assertRaises(SystemExit) as exc:
                release.main(args)
            self.assertEqual(exc.exception.code, 2)
            self.assertIn("path.html", error.getvalue())

    def test_no_source_build_before_required_inputs(self):
        with patch.object(release.wheel, "build") as builder:
            with (
                patch.object(release.bundle, "ROOT", self.build),
                self.assertRaisesRegex(ValueError, "Git checkout"),
            ):
                release.verify(self.downloads)
            (self.downloads / release.CHECKSUMS).unlink()
            with self.assertRaisesRegex(ValueError, "include"):
                release.verify(self.downloads)
            builder.assert_not_called()
