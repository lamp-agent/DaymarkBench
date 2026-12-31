"""Exercise archive imports from temporary data trees, never from the participant's code."""

import os
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from benchmarks import entries
from daymark import sdk, submission
from examples.sdk_agent import Observer

INFO = {
    "team": "Example Lab",
    "model": "No model",
    "revision": "v1",
    "runtime": "Python",
    "architecture": "rules",
}


class Timed(Observer):
    def act(self, obs):
        result = super().act(obs)
        self.usage[-1]["elapsed_ms"] = 0
        return result


def _entry(record, **declaration):
    return submission.package(record, "studio", **{**INFO, **declaration})


def _write(folder, data):
    path = folder / (data["sha256"] + ".json")
    path.write_text(submission._encode(data), encoding="utf-8", newline="\n")
    return path


class EntryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        args = submission.settings("studio")
        cls.record = sdk.evaluate(**args, create=Observer, label="Agent")
        cls.measured = sdk.evaluate(**args, create=Timed, label="Agent")
        cls.first = _entry(cls.record)
        cls.second = _entry(cls.measured, team="Another lab")

    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.base = self.root / "trusted"
        self.candidate = self.root / "candidate"
        self.base.mkdir()
        self.candidate.mkdir()
        self.changed = self.root / "paths.z"

    def paths(self, *names):
        self.changed.write_bytes(b"".join(n.encode("utf-8") + b"\0" for n in names))

    def check_diff(self):
        return entries.checked(self.candidate, changed=self.changed, base_dir=self.base)

    def test_readme_is_optional_and_only_at_top_level(self):
        self.assertEqual(entries.checked(self.candidate), [])
        (self.candidate / "README.md").write_text("Welcome", encoding="utf-8")
        self.assertEqual(entries.checked(self.candidate), [])
        (self.candidate / "README.md").unlink()
        for name in ("notes.txt", "unexpected.py", "readme.md", ".DS_Store", "A" * 64 + ".json"):
            p = self.candidate / name
            p.write_text("ignored?", encoding="utf-8")
            with self.subTest(name=name), self.assertRaises(ValueError):
                entries.checked(self.candidate)
            p.unlink()
        for name in ("subdir", "0" * 64 + ".json"):
            p = self.candidate / name
            p.mkdir()
            with self.subTest(name=name), self.assertRaises(ValueError):
                entries.checked(self.candidate)
            p.rmdir()

    def test_valid_archive_sorted_independent_measurements_do_not_execute_any_agent(self):
        self.assertEqual(self.record["run"], self.measured["run"])
        self.assertNotEqual(self.record["sha256"], self.measured["sha256"])
        expected = sorted((self.first, self.second), key=lambda x: x["sha256"])
        for entry in reversed(expected):
            _write(self.candidate, entry)
        self.paths(*(f"submissions/{x['sha256']}.json" for x in reversed(expected)))
        with (
            patch("daymark.connect.resolve", side_effect=AssertionError),
            patch("daymark.connect.attach", side_effect=AssertionError),
            patch("socket.socket.connect", side_effect=AssertionError),
            patch("subprocess.Popen", side_effect=AssertionError),
        ):
            self.assertEqual(entries.checked(self.candidate), expected)
            self.assertEqual(self.check_diff(), expected)

    def test_digest_must_match_the_verified_object_and_size_is_bounded_before_replay(self):
        wrong = self.candidate / ("0" * 64 + ".json")
        wrong.write_text(submission._encode(self.first), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "filename"):
            entries.checked(self.candidate)
        with (
            patch.object(submission, "MAX_BYTES", 10),
            patch.object(submission, "verify", side_effect=AssertionError),
            self.assertRaisesRegex(ValueError, "size"),
        ):
            entries.checked(self.candidate)
        for payload in (b"[]", b"\xff", b'{"x":1,"x":2}', b'{"cost":NaN}', b"{"):
            wrong.write_bytes(payload)
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                entries.checked(self.candidate)

    def test_symbolic_links_are_not_data_files_or_directories(self):
        source = _write(self.base, self.first)
        link = self.candidate / source.name
        try:
            link.symlink_to(source)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        with self.assertRaises(ValueError):
            entries.checked(self.candidate)
        link.unlink()
        (self.candidate / "README.md").symlink_to(source)
        with self.assertRaises(ValueError):
            entries.checked(self.candidate)
        alias = self.root / "alias"
        alias.symlink_to(self.base, target_is_directory=True)
        with self.assertRaises(ValueError):
            entries.checked(alias)

    @unittest.skipUnless(hasattr(os, "mkfifo"), "requires POSIX named pipes")
    def test_reject_special_files_before_opening(self):
        os.mkfifo(self.candidate / ("1" * 64 + ".json"))
        with (
            patch.object(submission, "verify", side_effect=AssertionError),
            self.assertRaises(ValueError),
        ):
            entries.checked(self.candidate)

    def test_renaming_an_archive_or_repeating_a_task_is_rejected(self):
        _write(self.candidate, self.first)
        new = _write(self.candidate, _entry(self.record, team="Other team", revision="v2"))
        with self.assertRaisesRegex(ValueError, "duplicate evaluation"):
            entries.checked(self.candidate)
        new.unlink()
        new = _write(self.candidate, _entry(self.measured, team="EXAMPLE  Lab", revision="V1"))
        with self.assertRaisesRegex(ValueError, "duplicate team"):
            entries.checked(self.candidate)
        new.unlink()
        _write(self.candidate, _entry(self.measured, revision="v2"))
        sampled = sdk.evaluate(
            **submission.settings("studio"), create=Observer, label="Agent", sampled=True
        )
        _write(self.candidate, _entry(sampled))
        self.assertEqual(len(entries.checked(self.candidate)), 3)

    def test_diff_checks_the_whole_tree_and_has_a_cli(self):
        for root in (self.base, self.candidate):
            (root / "README.md").write_text("Welcome", encoding="utf-8")
            _write(root, self.first)
        new = _write(self.candidate, self.second)
        self.paths("submissions/" + new.name)
        result = StringIO()
        flags = [
            "--directory",
            str(self.candidate),
            "--base-dir",
            str(self.base),
            "--changed",
            str(self.changed),
        ]
        with redirect_stdout(result):
            self.assertEqual(entries.main(flags), 0)
        self.assertIn("Verified 2", result.getvalue())
        with self.assertRaisesRegex(ValueError, "base-dir"):
            entries.checked(self.candidate, changed=self.changed)
        with self.assertRaisesRegex(ValueError, "changed"):
            entries.checked(self.candidate, base_dir=self.base)
        self.paths("submissions/" + new.name, "README.md")
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit) as reject:
            entries.main(flags)
        self.assertEqual(reject.exception.code, 2)

    def test_mixed_changes_and_non_nul_paths_fail_before_import(self):
        fresh = "submissions/" + _write(self.candidate, self.first).name
        with patch.object(submission, "verify", side_effect=AssertionError):
            for other in (
                "submissions/README.md",
                "new code.py",
                "README.md",
                "submissions/nested/file.json",
                "code\nname",
                fresh,
            ):
                self.paths(fresh, other)
                with self.subTest(name=other), self.assertRaises(ValueError):
                    self.check_diff()
            self.paths()
            with self.assertRaises(ValueError):
                self.check_diff()
            for payload in (fresh.encode(), b"\0", b"path\n", b"abc\0\0"):
                self.changed.write_bytes(payload)
                with self.subTest(payload=payload), self.assertRaises(ValueError):
                    self.check_diff()

    def test_existing_entries_cannot_be_edited_replaced_or_removed(self):
        source = _write(self.base, self.first)
        target = _write(self.candidate, self.first)
        name = "submissions/" + source.name
        self.paths(name)
        with self.assertRaises(ValueError):
            self.check_diff()
        self.paths("ordinary-doc.md")
        target.write_bytes(target.read_bytes() + b"\n")
        with self.assertRaisesRegex(ValueError, "changed"):
            self.check_diff()
        self.paths(name)
        target.unlink()
        with self.assertRaisesRegex(ValueError, "removed"):
            self.check_diff()
        other = _write(self.candidate, self.second)
        self.paths(name, "submissions/" + other.name)
        with self.assertRaises(ValueError):
            self.check_diff()

    def test_non_submission_changes_are_allowed_but_data_pr_preserves_readme(self):
        (self.base / "README.md").write_text("Original", encoding="utf-8")
        (self.candidate / "README.md").write_text("New text", encoding="utf-8")
        self.paths("submissions/README.md", "docs/submit.md")
        self.assertEqual(self.check_diff(), [])
        self.assertEqual(entries.checked(self.candidate, changed=self.changed), [])
        new = _write(self.candidate, self.first)
        self.paths("submissions/" + new.name)
        with self.assertRaisesRegex(ValueError, "changed"):
            self.check_diff()
        (self.candidate / "README.md").unlink()
        with self.assertRaisesRegex(ValueError, "README"):
            self.check_diff()
