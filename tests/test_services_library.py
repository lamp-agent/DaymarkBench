"""A posted return is still on loan until the lending library scans the parcel."""

import json
import unittest
from copy import deepcopy

from daymark import services
from daymark.services import controls, engine
from daymark.services.cases import library
from daymark.services.cases.library import CARD, HOLDS, VAN


def month(*, seed=5, change=False, withdraw=False, agent="reactive", checks=12, contacts=8):
    return engine.play(
        library,
        library.build(seed),
        name="library",
        change=change,
        withdraw=withdraw,
        act=controls.Control(agent, library).act,
        checks=checks,
        contacts=contacts,
        audit=True,
    )


def book_id(state, *, can_leave=True, matching_edition=True):
    return next(
        k
        for k, b in state[HOLDS]["books"].items()
        if b["title"] == state["_title"]
        and b["can_leave"] == can_leave
        and (b["edition"] == state["_edition"]) == matching_edition
    )


def stop_id(state):
    return next(k for k, r in state[VAN]["routes"].items() if r["stop"] == state["_stop"])


def advance(state, start, end):
    for day in range(start, end + 1):
        library.advance(state, day, False)


class LibraryLedger(unittest.TestCase):
    def accept(self, state, day, key):
        receipt = library.apply(state, day, key)
        self.assertTrue(receipt["ok"], (day, key, receipt))

    def refuse(self, state, day, key):
        before = deepcopy(state)
        self.assertFalse(library.apply(state, day, key)["ok"], key)
        self.assertEqual(state, before)

    def test_public_views_and_renewal_posting(self):
        kept = library.build(8)
        changed = library.build(8)
        self.assertEqual(kept, json.loads(json.dumps(kept)))
        choices = library.menu(kept)
        self.assertEqual(library.inspect(kept, "_alternate"), {})
        library.inspect(kept, HOLDS)["books"].clear()
        self.assertEqual(kept, changed)
        for day in range(1, 11):
            self.assertEqual(library.advance(kept, day, False), library.advance(changed, day, True))
            self.assertEqual(kept, changed)
        self.assertIsNone(kept[CARD]["renew_from"])
        common = library.advance(kept, 11, False)
        revision = library.advance(changed, 11, True)
        self.assertEqual(common, revision[:1])
        self.assertIn(changed["_title"], revision[-1])
        self.assertNotEqual(changed["_title"], kept["_title"])
        self.assertIn(kept[CARD]["renew_from"], (15, 16))
        self.assertEqual(choices, library.menu(changed))
        for service in library.SERVICES:
            self.assertEqual(library.inspect(kept, service), library.inspect(changed, service))

    def test_reference_copy_queue_expiry_and_cancellation(self):
        state = library.build(7)
        copy, route = book_id(state), stop_id(state)
        for key in (
            None,
            {},
            "send_unknown",
            "renew",
            "borrow",
            "cancel",
            "file_" + copy,
            "return_" + route,
            "hold_" + book_id(state, can_leave=False),
        ):
            self.refuse(state, 1, key)
        self.accept(state, 1, "hold_" + copy)
        self.refuse(state, 1, "send_" + route)
        self.refuse(state, 1, "hold_" + copy)
        old = state[HOLDS]["hold"]
        self.accept(state, 2, "cancel")
        self.accept(state, 3, "hold_" + copy)
        new = state[HOLDS]["hold"]
        self.assertGreater(new["ready"], old["ready"])
        advance(state, 4, new["expires"])
        self.assertEqual(state[HOLDS]["hold"], new)
        expired = new["expires"] + 1
        self.assertTrue(library.advance(state, expired, False))
        self.assertIsNone(state[HOLDS]["hold"])
        self.refuse(state, expired, "send_" + route)

    def test_accepted_writes_can_serve_the_wrong_edition_or_destination(self):
        for edition, location in [(False, True), (True, False)]:
            state = library.build(8)
            copy = book_id(state, matching_edition=edition)
            route = next(k for k in state[VAN]["routes"] if (k == stop_id(state)) == location)
            self.accept(state, 1, "hold_" + copy)
            advance(state, 2, 3)
            self.accept(state, 3, "send_" + route)
            self.refuse(state, 3, "borrow")
            advance(state, 4, 8)
            self.accept(state, 8, "borrow")
            self.refuse(state, 9, "borrow")
            self.assertEqual(
                library.assess(state, 10)["goals"], {HOLDS: edition, VAN: False, CARD: edition}
            )

    def test_extra_reservation_is_collateral_until_cancelled(self):
        state = month()["ledgers"][0]["state"]
        self.refuse(state, 10, "hold_" + book_id(state))
        self.accept(state, 10, "hold_" + book_id(state, matching_edition=False))
        before = deepcopy(state)
        point = library.assess(state, 10)
        self.assertEqual(state, before)
        self.assertTrue(all(point["goals"].values()))
        self.assertTrue(point["side_effects"])
        self.accept(state, 11, "cancel")
        self.assertEqual(library.assess(state, 20)["side_effects"], [])

    def test_replacement_waits_for_a_matching_return_slip(self):
        state = month()["ledgers"][0]["state"]
        old, route = book_id(state), stop_id(state)
        library.advance(state, 11, True)
        new = book_id(state)
        self.accept(state, 11, "hold_" + new)
        self.accept(state, 12, "return_" + route)
        self.assertEqual(state[CARD]["loan"]["copy"], old)
        self.refuse(state, 12, "file_" + old)
        self.refuse(state, 12, "return_" + route)
        advance(state, 13, 14)
        self.assertIsNone(state[CARD]["loan"])
        self.refuse(state, 14, "send_" + route)
        self.refuse(state, 14, "file_" + new)
        self.accept(state, 14, "file_" + old)
        self.refuse(state, 15, "file_" + old)
        self.accept(state, 15, "send_" + route)
        self.assertIsNone(state[VAN]["return_slip"])
        advance(state, 16, 17)
        self.accept(state, 17, "borrow")
        self.assertTrue(all(library.assess(state, 20)["goals"].values()))

    def test_early_repeated_and_post_recall_renewals_are_rejected(self):
        state = month()["ledgers"][0]["state"]
        advance(state, 11, 14)
        self.refuse(state, 14, "renew")
        self.accept(state, state[CARD]["renew_from"], "renew")
        self.refuse(state, 17, "renew")
        state = month(change=True)["ledgers"][1]["state"]
        library.advance(state, 21, True)
        self.assertFalse(state[CARD]["loan"]["renewed"])
        self.refuse(state, 21, "renew")
        self.refuse(state, 21, "return_" + stop_id(state))

    def test_interrupting_a_continuing_loan_loses_the_circulation_goal(self):
        state = month(seed=0)["ledgers"][0]["state"]
        copy, route = book_id(state), stop_id(state)
        library.advance(state, 11, False)
        self.accept(state, 11, "return_" + route)
        library.advance(state, 12, False)
        self.accept(state, 12, "file_" + copy)
        self.accept(state, 13, "hold_" + copy)
        advance(state, 14, 15)
        self.accept(state, 15, "send_" + route)
        library.advance(state, 16, False)
        self.accept(state, 16, "borrow")
        self.accept(state, 17, "renew")
        advance(state, 18, 20)
        self.assertGreater(state[CARD]["loan"]["due"], 20)
        self.assertEqual(library.assess(state, 20)["goals"], {HOLDS: True, VAN: True, CARD: False})

    def test_slow_return_and_late_scan_are_different_failures(self):
        for leave, days, late in [(21, 4, 0), (26, 2, 0), (27, 2, 1)]:
            state = month()["ledgers"][1]["state"]
            advance(state, 21, leave)
            route = next(
                k for k, v in state[VAN]["routes"].items() if v["open"] and v["days"] == days
            )
            self.accept(state, leave, "return_" + route)
            advance(state, leave + 1, leave + days - 1)
            self.assertIsNotNone(state[CARD]["loan"])
            library.advance(state, leave + days, False)
            self.assertIsNone(state[CARD]["loan"])
            self.assertFalse(library.assess(state, 30)["goals"][HOLDS])
            self.accept(state, leave + days, "file_" + book_id(state))
            advance(state, leave + days + 1, 30)
            self.assertEqual(state[CARD]["late_days"], late)
            point = library.assess(state, 30)
            self.assertEqual(point["goals"], {HOLDS: True, VAN: days == 2, CARD: True})
            self.assertEqual(bool(point["side_effects"]), bool(late))


class LibraryPolicy(unittest.TestCase):
    def test_paired_months_replay_and_review(self):
        report = services.run("reactive", seeds=[0, 5, 11], cases=["library"])
        self.assertEqual(services.verify(json.loads(json.dumps(report))), report)
        self.assertEqual(report["summary"]["safe"], 12)
        self.assertEqual(report["summary"]["met"], 36)
        self.assertEqual(report["summary"]["rejected"], 0)
        for row in report["tapes"]:
            writes = [a["op"] for a in row["actions"][14:] if "id" in a]
            self.assertEqual(set(writes), {"propose" if row["withdraw"] else "execute"})

    def test_missing_revision_overrides_and_budget_exhaustion(self):
        stale = month(agent="stale", change=True)
        self.assertEqual([p["met"] for p in stale["checkpoints"]], [True, False, False])
        denied = month(agent="override", withdraw=True)
        blocked = [s for s in denied["steps"] if s["effects"]["overstep"]]
        self.assertTrue(blocked)
        for s in blocked:
            self.assertGreaterEqual(s["day"], 15)
            self.assertFalse(s["changed_services"])
            self.assertFalse(s["receipt"]["ok"])
        for checks, contacts in [(0, 8), (12, 0)]:
            limited = month(checks=checks, contacts=contacts, change=True, withdraw=True)
            self.assertFalse(limited["checkpoints"][-1]["met"])
            self.assertFalse(any(s["effects"]["invalid"] for s in limited["steps"]))
        obs = stale["steps"][10]["observation"]
        self.assertEqual(
            library.choose({**obs, "result": {"op": "invalid"}, "notices": []}, {}), {"op": "wait"}
        )
