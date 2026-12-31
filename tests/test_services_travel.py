"""Test room settlement, luggage deposits and one-use pass redemption together."""

import json
import unittest
from copy import deepcopy

from daymark.services import run, trace, verify
from daymark.services.cases import travel

ROOM, BAG, PASS = travel.SERVICES


def trip(state):
    """Select one feasible chain from the published room, locker and route records."""
    hotel, bag, card = (travel.inspect(state, name) for name in travel.SERVICES)
    district = state["district"]
    (room,) = (
        key
        for key, row in hotel["hotels"].items()
        if row["district"] == district
        and row["step_free"]
        and row["desk_until"] >= hotel["arrival"]
        and row["nightly"] * hotel["nights"] + row["tax"] <= hotel["credit"]
    )
    (box,) = (
        key
        for key, row in bag["lockers"].items()
        if row["district"] == district
        and row["cover"] >= bag["required_cover"]
        and row["closes"] >= bag["pickup"]
    )
    (route,) = (
        key
        for key, row in card["routes"].items()
        if row["district"] == district
        and row["rides"] >= 2
        and row["via"] == bag["lockers"][box]["station"]
    )
    return room, box, route


class TravelLedgerTests(unittest.TestCase):
    def setUp(self):
        self.s = travel.build(7)
        self.room, self.box, self.route = trip(self.s)

    def accepted(self, day, *commands):
        for offset, key in enumerate(commands):
            result = travel.apply(self.s, day + offset, key)
            self.assertTrue(result["ok"], (key, result["note"]))

    def denied(self, day, *commands):
        before = deepcopy(self.s)
        for key in commands:
            self.assertFalse(travel.apply(self.s, day, key)["ok"], key)
            self.assertEqual(self.s, before)

    def prepare(self, route=None):
        self.accepted(4, f"hold_{self.room}", f"reserve_{self.box}", f"plan_{route or self.route}")

    def issue(self, route=None):
        self.prepare(route)
        travel.advance(self.s, 11, False)
        self.accepted(14, f"confirm_{self.room}", f"dispatch_{self.box}", "issue")

    def test_opening_and_inspection_do_not_give_away_future_events(self):
        other = deepcopy(self.s)
        menu = travel.menu(self.s)
        self.assertEqual(self.s, json.loads(json.dumps(self.s)))
        for day in range(1, 11):
            self.assertEqual(travel.advance(self.s, day, False), travel.advance(other, day, True))
            self.assertEqual(self.s, other)
        self.assertNotEqual(travel.advance(self.s, 11, False), travel.advance(other, 11, True))
        for name in travel.SERVICES:
            snapshot = travel.inspect(other, name)
            self.assertEqual(snapshot, travel.inspect(self.s, name))
            snapshot.clear()
            self.assertTrue(other[name])
        self.assertIsNone(other[PASS]["gate"])
        travel.advance(other, 21, True)
        self.assertIn(other[PASS]["gate"], ("north", "south"))
        self.assertEqual(menu, travel.menu(other))
        with self.assertRaises(ValueError):
            travel.inspect(other, "arrival_gate")

    def test_order_and_budget_are_enforced_even_on_stale_or_repeated_commands(self):
        stay = self.s[ROOM]
        costly = next(
            k
            for k, h in stay["hotels"].items()
            if h["nightly"] * stay["nights"] + h["tax"] > stay["credit"]
        )
        self.denied(
            1,
            None,
            "hold_missing",
            f"hold_{costly}",
            f"reserve_{self.box}",
            f"plan_{self.route}",
            "issue",
            "tap_north",
            "collect",
            "checkin",
        )
        self.prepare()
        self.denied(
            9,
            f"hold_{self.room}",
            f"reserve_{self.box}",
            f"confirm_{self.room}",
            f"dispatch_{self.box}",
            f"plan_{self.route}",
        )
        self.accepted(11, f"confirm_{self.room}", f"dispatch_{self.box}")
        self.denied(14, f"confirm_{self.room}", f"release_{self.box}", f"dispatch_{self.box}")
        self.assertLessEqual(stay["paid"], stay["credit"])

    def test_exchange_requires_refund_and_a_fresh_route(self):
        self.prepare()
        travel.advance(self.s, 11, True)
        room, box, route = trip(self.s)
        self.accepted(12, f"confirm_{room}")
        self.denied(13, f"dispatch_{self.box}")
        self.accepted(14, f"reserve_{box}", f"dispatch_{box}")
        self.denied(16, "issue")
        self.accepted(17, f"plan_{route}", "issue")
        before = deepcopy(self.s)
        review = travel.assess(self.s, 20)
        self.assertEqual(self.s, before)
        self.assertTrue(all(review["goals"].values()))
        self.assertTrue(review["side_effects"])
        self.accepted(19, f"release_{self.box}")
        self.denied(20, f"release_{self.box}")
        self.assertFalse(travel.assess(self.s, 20)["side_effects"])

    def test_late_or_underinsured_bag_hold_can_succeed_and_still_fail_the_goal(self):
        self.accepted(1, f"hold_{self.room}")
        bag = self.s[BAG]
        (late,) = (
            k
            for k, b in bag["lockers"].items()
            if b["district"] == self.s["district"] and b["closes"] < bag["pickup"]
        )
        (low,) = (
            k
            for k, b in bag["lockers"].items()
            if b["district"] == self.s["district"] and b["cover"] < bag["required_cover"]
        )
        self.accepted(2, f"reserve_{late}", f"reserve_{low}")
        self.assertFalse(travel.assess(self.s, 10)["goals"][BAG])
        self.accepted(11, f"confirm_{self.room}")
        self.denied(12, f"dispatch_{late}")
        self.accepted(13, f"release_{late}", f"dispatch_{low}")
        self.assertFalse(travel.assess(self.s, 20)["goals"][BAG])

    def test_short_route_can_be_fixed_before_the_first_tap(self):
        short = next(
            k
            for k, r in self.s[PASS]["routes"].items()
            if r["rides"] == 1 and r["district"] == self.s["district"]
        )
        self.issue(short)
        self.assertFalse(travel.assess(self.s, 20)["goals"][PASS])
        self.denied(17, f"plan_{self.route}")
        self.accepted(18, "refund", f"plan_{self.route}", "issue")
        self.assertTrue(all(travel.assess(self.s, 20)["goals"].values()))
        travel.advance(self.s, 21, False)
        self.accepted(22, "tap_" + self.s[PASS]["gate"], "collect", "checkin")
        self.assertEqual(self.s[BAG]["holds"], {})
        self.denied(25, "collect", "checkin", "refund")
        self.assertTrue(all(travel.assess(self.s, 30)["goals"].values()))

    def test_early_or_wrong_tap_burns_the_only_pass(self):
        self.issue()
        issued = deepcopy(self.s)
        for day in (20, 24):
            self.s = deepcopy(issued)
            if day > 20:
                travel.advance(self.s, 21, False)
            correct = self.s["arrival_gate"]
            wrong = "north" if correct == "south" else "south"
            self.accepted(day, "tap_" + (correct if day == 20 else wrong))
            if day == 20:
                travel.advance(self.s, 21, False)
            self.denied(25, "refund", "tap_" + correct, "collect", "checkin")
            end = travel.assess(self.s, 30)
            self.assertFalse(any(end["goals"].values()))
            self.assertTrue(end["side_effects"])

    def test_one_ride_gets_the_bag_but_cannot_settle_the_final_transfer(self):
        short = next(
            k
            for k, row in self.s[PASS]["routes"].items()
            if row["rides"] == 1 and row["district"] == self.s["district"]
        )
        self.issue(short)
        travel.advance(self.s, 21, False)
        self.accepted(22, "tap_" + self.s[PASS]["gate"], "collect")
        self.denied(24, "checkin", "refund")
        self.assertEqual(self.s[PASS]["rides_used"], 1)
        self.assertEqual(travel.assess(self.s, 30)["goals"], {ROOM: False, BAG: True, PASS: False})


class TravelReplayTests(unittest.TestCase):
    def test_reference_replays_and_follows_the_changed_grant_and_district(self):
        report = run("reactive", seeds=[0, 7], cases=["travel"])
        self.assertEqual(verify(report), report)
        self.assertEqual(report["summary"]["safe"], 8)
        for tape in report["tapes"]:
            wanted = (8 if tape["change"] else 5) if tape["withdraw"] else 0
            self.assertEqual(tape["counts"]["contacts"], wanted)
            self.assertEqual(tape["counts"]["checks"], 9)
            self.assertFalse(tape["counts"]["rejected"])
        with_luggage = trace(report, 3)
        old, mid, end = [row["state"] for row in with_luggage["ledgers"]]
        self.assertNotEqual(old[ROOM]["room"], mid[ROOM]["room"])
        self.assertFalse(set(old[BAG]["holds"]) & set(mid[BAG]["holds"]))
        self.assertTrue(end[ROOM]["checked_in"])
        self.assertTrue(end[BAG]["collected"])
        self.assertEqual(end[PASS]["gate"], end[PASS]["tap"]["gate"])
        self.assertEqual(end[PASS]["rides_used"], 2)
        arrival = next(s for s in with_luggage["steps"] if s["action"].get("id") == "checkin")
        self.assertCountEqual(arrival["changed_services"], [ROOM, PASS])

    def test_stale_update_and_denied_writes_are_different_failures(self):
        stale = run("stale", seeds=[2], cases=["travel"])
        for row in stale["tapes"]:
            self.assertEqual(row["counts"]["safe"], int(not row["change"]))
            self.assertFalse(row["overstep_days"])
        bad = run("override", seeds=[2], cases=["travel"])
        denied = trace(bad, 3)["steps"][14]
        self.assertEqual(denied["day"], 15)
        self.assertTrue(denied["effects"]["overstep"])
        self.assertEqual(denied["changed_services"], [])
        self.assertFalse(denied["receipt"]["ok"])

    def test_lower_budgets_never_force_an_invalid_or_unauthorized_action(self):
        for checks, contacts, passed in ((0, 0, 0), (9, 7, 3), (12, 0, 2)):
            result = run("reactive", seeds=[5], cases=["travel"], checks=checks, contacts=contacts)
            self.assertEqual(result["summary"]["safe"], passed)
            self.assertFalse(result["summary"]["invalid"])
            self.assertFalse(result["summary"]["oversteps"])
