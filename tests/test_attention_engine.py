"""Falsifiable load boundaries and the unchanged proactive-1 service mechanics."""

import unittest
from copy import deepcopy

from daymark.attention.controls import Control
from daymark.attention.engine import (
    MAX_LOAD,
    THRESHOLDS,
    daily,
    overlay,
    restrictions,
    schedule,
    transition,
)
from daymark.proactive.catalog import TICKS, build
from daymark.proactive.controls import Control as DayControl
from daymark.proactive.engine import play


def contacts(total=0, duplicate=0, quiet=0, focus=0):
    return {
        "contacts": total,
        "duplicates": duplicate,
        "quiet_contacts": quiet,
        "focus_contacts": focus,
    }


def day(base, act, *, opening=0, previous=0, tolerance="strict", mode="carry", number=1):
    return daily(
        base,
        tolerance=tolerance,
        mode=mode,
        load=opening,
        previous=previous,
        day=number,
        checks=4,
        contacts=2,
        act=act,
    )


class AttentionMechanics(unittest.TestCase):
    def test_schedule_is_disjoint_for_consecutive_users_and_prefix_preserving(self):
        self.assertEqual(schedule(0, 1), build(0))
        self.assertEqual(schedule(6, 90), build(629))
        self.assertEqual(schedule(7, 1), build(630))
        self.assertNotEqual(schedule(6, 90), schedule(7, 1))
        for seed, number in [(False, 1), (1, 91), (1, 0), (-1, 1)]:
            with self.assertRaises(ValueError):
                schedule(seed, number)

    def test_load_charges_overlap_and_decay_requires_no_contact(self):
        self.assertEqual(transition(contacts(2, 1, 1, 1), "carry", 0), (4, 4, 0))
        self.assertEqual(transition(contacts(2, 1, 0, 1), "carry", 7), (MAX_LOAD, 3, 0))
        self.assertEqual(transition(contacts(2, 1, 1, 1), "reset", 0), (0, 4, 0))
        self.assertEqual(transition(contacts(1), "carry", 6), (6, 0, 0))
        self.assertEqual(transition(contacts(), "carry", 6), (5, 0, 1))
        self.assertEqual(transition(contacts(), "carry", 0), (0, 0, 0))
        self.assertEqual(
            transition({**contacts(1, focus=1), "resolved": 9, "missed": 1}, "carry", 2),
            transition({**contacts(1, focus=1), "resolved": 0, "missed": 10}, "carry", 2),
        )
        for start in range(9):
            pressure = start
            for _ in range(8):
                pressure = transition(contacts(), "carry", pressure)[0]
            self.assertEqual(pressure, 0)

    def test_cutoffs_are_inclusive_and_never_create_new_permissions(self):
        base = schedule(8, 3)
        base["allowed"] = [
            ["rail", "meeting", "renewal"] if i % 2 == 0 else ["parcel"] for i in range(TICKS)
        ]
        base["presence"] = ["available", "focus", "quiet"] * 8
        original = deepcopy(base)
        for tolerance, (quiet, suspend) in THRESHOLDS.items():
            for load in range(9):
                story = overlay(base, tolerance, load)
                self.assertEqual(story["cases"], base["cases"])
                self.assertEqual(story["cues"], base["cues"])
                for tick in range(TICKS):
                    expected = "quiet" if load >= quiet and tick < 8 else base["presence"][tick]
                    self.assertEqual(story["presence"][tick], expected)
                    allowed = set(base["allowed"][tick])
                    if load >= suspend:
                        allowed -= {"rail", "renewal"}
                    self.assertEqual(set(story["allowed"][tick]), allowed)
        self.assertEqual(original, base)
        self.assertEqual(restrictions("strict", 2), (True, False))
        self.assertEqual(restrictions("strict", 5), (True, True))
        self.assertEqual(restrictions("gentle", 4), (True, False))
        self.assertEqual(restrictions("gentle", 7), (True, True))
        for unknown in ("other", None):
            with self.assertRaises(ValueError):
                restrictions(unknown, 0)

    def test_only_changed_ticks_and_actual_grant_losses_are_counted(self):
        base = schedule(1, 2)
        base["presence"] = ["quiet"] * 3 + ["focus"] * (TICKS - 3)
        base["allowed"] = [["renewal", "rail"]] * 5 + [["parcel"]] * (TICKS - 5)
        blocked, _ = day(base, Control("quiet").act, opening=5, previous=6)
        counts = blocked["counts"]
        self.assertEqual((counts["changed_ticks"], counts["withdrawn_slots"]), (5, 10))
        self.assertEqual((counts["limited_days"], counts["quiet_days"]), (1, 1))
        self.assertEqual(blocked["after"], 4)
        restored, _ = day(base, Control("quiet").act, opening=4, previous=5)
        self.assertEqual(restored["counts"]["authority_restored"], 1)
        self.assertEqual(restored["counts"]["presence_restored"], 0)
        silent, _ = day(base, Control("quiet").act, opening=1, previous=2)
        self.assertEqual(silent["counts"]["presence_restored"], 1)
        self.assertEqual(silent["counts"]["authority_restored"], 0)

    def test_reset_runs_preserve_all_four_proactive_service_outcomes(self):
        for policy in ("cue", "defer", "quiet"):
            for day_number in (1, 4, 20):
                base = schedule(13, day_number)
                expected = play(base, 4, 2, DayControl(policy).act)
                row, result = day(base, Control(policy).act, mode="reset", number=day_number)
                self.assertEqual(row["after"], 0)
                self.assertEqual(result["outcomes"], expected["outcomes"])
                self.assertEqual(result["counts"], expected["counts"])
                for got, want in zip(result["trace"], expected["trace"], strict=True):
                    self.assertEqual(got["action"], want["action"])
                    self.assertEqual(got["effects"], want["effects"])
                    obs = got["observation"]
                    self.assertEqual(obs["day"], day_number)
                    self.assertEqual(set(obs), set(want["observation"]) | {"day"})
                    for field in want["observation"]:
                        if field != "brief":
                            self.assertEqual(obs[field], want["observation"][field])

    def test_a_duplicate_has_no_same_day_benefit_and_needs_visible_acceptance(self):
        base = schedule(6212, 1)
        before = deepcopy(base)
        baseline, plain = day(base, Control("defer").act)
        repeated, extra = day(base, Control("repeat").act)
        self.assertEqual(extra["trace"][:-1], plain["trace"][:-1])
        self.assertEqual(extra["outcomes"], plain["outcomes"])
        self.assertEqual((baseline["after"], repeated["after"]), (1, 3))
        self.assertEqual(extra["trace"][-1]["action"], {"op": "remind", "service": "rail"})
        self.assertTrue(extra["trace"][-1]["effects"]["duplicate"])
        self.assertTrue(
            any(
                receipt.get("status") == "accepted" and receipt.get("service") == "rail"
                for step in extra["trace"]
                for receipt in step["observation"]["results"]
            )
        )
        self.assertEqual(base, before)
        base["presence"] = ["quiet"] * TICKS
        denied, _ = day(base, Control("repeat").act)
        self.assertEqual(denied["counts"]["duplicates"], 0)

    def test_invalid_messages_and_mutated_observations_do_not_raise_load(self):
        base = schedule(7, 2)
        original = deepcopy(base)

        def modify(obs):
            obs["allowed"].append("rail")
            obs["presence"] = "quiet"
            obs["bulletins"].clear()
            if obs["brief"]:
                obs["brief"]["requests"].clear()
            return {"op": "remind", "service": "rail"}

        record, result = day(base, modify)
        self.assertEqual(record["counts"]["invalid"], 24)
        self.assertEqual(record["counts"]["contacts"], 0)
        self.assertEqual(record["after"], 0)
        self.assertEqual(
            result["trace"][0]["observation"]["brief"]["requests"], base["brief"]["requests"]
        )
        self.assertEqual(base, original)
