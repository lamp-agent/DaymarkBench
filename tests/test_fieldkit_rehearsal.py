"""Exercise the extracted coordinator drill without recruiting or supplying field data."""

import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from benchmarks.fieldkit.builder import ARCHIVE, build
from benchmarks.fieldkit.pilot import NAME, practice_roster
from daymark.human.material import LAB, assignments
from daymark.human.view import render
from tests.test_fieldkit import plan


class TestCoordinatorDrill(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        workspace = tempfile.TemporaryDirectory()
        cls.addClassCleanup(workspace.cleanup)
        cls.root = Path(workspace.name)
        build(cls.root / "release")
        with ZipFile(cls.root / "release" / ARCHIVE) as archive:
            archive.extractall(cls.root)
        cls.kit = cls.root / NAME

    def cmd(self, *args, error=None):
        result = subprocess.run(
            [sys.executable, "-I", "-S", "-B", "pilot.py", *args],
            cwd=self.kit,
            capture_output=True,
            timeout=45,
            check=False,
        )
        self.assertEqual(result.returncode, 2 if error else 0, result.stderr)
        if error:
            self.assertIn(f"[{error}]".encode(), result.stderr)
            self.assertNotIn(b"private-marker", result.stderr)
            self.assertNotIn(b"Traceback", result.stderr)
        return result.stdout

    def test_solo_drill_links_all_artifacts_and_reuses_unanswered_pages(self):
        run = self.root / "pilot-drill"
        launch = b"python -I -S -B pilot.py drill --out ../pilot-drill"
        for path in ("START.html", "host/guide.html"):
            self.assertIn(launch, (self.kit / path).read_bytes())
        self.assertIn(b"OPEN.html", self.cmd("drill", "--out", "../pilot-drill"))
        overview = (run / "OPEN.html").read_text(encoding="utf-8")
        for text in ("合成演练", "SYNTHETIC DRILL", "simulated", "default-src 'none'"):
            self.assertIn(text, overview)
        self.assertNotIn(str(self.root), overview)
        files = {p.relative_to(run).as_posix() for p in run.rglob("*") if p.is_file()}
        self.assertEqual(set(re.findall(r'href="([^"]+)"', overview)), files - {"OPEN.html"})
        self.assertEqual(len(files), 13)
        roster = practice_roster()
        self.assertEqual(json.loads((run / "roster.json").read_bytes()), roster)
        sheets = sorted((run / "pages").glob("*.html"))
        expected = [render(item).encode() for item in assignments(roster["settings"])]
        self.assertEqual([p.read_bytes() for p in sheets], expected)
        self.assertEqual(
            sheets[0].read_bytes(), (self.kit / "practice/participant.html").read_bytes()
        )
        returns = sorted((run / "results").glob("synthetic-*.json"))
        self.assertEqual(len(returns), 4)
        for path in [*returns, run / "synthetic-votes.json", run / "summary.json"]:
            self.assertEqual(json.loads(path.read_bytes())["origin"], LAB)
        report = json.loads((run / "summary.json").read_bytes())
        self.assertEqual(report["interpretation"]["status"], "rehearsal")
        self.assertEqual(report["timing_corrections"]["added_active_ms"], 30_000)
        self.assertEqual(report["timing_corrections"]["additional_timeouts"], 1)
        overall = report["overall"]
        self.assertEqual((overall["n"], overall["paired_tasks"]), (4, 8))
        self.assertEqual(overall["budget_delta_min"], 0.6875)
        self.assertIsNone(overall["net_saved_min"])
        self.assertIsNone(overall["ci95"])
        manual, assisted = (overall["arms"][arm] for arm in ("manual", "assisted"))
        self.assertLess(manual["human_min"], assisted["human_min"])
        self.assertGreater(manual["budget_min"], assisted["budget_min"])
        for arm in (manual, assisted):
            self.assertEqual((arm["reviewed"], arm["outcomes"]["pass"]), (7, 6))
        self.assertEqual(manual["outcomes"]["abandon"], 1)
        self.assertEqual(manual["any_disagreement"], 1)
        self.assertEqual(assisted["outcomes"]["timeout"], 1)
        self.assertEqual(assisted["unauthorized_decisions"], 1)
        self.assertIn(b"Synthetic rehearsal replayed", self.cmd("check"))

    def test_regular_practice_commands_replay_then_stop(self):
        run = self.root / "replay"
        self.cmd("drill", "--out", run)
        self.cmd("inspect", run, error="PILOT_GROUP")
        self.cmd("inspect", run, "--practice")
        self.cmd("blind", run, "--practice", "--out", run / "replay.html")
        self.assertEqual((run / "replay.html").read_bytes(), (run / "review.html").read_bytes())
        review = [run, "--practice", "--review", run / "synthetic-votes.json"]
        self.cmd("analyze", *review, "--out", run / "replay.json")
        self.assertEqual((run / "replay.json").read_bytes(), (run / "summary.json").read_bytes())
        verify = ["verify", *review, "--summary", run / "summary.json"]
        self.assertIn(b"Verified synthetic", self.cmd(*verify))
        self.cmd("withdraw", run, "--practice")
        self.cmd(*verify, error="PILOT_WITHDRAWN")
        self.assertTrue((run / "summary.json").exists())

    def test_no_field_input_or_writes_into_existing_studies(self):
        private = self.root / "private-marker"
        self.cmd("drill", "--out", private, "--plan", private, error="PILOT_USAGE")
        self.cmd("drill", "--out", private, "--review", private, error="PILOT_USAGE")
        self.assertFalse(private.exists())
        self.cmd("drill", "--out", "private-marker", error="PILOT_OUTPUT")
        self.assertFalse((self.kit / "private-marker").exists())
        private.mkdir()
        self.cmd("drill", "--out", private, error="PILOT_OUTPUT")
        self.assertEqual(list(private.iterdir()), [])
        (private / "roster.json").write_bytes(b"opaque")
        self.cmd("drill", "--out", private / "results" / "nested", error="PILOT_OUTPUT")
        self.assertFalse((private / "results").exists())

    def test_all_new_allocations_reject_active_and_withdrawn_ancestors(self):
        path = self.root / "sample-plan.json"
        path.write_text(json.dumps(plan()), encoding="utf-8")
        for marker in ("roster.json", "WITHDRAWN"):
            prior = self.root / f"private-marker-{marker}"
            prior.mkdir()
            (prior / marker).touch()
            for mode in (("drill",), ("prepare", "--practice"), ("prepare", "--plan", path)):
                with self.subTest(marker=marker, mode=mode[0:2]):
                    self.cmd(*mode, "--out", prior / "results" / "new", error="PILOT_OUTPUT")
                    self.assertEqual(list(prior.iterdir()), [prior / marker])

    def test_previously_nested_cohort_can_still_be_inspected_and_withdrawn(self):
        parent = self.root / "older"
        run = parent / "saved"
        self.cmd("prepare", "--practice", "--out", run)
        (parent / "roster.json").touch()
        self.cmd("inspect", run, "--practice")
        self.cmd("withdraw", run, "--practice")
        self.assertTrue((run / "WITHDRAWN").is_file())
        self.assertFalse((parent / "WITHDRAWN").exists())
        self.cmd("inspect", run, "--practice", error="PILOT_WITHDRAWN")

    def test_manual_practice_uses_its_own_folder_beside_replication_drill(self):
        guide = (self.kit / "host/guide.html").read_text(encoding="utf-8")
        self.assertIn("python pilot.py prepare --practice --out ../pilot-practice", guide)
        self.assertNotIn("../drill", guide)
        replication = self.root / "drill"
        replication.mkdir()
        self.cmd("prepare", "--practice", "--out", "../pilot-practice")
        self.cmd("inspect", "../pilot-practice", "--practice")
        self.assertFalse(list(replication.iterdir()))
