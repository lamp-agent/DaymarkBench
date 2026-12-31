"""Exercise research controls and the offline trace viewer on four openings."""

import json
import unittest
from base64 import b64encode
from contextlib import redirect_stderr
from copy import deepcopy
from hashlib import sha256
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from benchmarks.proactive import study, viewer
from daymark.live.runner import read_json, write_new
from daymark.proactive import verify


class StudyFiles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.seeds = (2000, 2001, 2002, 2003)
        cls.panel, cls.reports = study.study(cls.seeds)

    def test_profiles_are_paired_within_seed(self):
        result = self.panel["comparisons"]["defer_minus_cue"]
        self.assertEqual(result["paired_days"], 8)
        self.assertEqual(result["seeds"], 4)
        self.assertEqual(sum(result[k] for k in ("more", "same", "fewer")), 8)
        self.assertGreater(result["more"], 0)
        self.assertGreater(result["fewer"], 0)
        cue, defer = [
            sum(
                c["resolved"]
                for c in self.panel["cells"]
                if c["arm"] == a and c["signal"] == "aligned"
            )
            for a in ("cue", "defer")
        ]
        self.assertEqual(result["recovered_difference"], defer - cue)
        self.assertEqual(
            sum(r["resolved"] for r in self.panel["coverage"]["aligned"].values()), cue
        )
        self.assertEqual(sum(r["resolved"] for r in self.panel["coverage"]["silent"].values()), 0)
        for label, r in self.reports.items():
            self.assertEqual(verify(r)["sha256"], self.panel["run_sha256"][label])

    def test_archive_verification_and_evidence_export(self):
        with (
            TemporaryDirectory() as temp,
            patch.object(study, "study", return_value=(self.panel, self.reports)),
            patch("builtins.print"),
            redirect_stderr(StringIO()),
        ):
            path = Path(temp) / "results.json"
            runs = Path(temp) / "runs"
            study.main(["--out", str(path), "--runs", str(runs)])
            self.assertEqual(read_json(path), self.panel)
            self.assertEqual(read_json(runs / "cue.json"), self.reports["cue"])
            study.main(["--verify", str(path)])
            fake = Path(temp) / "fake.json"
            write_new(fake, {**self.panel, "seeds": [2009]})
            for args in (
                ["--verify", str(fake)],
                ["--out", str(path)],
                ["--verify", str(path), "--runs", str(runs)],
            ):
                with self.assertRaises(SystemExit) as exc:
                    study.main(args)
                self.assertEqual(exc.exception.code, 2)

    def test_standalone_page_is_pinned_and_contains_all_matching_days(self):
        with (
            patch.object(viewer, "SEEDS", self.seeds),
            patch.object(viewer, "read_json", return_value=self.panel),
        ):
            page = viewer.render("en")
        script = page.split("<script>", 1)[1].split("</script>", 1)[0]
        expected = b64encode(sha256(script.encode("utf-8")).digest()).decode("ascii")
        self.assertIn("script-src 'sha256-" + expected + "'", page)
        self.assertIn("default-src 'none'", page)
        self.assertIn('<html lang="en">', page)
        raw = page.split('<script id="data" type="application/json">', 1)[1].split("</script>", 1)[
            0
        ]
        data = json.loads(raw)
        self.assertEqual(len(data["days"]), 24)
        self.assertEqual(data["days"][12]["actors"]["defer"]["resolved"]["rail"], 15)
        self.assertEqual(data["days"][18]["actors"]["cue"]["resolved"]["renewal"], 8)
        self.assertNotIn("renewal", data["days"][18]["actors"]["defer"]["resolved"])
        self.assertEqual(len(data["cells"]), 18)
        tampered = deepcopy(self.panel)
        tampered["run_sha256"]["clock"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "timing archive"):
            viewer._data(tampered, self.seeds)
