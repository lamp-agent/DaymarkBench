"""The common package must work outside the checkout with standard-library Python."""

import contextlib
import io
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from benchmarks.replication import __main__ as kit
from benchmarks.replication import protocol, replicate
from daymark.holdout import blind
from daymark.live.catalog import digest
from daymark.live.runner import read_json


class Distribution(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.release = self.root / "common"
        self.hash = kit.build(self.release)
        self.zip = self.release / kit.ARCHIVE
        self.sidecar = self.release / kit.CHECKSUM

    def test_exact_inventory_and_repeatable_bytes(self):
        self.assertEqual(set(self.release.iterdir()), {self.zip, self.sidecar})
        self.assertEqual(self.sidecar.read_text("ascii"), f"{self.hash}  {kit.ARCHIVE}\n")
        with self.assertRaises(ValueError):
            kit.build(self.release)
        self.assertEqual(kit.archive(), self.zip.read_bytes())
        with ZipFile(self.zip) as package:
            self.assertIsNone(package.testzip())
            prefix = kit.NAME + "/"
            self.assertTrue(all(k.startswith(prefix) for k in package.namelist()))
            files = {k[len(prefix) :]: package.read(k) for k in package.namelist()}
            self.assertEqual(len(files), len(package.namelist()))
        manifest = json.loads(files.pop("MANIFEST.json"))
        self.assertEqual(manifest, replicate.manifest_for(replicate.inventory(files)))
        self.assertEqual(manifest["planned_teams"], 3)
        self.assertEqual(manifest["external_validation"], "pending")
        self.assertIn("START.html", files)
        self.assertIn("README.zh-CN.md", files)
        self.assertIn("daymark/holdout/blind.py", files)
        self.assertEqual(
            sorted(k.rsplit("/", 1)[-1] for k in files if "/records/" in k),
            ["q27-instant.json", "q27-ledger.json"],
        )
        self.assertTrue(
            all(k.endswith((".py", ".md", ".json", ".html")) or k == "LICENSE" for k in files)
        )
        self.assertFalse(any("private" in k or "__pycache__" in k for k in files))
        self.assertEqual(json.loads(files["TASKS.json"]), protocol.tasks())
        self.assertEqual(digest(json.loads(files["EXPECTED.json"])), protocol.REFERENCE_SHA256)

    def test_verified_standalone_replay(self):
        self.assertEqual(kit.verify(self.release), self.hash)
        result = read_json(kit.HERE / "EXPECTED.json")
        self.assertEqual(
            set(result["controls"]), {"personal", "proactive", "lifelong", "digital_twin"}
        )
        for group in result["controls"].values():
            a, b = group["agents"].values()
            self.assertEqual(a["tapes"], b["tapes"])
            self.assertNotEqual(a["counts"], b["counts"])
        pair = result["primary"]["outcome"]
        for arm in pair["arms"].values():
            self.assertEqual(arm["audit"]["decisions"], 2048)
            self.assertEqual(arm["audit"]["summary"][0]["safe"], 4)
        row = pair["comparison"]["rows"][0]
        self.assertEqual((row["fixed"], row["regressed"]), (2, 2))
        self.assertIsNone(row["effects"]["safe"]["opening_interval95"])
        self.assertFalse(pair["positive"])

    def test_recomputed_sidecar_cannot_bless_a_different_zip(self):
        with contextlib.redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit):
            kit.main(["--verify", str(self.root / "private-qa-marker")])
        self.assertIn("[REPL_VERIFY]", err.getvalue())
        self.assertNotIn("private-qa-marker", err.getvalue())
        data = self.zip.read_bytes() + b"trailing content"
        self.zip.write_bytes(data)
        with self.assertRaisesRegex(ValueError, "checksum"):
            kit.verify(self.release)
        self.sidecar.write_bytes(kit.checksum(data))
        with self.assertRaisesRegex(ValueError, "archive"):
            kit.verify(self.release)

    def _command(self, *args, status=2):
        result = subprocess.run(
            [sys.executable, "-I", "-S", "-B", "replicate.py", *args],
            cwd=self.root / kit.NAME,
            capture_output=True,
            timeout=90,
            check=False,
        )
        self.assertEqual(result.returncode, status, result.stdout + result.stderr)
        self.assertNotIn(b"private-qa-marker", result.stdout + result.stderr)
        self.assertNotIn(b"Traceback", result.stderr)
        return result.stdout + result.stderr

    def test_manifest_details_are_not_disclosed_in_discrepancy_reports(self):
        with ZipFile(self.zip) as z:
            z.extractall(self.root)
        folder = self.root / kit.NAME
        index = folder / "MANIFEST.json"
        index.write_bytes(replicate.encoded({**read_json(index), "draft": "private-qa-marker"}))
        self.assertIn(b"[REPL_KIT]", self._command("--out", "../review", status=1))
        for p in (self.root / "review").iterdir():
            self.assertNotIn(b"private-qa-marker", p.read_bytes())
        self.assertEqual(
            read_json(self.root / "review" / "differences.json")[0]["path"], "$.manifest"
        )
        self.assertIn(b"[REPL_KIT]", self._command("exchange", "rehearse", "--out", "../practice"))
        self.assertFalse((self.root / "practice").exists())

    def test_exchange_accepts_original_records_without_disclosing_local_paths(self):
        with ZipFile(self.zip) as z:
            z.extractall(self.root)
        # Create a public example through the original API, then read it with the portable CLI.
        practice = self.root / "private-qa-marker"
        record = blind.rehearse(practice)
        hash_ = record["registration"]["commitment"]
        receipt = record["final_receipt"]
        group = ["--vault", practice / "vault", "--commitment", hash_]
        check = self._command(
            "exchange",
            "verify",
            *group,
            "--receipt",
            receipt,
            "--report",
            practice / "report.json",
            status=0,
        )
        self.assertIn(b"both scoring implementations", check)
        duplicate = self._command(
            "exchange", "receive", *group, "--answers", practice / "response-1.json"
        )
        self.assertIn(b"[ROUND_ACCEPTED]", duplicate)
        incomplete = self.root / "private-qa-marker-missing"
        incomplete.mkdir()
        for name in ("private.json", "registration.json"):
            shutil.copyfile(practice / "vault" / name, incomplete / name)
        early = self._command(
            "exchange",
            "score",
            "--vault",
            incomplete,
            "--commitment",
            hash_,
            "--receipt",
            receipt,
            "--out",
            "../too-early.json",
        )
        self.assertIn(b"[ROUND_MISSING]", early)
        self.assertFalse((self.root / "too-early.json").exists())
        mixed = self._command(
            "exchange",
            "respond",
            "--request",
            practice / "request-2.json",
            "--commitment",
            hash_,
            "--previous",
            "0" * 64,
            "--agent",
            "constraints",
            "--out",
            "../mismatched-response.json",
        )
        self.assertIn(b"[ROUND_LINK]", mixed)
        self.assertFalse((self.root / "mismatched-response.json").exists())
        error = self._command("exchange", "unknown-private-qa-marker")
        self.assertIn(b"[ROUND_USAGE]", error)
        self.assertIn(
            b"[REPL_USAGE]", self._command("--out", "../x", "--typo", "private-qa-marker")
        )

    def test_portable_failure_codes_separate_frozen_and_practice_materials(self):
        cases = {
            ("L2", "copied frozen acquisition"): "L2_FROZEN",
            ("L2", "wrong arm or layout"): "L2_DESIGN",
            ("L3", "public rehearsal is ineligible"): "L3_REHEARSAL",
            ("L3", "private-qa-marker"): "L3_RELEASE",
        }
        for (stage, reason), expected in cases.items():
            code = replicate._failure(ValueError(reason), stage)
            self.assertEqual(code, expected)
            report = replicate._summary(stage, "incomplete", {}, [], code)
            self.assertIn(code, report)
            self.assertNotIn("private-qa-marker", report)
            self.assertTrue(all(replicate.GUIDANCE[code]))

    def test_tampering_stops_before_import_and_returns_redacted_differences(self):
        with ZipFile(self.zip) as package:
            package.extractall(self.root)
        folder = self.root / kit.NAME
        changed = folder / "daymark/__init__.py"
        changed.write_text("raise AssertionError('unexpected import')", encoding="utf-8")
        command = [sys.executable, "-I", "-S", "-B", "replicate.py", "--out", "../result"]
        first = subprocess.run(command, cwd=folder, capture_output=True, check=False)
        self.assertEqual(first.returncode, 1)
        out = self.root / "result"
        evidence = read_json(out / "evidence.json")
        self.assertEqual(evidence["findings"], {})
        self.assertEqual(evidence["external_validation"], "pending")
        entries = read_json(out / "differences.json")
        self.assertTrue(any("daymark/__init__.py" in row["path"] for row in entries))
        form = read_json(out / "receipt.template.json")
        self.assertEqual(form["state"], "blank")
        self.assertIsNone(form["team_code"])
        self.assertEqual(
            form["evidence_sha256"], replicate.sha((out / "evidence.json").read_bytes())
        )
        self.assertFalse((out / "receipt.json").exists())
        repeated = subprocess.run(command, cwd=folder, capture_output=True, check=False)
        self.assertEqual(repeated.returncode, 2)
        self.assertEqual(read_json(out / "evidence.json"), evidence)
        self.assertNotIn(str(self.root), json.dumps(evidence))

    def test_packaged_blind_entry_is_usable_and_rehearsal_is_ineligible(self):
        with ZipFile(self.zip) as package:
            package.extractall(self.root)
        command = [
            sys.executable,
            "-E",
            "-s",
            "-S",
            "-B",
            "-m",
            "daymark.holdout",
            "blind",
            "rehearse",
            "--out",
            "../practice",
        ]
        result = subprocess.run(command, cwd=self.root / kit.NAME, capture_output=True, check=False)
        self.assertEqual(result.returncode, 0)
        practice = self.root / "practice"
        record = read_json(practice / "report.json")
        commitment = record["registration"]["commitment"]
        receipt = record["final_receipt"]
        self.assertEqual(blind.verify(practice / "vault", commitment, receipt, record), record)
        with self.assertRaisesRegex(ValueError, "rehearsal"):
            protocol.released(practice, commitment, receipt)


class InferenceRecords(unittest.TestCase):
    def test_reusing_either_frozen_record_is_not_fresh_inference(self):
        with self.assertRaisesRegex(ValueError, "copied"):
            protocol.compare_panel(protocol.RECORDS)

    def test_timing_is_outside_the_decision_comparison(self):
        # Synthetic timing perturbation exercises the comparator only. No model calls.
        with TemporaryDirectory() as directory:
            for arm in protocol.RAW:
                name = f"q27-{arm}.json"
                record = read_json(protocol.RECORDS / name)
                record["responses"][0][-1] += 1
                record["usage"]["elapsed_ms"] += 1
                del record["sha256"]
                record["sha256"] = digest(record)
                (Path(directory) / name).write_bytes(replicate.encoded(record))
            result = protocol.compare_panel(directory)
        frozen = read_json(kit.HERE / "EXPECTED.json")["primary"]
        self.assertEqual(frozen["outcome"], result["outcome"])
        self.assertNotEqual(frozen["acquisition"], result["acquisition"])

    def test_wrong_arm_and_malformed_response_do_not_reach_scoring(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "q27-instant.json"
            path.write_bytes((protocol.RECORDS / "q27-ledger.json").read_bytes())
            with self.assertRaisesRegex(ValueError, "arm or layout"):
                protocol.compare_panel(directory)
            data = read_json(protocol.RECORDS / path.name)
            data["responses"][0][1] = "Z"
            del data["sha256"]
            data["sha256"] = digest(data)
            path.write_bytes(replicate.encoded(data))
            with self.assertRaisesRegex(ValueError, "response"):
                protocol.compare_panel(directory)

    def test_differences_preserve_type_and_exact_json_location(self):
        self.assertEqual(
            list(replicate.difference({"observed": [True, 2]}, {"observed": [1, 2]})),
            [{"path": "$.observed[0]", "expected": True, "observed": 1}],
        )
