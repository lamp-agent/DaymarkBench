"""Check what a candidate release can establish from the published evidence."""

import gzip
import io
import json
import unittest
import zlib
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from unittest.mock import patch

from benchmarks import distribution, publication, readiness
from daymark.live.runner import read_json


class EvidenceTest(unittest.TestCase):
    def test_non_object_evidence_is_invalid_even_when_external_work_is_pending(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "input.json"
            for value in (None, [], 1, "value", True):
                path.write_text(json.dumps(value), encoding="utf-8")
                with (
                    self.subTest(value=value),
                    patch.object(
                        readiness, "inventory", side_effect=lambda: readiness._signed(path)
                    ),
                    redirect_stderr(io.StringIO()) as log,
                ):
                    with self.assertRaises(SystemExit) as exc:
                        readiness.main(["--require-final"])
                    self.assertEqual(exc.exception.code, 2)
                    self.assertIn("expected a JSON object in input.json", log.getvalue())

    def test_truncated_workflow_archive_names_the_record(self):
        schedule = ({"name": "example"},)
        filename = "example.json.gz"
        table = {
            "assignments_sha256": readiness.digest(schedule),
            "workflows": {"example": {}},
            "acquisitions": {filename: "unused"},
        }
        table["sha256"] = readiness._sha(table)
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "workflow_order"
            records = folder / "records"
            records.mkdir(parents=True)
            (folder / "results.json").write_text(json.dumps(table), encoding="utf-8")
            (records / filename).write_bytes(gzip.compress(b"{}\n")[:-1])
            with (
                patch.object(readiness, "FOLDER", root),
                patch.object(readiness.order, "SCHEDULE", schedule),
                patch.object(readiness.order, "RECORDS", records),
                patch.object(
                    readiness, "inventory", side_effect=lambda: readiness._order(["example"])
                ),
                redirect_stderr(io.StringIO()) as log,
                self.assertRaises(SystemExit) as exc,
            ):
                readiness.main(["--out", str(root / "inventory.json"), "--require-local"])
            self.assertEqual(exc.exception.code, 2)
            self.assertIn("invalid workflow archive example.json.gz", log.getvalue())
            self.assertFalse((root / "inventory.json").exists())

    def test_unreadable_archive_or_malformed_nested_evidence_is_an_input_error(self):
        for error in (EOFError(), zlib.error("damaged stream"), AttributeError("wrong shape")):
            with (
                self.subTest(error=error),
                patch.object(readiness, "inventory", side_effect=error),
                redirect_stderr(io.StringIO()) as log,
            ):
                with self.assertRaises(SystemExit) as exc:
                    readiness.main(["--require-final"])
                self.assertEqual(exc.exception.code, 2)
                self.assertIn(str(error) or type(error).__name__, log.getvalue())

    def test_one_layout_cannot_count_as_a_checkpoint(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for index, layout in enumerate(("forward", "reverse")):
                name = f"q27-{layout}.json"
                copyfile(readiness.panel.RECORDS / name, folder / name)
                self.assertEqual(len(readiness._paired(folder, ["q27"])), index)
            with self.assertRaisesRegex(ValueError, "duplicate checkpoint"):
                readiness._paired(folder, ["q27", "q27"])
            for layout in ("forward", "reverse"):
                copyfile(folder / f"q27-{layout}.json", folder / f"other-{layout}.json")
            with self.assertRaisesRegex(ValueError, "unexpected model"):
                readiness._paired(folder, ["other"])

    def test_only_correctly_labeled_complete_runs_count(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for layout in ("forward", "reverse"):
                name = f"q27-{layout}.json"
                copyfile(readiness.panel.RECORDS / name, root / name)
            path = root / "q27-reverse.json"
            entry = read_json(path)
            entry["usage"]["decisions"] -= 1
            path.write_text(json.dumps(entry), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "changed evidence"):
                readiness._paired(root, ["q27"])
            entry["sha256"] = readiness._sha(entry)
            path.write_text(json.dumps(entry), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "unexpected model"):
                readiness._paired(root, ["q27"])

    def test_year_requires_daily_actions(self):
        row = {
            "agent": "adaptive",
            "session": "decision",
            "slots": 3,
            "days": 365,
            "summary": {"timelines": 2, "decisions": 730},
        }
        self.assertEqual(readiness._horizon([row, row, {**row, "slots": 2, "days": 1000}]), [365])
        for timelines, decisions in ((0, 0), (2, 729), (1, 366)):
            row["summary"] = {"timelines": timelines, "decisions": decisions}
            with self.assertRaisesRegex(ValueError, "matching run"):
                readiness._horizon([row])

    def test_matched_recount_requires_the_same_distance_evidence(self):
        result = readiness._recovery()
        self.assertEqual(result["recorded_months"], 1920)
        self.assertEqual(result["distinct_months"], 982)
        self.assertEqual(result["pairs"], 15)
        self.assertEqual(result["distinct_pairs"], 13)
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "recount.json"
            data = read_json(readiness.matched.REPORT)
            with patch.object(readiness.matched, "REPORT", path):
                self.assertIsNone(readiness._recovery())
                data["recovery_sha256"] = "0" * 64
                data["sha256"] = readiness._sha(data)
                path.write_text(json.dumps(data), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "different matched sample"):
                    readiness._recovery()

    def test_two_kits_are_not_two_completed_studies(self):
        self.assertEqual(readiness.EXTERNAL, {"human_studies": 0, "replication_teams": 0})
        local = {**readiness.TARGETS, **readiness.EXTERNAL}
        result = readiness._status(local)
        self.assertTrue(result["engineering_complete"])
        self.assertFalse(result["final_ready"])
        self.assertEqual(result["pending"], list(readiness.EXTERNAL))
        self.assertFalse(readiness._status({**local, "checkpoints": 14})["engineering_complete"])
        self.assertTrue(readiness._status(readiness.TARGETS)["final_ready"])
        for value in (True, 1.0, -1, "1"):
            with self.assertRaisesRegex(ValueError, "criterion set"):
                readiness._status({**local, "human_studies": value})
        with self.assertRaisesRegex(ValueError, "criterion set"):
            readiness._status({k: v for k, v in local.items() if k != "replication_teams"})

    def test_kit_rehearsals_never_count_as_research_returns(self):
        items = readiness._handoff()
        for key, module in {**readiness.handoff.ROLES, "coordinator": readiness.handoff}.items():
            self.assertEqual(items[key]["archive"], module.ARCHIVE)
            self.assertGreater(items[key]["bytes"], 0)
            self.assertEqual(len(items[key]["sha256"]), 64)
        self.assertEqual(items["observations"]["rows_per_split"], {"test": 116, "validation": 58})
        local = readiness._status({**readiness.TARGETS, **readiness.EXTERNAL})
        pending = distribution._external(local["criteria"])
        self.assertEqual(pending["human_trial"]["completed_studies"], 0)
        self.assertEqual(pending["external_replication"]["accepted_teams"], 0)
        self.assertEqual({row["status"] for row in pending.values()}, {"pending"})
        advanced = readiness._status({**readiness.TARGETS, "replication_teams": 2})
        manifest = distribution._external(advanced["criteria"])
        self.assertEqual(manifest["human_trial"]["status"], "completed")
        self.assertEqual(manifest["external_replication"]["accepted_teams"], 2)
        self.assertEqual(manifest["external_replication"]["status"], "pending")
        self.assertEqual(manifest["external_replication"]["target"], 3)

    def test_cli_distinguishes_pending_evidence_and_altered_snapshot(self):
        local = {**readiness.TARGETS, **readiness.EXTERNAL}
        with (
            patch.object(readiness, "inventory", return_value=readiness._status(local)) as build,
            TemporaryDirectory() as tmp,
            redirect_stdout(io.StringIO()),
            redirect_stderr(io.StringIO()),
        ):
            path = str(Path(tmp) / "readiness.json")
            self.assertEqual(readiness.main(["--out", path, "--require-local"]), 0)
            self.assertEqual(readiness.main(["--verify", path, "--require-final"]), 1)
            build.return_value = readiness._status(local, missing_reports=["workflow_order"])
            self.assertEqual(readiness.main(["--require-local"]), 1)
            with self.assertRaises(SystemExit) as exc:
                readiness.main(["--verify", path])
            self.assertEqual(exc.exception.code, 2)

    def test_materials_only_include_a_matching_candidate_report_and_paper(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "assets"
            target.mkdir()
            source = root / "paper"
            source.mkdir()
            path = root / "checklist.json"
            data = b"example publication"
            (source / distribution.PAPER).write_bytes(data)
            report = {
                "engineering_complete": True,
                "evidence": {"paper": {"pdf_sha256": sha256(data).hexdigest()}},
            }
            with (
                patch.object(readiness, "CHECKLIST", path),
                patch.object(distribution, "ROOT", root),
                patch.object(readiness, "inventory", return_value=report) as build,
            ):
                path.write_text(json.dumps({**report, "engineering_complete": 1}), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "checklist differs"):
                    distribution._evidence(target)
                path.write_text(json.dumps(report), encoding="utf-8")
                build.return_value = {"engineering_complete": False}
                with self.assertRaisesRegex(ValueError, "incomplete"):
                    distribution._evidence(target)
                build.return_value = report
                self.assertEqual(distribution._evidence(target), report)
                self.assertEqual((target / distribution.READINESS).read_bytes(), path.read_bytes())
                self.assertEqual((target / distribution.PAPER).read_bytes(), data)


class PublicationTest(unittest.TestCase):
    def test_archived_stable_release_and_site(self):
        item = publication.receipts()
        self.assertTrue(item["sdk"]["wheel"].endswith("/" + publication.WHEEL))
        self.assertEqual(item["sdk"]["version"], "1.9.0")
        self.assertEqual(item["board"]["archived_release"], item["sdk"]["release"])
        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            (path / publication.RELEASE_SUMS).write_bytes(b"other release")
            with self.assertRaisesRegex(ValueError, "different file"):
                publication.verify_downloads(path)
            copyfile(publication.ROOT / "release.txt", path / publication.RELEASE_SUMS)
            (path / publication.WHEEL).write_bytes(b"incomplete wheel")
            with self.assertRaisesRegex(ValueError, "different file"):
                publication.verify_downloads(path)

    def test_manifest_changes_and_duplicate_names_are_detected(self):
        line = b"a" * 64 + b"  scores.json\n"
        with self.assertRaisesRegex(ValueError, "different published"):
            publication._sums(line, publication.SITE_HASH)
        for content in (line * 2, b"broken\n", b"a" * 64 + b"  review/..\n"):
            with self.assertRaisesRegex(ValueError, "unexpected published"):
                publication._sums(content, sha256(content).hexdigest())
