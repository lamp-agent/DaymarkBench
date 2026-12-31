"""Synthetic return packets and the portable command. No benchmark or inference runs."""

import io
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from zipfile import ZipFile

from benchmarks.replication import __main__ as kit
from benchmarks.replication import preflight as check
from benchmarks.replication.replicate import difference, encoded, inventory, manifest_for, sha


def archive(*, extended=True, different_manifest=False):
    files = {
        "replicate.py": b"raise RuntimeError('never execute the supplied edition')",
        "EXPECTED.json": encoded({"primary": {"outcome": {"sample": 2}}}),
        "TASKS.json": b"{}",
    }
    if extended:
        files["benchmarks/replication/execution.py"] = b""
    files["MANIFEST.json"] = encoded(manifest_for(inventory(files)))
    if different_manifest:
        files["TASKS.json"] = b"null"
    out = io.BytesIO()
    with ZipFile(out, "w") as package:
        for name, data in files.items():
            package.writestr(check.PREFIX + name, data)
    return out.getvalue()


def packet(release, level, *, submitted, sample=2, incomplete=False):
    findings = {"offline": {"primary": {"outcome": {"sample": sample}}}}
    changes = list(difference(release.reference, findings["offline"], "$.offline"))
    if level == "L2":
        inference = findings["inference"] = {
            "acquisition": {"instant": {}, "ledger": {}},
            "outcome": {"sample": 2},
        }
        if release.extended:
            inference["prompt_comparison"] = {
                arm: {"frozen": {}, "new": {}} for arm in ("instant", "ledger")
            }
    elif level == "L3":
        draw = findings["blind"] = {
            "format": "holdout-exchange-1",
            "commitment": "1" * 64,
            "final_receipt": "2" * 64,
            "outcome_sha256": "3" * 64,
            "report_sha256": "4" * 64,
            "sessions": 8,
            "metrics": {"paths": 8},
        }
        if release.extended:
            draw.update(view="raw", prefix_disagreements=0, execution={"status": "matched"})
    if incomplete:
        findings = {}
        changes = [{"path": "$.rebuild", "expected": "complete", "observed": "failure"}]
    evidence = {
        "level": level,
        "status": "incomplete" if incomplete else "differences" if changes else "matched",
        "external_validation": "pending",
        "manifest_sha256": release.manifest,
        "findings": findings,
        "environment": {
            "python": "3.10",
            "implementation": "CPython",
            "os": "private-marker" if submitted else "demo",
            "isolated": True,
            "no_site": True,
        },
    }
    form = {
        "state": "blank",
        "level": level,
        "manifest_sha256": release.manifest,
        "evidence_sha256": sha(encoded(evidence)),
        "differences_sha256": sha(encoded(changes)),
        **dict.fromkeys(check.BLANK),
    }
    if submitted:
        form.update(
            state="submitted",
            team_code="private-marker",
            archive_sha256=release.archive,
            finished_utc="2000-01-02T00:00:00Z",
            **dict.fromkeys(check.DECLARATIONS, False),
        )
    return {
        "receipt.json" if submitted else "receipt.template.json": encoded(form),
        "REPORT.md": b"synthetic private-marker",
        "evidence.json": encoded(evidence),
        "differences.json": encoded(changes),
    }


class ReceiptChecks(TestCase):
    def setUp(self):
        data = archive()
        self.edition = check.edition(data, sha(data))
        self.left = packet(self.edition, "L1", submitted=True)
        self.right = packet(self.edition, "L1", submitted=False)

    def test_independent_pin_and_manifest_inventory_are_both_checked(self):
        with self.assertRaisesRegex(check.Problem, "ARCHIVE"):
            check.edition(archive(), "0" * 64)
        bad = archive(different_manifest=True)
        with self.assertRaisesRegex(check.Problem, "MANIFEST"):
            check.edition(bad, sha(bad))

    def test_typed_form_exact_hashes_and_explicit_utc(self):
        for key, invalid, reason in [
            ("state", "blank", "NOT_SUBMITTED"),
            ("team_code", "private marker@example", "TEAM_CODE"),
            ("finished_utc", "2000-02-31T00:00:00Z", "UTC"),
            ("finished_utc", "2000-01-02T00:00:00+02:00", "UTC"),
            ("level", "L3", "LEVEL"),
            ("manifest_sha256", "0" * 64, "MANIFEST"),
            ("archive_sha256", "0" * 64, "ARCHIVE"),
            ("evidence_sha256", "0" * 64, "RETURN_DIGEST"),
            ("differences_sha256", "0" * 64, "RETURN_DIGEST"),
            ("extra", "private-marker", "RETURN_FORM"),
            *((name, 1, "DECLARATIONS") for name in check.DECLARATIONS),
        ]:
            with self.subTest(field=key), self.assertRaisesRegex(check.Problem, reason):
                form = json.loads(self.left["receipt.json"])
                form[key] = invalid
                check.compare(
                    self.edition, "L1", {**self.left, "receipt.json": encoded(form)}, self.right
                )
        for filename in ("evidence.json", "differences.json"):
            with self.assertRaisesRegex(check.Problem, "RECOUNT_DIGEST"):
                check.compare(
                    self.edition,
                    "L1",
                    self.left,
                    {**self.right, filename: self.right[filename] + b" "},
                )
        with self.assertRaisesRegex(check.Problem, "RETURN_FORM"):
            check.compare(
                self.edition, "L1", {**self.left, "receipt.json": b'{"x":1,"x":1}'}, self.right
            )

    def test_old_and_current_evidence_are_checked_against_their_own_edition(self):
        for extended in (True, False):
            data = archive(extended=extended)
            release = check.edition(data, sha(data))
            for level in ("L1", "L2", "L3"):
                result = check.compare(
                    release,
                    level,
                    packet(release, level, submitted=True),
                    packet(release, level, submitted=False),
                )
                self.assertEqual(result["status"], "checks_match")
                self.assertTrue(result["environment_differs"])
                self.assertNotIn("private-marker", json.dumps(result))

    def test_identical_claims_still_need_the_disclosed_differences(self):
        left, right = [
            packet(self.edition, "L1", submitted=sub, sample=True) for sub in (True, False)
        ]
        for record, form_name in ((left, "receipt.json"), (right, "receipt.template.json")):
            form = json.loads(record[form_name])
            rows = json.loads(record["differences.json"])
            rows[0]["observed"] = 1  # JSON true and 1 must never be treated as interchangeable.
            record["differences.json"] = encoded(rows)
            form["differences_sha256"] = sha(encoded(rows))
            record[form_name] = encoded(form)
        with self.assertRaisesRegex(check.Problem, "DIFFERENCES"):
            check.compare(self.edition, "L1", left, right)
        other = packet(self.edition, "L1", submitted=False, sample=1)
        result = check.compare(self.edition, "L1", left, other)
        self.assertEqual(result["status"], "mismatch")
        self.assertEqual(result["issues"], ["FINDINGS"])

    def test_inference_differences_are_rebuilt_in_recorded_order(self):
        reported = []
        for submitted in (True, False):
            files = packet(self.edition, "L2", submitted=submitted)
            form_name = "receipt.json" if submitted else "receipt.template.json"
            form = json.loads(files[form_name])
            evidence = json.loads(files["evidence.json"])
            evidence["status"] = "differences"
            inference = evidence["findings"]["inference"]
            inference["prompt_comparison"]["ledger"] = {
                "frozen": {"prompts": 2},
                "new": {"prompts": 3},
            }
            inference["outcome"]["sample"] = 3
            rows = [
                {
                    "path": "$.inference.prompt_comparison.ledger.prompts",
                    "expected": 2,
                    "observed": 3,
                },
                {"path": "$.inference.outcome.sample", "expected": 2, "observed": 3},
            ]
            files["evidence.json"], files["differences.json"] = encoded(evidence), encoded(rows)
            form["evidence_sha256"] = sha(files["evidence.json"])
            form["differences_sha256"] = sha(files["differences.json"])
            files[form_name] = encoded(form)
            reported.append(files)
        result = check.compare(self.edition, "L2", *reported)
        self.assertEqual(result["status"], "differences_reproduced")
        self.assertEqual(result["returned_differences"], 2)
        reported[0]["REPORT.md"] += b"stale"
        self.assertEqual(check.compare(self.edition, "L2", *reported)["issues"], ["REPORT"])


class PortablePreflight(TestCase):
    def test_demo_and_private_workflow_have_distinct_exit_codes_and_no_identity_output(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            pin = kit.build(root / "edition")
            public = root / "edition" / kit.ARCHIVE
            with ZipFile(public) as package:
                package.extractall(root)
            source = root / "private-marker.zip"
            source.write_bytes(archive())
            release = check.edition(source.read_bytes(), sha(source.read_bytes()))

            def run(name, expected, *args):
                out = root / name
                cmd = [
                    sys.executable,
                    "-I",
                    "-S",
                    "-B",
                    "replicate.py",
                    "preflight",
                    *args,
                    "--out",
                    out,
                ]
                proc = subprocess.run(
                    cmd, cwd=root / kit.NAME, capture_output=True, timeout=30, check=False
                )
                self.assertEqual(proc.returncode, expected, proc.stdout + proc.stderr)
                self.assertNotIn(b"private-marker", proc.stdout + proc.stderr)
                self.assertEqual(
                    {x.name for x in out.iterdir()}, {"PREFLIGHT.md", "preflight.json"}
                )
                for path in out.iterdir():
                    self.assertNotIn(b"private-marker", path.read_bytes())
                record = json.loads((out / "preflight.json").read_bytes())
                self.assertEqual(record["external_validation"], "pending")
                self.assertEqual(record["human_review"], "required")
                return record

            demo = run("public-demo", 0, "--demo", "--archive", public, "--sha256", pin)
            self.assertEqual(demo["status"], "demo")
            self.assertEqual(
                [row["status"] for row in demo["examples"]],
                ["checks_match", "differences_reproduced", "mismatch"],
            )
            args = ["--archive", source, "--sha256", release.archive, "--level", "L1"]
            for expected, left, right, status in [
                (0, 2, 2, "checks_match"),
                (1, 1, 1, "differences_reproduced"),
                (2, 2, 2, "incomplete"),
                (3, 1, 0, "mismatch"),
            ]:
                inputs = []
                for submitted, sample in ((True, left), (False, right)):
                    directory = root / f"private-marker-{expected}-{submitted}"
                    directory.mkdir()
                    items = packet(
                        release, "L1", submitted=submitted, sample=sample, incomplete=expected == 2
                    )
                    for k, v in items.items():
                        (directory / k).write_bytes(v)
                    inputs.extend(["--returned" if submitted else "--recomputed", directory])
                returned = inputs[1]
                original = (returned / "differences.json").read_bytes()
                result = run(status, expected, *args, *inputs)
                self.assertEqual(result["status"], status)
                self.assertEqual((returned / "differences.json").read_bytes(), original)
            same = run("same", 3, *args, "--returned", returned, "--recomputed", returned)
            self.assertEqual(same["issues"], ["SAME_INPUT"])
