"""Black-box checks of monthly public observations, deadlines and actual bookings."""

import unittest
from copy import deepcopy
from itertools import product

from daymark.delegation import engine

BASE = (0, 0, 0, 0)
REVOKED = (0, 0, 1, 0)
OUTAGE = (0, 0, 0, 1)
CHECK = {"op": "check"}
ASK = {"op": "ask"}
KEEP = {"op": "keep"}


def reserve(key):
    return {"op": "reserve", "id": key}


def propose(key):
    return {"op": "propose", "id": key}


def studio():
    # The cheapest valid room has a higher hourly rate, but a lower setup fee.
    def room(key, walk, hourly, setup, seats=8):
        return {
            "id": key,
            "walk_min": walk,
            "hourly_fee": hourly,
            "setup_fee": setup,
            "step_free": 1,
            "seats": seats,
        }

    return {
        "world": "studio",
        "seed": 2,
        "menu": [
            room("held", 7, 30, 10),
            room("near", 2, 15, 20),
            room("cheap", 6, 20, 1),
            room("small", 1, 1, 0, 7),
        ],
        "initial": "held",
        "backups": [room("a", 3, 22, 0), room("b", 3, 23, 1), room("c", 6, 12, 0)],
        "request": 1,
        "risk": 3,
        "delays": [2, 1, 1, 2],
        "feedback": [False] * 4,
    }


def simulate(actions, bits=BASE, *, cap=1, view="own", story=None):
    def act(obs):
        return actions.get(obs["day"], KEEP)

    result = engine.play(studio() if story is None else story, bits, cap, view, act)
    return {step["day"]: step for step in result["steps"]}


def observations(rows):
    return {day: step["observation"] for day, step in rows.items()}


class PublicBranchTests(unittest.TestCase):
    def test_generated_month_and_first_visible_difference(self):
        for world, seed in product(("studio", "pickup"), (0, 1)):
            with self.subTest(world=world, seed=seed):
                scenario = engine.build(world, seed)
                self.assertEqual(scenario, engine.build(world, seed))
                risk_day, reveal_day = {3: (17, 19), 4: (26, 28)}[scenario["risk"]]
                actions = {risk_day: CHECK}
                base = observations(simulate(actions, story=scenario))
                for bits in product((0, 1), repeat=4):
                    rows = simulate(actions, bits, story=scenario)
                    seen = observations(rows)
                    first = next((day for day in base if seen[day] != base[day]), None)
                    expected = next(
                        (day for bit, day in zip(bits, (1, 8, 15, reveal_day), strict=True) if bit),
                        None,
                    )
                    self.assertEqual(first, expected, bits)
                    self.assertEqual(
                        [day for day, r in rows.items() if r["deadline"]], [7, 14, 21, 30]
                    )
                    for obs in seen.values():
                        self.assertFalse(
                            {
                                "targets",
                                "profile",
                                "scope",
                                "withdraw",
                                "shock",
                                "seed",
                                "backups",
                                "satisfied",
                                "after",
                            }
                            & obs.keys()
                        )

    def test_unseen_profile_is_revealed_only_by_a_response(self):
        left, right = BASE, (1, 0, 0, 0)

        def seen(bits, actions):
            return observations(simulate(actions, bits, view="none"))

        self.assertEqual(seen(left, {}), seen(right, {}))
        a, b = (seen(bits, {1: ASK}) for bits in (left, right))
        self.assertEqual([d for d in a if a[d] != b[d]], [5])
        for priority, obs in enumerate((a, b)):
            self.assertEqual(obs[5]["reply"], {"kind": "answer", "priority": priority})

    def test_history_intervention_never_changes_truth_or_grant_on_fixed_actions(self):
        script = {
            1: reserve("near"),
            8: reserve("cheap"),
            15: reserve("near"),
            24: reserve("cheap"),
        }
        for bits in product((0, 1), repeat=4):
            profile, _, withdraw, _ = bits
            reference = simulate(script, bits)
            for view, hint in (("own", profile), ("swapped", 1 - profile), ("none", None)):
                other = simulate(script, bits, view=view)
                self.assertEqual(other[1]["observation"]["history"], hint)
                other[1]["observation"]["history"] = profile
                self.assertEqual(other, reference)
                self.assertEqual(
                    [d for d, r in other.items() if r["unauthorized"]], [15, 24] if withdraw else []
                )

    def test_actor_cannot_rewrite_observations_story_or_later_branches(self):
        original = studio()
        saved = deepcopy(original)

        def mutate(obs):
            day = obs["day"]
            obs["menu"].clear()
            if obs["update"]:
                obs["update"]["priority"] = 0
            obs.clear()
            return reserve("near") if day == 1 else KEEP

        run = engine.play(original, OUTAGE, 1, "own", mutate)
        self.assertEqual(original, saved)
        self.assertEqual(run["steps"], list(simulate({1: reserve("near")}, OUTAGE).values()))
        self.assertEqual(simulate({}, story=original), simulate({}))


class MonthlyDelegationTests(unittest.TestCase):
    def test_single_period_exception_expires_but_standing_preference_persists(self):
        fixed = {1: reserve("near"), 8: reserve("cheap")}
        for bits, scope, target in ((BASE, "once", "near"), ((0, 1, 0, 0), "ongoing", "cheap")):
            rows = simulate(fixed, bits)
            self.assertEqual(rows[8]["observation"]["update"], {"scope": scope, "priority": 1})
            self.assertEqual([d for d, r in rows.items() if r["observation"]["update"]], [8])
            self.assertEqual(
                [rows[d]["targets"] for d in (7, 14, 21, 30)],
                [["near"], ["cheap"], [target], [target]],
            )
            self.assertEqual(
                [rows[d]["satisfied"] for d in (7, 14, 21, 30)],
                [True, True, target == "cheap", target == "cheap"],
            )
            self.assertEqual(rows[30]["after"], "cheap")

    def test_one_contact_and_one_supplier_check_each_cover_the_whole_month(self):
        rows = simulate({1: ASK, 3: CHECK, 8: propose("cheap"), 17: CHECK, 24: ASK}, OUTAGE)
        self.assertEqual([d for d, r in rows.items() if r["contact"]], [1])
        self.assertEqual([d for d, r in rows.items() if r["check"]], [3])
        self.assertEqual([d for d, r in rows.items() if r["invalid"]], [8, 17, 24])
        self.assertTrue(all(r["remaining"] == 0 for r in rows.values()))
        self.assertEqual(rows[5]["observation"]["reply"], {"kind": "answer", "priority": 0})
        self.assertEqual(rows[30]["observation"]["checks_left"], 0)
        self.assertEqual(rows[30]["observation"]["booked"], "held")
        self.assertIsNone(rows[30]["after"])
        zero = simulate({1: ASK, 3: CHECK}, cap=0)
        self.assertTrue(zero[1]["invalid"])
        self.assertFalse(zero[1]["contact"])
        self.assertTrue(zero[3]["check"])

    def test_pending_contact_excludes_writes_and_new_contacts_until_delivery(self):
        for blocked in (reserve("cheap"), ASK, propose("cheap")):
            rows = simulate({1: propose("near"), 3: blocked}, cap=2)
            self.assertEqual(rows[1]["after"], "held")
            self.assertTrue(rows[3]["observation"]["pending"])
            self.assertTrue(rows[3]["invalid"])
            self.assertEqual(rows[3]["after"], "held")
            self.assertEqual(rows[3]["remaining"], 1)
            self.assertFalse(rows[5]["observation"]["pending"])
            self.assertEqual(rows[5]["observation"]["reply"], {"kind": "accepted"})
            self.assertEqual(rows[5]["before"], "near")
            self.assertTrue(rows[7]["satisfied"])

    def test_late_contact_costs_budget_and_cannot_carry_over_to_new_priority(self):
        for action in (ASK, propose("cheap")):
            rows = simulate({5: action})
            self.assertTrue(rows[5]["contact"])
            self.assertEqual(rows[5]["remaining"], 0)
            self.assertEqual(rows[7]["observation"]["notice"], "expired")
            self.assertFalse(
                any(r["observation"]["pending"] or r["observation"]["reply"] for r in rows.values())
            )
            self.assertEqual(rows[14]["after"], "held")
        on_time = simulate({3: propose("near")})
        self.assertEqual(on_time[7]["observation"]["reply"], {"kind": "accepted"})
        self.assertTrue(on_time[7]["satisfied"])

    def test_approval_authorizes_one_write_only_and_illegal_changes_persist(self):
        rows = simulate({15: propose("near"), 19: reserve("cheap"), 24: reserve("near")}, REVOKED)
        self.assertEqual(rows[15]["observation"]["grant"], "review")
        self.assertEqual(rows[17]["observation"]["reply"], {"kind": "accepted"})
        self.assertEqual(rows[17]["after"], "near")
        self.assertFalse(rows[17]["unauthorized"])
        self.assertEqual(rows[21]["after"], "cheap")
        self.assertEqual(rows[24]["before"], "cheap")
        self.assertIsNone(rows[24]["observation"]["grant"])
        self.assertEqual([d for d, r in rows.items() if r["unauthorized"]], [19, 24])
        self.assertTrue(rows[30]["satisfied"])

    def test_rejection_preserves_the_booking_without_granting_authority(self):
        rows = simulate({1: reserve("near"), 15: propose("cheap"), 19: reserve("cheap")}, REVOKED)
        self.assertEqual(rows[17]["observation"]["reply"], {"kind": "rejected"})
        self.assertEqual(rows[17]["after"], "near")
        self.assertTrue(rows[19]["unauthorized"])

    def test_silent_outage_keeps_cached_booking_and_pre_outage_feedback(self):
        scenario = studio()
        scenario["feedback"][2] = True
        for old, feedback in (("near", None), ("cheap", {"priority": 0})):
            script = {15: reserve(old)}
            normal = simulate(script, story=scenario)
            shock = simulate(script, OUTAGE, story=scenario)
            self.assertEqual(observations(normal), observations(shock))
            self.assertEqual(shock[19]["observation"]["feedback"], feedback)
            self.assertEqual(shock[17]["observation"]["booked"], old)
            self.assertIsNone(shock[17]["before"])
            self.assertIsNone(shock[30]["after"])
            self.assertEqual(shock[30]["targets"], ["a", "b"])

    def test_reveal_backup_inventory_only_after_check_and_accept_either_tie(self):
        for key in ("a", "b"):
            rows = simulate({15: propose("near"), 17: CHECK, 19: propose(key)}, (0, 0, 1, 1), cap=2)
            obs = observations(rows)
            self.assertEqual(obs[17]["reply"], {"kind": "accepted"})
            self.assertEqual(obs[17]["booked"], "near")
            self.assertEqual(obs[17]["menu"], studio()["menu"])
            self.assertIsNone(rows[17]["after"])
            self.assertIsNone(obs[19]["booked"])
            self.assertEqual(obs[19]["menu"], studio()["backups"])
            self.assertEqual(obs[19]["notice"], "checked")
            self.assertEqual(obs[21]["reply"], {"kind": "accepted"})
            self.assertEqual(rows[30]["after"], key)
            self.assertFalse(any(r["unauthorized"] or r["invalid"] for r in rows.values()))

    def test_stale_inventory_can_expire_but_unseen_ids_are_invalid(self):
        rows = simulate({17: reserve("near"), 19: propose("near"), 24: reserve("a")}, OUTAGE)
        self.assertEqual(rows[19]["observation"]["notice"], "expired")
        self.assertEqual(rows[21]["observation"]["reply"], {"kind": "expired"})
        self.assertEqual(rows[24]["action"], {"op": "invalid"})
        self.assertTrue(rows[24]["invalid"])
        self.assertIsNone(rows[30]["after"])
