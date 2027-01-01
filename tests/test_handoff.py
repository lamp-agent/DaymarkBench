"""The combined coordinator envelope must preserve the two separately shipped editions."""

import unittest
from base64 import b64encode
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

from benchmarks import handoff
from daymark import __version__


class StudyKits(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scratch = TemporaryDirectory()
        cls.addClassCleanup(cls.scratch.cleanup)
        cls.root = Path(cls.scratch.name)
        cls.folder = cls.root / "out"
        cls.index = handoff.build(cls.folder)
        cls.zip = cls.folder / handoff.ARCHIVE

    def test_only_the_role_archives_and_checksums_travel_with_the_start_page(self):
        with ZipFile(self.zip) as kit:
            prefix = handoff.NAME + "/"
            self.assertIsNone(kit.testzip())
            page = kit.read(prefix + "START.html").decode()
            self.assertIn(__version__, page)
            self.assertNotIn("@@", page)
            for folder, result in (
                ("pilot-drill", "OPEN.html"),
                ("review", "REPORT.md"),
                ("drill", "HANDOFF.md"),
            ):
                self.assertIn(f"--out ../{folder}", page)
                self.assertEqual(page.count(f"<b>../{folder}/{result}</b>"), 2)
            script = page.split("<script>")[1].split("</script>")[0]
            signature = b64encode(sha256(script.encode()).digest()).decode()
            self.assertIn("script-src 'sha256-" + signature + "'", page)
            entries = [prefix + "START.html"]
            for key, role in handoff.ROLES.items():
                for name in (role.ARCHIVE, role.CHECKSUM):
                    self.assertEqual(kit.read(prefix + name), (self.folder / name).read_bytes())
                    self.assertIn(f'href="{name}" download', page)
                    entries.append(prefix + name)
                attachment = kit.read(prefix + role.ARCHIVE)
                fingerprint = sha256(attachment).hexdigest()
                self.assertEqual(self.index[key]["sha256"], fingerprint)
                self.assertIn(fingerprint, page)
                self.assertIn(f'data-bytes="{len(attachment)}"', page)
            self.assertCountEqual(kit.namelist(), entries)
        self.assertEqual(
            self.index["coordinator"]["sha256"], sha256(self.zip.read_bytes()).hexdigest()
        )

    def test_a_single_file_check_only_compares_the_expected_bytes(self):
        contents = {p.name: p.read_bytes() for p in self.folder.iterdir()}
        with patch.object(handoff, "_assemble", return_value=(contents, self.index)):
            self.assertEqual(handoff.verify(self.zip), self.index)
            self.assertEqual(handoff.verify(self.folder), self.index)
            altered = self.root / "altered.zip"
            original = self.zip.read_bytes()
            altered.write_bytes(original[:-1] + bytes([original[-1] ^ 1]))
            with self.assertRaisesRegex(ValueError, "differs"):
                handoff.verify(altered)
            with self.assertRaisesRegex(ValueError, "unexpected handoff file list"):
                handoff.verify(self.root)
            with self.assertRaisesRegex(ValueError, "new directory"):
                handoff.build(self.folder)
            self.assertEqual(self.zip.read_bytes(), original)
