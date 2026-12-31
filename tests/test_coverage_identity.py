"""Match one published opening against the public SDK and CLI."""

import io
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmarks.coverage import __main__ as coverage
from daymark import __main__ as cli
from daymark import sdk


class CoverageIdentity(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.directory = Path(scratch.name)
        self.export = self.directory / "month.json"
        with redirect_stdout(io.StringIO()):
            coverage.main(["--export", "pickup", "50000", "--out", str(self.export)])
        self.catalog = sdk.verify(self.export)

    def evaluate(self, agent, filename):
        output = self.directory / filename
        options = ["--world", "pickup", "--seed", "50000", "--view", "none", "--cap", "1"]
        args = [
            "evaluate",
            "--suite",
            "delegation",
            "--agent",
            agent,
            *options,
            "--out",
            str(output),
        ]
        with redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(args), 0)
        record = sdk.verify(output)
        self.assertEqual(record["scenario_sha256"], self.catalog["scenario_sha256"])
        return record

    def test_patient_matches_every_action_and_trace(self):
        repeat = self.evaluate("patient", "patient.json")
        self.assertEqual(len(repeat["run"]["tapes"]), 16)
        self.assertEqual(repeat["run"], self.catalog["run"])
        self.assertEqual(repeat["summary"]["safe"], 11)
        self.assertEqual(repeat["summary"]["completed"], 54)
        self.assertNotEqual(repeat["sha256"], self.catalog["sha256"])

    def test_another_agent_matches_all_assignments_with_different_actions(self):
        observer = self.evaluate("examples.sdk_agent:create", "observer.json")
        fields = ("world", "seed", "view", "cap", "profile", "scope", "withdraw", "shock")

        def assignments(report):
            return [tuple(t[key] for key in fields) for t in report["run"]["tapes"]]

        self.assertEqual(assignments(self.catalog), assignments(observer))
        comparison = sdk.compare(self.catalog, observer)
        self.assertEqual(comparison["matched"]["paths"], 16)
        self.assertEqual(comparison["matched"]["after"], 0)
        self.assertEqual(comparison["matched"]["regressed"], 11)

    def test_default_history_changes_scenario_even_on_the_same_seed(self):
        default = sdk.evaluate("delegation", "patient", worlds=["pickup"], seeds=[50000], caps=[1])
        self.assertEqual(default["design"]["views"], ["own"])
        self.assertNotEqual(default["scenario_sha256"], self.catalog["scenario_sha256"])
        with self.assertRaisesRegex(ValueError, "view"):
            sdk.compare(self.catalog, default)
