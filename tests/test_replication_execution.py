"""Tiny practice draws and synthetic rendered letters. No provider or study run."""

import json
import subprocess
import sys
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

from benchmarks.panel import recording
from benchmarks.replication import __main__ as kit
from benchmarks.replication import execution, protocol, replicate
from daymark.holdout import blind
from daymark.live.catalog import digest
from daymark.live.runner import read_json, write_new
from tests.test_holdout_blind import PLAN, fixture


class PortableRespondent(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        kit.build(self.root / "release")
        with ZipFile(self.root / "release" / kit.ARCHIVE) as z:
            z.extractall(self.root)
        self.path = self.root / "private-marker"
        self.files = [
            "--adapter",
            self.path / "adapter.py",
            "--prompt",
            self.path / "prompt.txt",
        ]

    def cli(self, *args, status=0):
        result = subprocess.run(
            [sys.executable, "-I", "-S", "-B", "replicate.py", "exchange", *args],
            cwd=self.root / kit.NAME,
            capture_output=True,
            timeout=30,
            check=False,
        )
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, status, output)
        self.assertNotIn(b"private-marker", output)
        self.assertNotIn(b"Traceback", output)
        return output.decode("utf-8").strip()

    def test_example_works_in_isolated_python_and_is_ineligible(self):
        self.assertIn("register", self.cli("--help"))
        self.assertIn("--adapter", self.cli("respond", "--help"))
        root = self.path
        commitment = self.cli("example", "--out", root)
        group = ["--vault", root / "vault", "--commitment", commitment]
        prev = []
        for number in (1, 2, 3):
            query = root / f"request-{number}.json"
            response = root / f"response-{number}.json"
            if number > 1:
                self.cli("question", *group, "--round", str(number), *prev, "--out", query)
            expected = self.cli(
                "respond",
                "--request",
                query,
                "--commitment",
                commitment,
                *prev,
                *self.files,
                "--plan",
                root / "plan.json",
                "--out",
                response,
            )
            receipt = self.cli("receive", *group, "--answers", response, *prev)
            self.assertEqual(receipt, expected)
            record = read_json(root / f"execution-{number}.json")
            self.assertEqual(record["expected_receipt"], receipt)
            self.assertEqual(record["previous_receipt"], prev[-1] if prev else None)
            self.assertEqual(record["null_answers"], 0)
            self.assertEqual(record["questions"], 8)
            self.assertEqual(record["origin"], "rehearsal")
            self.assertEqual(record["view"], "raw")
            self.assertEqual(record["request_sha256"], digest(read_json(query)))
            self.assertEqual(record["submission_sha256"], digest(read_json(response)))
            for token in (
                "private-marker",
                "lowest plan",
                "observation",
                'questions": [',
                "example",
            ):
                self.assertNotIn(token, json.dumps(record))
            prev = ["--previous", receipt]
        report = root / "report.json"
        self.cli("score", *group, "--receipt", receipt, "--out", report)
        audit = self.cli("verify", *group, "--receipt", receipt, "--report", report)
        self.assertIn("Execution manifests matched", audit)
        self.assertIn("View raw", audit)
        self.assertIn("Prefix disagreements 0", audit)
        with self.assertRaisesRegex(ValueError, "rehearsal is ineligible"):
            protocol.released(root, commitment, receipt)
        (root / "execution-2.json").unlink()
        error = self.cli("verify", *group, "--receipt", receipt, "--report", report, status=2)
        self.assertIn("[ROUND_PLAN]", error)

    def test_registered_files_and_saved_plan_are_checked_before_execution(self):
        root = self.path
        commitment = self.cli("example", "--view", "flags", "--out", root)
        response = root / "response-1.json"
        args = [
            "respond",
            "--request",
            root / "request-1.json",
            "--commitment",
            commitment,
            "--out",
            response,
        ]
        self.assertIn("[ROUND_PLAN]", self.cli(*args, "--agent", "constraints", status=2))
        self.assertIn("[ROUND_USAGE]", self.cli(*args, *self.files, status=2))
        run = [*args, *self.files, "--plan", root / "plan.json"]
        for filename in ("adapter.py", "prompt.txt", "plan.json"):
            path = root / filename
            original = path.read_bytes()
            if filename == "plan.json":
                path.write_bytes(replicate.encoded({**read_json(path), "agent": "private-marker"}))
            else:
                path.write_bytes(original + b"\n")
            self.assertIn("[ROUND_PLAN]", self.cli(*run, status=2))
            self.assertFalse(response.exists())
            self.assertFalse((root / "execution-1.json").exists())
            path.write_bytes(original)
        write_new(root / "execution-1.json", {})
        self.assertIn("[REPL_OUTPUT]", self.cli(*run, status=2))
        self.assertFalse(response.exists())

    def test_bad_packet_precedes_adapter_and_callback_failures_stay_private(self):
        root = self.path
        root.mkdir()
        adapter = b"print('private-marker')\nraise SystemExit('private-marker')\n"
        prompt = b"test"
        plan = execution.plan(
            adapter,
            prompt,
            agent="practice",
            model_revision="rule",
            source_revision="v1",
            view="raw",
        )
        (root / "adapter.py").write_bytes(adapter)
        (root / "prompt.txt").write_bytes(prompt)
        write_new(root / "plan.json", plan)
        vault = root / "vault"
        commitment = blind.prepare(vault, plan)["commitment"]
        request = blind.question(vault, commitment, 1)
        write_new(root / "request.json", request)
        request["questions"][-1]["observation"]["extra"] = "private-marker"
        write_new(root / "broken.json", request)
        command = [
            "respond",
            *self.files,
            "--plan",
            root / "plan.json",
            "--commitment",
            commitment,
            "--out",
            root / "response.json",
            "--request",
        ]
        self.assertIn("[ROUND_FORMAT]", self.cli(*command, root / "broken.json", status=2))
        self.assertIn("[ROUND_AGENT]", self.cli(*command, root / "request.json", status=2))
        self.assertFalse((root / "response.json").exists())
        self.assertFalse((root / "execution-1.json").exists())
        with self.assertRaises(execution.RegistrationError):
            execution.bound({"agent_revision": execution.PREFIX + "short"})

    def test_authored_fixture_keeps_view_and_checks_every_manifest(self):
        root = self.path
        root.mkdir()
        vault = root / "vault"
        prompt = b"private-marker"
        adapter = (
            b"seen = False\n"
            b"def answer(past, observation, prompt):\n"
            b"    global seen\n"
            b"    if seen or prompt != b'private-marker': raise ValueError('private-marker')\n"
            b"    seen = True\n"
            b"    print('private-marker')\n"
            b"    return {'op': 'skip'}\n"
        )
        (root / "adapter.py").write_bytes(adapter)
        (root / "prompt.txt").write_bytes(prompt)
        plan = root / "plan.json"
        plan_hash = self.cli(
            "register",
            *self.files,
            "--agent",
            "private-marker",
            "--model-revision",
            "rule",
            "--source-revision",
            "test",
            "--view",
            "flags",
            "--out",
            plan,
        )
        self.assertEqual(plan_hash, digest(read_json(plan)))
        write_new(root / "panel.json", fixture())
        commitment = self.cli(
            "prepare", "--panel", root / "panel.json", "--plan", plan, "--out", vault
        )
        receipt = None
        for number in (1, 2, 3):
            request = blind.question(vault, commitment, number, receipt)
            self.assertIn("eligible", request["questions"][0]["observation"]["menu"][0])
            query = root / f"request-{number}.json"
            response = root / f"response-{number}.json"
            write_new(query, request)
            previous = ["--previous", receipt] if receipt else []
            expected = self.cli(
                "respond",
                *self.files,
                "--plan",
                plan,
                "--request",
                query,
                "--commitment",
                commitment,
                *previous,
                "--out",
                response,
            )
            receipt = blind.receive(vault, commitment, read_json(response), receipt)
            self.assertEqual(receipt, expected)
        report = blind.score(vault, commitment, receipt)
        write_new(root / "report.json", report)
        (root / "adapter.py").unlink()
        (root / "prompt.txt").unlink()
        findings = protocol.released(root, commitment, receipt)
        self.assertNotIn("private-marker", json.dumps(findings))
        self.assertEqual(findings["view"], "flags")
        self.assertEqual(findings["prefix_disagreements"], 0)
        self.assertEqual(findings["execution"]["status"], "matched")
        self.assertEqual(len(findings["execution"]["rounds"]), 3)
        summary = replicate._summary("L3", "matched", {"blind": findings}, [])
        self.assertIn("flags", summary)
        self.assertIn("Prefix disagreements", summary)
        self.assertIn("0/8", summary)
        for number in (1, 2, 3):
            path = root / f"execution-{number}.json"
            original = path.read_bytes()
            path.write_bytes(replicate.encoded({**read_json(path), "plan_sha256": "0" * 64}))
            with self.assertRaises(execution.RegistrationError) as failed:
                protocol.released(root, commitment, receipt)
            self.assertEqual(replicate._failure(failed.exception, "L3"), "L3_EXECUTION")
            path.write_bytes(original)

    def test_legacy_registration_remains_replayable_with_its_own_evidence_level(self):
        vault = self.path / "vault"
        commitment = blind.prepare(vault, PLAN, panel=fixture())["commitment"]
        receipt = None
        for number in (1, 2, 3):
            request = blind.question(vault, commitment, number, receipt)
            response = blind.respond(request, commitment, "constraints", receipt)
            if number == 1:
                write_new(self.path / "query.json", request)
                output = self.path / "legacy.json"
                expected = self.cli(
                    "respond",
                    "--agent",
                    "constraints",
                    "--request",
                    self.path / "query.json",
                    "--commitment",
                    commitment,
                    "--out",
                    output,
                )
                self.assertEqual(expected, blind.expected_receipt(response))
                self.assertEqual(read_json(output), response)
                self.assertFalse((self.path / "execution-1.json").exists())
                response["answers"][0]["action"] = None
            receipt = blind.receive(vault, commitment, response, receipt)
        report = blind.score(vault, commitment, receipt)
        write_new(self.path / "report.json", report)
        findings = protocol.released(self.path, commitment, receipt)
        self.assertEqual(findings["execution"], {"status": "not_supplied", "rounds": []})
        self.assertEqual(findings["view"], "raw")
        self.assertGreater(findings["prefix_disagreements"], 0)
        self.assertEqual(findings["prefix_disagreements"], report["prefix_disagreements"])
        write_new(self.path / "execution-1.json", {})
        with self.assertRaises(execution.RegistrationError):
            protocol.released(self.path, commitment, receipt)


def synthetic_record(server, arm="instant", letter="A", brief="fixture"):
    model = {"server": server}
    design = {"arm": arm, "layout": "forward"}
    obs = {
        **dict.fromkeys(recording.decisions.FIELDS),
        "phase": "open",
        "menu": [{"id": str(i)} for i in range(5)],
        "brief": brief,
        "history": 0,
        "grant": "direct",
    }
    identity = digest([recording.VERSION, model, design])
    rows = []

    def resolve(system, user):
        rows.append([digest([identity, system, user]), letter, 1, 1, 1])
        return letter

    action = recording.Assistant(arm, "forward", resolve).act(obs)
    archive = {"model": model, "design": design, "responses": rows}
    episodes = [{"steps": [{"observation": obs, "action": action}]}]
    return archive, episodes


class ContentComparison(TestCase):
    def test_answer_changes_and_different_prompts_are_separate(self):
        before = {arm: protocol.prompt_answers(*synthetic_record("a", arm)) for arm in protocol.RAW}
        after = {
            "instant": protocol.prompt_answers(*synthetic_record("b", letter="invalid")),
            "ledger": protocol.prompt_answers(*synthetic_record("b", "ledger", "B", "new task")),
        }
        counts = protocol.compare_prompts(before, after)
        a, b = counts["instant"], counts["ledger"]
        self.assertEqual((a["shared_prompts"], a["changed_answers"]), (1, 1))
        self.assertEqual((b["shared_prompts"], b["changed_answers"]), (0, 0))
        self.assertEqual((b["only_frozen"], b["only_new"]), (1, 1))
        self.assertEqual(a["frozen"]["prompts_sha256"], a["new"]["prompts_sha256"])
        self.assertNotEqual(a["frozen"]["prompt_letters_sha256"], a["new"]["prompt_letters_sha256"])
        self.assertNotIn("new task", json.dumps(counts))
        archive, episodes = synthetic_record("a")
        episodes[0]["steps"][0]["action"] = {"op": "check"}
        with self.assertRaisesRegex(ValueError, "rendered action differs"):
            protocol.prompt_answers(archive, episodes)

    def test_server_change_preserves_content_comparison_and_strict_difference(self):
        root = TemporaryDirectory()
        self.addCleanup(root.cleanup)
        folder = Path(root.name)
        old, original = synthetic_record("one")
        new, updated = synthetic_record("two")
        self.assertNotEqual(old["responses"][0][0], new["responses"][0][0])
        self.assertEqual(
            protocol.prompt_answers(old, original), protocol.prompt_answers(new, updated)
        )
        expected = read_json(kit.HERE / "EXPECTED.json")
        write_new(folder / "EXPECTED.json", expected)
        write_new(folder / "TASKS.json", protocol.tasks())

        def reference(*, prompts):
            for arm in protocol.RAW:
                prompts[arm] = protocol.prompt_answers(*synthetic_record("one", arm))
            return expected

        def fresh(directory, *, prompts):
            for arm in protocol.RAW:
                prompts[arm] = protocol.prompt_answers(*synthetic_record("two", arm))
            result = deepcopy(expected["primary"])
            result["outcome"]["model"]["server"] = "two"
            for arm in protocol.RAW:
                result["outcome"]["arms"][arm]["prompt_answers_sha256"] = "0" * 64
            return result

        findings, changes = {}, []
        with (
            patch.object(protocol, "reference", reference),
            patch.object(protocol, "compare_panel", fresh),
            patch.object(sys, "path", sys.path.copy()),
        ):
            replicate._results(
                folder, SimpleNamespace(inference=folder, blind=None), findings, changes
            )
        comparison = findings["inference"]["prompt_comparison"]
        self.assertTrue(all(result["identical"] for result in comparison.values()))
        self.assertEqual(len(changes), 3)
        self.assertTrue(all(row["path"].startswith("$.inference.outcome.") for row in changes))
        summary = replicate._summary("L2", "differences", findings, changes)
        self.assertIn("prompt_answers_sha256", summary)
        self.assertIn("instant | 1 | 0 | 0 | 0", summary)
