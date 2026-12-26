"""Check release labels and portable report reconstruction."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from benchmarks import bundle
from daymark import __version__


class BundleTests(unittest.TestCase):
    def test_version_and_citation(self):
        for name, prefix in (("CITATION.cff", "version: "), ("pyproject.toml", "version = ")):
            text = (bundle.ROOT / name).read_text(encoding="utf-8")
            self.assertIn(f'{prefix}"{__version__}"', text.splitlines())

    def test_reports_are_reconstructed(self):
        with TemporaryDirectory() as tmp, patch("builtins.print"):
            dest = Path(tmp)
            artifacts = dict(bundle.reports())
            self.assertEqual(len(artifacts), 6)
            self.assertIn(f"DaymarkBench-Delegation-{__version__}.html", artifacts)
            for name, content in artifacts.items():
                self.assertTrue(name.endswith(f"-{__version__}.html"))
                self.assertIn(b"<html", content)
                (dest / name).write_bytes(content)
            bundle.verify(dest)
            (dest / next(iter(artifacts))).write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "report differs"):
                bundle.verify(dest)

    def test_release_refuses_existing_destination(self):
        with (
            TemporaryDirectory() as tmp,
            patch.object(bundle.subprocess, "check_output", return_value=b""),
            self.assertRaises(FileExistsError),
        ):
            bundle.release(Path(tmp))
