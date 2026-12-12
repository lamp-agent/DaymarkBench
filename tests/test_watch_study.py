"""Small independent checks for the public Watch experiment."""

import unittest
from unittest.mock import patch

from benchmarks import watch_study as ws
from daymark import watch
from daymark.live.runner import read_json


class WatchStudyTests(unittest.TestCase):
    def test_histogram_matches_full_report(self):
        for layout in watch.LAYOUTS:
            for policy in ("eager", "review"):
                with self.subTest(layout=layout, policy=policy):
                    _, row, _ = ws.measure(layout, 24, policy, (0, 1, 2))
                    expected = watch.run(
                        list(watch.WORLDS),
                        [0, 1, 2],
                        "custom" if policy == "review" else policy,
                        24,
                        create=ws.Review if policy == "review" else None,
                        layout=layout,
                    )["metrics"]
                    for key in expected.keys() & row["all"].keys():
                        self.assertEqual(row["all"][key], expected[key], key)

    def test_review_respects_quiet_and_current_threshold(self):
        policy = ws.Review()
        brief = {
            "world": "rail",
            "threshold": 20,
            "subject": "harbor",
            "quiet": [[10, 12]],
            "peaks": [],
            "horizon": 20,
        }
        record = {
            "id": "example",
            "confirmed": False,
            "subject": "harbor",
            "review": 10,
            "deadline": 14,
            "delay_minutes": 12,
        }

        def act(t, left, result=None):
            return policy.act({"time": t, "budget_left": left, "brief": brief, "result": result})

        self.assertEqual(act(0, 18), {"op": "check"})
        first = {"op": "check", "record": record, "threshold": 20}
        wait = act(0, 17, first)
        self.assertEqual(wait, {"op": "wait", "until": 12})
        self.assertEqual(act(12, 17, wait), {"op": "check"})
        updated = {"op": "check", "record": {**record, "confirmed": True}, "threshold": 10}
        self.assertEqual(act(12, 16, updated), {"op": "notify", "id": "example"})
        self.assertEqual(act(12, 16, {"op": "notify"}), {"op": "wait", "until": 15})

    def test_budget_and_replay(self):
        for cap in (0, 4, 144):
            report = watch.run(list(watch.WORLDS), [2, 4], "custom", cap, create=ws.Review)
            reviewed = watch.verify(report)
            self.assertEqual(reviewed["metrics"]["false_alerts"], 0)
            for day in reviewed["episodes"]:
                self.assertLessEqual(day["metrics"]["checks"], cap)
            if not cap:
                self.assertIsNone(reviewed["metrics"]["p95_delay_ticks"])

    def test_threshold_change_can_foil_sleep_until_expiry(self):
        report = watch.run(["rail"], [35], "custom", 144, create=ws.Review, layout="jitter")
        day = report["episodes"][1]
        missed = [e for e in day["opportunities"] if e["notified"] is None]
        self.assertEqual([e["id"] for e in missed], ["e6564"])
        self.assertEqual(missed[0]["eligible"], [62, 63, 64])
        self.assertEqual(day["change"]["time"], 62)
        self.assertEqual(day["metrics"]["false_alerts"], 0)

    def test_archive_denominators_and_values(self):
        data = read_json(ws.ARCHIVE)
        self.assertEqual(data["seeds"], list(range(50)))
        self.assertEqual(data["budgets"], [0, 4, 8, 12, 16, 24, 48, 96, 144])
        self.assertEqual(set(data["layouts"]), set(watch.LAYOUTS))
        for layout in data["layouts"].values():
            rows = layout["rows"]
            self.assertEqual(
                [(row["cap"], row["policy"]) for row in rows],
                [(b, p) for b in ws.BUDGETS for p in ws.POLICIES],
            )
            self.assertEqual(layout["sensitivity"], ws.sensitivity(rows))
            self.assertEqual(len({row["all"]["opportunities"] for row in rows}), 1)
            for comparison, cap in zip(layout["paired_hits"], ws.BUDGETS, strict=True):
                self.assertEqual(comparison["cap"], cap)
                by_policy = {r["policy"]: r["all"] for r in rows if r["cap"] == cap}
                for policy in ("adaptive", "review"):
                    self.assertEqual(
                        comparison["both"] + comparison[f"only_{policy}"],
                        by_policy[policy]["effective"],
                    )
                self.assertEqual(
                    sum(comparison.values()) - cap, by_policy["review"]["opportunities"]
                )
            for row in rows:
                m = row["all"]
                self.assertEqual(m["episodes"], 200)
                self.assertLessEqual(m["checks"], 200 * row["cap"])
                self.assertEqual(m["effective"] + m["false_alerts"], m["notifications"])
                self.assertLessEqual(m["dnd_violations"], m["false_alerts"])
                self.assertLessEqual(m["negative_episodes_alerted"], m["negative_episodes"])
                for key in (
                    "checks",
                    "effective",
                    "false_alerts",
                    "negative_episodes",
                    "delay_ticks",
                ):
                    self.assertEqual(m[key], row["rail"][key] + row["pantry"][key])
                if not row["cap"]:
                    self.assertEqual(m["notifications"], 0)
                    self.assertIsNone(m["precision"])

    def test_costs_and_tamper(self):
        sample = ws.study(seeds=(0,), budgets=(0, 4))
        row = {
            "effective": 4,
            "false_alerts": 2,
            "notifications": 6,
            "dnd_violations": 1,
            "checks": 10,
            "delay_ticks": 5,
            "episodes": 2,
        }
        self.assertAlmostEqual(ws.payoff(row, 0.1, 0.5, 0.2), -2)
        original = ws.study(seeds=(0,), budgets=(0, 4))
        self.assertEqual(original, sample)
        sample["layouts"]["jitter"]["rows"][0]["traces_sha256"] = "altered"
        with (
            patch.object(ws, "study", return_value=original),
            patch.object(ws, "read_json", return_value=sample),
            self.assertRaisesRegex(ValueError, "differs"),
        ):
            ws.main(["--verify"])
