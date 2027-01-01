"""Check published wheels offline without importing a packaging backend."""

import csv
import json
import subprocess
import sys
import unittest
from base64 import urlsafe_b64encode
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from io import BytesIO, StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile, ZipInfo

from benchmarks.publication import wheel
from daymark import __version__


class RepeatableWheel(unittest.TestCase):
    def setUp(self):
        self.sources = {"daymark/example.py": b"pass\n", "daymark/data/test.json": b"{}\n"}
        self.files = {
            **self.sources,
            wheel.INFO + "METADATA": f"Name: daymarkbench\nVersion: {__version__}\n".encode(),
            wheel.INFO + "WHEEL": b"Tag: py3-none-any\n",
            wheel.INFO
            + "entry_points.txt": b"[console_scripts]\ndaymark = daymark.__main__:main\n",
            wheel.INFO + "licenses/LICENSE": b"MIT\n",
            wheel.INFO + "top_level.txt": b"daymark\n",
            wheel.RECORD: b"original\n",
        }

    def output(self, windows=False):
        buf = BytesIO()
        with ZipFile(buf, "w") as archive:
            for path in sorted(self.files, reverse=windows):
                item = ZipInfo(path, (2020 if windows else 2021, 7, 2, 0, 1, 2))
                item.create_system = 0 if windows else 3
                body = self.files[path]
                if windows and path.startswith(wheel.INFO):
                    body = body.replace(b"\n", b"\r\n")
                archive.writestr(item, body)
        return wheel._canonical(buf, self.sources)

    def test_isolated_builder_checks_its_own_version_before_running(self):
        run = subprocess.run(
            [sys.executable, "-I", "-B", "-c", wheel.BACKEND, "setuptools==unavailable"],
            capture_output=True,
            timeout=60,
            check=False,
        )
        self.assertNotEqual(run.returncode, 0)
        self.assertIn(b"Install setuptools==unavailable", run.stderr)

    def test_same_files_same_wheel_and_every_record_matches(self):
        output = self.output()
        self.assertEqual(self.output(windows=True), output)
        with ZipFile(BytesIO(output)) as archive:
            self.assertIsNone(archive.testzip())
            rows = list(csv.reader(archive.read(wheel.RECORD).decode().splitlines()))
            self.assertEqual([row[0] for row in rows], list(archive.namelist()))
            self.assertEqual(rows[-1], [wheel.RECORD, "", ""])
            for name, expected, length in rows[:-1]:
                payload = archive.read(name)
                self.assertEqual(payload, self.files[name])
                encoded = urlsafe_b64encode(sha256(payload).digest()).decode().rstrip("=")
                self.assertEqual((expected, int(length)), ("sha256=" + encoded, len(payload)))
            self.assertEqual(json.loads(archive.read("daymark/data/test.json")), {})

    def test_missing_or_extra_member_and_changed_source_are_errors(self):
        self.files["daymark/unexpected.py"] = b""
        with self.assertRaisesRegex(ValueError, "inventory"):
            self.output()
        del self.files["daymark/unexpected.py"]
        self.files["daymark/example.py"] += b"\n"
        with self.assertRaisesRegex(ValueError, "packaged source"):
            self.output()
        del self.files[wheel.INFO + "WHEEL"]
        with self.assertRaisesRegex(ValueError, "inventory"):
            self.output()

    def test_download_is_only_compared_and_no_file_is_replaced(self):
        payload = self.output()
        with (
            TemporaryDirectory() as temp,
            patch.object(wheel, "build", return_value=payload),
            redirect_stdout(StringIO()),
            redirect_stderr(StringIO()),
        ):
            target = Path(temp) / wheel.WHEEL
            wheel.main(["--out", temp])
            wheel.main(["--verify", str(target)])
            altered = payload[:-1] + bytes([payload[-1] ^ 1])
            target.write_bytes(altered)
            for arg in (["--verify", str(target)], ["--out", temp]):
                with self.assertRaises(SystemExit) as raised:
                    wheel.main(arg)
                self.assertEqual(raised.exception.code, 2)
                self.assertEqual(target.read_bytes(), altered)
