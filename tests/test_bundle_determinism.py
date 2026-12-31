"""Rebuild a tiny local release under different clocks and checkout settings."""

import os
import shutil
import subprocess
import unittest
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZIP_STORED, ZipFile

from benchmarks import bundle

DATE = "2025-12-31T23:58:45+0000"
REPORT = ("sample.html", b"<html>Sample</html>\n")


def _environment():
    # A test inside another checkout must never use its index, work tree or hooks.
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(
        GIT_CONFIG_NOSYSTEM="1",
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_ATTR_NOSYSTEM="1",
        GIT_DEFAULT_HASH="sha1",
    )
    for role in ("AUTHOR", "COMMITTER"):
        env[f"GIT_{role}_NAME"] = "Fixture"
        env[f"GIT_{role}_EMAIL"] = "fixture@example.org"
        env[f"GIT_{role}_DATE"] = DATE
    return env


def _fixture(repo):
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=repo).strip()

    repo.mkdir()
    git("init", "-q")
    git("config", "core.filemode", "false")
    git("config", "core.symlinks", "false")
    files = {
        ".gitattributes": (
            b"* text=auto eol=lf\n*.bin -text\nhidden export-ignore\n"
            b"revision export-subst\nwindows.txt text eol=crlf\n"
        ),
        "hidden": b"excluded by Git\n",
        "revision": b"$Format:%H$\n",
        "windows.txt": b"explicit line ending\r\n",
        "run.sh": b"#!/bin/sh\n",
        "alias": b"run.sh",
        "data/样例.bin": b"binary\x00payload\r\n",
    }
    for name, content in files.items():
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    git("add", ".")
    git("update-index", "--chmod=+x", "run.sh")
    # Write a Git link without requiring OS-level symlink permissions.
    target = git("hash-object", "alias").decode()
    git("update-index", "--cacheinfo", f"120000,{target},alias")
    commit = git("commit-tree", git("write-tree").decode(), "-m", "Fixture")
    git("update-ref", "HEAD", commit.decode())
    (repo / "untracked").write_bytes(b"local")
    return commit


class BundleDeterminism(unittest.TestCase):
    @unittest.skipUnless(shutil.which("git"), "building a source release requires Git")
    def test_cross_timezone_rebuild_preserves_git_export(self):
        with TemporaryDirectory() as tmp, patch.dict(os.environ, _environment(), clear=True):
            root = Path(tmp)
            repo = root / "repo"
            commit = _fixture(repo)
            first = root / "first"
            second = root / "second"
            with (
                patch.object(bundle, "ROOT", repo),
                patch.object(bundle, "NAME", "Sample"),
                patch.object(bundle, "reports", return_value=[REPORT]),
                patch("builtins.print"),
            ):
                for directory, zone, crlf in ((first, "UTC-8", "true"), (second, "EST5", "false")):
                    os.environ["TZ"] = zone
                    subprocess.check_call(["git", "config", "core.autocrlf", crlf], cwd=repo)
                    bundle.release(directory)
                    self.assertEqual((directory / REPORT[0]).read_bytes(), REPORT[1])

            filename = "Sample.zip"
            content = (first / filename).read_bytes()
            self.assertEqual(content, (second / filename).read_bytes())
            # A common reference catches differences between operating systems
            # even when each machine can reproduce its own output.
            self.assertEqual(
                sha256(content).hexdigest(),
                "ff714e8a758dc03b722dd941451c71c19cfaa95be403bc4ef46276f659b7a51a",
            )
            with ZipFile(first / filename) as archive:
                self.assertEqual(archive.comment, commit)
                self.assertNotIn("Sample/hidden", archive.namelist())
                self.assertNotIn("Sample/untracked", archive.namelist())
                self.assertIn("Sample/.gitattributes", archive.namelist())
                self.assertEqual(archive.read("Sample/revision"), commit + b"\n")
                self.assertEqual(archive.read("Sample/windows.txt"), b"explicit line ending\r\n")
                self.assertEqual(archive.read("Sample/data/样例.bin"), b"binary\x00payload\r\n")
                self.assertEqual(archive.read("Sample/alias"), b"run.sh")
                self.assertEqual(archive.read("Sample/reports/sample.html"), REPORT[1])
                for entry in archive.infolist():
                    self.assertEqual(entry.date_time, (2025, 12, 31, 23, 58, 44))
                    self.assertEqual(entry.create_system, 3)
                    self.assertEqual(entry.compress_type, ZIP_STORED)
                    self.assertEqual(entry.extra, b"")
                    mode = {"Sample/run.sh": 0o100755, "Sample/alias": 0o120777}.get(
                        entry.filename, 0o40755 if entry.is_dir() else 0o100644
                    )
                    self.assertEqual(entry.external_attr >> 16, mode)

    def test_invalid_name_is_never_silently_shortened(self):
        with self.assertRaisesRegex(ValueError, "invalid archive path"):
            bundle._entry("report\x00.html", (2025, 1, 1, 0, 0, 0))
