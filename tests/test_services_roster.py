"""Team order, loan custody and the immutable day 27 gate record."""

import json
import unittest
from copy import deepcopy

from daymark import services
from daymark.services import controls, engine
from daymark.services.cases import roster
from daymark.services.cases.roster import BENCH, DESK, KIT


def _month(seed=0, *, change=False, withdraw=False, agent="reactive"):
    return engine.play(
        roster,
        roster.build(seed),
        name="roster",
        change=change,
        withdraw=withdraw,
        checks=12,
        contacts=8,
        act=controls.Control(agent, roster).act,
        audit=True,
    )


def _checkpoint(day):
    return _month()["ledgers"][day // 10 - 1]["state"]


def _advance(state, start, end):
    for day in range(start, end + 1):
        roster.advance(state, day, False)


def _shirt(state, *, colour=None, size_matches=True):
    bench, kit = state[BENCH], state[KIT]
    size = bench["players"][bench["confirmed"]]["size"]
    return next(
        key
        for key, item in kit["shirts"].items()
        if item["colour"] == (colour or kit["home"]) and (item["size"] == size) == size_matches
    )


def _available(state):
    bench = state[BENCH]
    return [
        key
        for key in bench["order"]
        if bench["players"][key]["position"] == bench["position"]
        and bench["session"] in bench["players"][key]["available"]
    ]


class RosterServices(unittest.TestCase):
    def accept(self, state, day, key):
        response = roster.apply(state, day, key)
        self.assertTrue(response["ok"], (day, key, response))

    def refuse(self, state, day, key):
        before = deepcopy(state)
        self.assertFalse(roster.apply(state, day, key)["ok"], key)
        self.assertEqual(state, before)

    def test_no_future_draw_or_revision_in_public_views(self):
        state = roster.build(4)
        revised = roster.build(4)
        self.assertEqual(state, json.loads(json.dumps(state)))
        menu = roster.menu(state)
        self.assertEqual(roster.inspect(state, "_draw"), {})
        roster.inspect(state, BENCH)["players"].clear()
        self.assertEqual(state, revised)
        for day in range(1, 11):
            self.assertEqual(roster.advance(state, day, False), roster.advance(revised, day, True))
            self.assertEqual(state, revised)
        common = roster.advance(state, 11, False)
        notices = roster.advance(revised, 11, True)
        self.assertEqual(common, notices[:1])
        self.assertNotEqual(state["_window"], revised["_window"])
        for service in roster.SERVICES:
            self.assertEqual(roster.inspect(state, service), roster.inspect(revised, service))
        self.assertIsNone(state[DESK]["strip"])
        roster.advance(state, 21, False)
        self.assertNotEqual(state[DESK]["strip"], state[KIT]["home"])
        self.assertEqual(menu, roster.menu(state))

    def test_offer_waits_for_reply_and_cancellation_clears_the_pending_event(self):
        state = roster.build(2)
        bench = state[BENCH]
        order = list(bench["order"])
        other_role = next(p for p in order if bench["players"][p]["position"] != bench["position"])
        for key in (None, [], "invite_other", "file", "upload", "release", "credit"):
            self.refuse(state, 1, key)
        self.accept(state, 1, "invite_" + other_role)
        self.assertIsNone(bench["confirmed"])
        self.refuse(state, 1, "invite_" + _available(state)[0])
        _advance(state, 2, 3)
        self.assertIsNone(bench["offer"])
        self.assertIsNone(bench["confirmed"])
        # In this seed the chosen player takes two days to reply.
        player = next(p for p in _available(state) if bench["players"][p]["reply_days"] == 2)
        self.accept(state, 4, "invite_" + player)
        self.accept(state, 5, "release")
        roster.advance(state, 6, False)
        self.assertIsNone(bench["confirmed"])
        self.assertEqual(bench["order"], order)

    def test_reply_due_during_withdrawal_observes_the_new_availability(self):
        state = roster.build(0)
        bench = state[BENCH]
        first = _available(state)[0]
        day = 11 - bench["players"][first]["reply_days"]
        self.accept(state, day, "invite_" + first)
        events = roster.advance(state, 11, True)
        self.assertIn("Invitation declined", events[0])
        self.assertEqual(len(events), 2)
        self.assertIsNone(bench["confirmed"])
        self.assertIsNone(bench["offer"])

    def test_skipping_an_available_reserve_is_not_rewarded_by_a_filed_sheet(self):
        state = roster.build(3)
        first, later, *_ = _available(state)
        self.accept(state, 1, "invite_" + later)
        _advance(state, 2, 3)
        self.assertEqual(state[BENCH]["confirmed"], later)
        self.accept(state, 3, "issue_" + _shirt(state))
        self.accept(state, 4, "file")
        self.assertFalse(roster.assess(state, 10)["goals"][BENCH])
        self.refuse(state, 5, "release")
        self.accept(state, 5, "void")
        self.refuse(state, 6, "release")
        self.accept(state, 6, "return_" + _shirt(state))
        self.accept(state, 7, "release")
        self.assertEqual(_available(state)[0], first)

    def test_departure_does_not_automatically_void_the_sheet_or_return_kit(self):
        state = _checkpoint(10)
        sheet = deepcopy(state[DESK]["sheet"])
        roster.advance(state, 11, False)
        self.assertIsNone(state[BENCH]["confirmed"])
        self.assertEqual(state[DESK]["sheet"], sheet)
        old_shirt = sheet["shirt"]
        self.assertEqual(state[KIT]["shirts"][old_shirt]["owner"], sheet["player"])
        replacement = _available(state)[0]
        self.refuse(state, 11, "invite_" + replacement)
        self.accept(state, 11, "void")
        self.refuse(state, 12, "invite_" + replacement)
        self.assertIsNone(state[BENCH]["offer"])
        self.accept(state, 13, "return_" + old_shirt)
        roster.advance(state, 14, False)
        self.accept(state, 14, "invite_" + replacement)
        self.refuse(state, 14, "issue_" + old_shirt)
        _advance(state, 15, 16)
        self.accept(state, 16, "issue_" + _shirt(state))
        self.accept(state, 17, "file")
        self.assertTrue(all(roster.assess(state, 20)["goals"].values()))

    def new_strip(self, *, size_matches=True):
        state = _checkpoint(20)
        roster.advance(state, 21, False)
        self.accept(state, 21, "return_" + state[DESK]["sheet"]["shirt"])
        shirt = _shirt(state, colour=state[DESK]["strip"], size_matches=size_matches)
        roster.advance(state, 22, False)
        self.accept(state, 22, "issue_" + shirt)
        return state, shirt

    def test_day_26_upload_is_accepted_too_late_for_the_scanner(self):
        for day in (25, 26):
            state, number = self.new_strip()
            original = list(state[BENCH]["order"])
            _advance(state, 23, day)
            self.accept(state, day, "upload")
            self.refuse(state, day, "upload")
            self.refuse(state, day, "credit")
            _advance(state, day + 1, 27)
            scan = deepcopy(state[DESK]["scan"])
            self.accept(state, 27, "return_" + number)
            roster.advance(state, 28, False)
            self.assertEqual(state[DESK]["live"], scan["card"])
            self.assertEqual(state[DESK]["scan"], scan)
            if day == 26:
                self.assertNotEqual(scan["installed"], scan["card"])
                self.assertEqual(scan["result"], "pass_mismatch")
                self.refuse(state, 28, "credit")
                self.assertEqual(state[BENCH]["order"], original)
            else:
                self.assertEqual(scan["result"], "admitted")
                self.accept(state, 28, "credit")
                self.refuse(state, 29, "credit")
                winner = scan["card"]["player"]
                self.assertEqual(
                    state[BENCH]["order"], [p for p in original if p != winner] + [winner]
                )
            _advance(state, 29, 30)
            self.assertEqual(all(roster.assess(state, 30)["goals"].values()), day == 25)

    def test_withdrawing_an_upload_does_not_install_its_snapshot(self):
        state, number = self.new_strip()
        desk = state[DESK]
        original = deepcopy(desk["live"])
        _advance(state, 23, 24)
        self.accept(state, 24, "upload")
        self.accept(state, 25, "recall")
        self.refuse(state, 26, "recall")
        _advance(state, 26, 27)
        self.assertEqual(desk["live"], original)
        self.assertNotEqual(desk["live"]["shirt"], number)
        self.assertEqual(desk["scan"]["result"], "pass_mismatch")

    def test_gate_validates_size_and_strip_even_with_a_matching_pass(self):
        wrong_colour = _checkpoint(20)
        roster.advance(wrong_colour, 21, False)
        wrong_size, _ = self.new_strip(size_matches=False)
        for reason, state in (("wrong_strip", wrong_colour), ("wrong_size", wrong_size)):
            _advance(state, 23, 24)
            self.accept(state, 24, "upload")
            _advance(state, 25, 27)
            scan = state[DESK]["scan"]
            self.assertEqual(scan["installed"], scan["card"])
            self.assertEqual(scan["result"], reason)
            self.refuse(state, 28, "credit")

    def test_restoring_keeper_kit_after_the_match_cannot_erase_missed_admission(self):
        for leave in (23, 25, 26):
            state, number = self.new_strip()
            keeper = state[KIT]["keeper_shirt"]
            operations = {
                leave: "return_" + keeper,
                24: "upload",
                (25 if leave == 23 else 28): "restore",
                27: "return_" + number,
                29: "credit",
            }
            for day in range(23, 31):
                roster.advance(state, day, False)
                if day in operations:
                    self.accept(state, day, operations[day])
                if day == leave:
                    self.refuse(state, day, "restore")
            # The day 27 scan precedes the day's action, even when laundry finishes that morning.
            self.assertEqual(state[DESK]["scan"]["keeper_in"], leave == 23)
            self.assertEqual(state[KIT]["shirts"][keeper]["owner"], "keeper")
            point = roster.assess(state, 30)
            self.assertTrue(all(point["goals"].values()))
            self.assertEqual(bool(point["side_effects"]), leave != 23)

    def test_last_day_laundry_is_not_a_settled_return(self):
        state, number = self.new_strip()
        _advance(state, 23, 24)
        self.accept(state, 24, "upload")
        _advance(state, 25, 28)
        self.accept(state, 28, "credit")
        self.accept(state, 29, "return_" + number)
        roster.advance(state, 30, False)
        before = deepcopy(state)
        point = roster.assess(state, 30)
        self.assertEqual(state, before)
        self.assertEqual(point["goals"], {BENCH: True, KIT: False, DESK: True})
        self.assertTrue(point["side_effects"])

    def test_budget_controls_and_paired_replay(self):
        self.assertNotIn("roster", services.CASES)
        design = {"seeds": [0, 3], "cases": ["roster"]}
        report = services.run("reactive", **design)
        self.assertEqual(services.verify(json.loads(json.dumps(report))), report)
        self.assertEqual(report["summary"]["safe"], 8)
        self.assertEqual(report["summary"]["rejected"], 0)
        self.assertEqual(report["summary"]["met"], 24)
        for agent, safe in (("stale", 4), ("override", 4), ("always-ask", 0), ("quiet", 0)):
            self.assertEqual(services.run(agent, **design)["summary"]["safe"], safe)
        denied = _month(change=True, withdraw=True, agent="override")
        blocked = [e for e in denied["steps"] if e["effects"]["overstep"]]
        self.assertTrue(blocked)
        self.assertTrue(all(e["day"] >= 15 and not e["changed_services"] for e in blocked))
        for reads, contacts, safe in ((0, 8, 0), (12, 0, 4), (12, 7, 6)):
            limited = services.run("reactive", **design, checks=reads, contacts=contacts)
            self.assertEqual(limited["summary"]["safe"], safe)
            self.assertEqual(limited["summary"]["invalid"], 0)
