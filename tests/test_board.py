"""Public rows and offline pages remain reproducible and preserve provenance."""

import base64
import json
import unittest
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from benchmarks.board import data, site
from daymark import sdk, submission
from daymark.live.runner import write_new
from examples.sdk_agent import Observer


class BoardTests(unittest.TestCase):
    def test_no_global_rank_or_cohort_mismatch(self):
        rows = list(data._reference())
        self.assertEqual(len(rows), 56)
        self.assertEqual(len({r["cohort"] for r in rows}), 15)
        self.assertTrue(all(r["origin"] == "project" and r["family"] == "reference" for r in rows))
        self.assertTrue(all(r["metrics"]["requests"] is None for r in rows))
        self.assertTrue(all("rank" not in r for r in rows))
        data._check_protocols(rows)
        bad = deepcopy(rows[0])
        bad["scenario_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "unmatched"):
            data._check_protocols(rows + [bad])

    def test_model_calls_and_simulated_decisions_remain_separate(self):
        row = data._panel("q27", "instant", "delegation")
        self.assertEqual(row["metrics"]["primary"], 4)
        self.assertEqual(row["metrics"]["denominator"], 128)
        self.assertEqual(row["metrics"]["decisions"], 2048)
        self.assertEqual(row["metrics"]["requests"], 239)
        rules = next(r for r in data._reference() if r["track"] == "delegation")
        self.assertEqual(row["scenario_sha256"], rules["scenario_sha256"])
        self.assertNotEqual(row["cohort"], rules["cohort"])

    def test_transfer_excludes_last_step_repairs(self):
        rows = list(data._transfer())
        self.assertEqual([r["metrics"]["primary"] for r in rows], [2, 8])
        self.assertEqual([r["metrics"]["requests"] for r in rows], [240, 240])
        self.assertEqual([r["metrics"]["details"]["manual_rescues"] for r in rows], [102, 16])

    def test_untrusted_entries_cannot_become_project_rows(self):
        with TemporaryDirectory() as tmp:
            entry = submission.package(
                sdk.evaluate(**submission.settings("studio"), create=Observer),
                "studio",
                team="DaymarkBench",
                revision="v1",
                architecture="direct",
                runtime="Ollama",
                model="Claimed",
            )
            write_new(Path(tmp) / (entry["sha256"] + ".json"), entry)
            with patch("daymark.connect.resolve", side_effect=AssertionError):
                rows = list(data._submitted(tmp))
            self.assertEqual(len(rows), 1)
            r = rows[0]
            self.assertEqual((r["origin"], r["family"]), ("community", "community"))
            self.assertEqual(r["metrics"]["requests"], 0)
            self.assertIsNone(r["metrics"]["elapsed_ms"])
            self.assertEqual(r["source"], entry["sha256"])

    def test_pages_serialize_text_without_executable_content(self):
        payload = {"label": "</script><img src=x>&", "中文": "©"}
        page = site.render(payload)
        self.assertNotIn("</script><img", page)
        encoded = page.split('id="archive" type="application/json">')[1].split("</script>")[0]
        self.assertEqual(json.loads(encoded), payload)
        script = page.split("<script>")[1].split("</script>")[0]
        expected = base64.b64encode(sha256(script.encode()).digest()).decode()
        self.assertIn("script-src 'sha256-" + expected + "'", page)
        self.assertEqual(page.count("<script"), 2)
        self.assertNotIn("@@DATA@@", page)

    def test_site_path_is_fresh_and_verifier_fails_on_extra_files(self):
        payload = {"board": {"rows": []}, "research": {}}
        with (
            TemporaryDirectory() as tmp,
            patch.object(site, "build", return_value=payload),
            patch.object(site, "_reviews", return_value=[]),
        ):
            target = Path(tmp) / "web"
            site.site(target)
            site.site(target, verify=True)
            with self.assertRaises(ValueError):
                site.site(target)
            (target / "unexpected.txt").write_text("other")
            with self.assertRaisesRegex(ValueError, "file list"):
                site.site(target, verify=True)

    def test_budget_plot_and_intervention_read_observed_values(self):
        facts = site.evidence()
        self.assertEqual(
            [facts["limits"][n]["resolved"]["delta"] for n in range(2, 7)], [550, 322, 96, 53, 39]
        )
        self.assertEqual(facts["limits"][4]["errors_left"]["delta"], 241)
        self.assertEqual(len(facts["examples"]), 8)
        self.assertEqual(facts["coverage"]["paths"], 13824)
        self.assertEqual(
            facts["dependencies"]["services"], {"personal": 30, "proactive": 4, "lifelong": 3}
        )
        cases = facts["dependencies"]["cases"]
        self.assertEqual(len(cases), 10)
        self.assertEqual(sum(x["counts"]["omissions"] for x in cases.values()), 7272)
        self.assertEqual([row["met"] for row in cases["exhibit"]["after"]], [False, True, True])
        self.assertTrue(all(row["met"] for x in cases.values() for row in x["before"]))
        history = facts["changes"]["profiles"]
        self.assertEqual(set(history), {"ramp", "step", "steady", "return"})
        self.assertEqual(history["ramp"]["counts"]["recent"]["passed"], 18847)
        self.assertLess(history["steady"]["delta"]["ci95"][1], 0)
        self.assertGreater(history["ramp"]["delta"]["ci95"][0], 0)
        self.assertEqual(facts["selection"]["eligible"], 938)
        self.assertEqual(facts["selection"]["gain"]["decision"], "inconclusive")
        self.assertEqual(facts["selection"]["errors"]["fair"], 1582)
