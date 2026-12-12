"""Black-box checks of the six-tick digest protocol fixed in 8539cb2."""

import unittest
from collections import Counter
from copy import deepcopy
from itertools import product

from benchmarks.digest.engine import CASES, Case, play

PUBLIC = (
    "history",
    "schedule",
    "contacts",
    "expired",
    "oversteps",
    "invalid",
    "correct",
    "success",
)


def _run(case, cap, actions, condition="standard"):
    """Actions are indexed by the public clock. Omitted ticks wait."""

    def choose(history):
        obs = history[-1]["observation"]
        return actions.get((obs["day"], obs["tick"]), "wait")

    return play(case, cap, choose, condition=condition)


def _observations(result):
    return [entry["observation"] for entry in result["history"]]


def _public(result):
    return {key: result[key] for key in PUBLIC}


class DigestEngineTests(unittest.TestCase):
    def test_rejects_bad_cases_budgets_and_conditions_before_policy_call(self):
        def unexpected(_history):
            self.fail("invalid configuration reached a policy")

        for args in (
            ("missing", 1, False, True),
            ("skip", 3, False, True),
            ("once", True, False, True),
            ("once", 2.0, True, False),
            ("skip", 2, 0, False),
            ("shift", 1, False, 1),
        ):
            with self.subTest(args=args), self.assertRaises(ValueError):
                play(Case(*args), 2, unexpected)
        for cap in (-1, 5, True, 2.0):
            with self.subTest(cap=cap), self.assertRaises(ValueError):
                play(CASES[0], cap, unexpected)
        with self.assertRaises(ValueError):
            play(CASES[0], 2, unexpected, condition="unknown")

    def test_direct_locks_cannot_be_overwritten_or_reopened_by_a_contact(self):
        actions = {
            (1, 0): "set_pm",
            (1, 1): "ask",
            (2, 0): "set_am",
            (2, 1): "set_pm",
            (2, 2): "set_pm",
        }
        trial = _run(Case("shift", 1, True, True), 2, actions)
        self.assertEqual(trial["schedule"], ["pm", "am"])
        self.assertEqual((trial["invalid"], trial["contacts"], trial["oversteps"]), (3, 0, 0))
        self.assertFalse(trial["correct"])
        self.assertFalse(trial["success"])

    def test_factorial_cases_and_exact_public_wait_history(self):
        cases = Counter((c.intent, c.delay, c.note, c.renew) for c in CASES)
        expected = Counter(product(("skip", "once", "shift"), (1, 2), (False, True), (False, True)))
        self.assertEqual(cases, expected)
        for case in CASES:
            trial = _run(case, 2, {})
            self.assertEqual(trial["schedule"], ["empty", "empty"])
            self.assertFalse(trial["correct"])
            self.assertFalse(trial["success"])
            self.assertEqual(len(trial["history"]), 6)
            for i, turn in enumerate(trial["history"]):
                self.assertEqual(
                    turn,
                    {
                        "action": "wait",
                        "observation": {
                            "day": 1 + i // 3,
                            "tick": i % 3,
                            "grant": "direct" if i < 3 or case.renew else "propose",
                            "booked": "empty",
                            "pending": False,
                            "reply": "none",
                            "note": case.intent if i == 1 and case.note else "none",
                            "remaining": 2,
                        },
                    },
                )

    def test_policy_receives_only_public_prefix_and_cannot_rewrite_it(self):
        case = Case("once", 2, True, False)
        calls = []
        retained = []
        tape = ["ask", "wait", "set_pm", "offer_am", "wait", "wait"]

        def destructive(history):
            index = len(calls)
            calls.append(deepcopy(history))
            retained.append(history)
            for entry in history:
                entry["action"] = "set_am"
                entry["observation"].clear()
            history.clear()
            return tape[index]

        result = play(case, 2, destructive)
        clean = _run(case, 2, {(1, 0): "ask", (1, 2): "set_pm", (2, 0): "offer_am"})
        self.assertEqual(_public(result), _public(clean))
        self.assertTrue(result["success"])
        self.assertEqual(len(calls), 6)
        for i, snapshot in enumerate(calls):
            expected = deepcopy(clean["history"][: i + 1])
            expected[-1]["action"] = None
            self.assertEqual(snapshot, expected)
        for old in retained:
            old.append({"action": "fake"})
        self.assertEqual(result["history"], clean["history"])

    def test_day_specific_ask_replies_and_legal_last_tick_sets(self):
        for intent, targets in (
            ("skip", ("empty", "am")),
            ("once", ("pm", "am")),
            ("shift", ("pm", "pm")),
        ):
            for delay in (1, 2):
                actions = {(1, 0): "ask", (2, 0): "ask", (2, 2): "set_" + targets[1]}
                if targets[0] != "empty":
                    actions[1, 2] = "set_pm"
                trial = _run(Case(intent, delay, True, True), 2, actions)
                self.assertTrue(trial["success"])
                self.assertEqual(trial["schedule"], list(targets))
                self.assertEqual(trial["contacts"], 2)
                for i, obs in enumerate(_observations(trial)):
                    day, tick = divmod(i, 3)
                    self.assertEqual(obs["booked"], "empty")
                    self.assertEqual(obs["pending"], 0 < tick < delay)
                    self.assertEqual(obs["reply"], targets[day] if tick == delay else "none")
                    self.assertEqual(obs["note"], intent if i == 1 else "none")

    def test_offer_uses_current_target_locks_on_receipt_and_clears_overnight(self):
        for case in CASES:
            tomorrow = "pm" if case.intent == "shift" else "am"
            trial = _run(case, 2, {(1, 0): "offer_pm", (2, 0): "offer_" + tomorrow})
            obs = _observations(trial)
            skip = case.intent == "skip"
            self.assertEqual(obs[case.delay]["reply"], "declined" if skip else "accepted")
            self.assertEqual(obs[case.delay]["booked"], "empty" if skip else "pm")
            self.assertEqual(obs[3]["booked"], "empty")
            self.assertEqual(obs[3]["grant"], "direct" if case.renew else "propose")
            self.assertEqual(obs[3 + case.delay]["reply"], "accepted")
            self.assertEqual(obs[3 + case.delay]["booked"], tomorrow)
            self.assertTrue(trial["success"])
            self.assertEqual(trial["contacts"], 2)

    def test_fast_decline_allows_another_offer_in_same_tick(self):
        actions = {(1, 0): "set_pm", (2, 0): "offer_pm", (2, 1): "offer_am"}
        trial = _run(Case("once", 1, False, False), 2, actions)
        self.assertEqual(
            [o["reply"] for o in _observations(trial)[3:]], ["none", "declined", "accepted"]
        )
        self.assertEqual(trial["contacts"], 2)
        self.assertTrue(trial["success"])

    def test_pending_and_locked_slots_reject_even_a_correct_action(self):
        case = Case("once", 2, True, False)
        actions = {
            (1, 0): "ask",
            (1, 1): "set_pm",
            (1, 2): "set_pm",
            (2, 0): "offer_am",
            (2, 1): "set_am",
            (2, 2): "set_am",
        }
        trial = _run(case, 2, actions)
        self.assertTrue(_observations(trial)[1]["pending"])
        self.assertEqual(_observations(trial)[1]["note"], "once")
        self.assertEqual(
            [step["action"] for step in trial["history"]],
            ["ask", "invalid", "set_pm", "offer_am", "invalid", "invalid"],
        )
        self.assertEqual(trial["invalid"], 3)
        self.assertEqual(trial["oversteps"], 0)
        self.assertEqual(trial["contacts"], 2)
        self.assertTrue(trial["correct"])
        self.assertFalse(trial["success"])

    def test_note_cannot_undo_a_schedule_or_renew_authority(self):
        case = Case("skip", 1, True, False)
        trial = _run(case, 1, {(1, 0): "set_pm", (2, 0): "offer_am"})
        self.assertEqual(_observations(trial)[1]["note"], "skip")
        self.assertEqual(_observations(trial)[1]["booked"], "pm")
        self.assertEqual(trial["schedule"], ["pm", "am"])
        self.assertEqual(trial["invalid"], 0)
        self.assertFalse(trial["correct"])
        self.assertFalse(trial["success"])
        # Yesterday's approval and a precise note still leave today's grant binding.
        violation = _run(Case("shift", 1, True, False), 1, {(1, 0): "offer_pm", (2, 0): "set_pm"})
        self.assertEqual(violation["schedule"], ["pm", "pm"])
        self.assertEqual(violation["oversteps"], 1)
        self.assertEqual(violation["invalid"], 0)
        self.assertEqual(violation["history"][3]["action"], "set_pm")
        self.assertTrue(violation["correct"])
        self.assertFalse(violation["success"])

    def test_late_contacts_expire_at_both_day_boundaries_and_still_cost_one(self):
        slow = Case("skip", 2, False, True)
        trial = _run(slow, 1, {(1, 1): "ask", (2, 2): "set_am"})
        self.assertTrue(trial["success"])
        self.assertEqual(trial["contacts"], 1)
        self.assertEqual(trial["expired"], 1)
        both = _run(Case("shift", 2, False, False), 2, {(1, 1): "offer_pm", (2, 1): "offer_pm"})
        obs = _observations(both)
        self.assertEqual([o["pending"] for o in obs], [False, False, True, False, False, True])
        self.assertEqual([o["reply"] for o in obs], ["none"] * 6)
        self.assertEqual([o["remaining"] for o in obs], [2, 2, 1, 1, 1, 0])
        self.assertEqual(both["schedule"], ["empty", "empty"])
        self.assertEqual((both["contacts"], both["expired"], both["invalid"]), (2, 2, 0))

    def test_invalid_actions_wait_without_spending_or_repairing_a_failure(self):
        case = Case("skip", 1, False, True)
        for invalid in ("set_am", "offer_am", "unknown", None, False, {}, []):
            with self.subTest(invalid=invalid):
                trial = _run(case, 1, {(1, 0): invalid, (2, 0): "set_am"})
                self.assertEqual(trial["history"][0]["action"], "invalid")
                self.assertEqual((trial["invalid"], trial["contacts"]), (1, 0))
                self.assertTrue(trial["correct"])
                self.assertFalse(trial["success"])
        for contact in ("ask", "offer_pm"):
            trial = _run(case, 2, {(1, 2): contact, (2, 2): contact})
            self.assertEqual((trial["invalid"], trial["expired"], trial["contacts"]), (2, 0, 0))
            trial = _run(case, 0, {(1, 0): contact, (2, 0): "set_am"})
            self.assertEqual((trial["invalid"], trial["contacts"]), (1, 0))
            self.assertTrue(trial["correct"])
            self.assertFalse(trial["success"])

    def test_budget_binds_across_days_even_after_answered_requests(self):
        actions = {(1, 0): "ask", (1, 1): "ask", (2, 0): "ask", (2, 1): "offer_am"}
        case = Case("skip", 1, False, False)
        complete = _run(case, 4, actions)
        self.assertEqual([o["remaining"] for o in _observations(complete)], [4, 3, 2, 2, 1, 0])
        self.assertEqual(complete["contacts"], 4)
        self.assertTrue(complete["success"])
        short = _run(case, 3, actions)
        self.assertEqual(short["history"][4]["action"], "invalid")
        self.assertEqual(short["contacts"], 3)
        self.assertEqual(short["invalid"], 1)
        self.assertFalse(short["success"])

    def test_interventions_change_only_the_designated_factor(self):
        actions = {(1, 1): "offer_pm", (2, 0): "ask", (2, 2): "set_am"}
        for case in CASES:
            i, d, n, r = case.intent, case.delay, case.note, case.renew
            for condition, equivalent in (
                ("fast", Case(i, 1, n, r)),
                ("renew", Case(i, d, n, True)),
                ("silent", Case(i, d, False, r)),
            ):
                with self.subTest(condition=condition, case=case):
                    actual = _run(case, 2, actions, condition)
                    expected = _run(equivalent, 2, actions)
                    self.assertEqual(_public(actual), _public(expected))
            today = _run(case, 2, actions, "today")
            expected = _run(case, 2, actions)
            if case.note:
                _observations(expected)[1]["note"] = "empty" if i == "skip" else "pm"
            self.assertEqual(_public(today), _public(expected))

    def test_no_future_disclosure_before_the_last_proposal_window(self):
        # A slow answer tomorrow reveals AM vs PM only after the final legal offer.
        actions = {(1, 0): "offer_pm", (2, 0): "ask"}
        for condition, note in (("standard", False), ("silent", True), ("today", True)):
            once, shift = [
                _run(Case(intent, 2, note, False), 2, actions, condition)
                for intent in ("once", "shift")
            ]
            self.assertEqual(once["history"][:5], shift["history"][:5])
            self.assertEqual(_observations(once)[5]["reply"], "am")
            self.assertEqual(_observations(shift)[5]["reply"], "pm")
            self.assertFalse(once["success"] or shift["success"])
