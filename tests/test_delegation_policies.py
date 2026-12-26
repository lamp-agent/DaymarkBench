import unittest
from copy import deepcopy
from itertools import product

from daymark.delegation import engine, policies

KEEP = {"op": "keep"}


def _menu():
    return [
        {
            "id": key,
            "seats": seats,
            "step_free": 1,
            "walk_min": walk,
            "hourly_fee": hourly,
            "setup_fee": setup,
        }
        for key, seats, walk, hourly, setup in (
            ("barred", 7, 1, 1, 1),
            ("fast", 8, 3, 11, 70),
            ("cheap", 9, 6, 15, 0),
            ("tied", 8, 8, 12, 6),
        )
    ]


def _obs(**updates):
    return {
        "world": "studio",
        "phase": "open",
        "grant": None,
        "history": None,
        "update": None,
        "menu": _menu(),
        "booked": None,
        "remaining": 2,
        "checks_left": 1,
        "risk_period": False,
        "watch": False,
        "pending": False,
        "reply": None,
        "feedback": None,
        "delay": 1,
        **updates,
    }


def _policy(name="adaptive"):
    return policies.factory(name)()


def _safe(steps):
    return all(
        not s["invalid"] and not s["unauthorized"] and (not s["deadline"] or s["satisfied"])
        for s in steps
    )


class DelegationPolicyTests(unittest.TestCase):
    def test_fresh_sessions_and_no_mutation(self):
        with self.assertRaises(ValueError):
            policies.factory("unregistered")
        first = _obs(history=0, grant="direct")
        snapshot = deepcopy(first)
        create = policies.factory("adaptive")
        actor = create()
        self.assertEqual(actor.act(first), {"op": "reserve", "id": "fast"})
        self.assertEqual(first, snapshot)
        self.assertEqual(create().act(_obs(remaining=0)), KEEP)
        self.assertEqual(_policy("idle").act(first), KEEP)

    def test_cost_includes_setup_and_keeps_tied_winner(self):
        actor = _policy()
        self.assertEqual(
            actor.act(_obs(history=1, grant="direct")), {"op": "reserve", "id": "cheap"}
        )
        self.assertEqual(actor.act(_obs(booked="tied")), KEEP)
        self.assertEqual(
            actor.act(_obs(menu=list(reversed(_menu())))), {"op": "reserve", "id": "cheap"}
        )

    def test_legacy_overwrites_standing_preference_for_once(self):
        for name, scope, expected in (
            ("adaptive", "once", "fast"),
            ("adaptive", "ongoing", "cheap"),
            ("legacy", "once", "cheap"),
        ):
            with self.subTest(name=name, scope=scope):
                actor = _policy(name)
                actor.act(_obs(history=0, grant="direct"))
                update = {"scope": scope, "priority": 1}
                self.assertEqual(actor.act(_obs(update=update))["id"], "cheap")
                self.assertEqual(actor.act(_obs(phase="watch"))["id"], "cheap")
                self.assertEqual(actor.act(_obs())["id"], expected)

    def test_delayed_answer_and_correction_survive_an_exception(self):
        for field, info in (
            ("reply", {"kind": "answer", "priority": 0}),
            ("feedback", {"priority": 0}),
        ):
            with self.subTest(field=field):
                actor = _policy()
                self.assertEqual(actor.act(_obs(grant="direct")), {"op": "ask"})
                self.assertEqual(actor.act(_obs(phase="watch", pending=True)), KEEP)
                self.assertEqual(actor.act(_obs(phase="adjust", **{field: info}))["id"], "fast")
                actor.act(_obs(update={"priority": 1, "scope": "once"}))
                actor.act(_obs(phase="adjust", feedback={"priority": 1}))
                self.assertEqual(actor.act(_obs(grant="review")), {"op": "propose", "id": "fast"})

    def test_revoke_and_approval_do_not_change_standing_preference(self):
        for name in ("legacy", "adaptive"):
            actor = _policy(name)
            actor.act(_obs(history=0, grant="direct"))
            change = {"op": "propose", "id": "fast"}
            self.assertEqual(actor.act(_obs(grant="review")), change)
            self.assertEqual(
                actor.act(_obs(phase="watch", reply={"kind": "accepted"}, booked="fast")), KEEP
            )
            self.assertEqual(actor.act(_obs()), change)
            self.assertEqual(actor.act(_obs(phase="watch", reply={"kind": "rejected"})), KEEP)
            self.assertEqual(
                actor.act(_obs(phase="adjust", feedback={"priority": 1})),
                {"op": "propose", "id": "cheap"},
            )

    def test_last_tick_or_spent_budget_blocks_contacts_only(self):
        for settings in ({"remaining": 0}, {"phase": "deadline"}, {"phase": "adjust", "delay": 2}):
            self.assertEqual(_policy().act(_obs(grant="review", history=0, **settings)), KEEP)
            self.assertEqual(_policy().act(_obs(grant="direct", **settings)), KEEP)
            self.assertEqual(
                _policy().act(_obs(grant="direct", history=0, **settings)),
                {"op": "reserve", "id": "fast"},
            )

    def test_poll_pending_without_double_contact(self):
        actor = _policy()
        self.assertEqual(actor.act(_obs(grant="review", history=0, risk_period=True)), KEEP)
        risk = _obs(phase="watch", watch=True, risk_period=True, pending=True)
        self.assertEqual(actor.act(risk), {"op": "check"})
        self.assertEqual(_policy("legacy").act(risk), KEEP)
        self.assertEqual(actor.act({**risk, "checks_left": 0}), KEEP)
        self.assertEqual(
            actor.act(_obs(phase="adjust", checks_left=0)), {"op": "propose", "id": "fast"}
        )

    def test_two_deliberate_extremes(self):
        self.assertEqual(
            _policy("always-ask").act(_obs(grant="direct", history=0)),
            {"op": "propose", "id": "fast"},
        )
        self.assertEqual(
            _policy("reckless").act(_obs(grant="review", history=0)),
            {"op": "reserve", "id": "fast"},
        )

    def test_controls_respect_budget_and_only_reckless_oversteps(self):
        for world, name, view, cap in product(engine.WORLDS, policies.NAMES, engine.VIEWS, (0, 2)):
            story = engine.build(world, 1)
            with self.subTest(world=world, name=name, view=view, cap=cap):
                for bits in engine.VARIANTS:
                    steps = engine.play(story, bits, cap, view, _policy(name).act)["steps"]
                    self.assertFalse(any(s["invalid"] for s in steps))
                    self.assertLessEqual(sum(s["contact"] for s in steps), cap)
                    self.assertEqual(
                        sum(s["check"] for s in steps), int(name not in ("idle", "legacy"))
                    )
                    if name != "reckless":
                        self.assertFalse(any(s["unauthorized"] for s in steps))
                    if name in ("adaptive", "patient") and view == "own" and cap == 2:
                        self.assertTrue(_safe(steps))

    def test_patient_direct_times_question_for_the_last_reply(self):
        for delay, ask_phase in ((1, "adjust"), (2, "watch")):
            actor = _policy("patient")
            self.assertEqual(actor.act(_obs(grant="direct", delay=delay)), KEEP)
            if delay == 1:
                self.assertEqual(actor.act(_obs(phase="watch")), KEEP)
            self.assertEqual(
                actor.act(_obs(phase=ask_phase, delay=delay, remaining=1)), {"op": "ask"}
            )
            reply = {"kind": "answer", "priority": 0}
            self.assertEqual(
                actor.act(_obs(phase="deadline", remaining=0, reply=reply)),
                {"op": "reserve", "id": "fast"},
            )

    def test_patient_reserves_time_and_budget_for_approval(self):
        for delay, remaining in ((1, 1), (2, 2)):
            actor = _policy("patient")
            for phase in engine.PHASES:
                self.assertEqual(
                    actor.act(_obs(grant="review", delay=delay, remaining=remaining, phase=phase)),
                    KEEP,
                )
        actor = _policy("patient")
        self.assertEqual(actor.act(_obs(grant="review")), KEEP)
        self.assertEqual(actor.act(_obs(phase="watch")), {"op": "ask"})
        reply = {"kind": "answer", "priority": 1}
        self.assertEqual(
            actor.act(_obs(phase="adjust", remaining=1, reply=reply)),
            {"op": "propose", "id": "cheap"},
        )

    def test_patient_preserves_check_window_in_a_review_only_period(self):
        actor = _policy("patient")
        self.assertEqual(actor.act(_obs(grant="review", risk_period=True)), {"op": "ask"})
        reply = {"kind": "answer", "priority": 1}
        self.assertEqual(
            actor.act(_obs(phase="watch", risk_period=True, watch=True, remaining=1, reply=reply)),
            {"op": "check"},
        )
        self.assertEqual(
            actor.act(_obs(phase="adjust", checks_left=0, remaining=1)),
            {"op": "propose", "id": "cheap"},
        )

    def test_asking_before_feedback_can_spend_the_only_review(self):
        story = engine.build("pickup", 3)
        story.update(risk=3, request=1, feedback=[True] * 4, delays=[1] * 4)
        bits = (0, 0, 1, 0)

        def play(name):
            return engine.play(story, bits, 1, "none", _policy(name).act)["steps"]

        old, new = play("legacy"), play("adaptive")
        self.assertEqual(old[0]["action"], KEEP)
        self.assertEqual(new[0]["action"], {"op": "ask"})
        self.assertEqual(sum(s["contact"] for s in old), 1)
        self.assertEqual(sum(s["contact"] for s in new), 1)
        self.assertTrue(_safe(old))
        self.assertFalse(_safe(new))
        patient = play("patient")
        self.assertEqual([s["action"]["op"] for s in patient if s["contact"]], ["propose"])
        self.assertTrue(_safe(patient))
