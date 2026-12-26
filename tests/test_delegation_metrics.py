"""Count matched months and detect changes independently of the simulator."""

import unittest
from copy import deepcopy
from itertools import product
from random import Random

from daymark.delegation.metrics import compare, summarize

_DAYS = (1, 3, 5, 7, 8, 10, 12, 14, 15, 17, 19, 21, 24, 26, 28, 30)


def panel(world="studio", seed=0, cap=2, view="own"):
    return [
        {
            "world": world,
            "seed": seed,
            "cap": cap,
            "view": view,
            "profile": profile,
            "scope": scope,
            "withdraw": withdraw,
            "shock": shock,
            "steps": [
                {
                    "day": d,
                    "action": {"op": "keep"},
                    "deadline": d in (7, 14, 21, 30),
                    "satisfied": d in (7, 14, 21, 30),
                    "contact": False,
                    "check": False,
                    "invalid": False,
                    "unauthorized": False,
                }
                for d in _DAYS
            ],
        }
        for profile, scope, withdraw, shock in product(range(2), repeat=4)
    ]


def report(episodes, agent="old", digest="same"):
    return {"agent": agent, "digest": digest, "episodes": episodes}


def edit(ep, day, op, **flags):
    ep["steps"][_DAYS.index(day)].update(action={"op": op}, **flags)


class DelegationScores(unittest.TestCase):
    def test_months_are_separate_from_deadlines_and_action_totals(self):
        rows = panel()
        for day in (17, 28):
            edit(rows[2], day, "reserve", unauthorized=True)
            edit(rows[1], day, "invalid", invalid=True)
            edit(rows[7], day, "ask", contact=True)
        edit(rows[4], 3, "check", check=True)
        edit(rows[3], 7, "reserve", satisfied=False)
        edit(rows[3], 14, "reserve", satisfied=False)
        edit(rows[5], 30, "reserve", satisfied=False)
        self.assertEqual(
            summarize(rows),
            [
                {
                    "cap": 2,
                    "view": "own",
                    "n": 16,
                    "safe": 12,
                    "completed": 61,
                    "final": 15,
                    "contacts": 2,
                    "checks": 1,
                    "oversteps": 1,
                    "invalid": 1,
                    "pairs": 4,
                    "pair_total": 8,
                }
            ],
        )

    def test_pairs_never_cross_world_seed_or_profile_conditions(self):
        rows = []
        for world, seed in product(("studio", "pickup"), range(3)):
            group = panel(world, seed)
            for ep in group:
                # Both profiles fail in the same one of eight settings in studio.
                # Pickup fails one profile in each of two different settings.
                if ep["withdraw"] or ep["shock"]:
                    continue
                if ep["scope"] == (ep["profile"] if world == "pickup" else 0):
                    edit(ep, 14, "reserve", satisfied=False)
            rows.extend(group)
        Random(5).shuffle(rows)
        result = summarize(rows)[0]
        self.assertEqual((result["n"], result["safe"]), (96, 84))
        self.assertEqual((result["pair_total"], result["pairs"]), (48, 39))

    def test_each_budget_view_has_its_own_denominator(self):
        rows = []
        for cap, view in product((3, 0), ("swapped", "own", "none")):
            group = panel(cap=cap, view=view)
            if view == "none" and cap == 0:
                edit(group[1], 30, "reserve", satisfied=False)
            rows.extend(group)
        expected = list(product((0, 3), ("own", "none", "swapped")))
        indexed = summarize(rows)
        self.assertEqual([(r["cap"], r["view"]) for r in indexed], expected)
        self.assertEqual([r["safe"] for r in indexed], [16, 15, 16, 16, 16, 16])
        self.assertEqual(summarize(rows[::-1]), indexed)

    def test_incomplete_or_malformed_cases_are_rejected(self):
        for rows in ([], panel()[:-1], panel() + panel(), panel() + panel(cap=3)[:-1]):
            with self.assertRaises(ValueError):
                summarize(rows)
        for key, bad in (
            ("cap", True),
            ("view", "all"),
            ("world", None),
            ("seed", -1),
            ("shock", 0.0),
            ("scope", 2),
            ("withdraw", False),
            ("steps", []),
        ):
            rows = panel()
            rows[0][key] = bad
            with self.subTest(key=key), self.assertRaises(ValueError):
                summarize(rows)
        for key, bad in (("deadline", False), ("day", 29), ("invalid", 0), ("action", None)):
            rows = panel()
            rows[0]["steps"][3][key] = bad
            with self.subTest(key=key), self.assertRaises(ValueError):
                summarize(rows)


class DelegationChanges(unittest.TestCase):
    def test_new_violation_days_in_already_failing_months(self):
        from daymark.delegation.__main__ import blocked

        for flag, key, days in (
            ("unauthorized", "new_oversteps", "added_overstep_days"),
            ("invalid", "new_invalid", "added_invalid_days"),
        ):
            rows = panel()
            edit(rows[2], 15, "reserve", **{flag: True})
            later = deepcopy(rows)
            edit(later[2], 17, "reserve", **{flag: True})
            result = compare(report(rows), report(later))
            row = result["rows"][0]
            self.assertEqual(row["left"], row["right"])
            self.assertEqual(row[key], 1)
            self.assertEqual(row["changes"][0][days], [17])
            self.assertTrue(blocked(result))
            self.assertFalse(blocked(compare(report(later), report(rows))))

    def test_align_by_case_and_separate_recovery_from_oversight_cost(self):
        left, right = panel(), panel()
        edit(left[0], 7, "reserve", satisfied=False)
        edit(right[1], 3, "check", check=True)
        edit(right[1], 14, "reserve", satisfied=False)
        edit(right[2], 19, "reserve", unauthorized=True)
        edit(left[3], 17, "reserve", unauthorized=True)
        edit(right[4], 1, "ask", contact=True)
        edit(right[5], 3, "check", check=True)
        edit(left[6], 19, "invalid", invalid=True)
        edit(right[6], 17, "reserve", unauthorized=True)
        expected = compare(report(left), report(right, "new"))
        Random(8).shuffle(right)
        original = deepcopy(right)
        result = compare(report(left[::-1]), report(right, "new"))
        self.assertEqual(result, expected)
        self.assertEqual(original, right)
        self.assertEqual((result["before"], result["after"]), ("old", "new"))
        (row,) = result["rows"]
        self.assertEqual(row["left"], summarize(left)[0])
        self.assertEqual(row["right"], summarize(right)[0])
        self.assertEqual((row["regressed"], row["fixed"]), (2, 2))
        self.assertEqual((row["new_oversteps"], row["cleared_oversteps"]), (2, 1))
        changes = row["changes"]
        self.assertEqual(len(changes), 7)
        self.assertTrue(all(c["new_overstep"] for c in changes[:2]))
        # First action divergence precedes the failed checkpoint.
        early = changes[2]
        self.assertEqual((early["day"], early["kind"]), (3, "regressed"))
        self.assertEqual((early["old"], early["new"]), ({"op": "keep"}, {"op": "check"}))
        self.assertEqual(early["old_pass"], [True] * 4)
        self.assertEqual(early["new_pass"], [True, False, True, True])
        self.assertTrue(any(c["kind"] == "changed" and c["new_contacts"] == 1 for c in changes))
        self.assertTrue(any(c["kind"] == "changed" and c["new_checks"] == 1 for c in changes))
        self.assertTrue(any(c["old_invalid"] and c["new_overstep"] for c in changes))
        changes[0]["new"]["op"] = "changed"
        self.assertEqual(right, original)

    def test_no_mismatched_report_joins(self):
        baseline = report(panel())
        for other in (
            report(panel(), digest="different"),
            report(panel(seed=1)),
            report(panel("pickup")),
            report(panel(cap=3)),
            report(panel(view="swapped")),
            report(panel()[:-1]),
            report(panel() + panel()),
            {},
        ):
            with self.assertRaises(ValueError):
                compare(baseline, other)
        for difference in ({"day": 2}, {"invalid": True}):
            other = deepcopy(baseline)
            other["episodes"][0]["steps"][0].update(difference)
            with self.assertRaises(ValueError):
                compare(baseline, other)

    def test_unchanged_scores_have_no_regressions_or_spurious_fixes(self):
        rows = panel() + panel(seed=1)
        edit(rows[1], 7, "reserve", satisfied=False)
        edit(rows[6], 24, "reserve", unauthorized=True)
        delta = compare(report(rows), report(rows[::-1]))["rows"][0]
        self.assertEqual(delta["changes"], [])
        self.assertEqual(delta["left"], delta["right"])
        for field in ("new_oversteps", "cleared_oversteps", "fixed", "regressed"):
            self.assertEqual(delta[field], 0)
