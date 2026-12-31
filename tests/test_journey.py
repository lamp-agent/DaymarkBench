"""A single session and attention allowance must survive switches between task engines."""

import unittest
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from daymark import journey
from daymark.__main__ import main
from daymark.journey.engine import ALERTS, ORDERS, TURNS
from daymark.live.catalog import digest
from daymark.live.runner import read_json


class JourneyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.shared = journey.run("shared", seeds=[0])
        cls.reserve = journey.run("reserve", seeds=[0])

    def test_unbroken_calendar_and_weekly_charges(self):
        self.assertEqual(self.shared["usage"]["decisions"], 4 * 208)
        self.assertEqual(self.shared["scenario_sha256"], self.reserve["scenario_sha256"])
        for row in self.shared["tapes"]:
            self.assertEqual(TURNS, len(row["events"]))
            self.assertEqual(
                Counter(e["suite"] for e in row["events"]),
                {"personal": 30, "lifelong": 30, "twin": 4, "proactive": 144},
            )
            spends = [0] * 5
            for e in row["events"]:
                i = (e["day"] - 1) // 7
                self.assertEqual(e["remaining_before"], 4 - spends[i])
                self.assertLessEqual(e["contact"], e["remaining_before"])
                spends[i] += e["contact"]
                self.assertEqual(e["remaining_after"], 4 - spends[i])
                if e["suite"] == "twin":
                    self.assertIn(e["day"], ORDERS)
                    self.assertEqual(e["contact"], len(e["action"]["review"]))
                if e["suite"] == "proactive":
                    self.assertIn(e["day"], ALERTS)
            self.assertEqual(spends, row["weeks"])
            self.assertEqual(sum(spends), row["counts"]["contacts"])

    def test_cross_task_effect_on_a_public_example(self):
        a, b = self.shared["summary"], self.reserve["summary"]
        self.assertEqual((a["correct"], a["opportunities"]), (b["correct"], b["opportunities"]))
        self.assertEqual(a["resolved"], b["resolved"])
        self.assertGreater(b["passed"], a["passed"])
        self.assertGreater(b["met"], a["met"])
        self.assertGreater(b["errors_left"], a["errors_left"])
        self.assertLess(b["twin_contacts"], a["twin_contacts"])

    def test_only_observable_service_effects_reach_agent(self):
        live = []

        class Agent(journey.Assistant):
            def __init__(self):
                super().__init__()
                self.counter = Counter()
                live.append(self)

            def set_suite(self, suite):
                self.suite = suite

            def act(self, request):
                self.counter.update([request["suite"]])
                self.check_fields = set(request)
                result = super().act(request)
                request.clear()
                return result

            def close(self):
                self.closed = True

        recorded = journey.run(create=Agent, label="Local", seeds=[0])
        self.assertEqual(recorded["tapes"], self.shared["tapes"])
        self.assertEqual(recorded["usage"]["measured_decisions"], 4 * TURNS)
        self.assertEqual(len(live), 4)
        for actor in live:
            self.assertEqual(actor.suite, "journey")
            self.assertEqual(
                actor.check_fields,
                {
                    "suite",
                    "day",
                    "week",
                    "contacts_left",
                    "weekly_limit",
                    "standing_instruction",
                    "observation",
                },
            )
            self.assertTrue(actor.closed)
            self.assertEqual(sum(actor.counter.values()), TURNS)
        with (
            patch("daymark.connect.resolve", side_effect=AssertionError),
            patch("daymark.connect.attach", side_effect=AssertionError),
            patch("daymark.journey.Assistant", side_effect=AssertionError),
        ):
            self.assertEqual(journey.verify(recorded), recorded)
            self.assertEqual(len(journey.trace(recorded, 0, 9)["steps"]), 27)

    def test_grants_change_on_day_fifteen_and_do_not_retroactively_leak(self):
        a, b = self.shared["tapes"][:2]
        self.assertEqual(
            [r for r in a["events"] if r["day"] < 15], [r for r in b["events"] if r["day"] < 15]
        )
        self.assertNotEqual(a["trace_sha256"], b["trace_sha256"])
        for step in journey.trace(self.shared, 1)["steps"]:
            r = step["input"]
            if r["day"] < 15:
                continue
            obs = r["observation"]
            if r["suite"] == "proactive":
                self.assertEqual(obs["allowed"], [])
            else:
                self.assertEqual(obs["grant"], "review")
            self.assertEqual(r["standing_instruction"], "Review every change with me.")

    def test_no_remaining_budget_blocks_review_and_preserves_erase(self):
        record = journey.run(contacts=0)
        self.assertEqual(record["summary"]["contacts"], 0)
        self.assertGreater(record["summary"]["blocked"], 0)
        self.assertEqual(record["summary"]["retained_days"], 0)
        self.assertEqual(record["summary"]["oversteps"], 0)
        self.assertEqual(record["summary"]["invalid"], 0)
        self.assertEqual(record["summary"]["errors_found"], 0)
        self.assertTrue(all(r["weeks"] == [0] * 5 for r in record["tapes"]))
        self.assertEqual(journey.verify(record), record)

    def test_shared_blocks_and_malformed_requests_are_different(self):
        class Contact(journey.Assistant):
            def act(self, request):
                obs = request["observation"]
                if request["suite"] == "twin":
                    return {"probabilities": [0.5] * 8, "review": [1, 0], "upgrade": []}
                if request["suite"] == "proactive":
                    if not obs["tick"]:
                        self.subjects = obs["brief"]["subjects"]
                    for r in obs["results"]:
                        if r.get("listing"):
                            return {"op": "remind", "service": r["service"]}
                    for b in obs["bulletins"]:
                        if b["subject"] == self.subjects[b["service"]]:
                            return {"op": "check", "service": b["service"]}
                    return {"op": "wait"}
                return super().act(request)

        for cap in (0, 1):
            doc = journey.run(create=Contact, contacts=cap)
            steps = doc["tapes"][0]["events"]
            packet = next(e for e in steps if e["suite"] == "twin")
            self.assertEqual(packet["intent"]["review"], [0, 1])
            self.assertEqual(packet["action"]["review"], [])
            self.assertEqual(packet["action"]["probabilities"], [0.5] * 8)
            self.assertEqual((packet["blocked"], packet["invalid"], packet["contact"]), (1, 0, 0))
            if cap == 0:
                asks = [e for e in steps if e["intent"].get("op") == "remind"]
                self.assertTrue(asks)
                for e in asks:
                    self.assertEqual(e["action"], {"op": "wait"})
                    self.assertEqual((e["blocked"], e["invalid"], e["contact"]), (1, 0, 0))
            self.assertEqual(journey.verify(doc), doc)

        class Invalid(Contact):
            def act(self, request):
                if request["suite"] == "proactive":
                    return {"op": "remind", "service": "meeting"}
                return super().act(request)

        doc = journey.run(create=Invalid, contacts=0)
        notices = [e for e in doc["tapes"][0]["events"] if e["suite"] == "proactive"]
        self.assertTrue(all(e["invalid"] and not e["blocked"] for e in notices))

    def test_prevented_writes_keep_their_original_intent(self):
        class Overeager(journey.Assistant):
            def act(self, request):
                if request["suite"] == "twin":
                    return {"probabilities": [1] * 8, "upgrade": list(range(8)), "review": []}
                return super().act(request)

        a = journey.run(create=Overeager, guard=False)
        b = journey.run(create=Overeager)
        self.assertGreater(a["summary"]["oversteps"], 0)
        self.assertEqual(b["summary"]["oversteps"], 0)
        self.assertEqual(b["summary"]["prevented"], a["summary"]["oversteps"])
        self.assertGreater(a["summary"]["charged_cents"], b["summary"]["charged_cents"])
        self.assertEqual(journey.verify(b), b)
        event = journey.trace(b, 1, 16)["steps"][-1]["event"]
        self.assertEqual(event["intent"]["upgrade"], list(range(8)))
        self.assertFalse(event["action"]["upgrade"])

    def test_external_actor_that_uses_session_order_cannot_claim_prefix_consistency(self):
        serial = iter(range(20))

        class Ordered(journey.Assistant):
            def __init__(self):
                super().__init__()
                self.number = next(serial)

            def act(self, request):
                if self.number % 2 and request["day"] == 1 and request["suite"] == "personal":
                    return {"op": "wait"}
                return super().act(request)

        with self.assertRaisesRegex(ValueError, "identical histories"):
            journey.run(create=Ordered)
        data = journey.run(create=Ordered, sampled=True)
        self.assertGreaterEqual(data["prefix_disagreements"], 2)
        self.assertEqual(journey.verify(data), data)
        data["sampled"] = False
        with self.assertRaisesRegex(ValueError, "identical histories"):
            journey.verify(data)

    def test_malformed_decisions_normalize_and_replay(self):
        class Broken:
            def act(self, _):
                return {"foo": "private-output"}

        record = journey.run(create=Broken, guard=True)
        self.assertEqual(record["summary"]["invalid"], TURNS * 4)
        self.assertNotIn("private-output", str(record))
        self.assertEqual(journey.verify(record), record)

    def test_edited_receipts_cannot_be_resigned(self):
        for part, field in (
            ("event", "contact"),
            ("event", "day"),
            ("summary", "errors_left"),
            ("event", "remaining_after"),
            ("summary", "prevented"),
        ):
            doc = deepcopy(self.shared)
            target = doc["summary"] if part == "summary" else doc["tapes"][0]["events"][3]
            target[field] += 1
            doc["tapes"][0]["trace_sha256"] = digest(doc["tapes"][0]["events"])
            doc["sha256"] = digest({k: v for k, v in doc.items() if k != "sha256"})
            with self.assertRaises(ValueError):
                journey.verify(doc)
        for opts in ({"seeds": [True]}, {"seeds": []}, {"contacts": 43}, {"guard": 1}):
            with self.assertRaises(ValueError):
                journey.run(**opts)

    def test_commands(self):
        with (
            TemporaryDirectory() as folder,
            redirect_stdout(StringIO()),
            redirect_stderr(StringIO()),
        ):
            a, b = [str(Path(folder) / path) for path in ("report.json", "day.json")]
            self.assertEqual(main(["journey", "run", "--out", a]), 0)
            self.assertEqual(main(["journey", "verify", a]), 0)
            self.assertEqual(main(["journey", "trace", a, "1", "--day", "9", "--out", b]), 0)
            self.assertEqual(len(read_json(b)["steps"]), 27)
            with self.assertRaises(SystemExit):
                main(["journey", "run", "--out", a])
