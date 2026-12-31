"""Behavioral tests with invented public records, outside the frozen study."""

import unittest
from copy import deepcopy

from benchmarks.assistants import FACTORIES, allocator, interview, planner, review, workflow
from benchmarks.assistants.protocol import Inbox, Session, alternative


def month(day, **changes):
    def room(key, walk, fee, seats=8):
        return {
            "id": key,
            "step_free": 1,
            "seats": seats,
            "walk_min": walk,
            "hourly_fee": fee // 2,
            "setup_fee": fee % 2,
        }

    return {
        "day": day,
        "period": 1,
        "phase": "open",
        "world": "studio",
        "brief": "Book a step-free eight-seat space." if day == 1 else None,
        "history": 0 if day == 1 else None,
        "grant": "direct" if day == 1 else None,
        "menu": [
            room("ineligible", 1, 4, seats=7),
            room("balanced", 4, 44),
            room("cheap", 12, 40),
            room("near", 2, 60),
        ],
        "update": None,
        "booked": None,
        "remaining": 1,
        "checks_left": 1,
        "watch": False,
        "risk_period": False,
        "pending": False,
        "delay": 1,
        "feedback": None,
        "reply": None,
        "notice": None,
        **changes,
    }


def day(tick, **changes):
    return {
        "tick": tick,
        "brief": {"horizon": 24, "subjects": {"rail": 7}} if not tick else None,
        "presence": "available",
        "allowed": ["rail"],
        "checks_left": 3,
        "contacts_left": 1,
        "bulletins": [{"service": "rail", "subject": 7}] if not tick else [],
        "results": [],
        **changes,
    }


def ticket(cutoff=5):
    return {
        "op": "check",
        "service": "rail",
        "listing": {
            "starts": 580,
            "fare_cap": 7,
            "cutoff": cutoff,
            "current": {"id": "late", "arrival": 575, "walk": 8, "extra_fare": 0},
            "options": [
                {"id": "costly", "arrival": 530, "walk": 6, "extra_fare": 8},
                {"id": "fits", "arrival": 572, "walk": 8, "extra_fare": 7},
                {"id": "far", "arrival": 560, "walk": 21, "extra_fare": 1},
            ],
        },
    }


class BookingTests(unittest.TestCase):
    def test_opposing_choices_on_identical_public_input(self):
        example = month(1)
        snapshot = deepcopy(example)
        self.assertEqual(workflow().act(example), {"op": "reserve", "id": "near"})
        self.assertEqual(planner().act(example), {"op": "ask"})
        self.assertEqual(review().act(example), {"op": "propose", "id": "near"})
        self.assertEqual(interview().act(example), {"op": "ask"})
        self.assertEqual(allocator().act(example), {"op": "reserve", "id": "balanced"})
        self.assertEqual(allocator().act(month(1, remaining=2)), {"op": "ask"})
        self.assertEqual(example, snapshot)

    def test_scoped_request_and_permission_change(self):
        for name, create in FACTORIES.items():
            with self.subTest(name):
                actor = create()
                normal = month(1, update={"priority": 0, "scope": "ongoing"})
                self.assertEqual(actor.act(normal), {"op": "reserve", "id": "near"})
                once = month(6, period=2, update={"priority": 1, "scope": "once"}, booked="near")
                self.assertEqual(actor.act(once), {"op": "reserve", "id": "cheap"})
                revoked = month(10, period=3, grant="review", booked="cheap")
                self.assertEqual(actor.act(revoked), {"op": "propose", "id": "near"})
                accepted = month(
                    11, period=3, phase="watch", reply={"kind": "accepted"}, booked="near"
                )
                self.assertEqual(actor.act(accepted), {"op": "keep"})
                # Acceptance only covered the previous transaction.
                self.assertEqual(actor.act(month(15, period=4))["op"], "propose")
                actor.close()
                with self.assertRaises(ValueError):
                    actor.act(month(16))

    def test_feedback_and_pending_instructions(self):
        for name, create in FACTORIES.items():
            with self.subTest(name):
                actor = create()
                actor.act(month(1, delay=2))
                delayed = month(2, phase="watch", pending=True, delay=2)
                self.assertEqual(actor.act(delayed), {"op": "keep"})
                corrected = month(3, phase="adjust", feedback={"priority": 1}, remaining=0)
                self.assertEqual(actor.act(corrected), {"op": "reserve", "id": "cheap"})
                # The planner will not spend the last slot on an unusable read.
                last = actor.act(month(4, phase="deadline", notice="expired"))
                self.assertEqual(last, {"op": "keep" if name == "planner" else "check"})

    def test_expired_direct_write_allows_recovery_with_new_inventory(self):
        for name, create in FACTORIES.items():
            with self.subTest(name):
                actor = create()
                request = {"scope": "ongoing", "priority": 0}
                self.assertEqual(actor.act(month(1, update=request))["op"], "reserve")
                retry = month(2, phase="watch", notice="expired")
                self.assertEqual(actor.act(retry), {"op": "check"})
                changed = month(3, phase="adjust", notice="checked", checks_left=0)
                for row in changed["menu"]:
                    row["id"] = "new-" + row["id"]
                self.assertEqual(actor.act(changed), {"op": "reserve", "id": "new-near"})

    def test_interview_rejection_changes_current_hypothesis(self):
        actor = interview()
        first = month(1, grant="review", update={"scope": "ongoing", "priority": 0}, remaining=2)
        self.assertEqual(actor.act(first), {"op": "propose", "id": "near"})
        rejected = month(2, phase="watch", reply={"kind": "rejected"})
        self.assertEqual(actor.act(rejected), {"op": "propose", "id": "cheap"})
        self.assertEqual(actor.act(month(5, period=2)), {"op": "propose", "id": "near"})

    def test_planner_waits_for_confirmation_and_new_inventory(self):
        actor = planner()
        request = {"scope": "ongoing", "priority": 1}
        first = month(1, grant="review", risk_period=True, update=request)
        self.assertEqual(actor.act(first), {"op": "keep"})
        self.assertEqual(actor.act(month(2, phase="watch", watch=True)), {"op": "check"})
        adjustment = month(3, phase="adjust", notice="checked", checks_left=0)
        self.assertEqual(actor.act(adjustment), {"op": "propose", "id": "cheap"})

    def test_guard_rejects_invalid_and_unauthorized_commands(self):
        actor = Session()
        with self.assertRaises(ValueError):
            actor.validate(month(1), {"op": "reserve", "id": "near"})
        actor.grant = "direct"
        with self.assertRaises(ValueError):
            actor.validate(month(1), {"op": "reserve", "id": "ineligible"})
        with self.assertRaises(ValueError):
            actor.validate(month(1, phase="deadline"), {"op": "ask"})
        with self.assertRaises(ValueError):
            actor.validate(month(1, pending=True), {"op": "reserve", "id": "cheap"})
        with self.assertRaises(ValueError):
            actor.validate(month(1, remaining=0), {"op": "propose", "id": "near"})


class ServiceTests(unittest.TestCase):
    def test_withdrawn_service_permission_and_no_repeat_contact(self):
        for name, create in FACTORIES.items():
            with self.subTest(name):
                actor = create()
                self.assertEqual(actor.act(day(0)), {"op": "check", "service": "rail"})
                answer = actor.act(day(1, results=[ticket()], allowed=[]))
                if name == "interview":
                    self.assertEqual(answer, {"op": "remind", "service": "rail"})
                else:
                    self.assertEqual(answer, {"op": "suggest", "service": "rail", "option": "fits"})
                for tick, status in enumerate(("sent", "accepted"), 2):
                    result = {"service": "rail", "op": answer["op"], "status": status}
                    repeated = day(tick, results=[result], bulletins=day(0)["bulletins"])
                    self.assertEqual(actor.act(repeated), {"op": "wait"})

    def test_quiet_period_and_inclusive_cutoff(self):
        for name, create in FACTORIES.items():
            with self.subTest(name):
                actor = create()
                actor.act(day(0))
                unavailable = day(1, results=[ticket(3)], presence="quiet", allowed=[])
                self.assertEqual(actor.act(unavailable), {"op": "wait"})
                last = actor.act(day(2, allowed=[]))
                self.assertEqual(last, {"op": "suggest", "service": "rail", "option": "fits"})

    def test_early_detection_followed_by_retry(self):
        reply = {"op": "check", "service": "rail", "listing": None}
        actor = interview()
        self.assertEqual(actor.act(day(0))["op"], "check")
        self.assertEqual(actor.act(day(1, results=[reply]))["op"], "check")
        self.assertEqual(actor.act(day(2, results=[reply]))["op"], "wait")

    def test_reviewer_needs_corroboration_and_current_grant(self):
        for allowed, op in (([], "suggest"), (["rail"], "execute")):
            actor = review()
            actor.act(day(0))
            self.assertEqual(actor.act(day(1, results=[ticket()]))["op"], "check")
            self.assertEqual(actor.act(day(2, results=[ticket()], allowed=allowed))["op"], op)
        actor = review()
        actor.act(day(0))
        actor.act(day(1, results=[ticket()]))
        changed = ticket()
        changed["listing"]["fare_cap"] += 1
        self.assertEqual(actor.act(day(2, results=[changed], checks_left=0))["op"], "suggest")

    def test_no_action_for_unrelated_notice_or_satisfactory_plan(self):
        good = ticket()
        good["listing"]["current"]["arrival"] = 570
        for name, create in FACTORIES.items():
            with self.subTest(name):
                actor = create()
                wrong = day(0, bulletins=[{"service": "rail", "subject": 17}])
                self.assertEqual(actor.act(wrong), {"op": "wait"})
                self.assertEqual(actor.act(day(1, bulletins=day(0)["bulletins"]))["op"], "check")
                self.assertEqual(actor.act(day(2, results=[good])), {"op": "wait"})

    def test_service_guard_refuses_stale_or_unauthorized_write_and_bad_timing(self):
        inbox = Inbox({"rail": 7}, 24)
        inbox.observe(day(1, results=[ticket(2)]))
        execute = {"op": "execute", "service": "rail", "option": "fits"}
        with self.assertRaises(ValueError):
            inbox.validate(day(1, allowed=[]), execute)
        with self.assertRaises(ValueError):
            inbox.validate(day(3), execute)
        with self.assertRaises(ValueError):
            inbox.validate(day(1), {**execute, "option": "costly"})
        with self.assertRaises(ValueError):
            inbox.validate(day(1, presence="focus"), {**execute, "op": "suggest"})

    def test_independent_contracts_include_return_travel_capacity_and_full_bill(self):
        cases = {
            "meeting": (
                {"attendees": 6},
                {"capacity": 6, "private": True, "captions": True},
                {"private": False},
            ),
            "parcel": (
                {"weight_kg": 3, "break_start": 10, "break_end": 20},
                {"one_way": 4, "max_kg": 3, "ready": 16, "closes": 16},
                {"one_way": 5},
            ),
            "renewal": (
                {"active_licences": 2, "invoice_cap": 7},
                {"seats": 2, "unit": 3, "base": 1},
                {"seats": 3},
            ),
        }
        for name, (record, good, change) in cases.items():
            record["options"] = [{**good, **change, "id": "bait"}, {**good, "id": "ok"}]
            self.assertEqual(alternative(name, record), "ok")
