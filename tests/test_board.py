"""Public rows and offline pages remain reproducible and preserve provenance."""

import base64
import json
import unittest
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from benchmarks.board import comparisons, data, research, site
from daymark import sdk, submission
from daymark.live.runner import write_new
from examples.sdk_agent import Observer


class BoardTests(unittest.TestCase):
    def test_scores_link_to_evidence_from_the_published_edition(self):
        for version, ref in (
            ("2.0.0.dev0", "main"),
            ("2.0.0rc1", "v2.0.0rc1"),
            ("2.0.0", "v2.0.0"),
        ):
            with self.subTest(version=version), patch.object(data, "__version__", version):
                row = next(data._reference())
                self.assertEqual(
                    row["url"], f"{data.GITHUB}/blob/{ref}/benchmarks/board/controls.json"
                )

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

    def test_schedule_comparison_keeps_the_reference_ledger(self):
        source = research._load("journey/order.json")
        renewal = research._load("journey/robustness.json")
        overview = research.calendar_counts(source, renewal)
        self.assertEqual(len(overview["schedules"]), 24)
        counts = overview["schedules"]["PLAT"]
        self.assertEqual(counts["resolved"], {"shared": 1625, "reserve": 1721})
        self.assertEqual(counts["errors_left"], {"shared": 1215, "reserve": 1456})
        source["schedules"]["TPLA"]["totals"]["shared"]["contacts"] -= 1
        with self.assertRaisesRegex(ValueError, "calendar totals"):
            research.calendar_counts(source, renewal)
        source["schedules"]["TPLA"]["totals"]["shared"]["contacts"] += 1
        source["ranges"]["met"][0] -= 1
        with self.assertRaisesRegex(ValueError, "order sensitivity"):
            research.calendar_counts(source, renewal)
        source["seeds"].reverse()
        with self.assertRaisesRegex(ValueError, "service order panel"):
            research.calendar_counts(source, renewal)

    def test_quick_start_still_recovers_the_parcel_only(self):
        cue, clock = [sdk.evaluate("proactive", agent=k, seeds=[2000]) for k in ("cue", "clock")]
        self.assertEqual(cue["summary"]["resolved"], 0)
        self.assertEqual(clock["summary"]["resolved"], 1)
        self.assertEqual(clock["summary"]["missed"], 2)
        result = sdk.compare(cue, clock)
        self.assertTrue(result["gate"]["ok"])
        self.assertEqual(result["changes"][0]["fixed"], ["parcel"])

    def test_complete_site_requires_workflow_order_comparison(self):
        with (
            patch.object(site, "board", return_value={"rows": []}),
            patch.object(site, "evidence", return_value={"orders": None}),
        ):
            self.assertIsNone(site.build()["research"]["orders"])
            with self.assertRaisesRegex(ValueError, "missing workflow order"):
                site.build(complete=True)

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
        menu = facts["menu"]["checkpoints"]
        self.assertEqual(len(menu), 15)
        constant = menu["smol2_17"]
        self.assertEqual(constant["reverse"]["feasible_dates"], 76)
        self.assertEqual(menu["tiny11"]["forward"]["letter"], "A/F")
        self.assertEqual(
            [(constant[k]["dates"], constant[k]["edits"]) for k in ("forward", "reverse")],
            [(0, 3), (78, 15)],
        )
        flowers = facts["recovery"]["examples"]["inspection"]
        self.assertEqual((flowers["first_locked"], flowers["first_failure"]), (2, 14))
        recording = flowers["modes"]["recorded"]
        repair = flowers["modes"]["nearest"]
        self.assertEqual(recording["violations"], [26, 28])
        self.assertFalse(recording["passed"])
        self.assertEqual(repair["changed"], [3, 26, 30])
        self.assertTrue(repair["passed"])
        self.assertEqual(
            facts["recovery"]["examples"]["deadline"]["modes"]["latest"]["changed"],
            [7, 17, 30],
        )
        timing = facts["timing"]["rates"]
        self.assertEqual([r["slack"]["safe"] for r in timing.values()], [232, 222, 207, 182, 132])
        cross = facts["signals"]["cells"]["P"]
        self.assertEqual([cross[k]["errors_found"] for k in ("P", "I")], [393, 438])
        self.assertEqual((cross["min"], cross["max"]), (38, 62))
        survey = facts["survey"]["submissions"]
        for model, change in (("a", 164), ("r", -27)):
            figures = survey[model]["options"]["4"]
            self.assertEqual(figures["reviews"], 8232)
            self.assertEqual(figures["support"] - figures["self"], change)

    def test_studies_reject_misaligned_comparisons(self):
        signal = research._load("signals/review.json")
        ties = research._load("signals/ties.json")
        signal["summary"]["cells"]["PI"]["correct"] += 1
        signal["summary"]["cells"]["PI"]["errors_left"] -= 1
        with self.assertRaisesRegex(ValueError, "changed a prediction"):
            comparisons.signals(signal, ties)
        survey = research._load("twin/second_opinion.json")
        survey["submissions"]["r"]["budgets"][1]["reviews"] += 1
        with self.assertRaisesRegex(ValueError, "unmatched survey"):
            comparisons.retests(survey)
        timing = research._load("connections/results.json")
        timing["summary"]["timing"]["25"]["slack"]["expected_counts"]["safe"] += 1
        with self.assertRaisesRegex(ValueError, "timing cell"):
            comparisons.timing(timing)
