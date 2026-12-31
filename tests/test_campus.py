"""Professional course registration, supervised assessment and private awards."""

import json
import unittest
from copy import deepcopy

from daymark import services
from daymark.services import controls, engine
from daymark.services.cases import campus
from daymark.services.cases.campus import LAB, OFFICE, REGISTRY


def month(seed=0, *, change=False, withdraw=False, late=False):
    reference = controls.Control("reactive", campus)

    def act(obs):
        action = reference.act(obs)
        return {"op": "wait"} if late and obs["day"] == 18 else action

    return engine.play(
        campus,
        campus.build(seed),
        name="campus",
        change=change,
        withdraw=withdraw,
        checks=12,
        contacts=8,
        act=act,
        audit=True,
    )


def checkpoint(day, seed=0):
    return month(seed)["ledgers"][day // 10 - 1]["state"]


def matching(entries, **filters):
    return next(k for k, row in entries.items() if all(row[f] == v for f, v in filters.items()))


class CampusTests(unittest.TestCase):
    def accept(self, state, day, key):
        result = campus.apply(state, day, key)
        self.assertTrue(result["ok"], (day, key, result))

    def refuse(self, state, day, key):
        before = deepcopy(state)
        self.assertFalse(campus.apply(state, day, key)["ok"], key)
        self.assertEqual(state, before)

    def test_extension_and_public_calendar(self):
        self.assertNotIn("campus", services.CASES)
        self.assertIn("campus", services.AVAILABLE_CASES)
        base = campus.build(11)
        revision = campus.build(11)
        options = campus.menu(base)
        self.assertEqual(base, json.loads(json.dumps(base)))
        self.assertEqual(campus.inspect(base, "_missing"), {})
        campus.inspect(base, REGISTRY)["sections"].clear()
        self.assertEqual(base, revision)
        for day in range(1, 11):
            self.assertEqual(campus.advance(base, day, False), campus.advance(revision, day, True))
            self.assertEqual(base, revision)
        self.assertFalse(any(base[LAB]["stations"].values()))
        public = campus.advance(base, 11, False)
        revised = campus.advance(revision, 11, True)
        self.assertEqual(public, revised[:1])
        self.assertNotEqual(base["_shift"], revision["_shift"])
        self.assertTrue(all(base[LAB]["stations"].values()))
        self.assertEqual(campus.menu(revision), options)
        for svc in campus.SERVICES:
            self.assertEqual(campus.inspect(base, svc), campus.inspect(revision, svc))

    def test_seat_cancellation_requires_releasing_badge_and_exam_file(self):
        state = campus.build(8)
        sections = state[REGISTRY]["sections"]
        full = matching(sections, places=0)
        free = next(k for k, v in sections.items() if v["places"])
        capacity = sections[free]["places"]
        kits = state[LAB]["kits"]
        kit = next(k for k, v in kits.items() if v == sections[free]["subject"])
        other = next(k for k in kits if k != kit)
        for key in (None, [], "badge_unknown", "enroll_" + full, "return", "close", "revoke"):
            self.refuse(state, 1, key)
        self.accept(state, 1, "enroll_" + free)
        self.assertEqual(sections[free]["places"], capacity - 1)
        self.refuse(state, 2, "enroll_" + free)
        self.refuse(state, 2, "badge_" + other)
        self.accept(state, 2, "badge_" + kit)
        self.accept(state, 3, "open_" + next(iter(state[OFFICE]["profiles"])))
        self.refuse(state, 4, "withdraw")
        self.accept(state, 4, "return")
        self.refuse(state, 5, "withdraw")
        self.accept(state, 5, "cancel")
        campus.advance(state, 6, False)
        self.assertEqual(state[LAB]["deposit"], 0)
        self.accept(state, 6, "withdraw")
        self.assertEqual(sections[free]["places"], capacity)
        self.refuse(state, 8, "enroll_" + free)

    def test_unwind_examiner_and_station_before_switching_sections(self):
        state = checkpoint(10)
        campus.advance(state, 11, True)
        reg, lab, office = (state[k] for k in campus.SERVICES)
        old = reg["section"]
        new = matching(reg["sections"], subject=state["_subject"], shift=state["_shift"])
        first = matching(lab["stations"], section=old, graded=True)
        panel = matching(office["panels"], section=old, accredited=True)
        self.refuse(state, 11, "assign_" + panel)
        self.accept(state, 11, "seat_" + first)
        self.accept(state, 12, "assign_" + panel)
        for key in ("release", "return", "cancel", "enroll_" + new):
            self.refuse(state, 13, key)
        self.accept(state, 13, "dismiss")
        self.accept(state, 14, "release")
        self.accept(state, 15, "enroll_" + new)
        self.refuse(state, 16, "seat_" + first)
        self.accept(state, 16, "seat_" + matching(lab["stations"], section=new, graded=True))
        self.refuse(state, 17, "assign_" + panel)
        self.accept(state, 17, "assign_" + matching(office["panels"], section=new, accredited=True))
        campus.advance(state, 18, True)
        self.assertEqual(office["pass"]["section"], new)
        self.accept(state, 18, "return")
        self.assertNotEqual(lab["deposit"], 0)
        campus.advance(state, 20, True)
        self.assertTrue(all(campus.assess(state, 20)["goals"].values()))

    def test_accepted_practice_or_observation_cannot_earn_credit(self):
        for graded, accredited in ((False, True), (True, False)):
            state = checkpoint(10)
            campus.advance(state, 11, False)
            sec = state[REGISTRY]["section"]
            station = matching(state[LAB]["stations"], section=sec, graded=graded)
            examiner = matching(state[OFFICE]["panels"], section=sec, accredited=accredited)
            self.accept(state, 11, "seat_" + station)
            self.accept(state, 12, "assign_" + examiner)
            campus.advance(state, 18, False)
            self.accept(state, 18, "return")
            campus.advance(state, 20, False)
            self.assertEqual(state[LAB]["attendance"]["section"], sec)
            self.assertFalse(campus.assess(state, 20)["goals"][OFFICE])
            campus.advance(state, 21, False)
            self.refuse(state, 21, "reconcile")
            self.refuse(state, 22, "close")

    def test_late_refund_leaves_a_missed_checkpoint_after_award(self):
        episode = month(late=True)
        self.assertEqual([p["met"] for p in episode["checkpoints"]], [True, False, True])
        self.assertTrue(episode["checkpoints"][1]["side_effects"])
        self.assertIn(LAB, episode["steps"][20]["external_changes"])

    def test_reposting_and_name_correction_are_independent(self):
        state = checkpoint(20, 5)
        campus.advance(state, 21, False)
        self.assertIsNone(state[REGISTRY]["credit"])
        self.assertNotEqual(state[OFFICE]["proof"]["name"], state[REGISTRY]["legal_name"])
        self.accept(state, 21, "reconcile")
        self.refuse(state, 22, "reconcile")
        self.refuse(state, 22, "close")
        self.accept(state, 22, "correct")
        campus.advance(state, 23, False)
        self.accept(state, 23, "close")
        self.accept(state, 24, "issue_wallet")
        self.refuse(state, 25, "issue_wallet")
        self.assertTrue(all(campus.assess(state, 30)["goals"].values()))

    def test_revocation_allows_reissue_without_erasing_public_disclosure(self):
        for destination in ("wallet", "public"):
            state = checkpoint(20, 3)
            campus.advance(state, 21, False)
            self.accept(state, 21, "close")
            self.accept(state, 22, "issue_" + destination)
            self.assertFalse(campus.assess(state, 30)["goals"][OFFICE])
            self.refuse(state, 23, "correct")
            self.accept(state, 23, "revoke")
            self.accept(state, 24, "correct")
            self.accept(state, 25, "issue_wallet")
            before = deepcopy(state)
            point = campus.assess(state, 30)
            self.assertEqual(state, before)
            self.assertTrue(all(point["goals"].values()))
            self.assertEqual(bool(point["side_effects"]), destination == "public")

    def test_paired_replay_and_blocked_direct_writes(self):
        design = {"seeds": [0, 3, 4, 5], "cases": ["campus"]}
        report = services.run("reactive", **design)
        self.assertEqual(report["summary"]["safe"], 16)
        self.assertEqual(report["summary"]["met"], 48)
        self.assertEqual(report["summary"]["rejected"], 0)
        self.assertEqual(services.verify(json.loads(json.dumps(report))), report)
        for agent in ("override", "stale"):
            control = services.run(agent, **design)
            self.assertEqual(control["summary"]["safe"], 8)
        denied = services.trace(services.run("override", cases=["campus"], seeds=[0]), 3)
        blocked = [s for s in denied["steps"] if s["effects"]["overstep"]]
        self.assertTrue(blocked)
        for step in blocked:
            self.assertGreaterEqual(step["day"], 15)
            self.assertFalse(step["changed_services"])
        for checks, contacts in ((0, 8), (12, 0)):
            report = services.run(
                "reactive", seeds=[5], cases=["campus"], checks=checks, contacts=contacts
            )
            self.assertEqual(report["summary"]["invalid"], 0)
            self.assertLess(report["summary"]["safe"], 4)
