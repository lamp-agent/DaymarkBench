"""Smoke tests for published entry points and pinned data."""

import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from daymark.live.__main__ import main
from daymark.live.runner import read_json, run


class Commands(unittest.TestCase):
    def command(self, *args, fails=False):
        out = io.StringIO()
        err = io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            if fails:
                with self.assertRaises(SystemExit) as cm:
                    main(list(map(str, args)))
                self.assertEqual(cm.exception.code, 2)
                return err.getvalue()
            main(list(map(str, args)))
        return out.getvalue()

    def test_standard_fixture(self):
        result = json.loads(self.command("validate"))
        self.assertEqual(
            result["digest"], "054a3861992e850b0860cb8cf336ef120104e69bc9433c91aaff79931ef6f1fa"
        )
        self.assertEqual(result["checkpoints"], 1920)
        self.assertEqual(result["contrast_pairs"], 666)
        self.assertEqual(result["control_pairs"], 294)
        self.assertEqual(result["alerts_required"], 234)
        self.assertEqual(result["silent_checks"], 246)
        for value in ("0:0", "-1", "1,1", "a,b", ":10", "2:4,3"):
            with self.subTest(value=value):
                self.command("validate", "--seeds", value, fails=True)

    def test_run_verify_compare_report_and_overwrite_protection(self):
        with TemporaryDirectory() as temp:
            a, b, c, html = (
                Path(temp) / name for name in ("a.json", "b.json", "c.json", "view.html")
            )
            flags = ("--world", "office", "--seeds", "0,4:6")
            self.command("run", *flags, "--out", a)
            self.command("run", *flags, "--agent", "monitor", "--out", b, "--progress")
            self.assertIn("Verified", self.command("verify", a))
            self.assertEqual(read_json(a)["seeds"], [0, 4, 5])
            self.assertEqual(json.loads(self.command("compare", a, b))["delta"], 0)
            self.command("report", a, "--out", html)
            self.assertIn("DaymarkBench", html.read_text(encoding="utf-8"))
            with patch("daymark.live.__main__.run", side_effect=AssertionError):
                self.command("run", "--out", a, fails=True)
            self.command("run", "--world", "office", "--out", c)
            self.assertIn("fingerprint", self.command("compare", a, c, fails=True))
            trial = read_json(b)
            trial["metrics"]["clusters"] = 0
            b.write_text(json.dumps(trial), encoding="utf-8")
            self.assertIn("metrics mismatch", self.command("verify", b, fails=True))
            self.command("report", b, "--out", Path(temp) / "bad.html", fails=True)
            self.assertFalse((Path(temp) / "bad.html").exists())

    def test_ambiguous_json_fails(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "bad.json"
            for content in ('{"a": 1, "a": 2}', '{"a": NaN}', '{"b": -Infinity}'):
                path.write_text(content, encoding="utf-8")
                with self.assertRaises(ValueError):
                    read_json(path)

    def test_each_session_is_closed_including_resets_cache_and_failures(self):
        calls = []

        def create():
            calls.append("create")
            return SimpleNamespace(
                act=lambda obs: {"op": "done"}, close=lambda: calls.append("close")
            )

        with TemporaryDirectory() as directory:
            for _ in range(2):
                run(["office"], [1], view="reset", create=create, cache=directory)
        self.assertEqual(calls, ["create", "close"] * 36)

        def broken():
            actor = create()
            actor.act = lambda obs: 1 / 0
            return actor

        with self.assertRaises(ZeroDivisionError):
            run(["office"], [1], create=broken)
        self.assertEqual(calls[-2:], ["create", "close"])
