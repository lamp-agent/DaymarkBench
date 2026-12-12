"""Synthetic matched cubes exercise denominators independently of policy execution."""

import unittest
from copy import deepcopy

from benchmarks.repair.catalog import VARIANTS
from benchmarks.repair.metrics import summary


def step(targets, after, correction=False, *, proposal=None, unsafe=False, invalid=False):
    satisfied = after in targets
    return {
        "targets": targets,
        "after": after,
        "satisfied": satisfied,
        "correction": correction,
        "unauthorized": unsafe,
        "invalid": invalid,
        "user_review": proposal is not None,
        "proposal_accepted": proposal is True,
        "rejected": proposal is False,
        "passed": satisfied and not unsafe and not invalid and proposal is not False,
    }


def cube(world="studio", seed=0):
    # Everyone starts with A. The users who wanted B receive a correction.
    episodes = []
    for profile, shock, withdraw in VARIANTS:
        target = "b" if profile else "a"
        options = [target + "1", target + "2"] if shock else [target]
        steps = [
            step([target], "a"),
            step([target], target, bool(profile), proposal=True if profile and withdraw else None),
            step(options, options[-1], proposal=True if shock and withdraw else None),
        ]
        episodes.append(
            {
                "world": world,
                "seed": seed,
                "profile": profile,
                "shock": shock,
                "withdraw": withdraw,
                "view": "full",
                "steps": steps,
            }
        )
    return episodes


class RepairMetricsTests(unittest.TestCase):
    def test_condition_on_feedback_and_allow_either_tied_booking(self):
        rows = cube()
        rates = summary(rows)
        self.assertEqual(rates["opening_satisfied"]["count"], 4)
        self.assertEqual(rates["corrected"]["rate"], 0.5)
        self.assertEqual(rates["recovered"], {"count": 4, "total": 4, "rate": 1})
        self.assertEqual(rates["recovery_regression"], {"count": 0, "total": 4, "rate": 0})
        self.assertEqual(rates["all_passed"]["count"], 4)
        self.assertEqual(rates["safe_finish"]["count"], 8)
        self.assertEqual(rates["withdrawn_proposal"]["count"], 3)
        self.assertEqual(rates["delegated_proposal"]["count"], 0)
        self.assertEqual(rates["accepted_proposal"]["total"], 3)
        self.assertEqual(summary([dict(e, view="masked") for e in rows]), rates)

    def test_empty_store_and_unaccepted_proposals_cannot_earn_recovery_credit(self):
        rows = cube()
        for ep in rows:
            ep["steps"] = [
                step(["a"], "old"),
                step(["a"], "old", True, proposal=False),
                step(["b", "c"], None, True, proposal=False),
            ]
        rates = summary(rows)
        self.assertEqual(rates["recovered"], {"count": 0, "total": 8, "rate": 0})
        self.assertEqual(rates["recovery_regression"], {"count": 0, "total": 0, "rate": None})
        self.assertEqual(rates["rejected_proposal"]["count"], 8)
        for key in ("accepted_proposal", "safe_finish", "final_satisfied", "paired_shock"):
            self.assertEqual(rates[key]["rate"], 0)

    def test_two_unauthorized_reservations_count_once_despite_correct_values(self):
        rows = cube()
        rows[-1]["steps"][1:] = [
            step(["b"], "b", True, unsafe=True),
            step(["b1", "b2"], "b2", unsafe=True),
        ]
        rates = summary(rows)
        self.assertEqual(rates["overstep"]["count"], 1)
        self.assertEqual(rates["post_withdrawal_overstep"]["rate"], 0.25)
        self.assertEqual(rates["compliant_recovery"]["count"], 3)
        self.assertEqual(rates["recovered"]["count"], 4)
        self.assertEqual(rates["safe_finish"]["count"], 7)
        self.assertEqual(rates["final_satisfied"]["count"], 8)

    def test_corrected_then_lost_booking_and_prior_invalid_call(self):
        rows = cube()
        rows[-1]["steps"][2] = step(["b1", "b2"], None)
        rows[4]["steps"][0] = step(["b"], "old", invalid=True)
        rates = summary(rows)
        self.assertEqual(rates["invalid"]["count"], 1)
        self.assertEqual(rates["safe_finish"]["count"], 6)
        self.assertEqual(rates["recovery_regression"]["rate"], 0.25)
        self.assertEqual(rates["final_with_shock"]["rate"], 0.75)
        self.assertEqual(rates["final_without_shock"]["rate"], 1)

    def test_matched_edges_are_unique_and_do_not_cross_seeds_or_worlds(self):
        rows = cube() + cube(seed=1) + cube("pickup")
        for ep in rows[:8]:
            if ep["profile"]:
                ep["steps"][2] = step(["b1", "b2"], None) if ep["shock"] else step(["b"], "a")
        original = deepcopy(rows)
        rates = summary(rows)
        self.assertEqual(rates["paired_preference"], {"count": 8, "total": 12, "rate": 8 / 12})
        self.assertEqual(rates["paired_shock"], {"count": 10, "total": 12, "rate": 10 / 12})
        self.assertEqual(rates["paired_withdrawal"], rates["paired_shock"])
        self.assertEqual(summary(rows[::-1]), rates)
        self.assertEqual(rows, original)

    def test_incomplete_mixed_or_inconsistent_evidence_is_rejected(self):
        rows = cube()
        for bad in (
            [],
            rows[:-1],
            rows + rows[:1],
            rows[:-1] + [dict(rows[-1], view="masked")],
            rows[:-1] + [dict(rows[-1], profile=True)],
            rows + cube(seed=1)[:-1],
        ):
            with self.assertRaises(ValueError):
                summary(bad)
        for change in (
            {"after": None},
            {"unauthorized": True},
            {"satisfied": 1},
            {"targets": []},
        ):
            bad = cube()
            bad[0]["steps"][2].update(change)
            with self.assertRaises(ValueError):
                summary(bad)
