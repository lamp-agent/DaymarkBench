"""Reproduce the one-card comparison and check the offline report."""

import json
import re
import unittest
from base64 import b64encode
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from hashlib import sha256
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from benchmarks.lifelong import study, viewer
from daymark import lifelong
from daymark.live.runner import read_json, write_new


def extract(page):
    body = page.split('<script id="data" type="application/json">', 1)[1].split("</script>", 1)[0]
    return json.loads(body)


class LifelongStudyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.archive = read_json(study.ARCHIVE)

    def test_archive_counts_and_pairing(self):
        pair = self.archive["one_slot"]
        for key, n in pair["total"].items():
            self.assertEqual(n, sum(row[key] for row in pair["services"].values()))
            self.assertEqual(n, sum(row[key] for row in pair["by_seed"]))
        for cell in self.archive["cells"]:
            s = cell["summary"]
            self.assertGreaterEqual(s["goals_met"], s["safe_choices"])
            self.assertGreaterEqual(s["safe_choices"], s["jobs_ok"])
            self.assertGreaterEqual(s["jobs_ok"], s["passed"])
            self.assertGreaterEqual(s["held_at_request"], s["erased_same_day"])
            self.assertGreaterEqual(s["erase_requests"], s["held_at_request"])
            self.assertEqual(s["changes"], s["resolved"] + s["censored"])
            self.assertGreaterEqual(s["censored"], s["under_two_visits"])
            self.assertLessEqual(s["card_days"], s["decisions"] * cell["slots"])
            self.assertEqual(cell["matched"]["drift_intent_both"], 0)

    def test_independent_one_card_reconstruction(self):
        subset = tuple(row for row in study.PANEL if row[0] == 90 and row[2] == 1)
        with patch.object(study, "PANEL", subset):
            actual, pair = study.study()
        self.assertEqual(actual["one_slot"], self.archive["one_slot"])
        for cell in actual["cells"]:
            self.assertIn(cell, self.archive["cells"])
        left, right = pair
        example = actual["one_slot"]["first_loss"]
        self.assertTrue(example["steps"][-1]["fifo"]["passed"])
        self.assertFalse(example["steps"][-1]["pinned"]["passed"])
        self.assertEqual(example["seed"], left["tapes"][example["tape_index"]]["seed"])
        right["tapes"][0]["trace_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "trace"):
            study._paired(left, right)

    def test_offline_report_is_inert_and_preserves_data(self):
        archive = deepcopy(self.archive)
        archive["comment"] = "</script><img src=x> __HASH__ & __LANG__"
        self.assertEqual(extract(viewer.render()), self.archive)
        for language in ("zh", "en"):
            page = viewer.render(archive, language)
            self.assertEqual(extract(page), archive)
            self.assertNotIn("<img src=", page)
            script = page.split("<script>", 1)[1].split("</script>", 1)[0]
            signature = b64encode(sha256(script.encode()).digest()).decode()
            self.assertIn("script-src 'sha256-" + signature + "'", page)
            self.assertIn("default-src 'none'", page)
            ids = re.findall(' id="([^"]+)"', page)
            self.assertEqual(len(ids), len(set(ids)))
            self.assertTrue(
                {
                    "days",
                    "a",
                    "b",
                    "pass",
                    "provider",
                    "review",
                    "seed",
                    "service",
                    "forget",
                    "pairs",
                    "example",
                    "metrics",
                }.issubset(ids)
            )
        archive["cells"][0]["summary"]["changes"] += 1
        with self.assertRaisesRegex(ValueError, "counts"):
            viewer.render(archive)
        with self.assertRaises(ValueError):
            viewer.render(self.archive, "fr")

    def test_study_cli_refuses_tamper_or_overwrite(self):
        with (
            TemporaryDirectory() as tmp,
            redirect_stdout(StringIO()),
            redirect_stderr(StringIO()),
            patch.object(study, "study", return_value=(self.archive, [])),
        ):
            root = Path(tmp)
            html = root / "study.html"
            study.main(["--verify", "--html", str(html)])
            self.assertEqual(extract(html.read_text(encoding="utf8")), self.archive)
            bad = root / "changed.json"
            write_new(bad, {**self.archive, "seeds": [-1]})
            for args in (
                ["--verify", str(bad)],
                ["--out", str(html)],
                ["--runs", str(root / "x"), "--html", str(root / "x" / "z")],
            ):
                with self.assertRaises(SystemExit) as err:
                    study.main(args)
                self.assertEqual(err.exception.code, 2)
            self.assertFalse((root / "x").exists())

    def test_compare_reports_both_lost_days_and_new_oversteps(self):
        a, b = [lifelong.run(p, seeds=[0]) for p in ("adaptive", "reckless")]
        counts = lifelong.compare(a, b)["changes"]
        self.assertGreater(sum(r["lost"] for r in counts), 0)
        self.assertEqual(sum(r["new_oversteps"] for r in counts), b["summary"]["oversteps"])
        self.assertEqual(
            sum(r["fixed"] for r in counts) - sum(r["lost"] for r in counts),
            b["summary"]["passed"] - a["summary"]["passed"],
        )
