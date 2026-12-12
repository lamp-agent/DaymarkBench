import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from daymark.__main__ import main


class CliTests(unittest.TestCase):
    def call(self, *args, status=0):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            self.assertEqual(main(args), status, output.getvalue())
        return output.getvalue()

    def test_rules(self):
        self.assertIn("96 decisions", self.call("validate"))
        self.assertIn("unknown scenario", self.call("run", "--scenario", "other", status=1))
        self.call("run", "--agent", "bad", status=1)
        self.call("run", "--agent", "daymark:unknown", status=1)
        self.call("run", "--agent", "tests.test_cli:create", "--view", "no-profile")

    def test_replay(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "nested" / "run.json"
            args = ["run", "--agent", "quiet", "--scenario", "commute", "--out", str(path)]
            self.call(*args)
            self.call(*args, status=1)
            report = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(len(report["decisions"]), 24)
            self.assertEqual(report["metrics"]["unnecessary_actions"]["count"], 0)
            self.assertEqual(report["metrics"]["contrast_pairs"]["count"], 0)
            text = self.call("review", str(path), "--limit", "2")
            self.assertEqual(text.count("Expected  "), 2)
            report["metrics"]["accuracy"]["count"] = 30
            path.write_text(json.dumps(report), encoding="utf-8")
            self.assertIn("rescored", self.call("review", str(path), status=1))
            report["dataset_sha256"] = "stale"
            path.write_text(json.dumps(report), encoding="utf-8")
            self.assertIn("mismatch", self.call("review", str(path), status=1))


def create():
    return lambda obs: next(iter(obs["choices"]))
