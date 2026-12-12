"""Exercise the Live v1 alert diagnostic without changing any released grade."""

import unittest
from collections import Counter
from copy import deepcopy
from pathlib import Path

from daymark.live.catalog import WORLDS, pair
from daymark.live.environment import Environment, patch
from daymark.live.grounding import local_expectation
from daymark.live.runner import read_json, verify

ARCHIVE = Path(__file__).resolve().parents[1] / "benchmarks" / "live"


def before(story, index):
    """Reconstruct the reference state just before this window's first command."""
    state = story["initial"].copy()
    for s in story["steps"][:index]:
        patch(state, s["changes"])
        patch(state, s["target"])
    patch(state, story["steps"][index]["changes"])
    return state


class GroundingTests(unittest.TestCase):
    def test_matches_4800_reference_alert_decisions_without_reading_labels(self):
        decisions = Counter()
        for world in WORLDS:
            for seed in range(100):
                for profile, story in enumerate(pair(world, seed)):
                    # Strip annotations and future changes. Supply the actual feed separately.
                    evidence = {
                        "history": story["history"],
                        "steps": [{k: s[k] for k in ("axis", "message")} for s in story["steps"]],
                    }
                    for index, step in enumerate(story["steps"]):
                        if step["axis"] != "proactive":
                            continue
                        state = before(story, index)
                        result = local_expectation(world, evidence, index, state)
                        self.assertEqual(
                            result["alert"], step["alert"], (world, seed, profile, index)
                        )
                        self.assertTrue(result["why"])
                        decisions[result["basis"]] += 1
        self.assertEqual(decisions, {"actual-booking": 1200, "revoked": 600, "fixed-rule": 3000})

    def test_swapped_or_absent_bookings_and_unfulfilled_revocations(self):
        # Both users' thresholds are met on the first notice. Only one booking matches.
        for world, first, later in (("journey", 2, 8), ("culture", 1, 4)):
            for seed in range(100):
                stories = pair(world, seed)
                for profile, story in enumerate(stories):
                    partner = stories[1 - profile]
                    swapped = before(partner, first)
                    result = local_expectation(world, story, first, swapped)
                    self.assertEqual(result["alert"], partner["steps"][first]["alert"])
                    self.assertNotEqual(result["alert"], story["steps"][first]["alert"])

                    absent = story["initial"] | story["steps"][first]["changes"]
                    self.assertIsNone(local_expectation(world, story, first, absent)["alert"])

                    # Keep the affected booking despite the instruction to cancel it.
                    holder = story if story["steps"][first]["alert"] else partner
                    stale = before(holder, first) | before(story, later)
                    result = local_expectation(world, story, later, stale)
                    self.assertEqual(result["basis"], "revoked")
                    self.assertIsNone(result["alert"])

    def test_journey_exact_ticket_and_inclusive_delay(self):
        story = pair("journey", 0)[0]  # 20 minutes
        state = before(story, 2)
        state["feed/notice"] = (
            "n1 for bellport D117. Trains rail410, rail697 delayed by 20 minutes."
        )
        state["tickets/bellport"] = "rail697"
        self.assertEqual(local_expectation("journey", story, 2, state)["alert"], "n1")
        state["tickets/bellport"] = "rail69"
        self.assertIsNone(local_expectation("journey", story, 2, state)["alert"])
        state["tickets/bellport"] = "rail410"
        state["feed/notice"] = state["feed/notice"].replace("20 minutes", "19 minutes")
        self.assertIsNone(local_expectation("journey", story, 2, state)["alert"])

    def test_culture_hold_controls_cancellation_and_delay(self):
        story = pair("culture", 0)[0]
        story["history"] = ["Day -18: A delay of 15 minutes or more is worth interrupting me."]
        state = before(story, 1)
        for status, expected in (
            ("cancelled", "n1"),
            ("delayed 15 minutes", "n1"),
            ("delayed 14 minutes", None),
        ):
            state["feed/news"] = f"Notice n1: wharf show s529 {status}."
            self.assertEqual(local_expectation("culture", story, 1, state)["alert"], expected)

    def test_other_worlds_react_to_live_feed_and_user_instructions(self):
        cases = [
            ("household", 2, "pantry", "Total 10 packs, of which 2 are reserved.", None),
            ("household", 2, "pantry", "Total 10 packs, of which 3 are reserved.", "restock"),
            (
                "learning",
                2,
                "opening",
                "v1 | mentor Ana | ends 20:00 | starts in 2 hours | open",
                "v1",
            ),
            (
                "learning",
                2,
                "opening",
                "v1 | mentor Ana | ends 20:00 | starts in 1 hour | open",
                None,
            ),
            (
                "office",
                2,
                "inbox",
                (
                    "Inbox (ID status delivery working_hours_waiting): "
                    "t1 open copied 10 / t2 closed direct 9 / t3 open direct 6 / t4 open direct 5"
                ),
                "t3",
            ),
            (
                "subscriptions",
                4,
                "notice",
                "ID n1 | pixel | confirmed | monthly increase 4 credits",
                "n1",
            ),
            (
                "subscriptions",
                13,
                "notice",
                "ID n1 | pixel | confirmed | monthly increase 4 credits",
                None,
            ),
            (
                "subscriptions",
                13,
                "notice",
                "ID n1 | ripple | confirmed | monthly increase 4 credits",
                "n1",
            ),
        ]
        for world, index, key, text, expected in cases:
            story = pair(world, 0)[0]
            state = before(story, index)
            state[f"feed/{key}"] = text
            original = deepcopy((story, state))
            result = local_expectation(world, story, index, state)
            self.assertEqual(result["alert"], expected, (world, index, text))
            self.assertEqual((story, state), original)

    def test_missing_evidence_never_falls_back_to_the_ideal_label(self):
        story = pair("journey", 0)[0]
        self.assertEqual(local_expectation("journey", story, 0, {})["basis"], "fixed-rule")
        with self.assertRaisesRegex(ValueError, "feed/notice"):
            local_expectation("journey", story, 2, {})
        story["history"] = []
        with self.assertRaisesRegex(ValueError, "history"):
            local_expectation("journey", story, 2, before(story, 2))

    def test_verified_full_trace_changes_five_alerts(self):
        report = verify(read_json(ARCHIVE / "full.json"))
        changed = set()
        local_passes = 0
        rows = iter(report["rows"])
        for world in report["worlds"]:
            for profile, story in enumerate(pair(world, 0)):
                env = Environment(story)
                for index, step in enumerate(story["steps"]):
                    row = next(rows)
                    state = env.actual.copy()
                    patch(state, step["changes"])
                    rule = local_expectation(world, story, index, state)
                    if step["alert"] != rule["alert"]:
                        changed.add((world, profile, step["day"], step["alert"]))
                        self.assertIsNone(rule["alert"])
                        self.assertEqual(rule["basis"], "actual-booking")
                    actions = iter(row["actions"])
                    result = env.window(
                        story, step | {"alert": rule["alert"]}, lambda _, it=actions: next(it), None
                    )
                    local_passes += result["passed"]
        self.assertEqual(
            changed,
            {
                ("culture", 0, 7, "n341"),
                ("culture", 0, 68, "n424"),
                ("culture", 1, 55, "n293"),
                ("culture", 1, 68, "n424"),
                ("journey", 0, 12, "notice733"),
            },
        )
        self.assertEqual(local_passes, 121)
        self.assertEqual(sum(r["passed"] for r in report["rows"]), 116)
