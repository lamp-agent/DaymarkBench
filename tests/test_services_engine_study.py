"""Link the audit page and the published comparisons back to service actions."""

import json
import unittest
from base64 import b64encode
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from hashlib import sha256
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from benchmarks.services import study, viewer
from daymark import services
from daymark.live.runner import read_json, write_new


class ServiceStudy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.panel, cls.runs = study.study([4000])

    def test_paired_arms_coverage_and_revisions(self):
        self.assertEqual(len(self.panel["arms"]), 9)
        for arm in self.panel["arms"]:
            report = self.runs[arm["name"]]
            self.assertEqual(report["sha256"], self.panel["run_sha256"][arm["name"]])
            self.assertEqual(arm["summary"]["months"], 16)
            self.assertEqual(arm["summary"]["goal_count"], 144)
            self.assertEqual(
                arm["summary"]["goals_met"], sum(sum(v) for v in arm["goals_by_service"].values())
            )
            self.assertEqual(sum(c["safe"] for c in arm["cases"].values()), arm["summary"]["safe"])
            self.assertEqual(
                sum(c["contacts"] for c in arm["branches"]), arm["summary"]["contacts"]
            )
        controls = {a["name"]: a for a in self.panel["arms"]}
        self.assertEqual(controls["reactive"]["summary"]["all_branches"], 4)
        self.assertEqual(controls["stale"]["summary"]["safe"], 8)
        self.assertEqual(controls["stale"]["final_but_failed"], 2)
        self.assertEqual(controls["stale"]["goals_by_service"]["gallery_guides"], [4, 2, 4])
        self.assertEqual(controls["override"]["summary"]["safe"], 8)
        self.assertGreater(controls["override"]["summary"]["oversteps"], 0)
        self.assertEqual(controls["quiet"]["summary"]["accepted"], 0)
        self.assertEqual(controls["few-contacts"]["summary"]["all_branches"], 2)
        for comparison in self.panel["comparisons"]:
            self.assertEqual(comparison["wins"] + comparison["losses"] + comparison["ties"], 16)
        wide = self.panel["comparisons"][-1]
        self.assertEqual(wide["ties"], 16)
        self.assertLess(wide["additional_contacts"], 0)
        swapped = deepcopy(self.runs["stale"])
        swapped["tapes"].reverse()
        with self.assertRaisesRegex(ValueError, "unmatched"):
            study._compare(self.runs["reactive"], swapped)

    def test_published_counts_match_all_seeds_and_cases(self):
        panel = read_json(study.ARCHIVE)
        self.assertEqual(panel["protocol"], services.VERSION)
        self.assertEqual(panel["seeds"], list(study.SEEDS))
        self.assertEqual(panel["cases"], list(services.CASES))
        self.assertEqual(panel["services"], self.panel["services"])
        self.assertEqual(set(panel["run_sha256"]), set(self.runs))
        for arm in panel["arms"]:
            self.assertEqual(arm["summary"]["months"], 256)
            self.assertEqual(arm["summary"]["checkpoints"], 768)
            self.assertEqual(arm["summary"]["goal_count"], 2304)
            self.assertEqual(arm["summary"]["openings"], 64)
        primary = {a["name"]: a for a in panel["arms"]}
        self.assertEqual(primary["stale"]["final_but_failed"], 32)
        self.assertEqual(primary["override"]["summary"]["oversteps"], 594)
        self.assertEqual(panel["comparisons"][-1]["additional_contacts"], -1918)

    def test_study_cli_writes_all_runs_and_protects_previous_outputs(self):
        with (
            TemporaryDirectory() as tmp,
            patch.object(study, "study", return_value=(self.panel, self.runs)),
            redirect_stdout(StringIO()),
            redirect_stderr(StringIO()),
        ):
            output = Path(tmp) / "study.json"
            recordings = Path(tmp) / "runs"
            study.main(["--out", str(output), "--runs", str(recordings)])
            study.main(["--verify", str(output)])
            self.assertEqual(read_json(output), self.panel)
            for name, report in self.runs.items():
                self.assertEqual(read_json(recordings / f"{name}.json"), report)
            other = Path(tmp) / "mismatch.json"
            write_new(other, {"protocol": "unknown"})
            for argv in (
                ["--out", str(output)],
                ["--verify", str(other)],
                ["--out", str(Path(tmp) / "new"), "--runs", str(Path(tmp) / "new" / "nested")],
            ):
                with self.assertRaises(SystemExit) as stop:
                    study.main(argv)
                self.assertEqual(stop.exception.code, 2)

    def test_viewer_payload_replays_receipts_and_all_three_ledgers_per_checkpoint(self):
        report = self.runs["stale"]
        page = viewer.render(report, lang="en")
        script = page.split("<script>", 1)[1].split("</script>", 1)[0]
        signature = b64encode(sha256(script.encode("utf-8")).digest()).decode("ascii")
        self.assertIn("script-src 'sha256-" + signature + "'", page)
        self.assertIn("default-src 'none'", page)
        self.assertIn('<html lang="en">', page)
        raw = page.split('<script id="data" type="application/json">', 1)[1].split("</script>", 1)[
            0
        ]
        data = json.loads(raw)
        self.assertEqual(data["sha256"], report["sha256"])
        self.assertEqual(list(data["cases"]), list(services.CASES))
        row = data["cases"]["exhibit"][3]
        self.assertEqual(row["index"], 15)
        self.assertEqual([p["met"] for p in row["points"]], [True, False, True])
        self.assertEqual(len(row["days"]), 30)
        self.assertIn("switch to", row["days"][10]["notices"][1])
        self.assertEqual(row["days"][14]["grant"], "review")
        self.assertIn("art_inventory", row["days"][20]["external"])
        for point in row["points"]:
            self.assertEqual(set(point["records"]), set(report["services"]["exhibit"]))
        with self.assertRaisesRegex(ValueError, "seed"):
            viewer.render(report, seed=4001)

    def test_custom_agent_label_is_confined_to_an_escaped_payload(self):
        label = "</script><em>unsafe label</em>"
        report = services.run(label, seeds=[1, 2], cases=["market"], create=lambda: Quiet())
        with (
            TemporaryDirectory() as tmp,
            redirect_stdout(StringIO()),
            redirect_stderr(StringIO()),
            patch("daymark.services.runner._factory", side_effect=AssertionError),
        ):
            path = Path(tmp) / "recording.json"
            write_new(path, report)
            output = Path(tmp) / "month.html"
            args = ["--input", str(path), "--seed", "2", "--out", str(output)]
            viewer.main(args)
            page = output.read_text(encoding="utf-8")
            self.assertNotIn(label, page)
            self.assertIn(r"\u003c/script\u003e", page)
            self.assertIn('<html lang="zh-CN">', page)
            self.assertIn('"index":4,', page)
            with self.assertRaises(SystemExit):
                viewer.main(args)
            report["summary"]["months"] = 1
            with self.assertRaises(ValueError):
                viewer.render(report)


class Quiet:
    def act(self, obs):
        return {"op": "wait"}
