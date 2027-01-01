"""The organizer drill uses only the public exercise and the adapter in a verified kit."""

import re
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

from benchmarks.replication import __main__ as kit
from benchmarks.replication import execution, protocol, rehearsal, replicate
from daymark.holdout import blind
from daymark.live.runner import read_json, write_new
from tests.test_holdout_blind import PLAN, fixture


class OrganizerDrill(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.drill = self.root / "drill"
        self.kit = self.root / kit.NAME
        kit.build(self.root / "distribution")
        with ZipFile(self.root / "distribution" / kit.ARCHIVE) as package:
            package.extractall(self.root)

    def exchange(self, *args, status=0):
        result = subprocess.run(
            [sys.executable, "-I", "-S", "-B", "replicate.py", "exchange", *args],
            cwd=self.kit,
            capture_output=True,
            timeout=25,
            check=False,
        )
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, status, output)
        self.assertNotIn(b"private-marker", output)
        self.assertNotIn(b"Traceback", output)
        return output.decode("utf-8").strip()

    def test_packaged_drill_and_printed_recount_command(self):
        self.assertIn("drill", self.exchange("--help"))
        output = self.exchange("drill", "--out", "../drill")
        guide = (self.drill / "HANDOFF.md").read_text(encoding="utf-8")
        self.assertIn("Zero independent teams", output)
        self.assertIn("checkpoint_and_release 8/8", output)
        self.assertNotIn(str(self.root), guide + output)
        for link in re.findall(r"\]\(([^)]+)\)", guide):
            self.assertTrue((self.drill / link).is_file(), link)

        author, respondent, released = (
            self.drill / role for role in ("author", "respondent", "released")
        )
        report = read_json(released / "report.json")
        registration = report["registration"]
        self.assertEqual(registration["origin"], "rehearsal")
        self.assertEqual(registration["plan"]["view"], "raw")
        self.assertEqual((registration["sessions"], registration["decision_budget"]), (8, 24))
        self.assertEqual(report["metrics"]["all_goals_safe"], 4)
        self.assertEqual(report["prefix_disagreements"], 0)
        self.assertFalse((respondent / "vault").exists())
        self.assertFalse(any(self.drill.rglob("receipt.json")))
        self.assertFalse(any(self.drill.rglob("*.py")))
        previous = None
        for number in (1, 2, 3):
            record = read_json(released / f"execution-{number}.json")
            self.assertEqual(record["origin"], "rehearsal")
            self.assertEqual(record["previous_receipt"], previous)
            self.assertEqual((record["questions"], record["null_answers"]), (8, 0))
            previous = record["expected_receipt"]
            self.assertIn(f"R{number} {previous}", guide)
            self.assertIn(f"R{number} {previous}", output)
            for name in (f"request-{number}.json", f"response-{number}.json"):
                self.assertEqual((author / name).read_bytes(), (respondent / name).read_bytes())
        self.assertEqual(previous, report["final_receipt"])
        # The operator can paste the exact command printed in the handoff guide.
        command = next(row for row in guide.splitlines() if row.startswith("python "))
        self.assertTrue(command.startswith("python -I -S -B replicate.py exchange verify "))
        recount = self.exchange(*command.split()[6:])
        self.assertIn("Execution manifests matched", recount)
        self.assertIn("public rehearsal", recount)
        self.assertIn("Zero independent teams", recount)
        with self.assertRaises(ValueError) as rejected:
            protocol.released(released, registration["commitment"], previous)
        self.assertEqual(replicate._failure(rejected.exception, "L3"), "L3_REHEARSAL")
        self.assertIn("REPL_OUTPUT", self.exchange("drill", "--out", "../drill", status=2))
        self.assertEqual((self.drill / "HANDOFF.md").read_text(encoding="utf-8"), guide)

    def test_authored_fixture_does_not_claim_team_eligibility(self):
        vault = self.root / "fixture" / "vault"
        report = vault.parent / "report.json"
        commitment = blind.prepare(vault, PLAN, panel=fixture())["commitment"]
        receipt = None
        for number in (1, 2, 3):
            request = blind.question(vault, commitment, number, receipt)
            response = blind.respond(request, commitment, "constraints", receipt)
            receipt = blind.receive(vault, commitment, response, receipt)
        write_new(report, blind.score(vault, commitment, receipt))
        recount = self.exchange(
            "verify",
            "--vault",
            vault,
            "--commitment",
            commitment,
            "--receipt",
            receipt,
            "--report",
            report,
        )
        self.assertIn("authored draw", recount)
        self.assertIn("eligibility awaits human review", recount)
        self.assertNotIn("public rehearsal", recount)
        self.assertIn("Execution manifests not_supplied", recount)

    def test_no_extra_inputs_and_no_work_in_a_checkout_or_the_kit(self):
        for option in ("--adapter", "--panel", "--agent", "--request", "--view"):
            output = self.exchange("drill", "--out", "../drill", option, "private-marker", status=2)
            self.assertIn("ROUND_USAGE", output)
        (self.root / "private-marker" / ".git").mkdir(parents=True)
        for out in ("../private-marker/practice", "inside"):
            self.assertIn("REPL_OUTPUT", self.exchange("drill", "--out", out, status=2))
        adapter = self.kit / "benchmarks/replication/example_adapter.py"
        adapter.write_bytes(adapter.read_bytes() + b"\n")
        self.assertIn("REPL_KIT", self.exchange("drill", "--out", "../drill", status=2))
        self.assertFalse(self.drill.exists())

    def test_no_release_or_next_round_on_receipt_disagreement(self):
        original = execution.respond
        trusted = (self.kit / "benchmarks/replication/example_adapter.py").read_bytes()
        seen = []

        def inspect(request, commitment, previous, frozen, adapter, prompt, out):
            self.assertEqual(adapter.replace(b"\r\n", b"\n"), trusted)
            self.assertEqual(out.parent, self.drill / "respondent")
            self.assertFalse((self.drill / "released/vault").exists())
            for question in request["questions"]:
                self.assertEqual(set(question), {"id", "past", "observation"})
                self.assertNotIn("targets", question["observation"])
            seen.append(request["round"])
            receipt = original(request, commitment, previous, frozen, adapter, prompt, out)
            return "wrong" if request["round"] == 2 else receipt

        with (
            patch.object(execution, "respond", side_effect=inspect),
            self.assertRaisesRegex(ValueError, "receipt mismatch"),
        ):
            rehearsal.run(self.drill)
        self.assertEqual(seen, [1, 2])
        for name in (
            "author/request-3.json",
            "released/vault",
            "released/report.json",
            "HANDOFF.md",
        ):
            self.assertFalse((self.drill / name).exists())
