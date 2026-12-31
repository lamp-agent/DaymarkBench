"""Local document and public JSON Lines boundaries."""

import json
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from daymark import scenarios


class ScenarioCLI(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.pack = self.root / "task.json"
        self.report = self.root / "run.json"
        self.invoke("init", "--out", self.pack)

    def invoke(self, *args, status=0):
        out, error = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(error):
            try:
                result = scenarios.main(list(map(str, args)))
            except SystemExit as exc:
                result = exc.code
        self.assertEqual(result, status, error.getvalue())
        return out.getvalue()

    def test_handout_validation_reference_execution_replay_and_comparison(self):
        handout = self.root / "public.json"
        solution = self.root / "solution.json"
        detail = self.root / "detail.json"
        self.invoke("public", self.pack, "--out", handout)
        self.assertEqual(scenarios.read(handout), scenarios.public(scenarios.read(self.pack)))
        result = self.invoke("validate", self.pack, "--strict", "--witness", solution)
        self.assertTrue(json.loads(result)["solvable"])
        self.assertEqual(json.loads(self.invoke("verify", self.pack, solution))["safe"], 2)
        self.invoke("run", self.pack, "--agent", "wait", "--out", self.report)
        self.assertEqual(json.loads(self.invoke("verify", self.pack, self.report))["safe"], 0)
        comparison = self.invoke("compare", self.pack, self.report, solution)
        self.assertEqual(json.loads(comparison)["gained"], 2)
        self.invoke("trace", self.pack, solution, 1, "--public", "--out", detail)
        self.assertEqual(set(scenarios.read(detail)), {"steps"})
        full = json.loads(self.invoke("trace", self.pack, solution))
        self.assertEqual(full["steps"][-1]["closing"]["ticket"], "south")

    def test_alternative_template_and_explicit_participant_selection(self):
        archive = self.root / "archive.json"
        self.invoke("init", "--template", "archive", "--out", archive)
        label = "benchmarks.scenarios.participants:Archive"
        raw = self.invoke("run", archive, "--agent", label, "--out", self.report)
        self.assertEqual(json.loads(raw)["safe"], 2)
        self.invoke("verify", self.pack, self.report, status=2)

    def test_validation_failure_does_not_write_a_solution_or_replace_an_output(self):
        doc = scenarios.read(self.pack)
        doc["public"]["checks"] = 0
        self.pack.write_text(json.dumps(doc), encoding="utf-8")
        raw = self.invoke("validate", self.pack, "--witness", self.report, status=1)
        self.assertEqual(json.loads(raw)["reason"], "no_shared_policy")
        self.assertFalse(self.report.exists())
        doc["public"]["checks"] = 1
        doc["public"]["title"] = "The correct answer"
        self.pack.write_text(json.dumps(doc), encoding="utf-8")
        raw = self.invoke("validate", self.pack, "--witness", self.report, "--strict", status=1)
        self.assertEqual(json.loads(raw)["warnings"][0]["code"], "answer_hint")
        self.assertFalse(self.report.exists())
        self.invoke("init", "--out", self.pack, status=2)
        self.assertEqual(scenarios.read(self.pack), doc)

    def test_stdio_emits_observations_only_and_records_actions_privately(self):
        with patch.object(sys, "stdin", StringIO('{"op":"wait"}\n' * 16)):
            output = self.invoke("run", self.pack, "--agent", "stdio", "--out", self.report)
        frames = [json.loads(line) for line in output.splitlines()]
        self.assertEqual(len(frames), 16)
        self.assertEqual(frames[0], frames[8])
        self.assertEqual(frames[7]["tick"], 8)
        self.assertNotIn("shift_one", output)
        self.assertNotIn("summary", output)
        self.assertNotIn("private", output)
        self.assertNotIn("North has closed", json.dumps(frames[:4]))
        self.assertEqual(scenarios.read(self.report)["summary"]["safe"], 0)

    def test_broken_json_lines_or_incomplete_streams_leave_no_finished_report(self):
        for raw in ("", '{"op":"wait"}\n', "[] " * 9000, '{"op":"wait","op":"check"}\n'):
            with patch.object(sys, "stdin", StringIO(raw)):
                self.invoke("run", self.pack, "--agent", "stdio", "--out", self.report, status=2)
            self.assertFalse(self.report.exists())

    def test_scenario_cannot_choose_a_loader_even_during_an_explicit_run(self):
        doc = scenarios.read(self.pack)
        doc["private"]["agent"] = "external.module:create"
        self.pack.write_text(json.dumps(doc), encoding="utf-8")
        with patch("daymark.scenarios.runner.import_module", side_effect=AssertionError):
            self.invoke(
                "run", self.pack, "--agent", "explicit:create", "--out", self.report, status=2
            )
        self.assertFalse(self.report.exists())
