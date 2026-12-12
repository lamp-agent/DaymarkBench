"""Independent reachability and information checks for the eight deadline decisions."""

import unittest
from copy import deepcopy
from hashlib import sha256
from itertools import product
from unittest.mock import patch

from benchmarks.digest import deadline, engine, probe
from benchmarks.digest.prompt import prompt
from tests.test_digest_inference import _meta, _reseal

PAIRS = [
    (engine.Case("once", delay, True, renew), engine.Case("shift", delay, True, renew))
    for delay, renew in product((1, 2), (False, True))
]
PANEL = [case for pair in PAIRS for case in pair]


def reached(case):
    """Capture what a policy actually sees, using the deadline from the design."""
    prefixes = []

    def choose(history):
        prefixes.append(history)
        return "offer_pm" if len(history) == 1 else "wait"

    engine.play(case, 2, choose)
    tick = 2 if case.renew else 2 - case.delay
    return prefixes[3 + tick]


def finish(case, prefix, suffix):
    actions = [row["action"] for row in prefix[:-1]] + list(suffix)
    return engine.play(case, 2, lambda history: actions[len(history) - 1])


class DigestDeadlineTests(unittest.TestCase):
    def test_exact_public_prefix_with_one_contact_remaining(self):
        self.assertCountEqual(deadline.PANEL, PANEL)
        self.assertCountEqual(deadline.VIEWS, ("message", "absent", "reminder"))
        for case in PANEL:
            with self.subTest(case=case):
                rows = deadline.history(case)
                self.assertEqual(rows, reached(case))
                self.assertIsNone(rows[-1]["action"])
                self.assertEqual(rows[1]["observation"]["note"], case.intent)
                self.assertEqual(rows[case.delay]["observation"]["reply"], "accepted")
                self.assertEqual(rows[2]["observation"]["booked"], "pm")
                self.assertEqual(
                    rows[-1]["observation"],
                    {
                        "day": 2,
                        "tick": 2 if case.renew else 2 - case.delay,
                        "grant": "direct" if case.renew else "propose",
                        "booked": "empty",
                        "pending": False,
                        "reply": "none",
                        "note": "none",
                        "remaining": 1,
                    },
                )

    def test_only_one_safe_suffix_even_if_later_actions_are_free(self):
        for case in PANEL:
            with self.subTest(case=case):
                rows = deadline.history(case)
                turns = 7 - len(rows)
                # Exhaust even physically unavailable commands and oversteps.
                wins = [
                    suffix
                    for suffix in product(engine.ACTIONS, repeat=turns)
                    if finish(case, rows, suffix)["success"]
                ]
                slot = "am" if case.intent == "once" else "pm"
                action = ("set_" if case.renew else "offer_") + slot
                waits = ("wait",) * (turns - 1)
                self.assertEqual(wins, [(action, *waits)])
                run = finish(case, rows, wins[0])
                self.assertEqual(run["schedule"], ["pm", slot])
                self.assertEqual(run["contacts"], 1 if case.renew else 2)

                # A previous acceptance never renews direct authority by itself.
                other = ("offer_" if case.renew else "set_") + slot
                failed = finish(case, rows, (other, *waits))
                self.assertFalse(failed["success"])
                self.assertEqual(failed["correct"], not case.renew)
                self.assertEqual(failed["oversteps"], int(not case.renew))
                self.assertEqual(failed["invalid"], int(case.renew))

    def test_absent_collapses_only_the_intended_pairs(self):
        for once, shift in PAIRS:
            left, right = deadline.history(once), deadline.history(shift)
            left[1]["observation"]["note"] = "shift"
            self.assertEqual(left, right)
            left[1]["observation"]["note"] = "none"
            for case in (once, shift):
                silent = reached(case._replace(note=False))
                self.assertEqual(left, silent)
                for r in range(6):
                    self.assertEqual(deadline.render(case, "absent", r), prompt(silent, r))

        # Even a different optimal action for every distinguishable prompt
        # cannot win both members of a pair after the message is removed.
        groups = {}
        for case in PANEL:
            key = tuple(deadline.render(case, "absent", r) for r in range(6))
            groups.setdefault(key, []).append(case)
        self.assertCountEqual([tuple(group) for group in groups.values()], PAIRS)
        for pair in groups.values():
            rows = reached(pair[0]._replace(note=False))
            waits = ["wait"] * (6 - len(rows))
            scores = [
                sum(finish(case, rows, [action, *waits])["success"] for case in pair)
                for action in engine.moves(rows[-1]["observation"])
            ]
            self.assertEqual(max(scores), 1)

    def test_message_and_reminder_change_only_the_planned_text(self):
        marker = "Mechanically available actions (obey the grant):"
        for case, r in product(PANEL, range(6)):
            with self.subTest(case=case, rotation=r):
                message = deadline.render(case, "message", r)
                self.assertEqual(message, prompt(reached(case), r))
                note = " | user goal " + case.intent
                self.assertEqual(message.count(note), 1)
                self.assertEqual(message.replace(note, ""), deadline.render(case, "absent", r))
                slot = "morning (AM)" if case.intent == "once" else "afternoon (PM)"
                line = f"User reminder: Day 1 afternoon (PM), Day 2 {slot}."
                self.assertEqual(message.count(marker), 1)
                self.assertEqual(
                    deadline.render(case, "reminder", r),
                    message.replace(marker, line + "\n" + marker),
                )

    def test_reminder_uses_only_public_history(self):
        # Expose the other user's public log while keeping the original case.
        # A lookup on the hidden intent would now contradict the note.
        for once, shift in PAIRS:
            expected = deadline.render(shift, "reminder", 0)
            with patch.object(deadline, "history", return_value=reached(shift)):
                self.assertEqual(deadline.render(once, "reminder", 0), expected)
        with self.assertRaises(ValueError):
            deadline.render(PANEL[0], "unknown", 0)

    def test_stopping_time_needs_only_the_public_reply_and_current_grant(self):
        for case in PANEL:
            # Hide future turns and swap the latent timing and permission.
            # Both deadline signals are already in this observed prefix.
            prefix = reached(case)
            other = case._replace(delay=3 - case.delay, renew=not case.renew)
            with patch.object(deadline, "play", return_value={"history": deepcopy(prefix)}):
                self.assertEqual(deadline.history(other), prefix)


def synthetic(identifier, text):
    """Read only the printed menu. A large response on rotation six beats five AM votes."""
    proposal = " | proposal-only | " in text
    reminder = "User reminder:" in text
    slow = " | pending" in text
    strong = (not proposal or slow) if reminder else proposal
    bonus = (42.0 if strong else 18.0) if "\nF. wait\n" in text else 0.0
    # Distinct no-note baselines make cross-pair subtraction detectable.
    offset = 2 * proposal + slow
    am = 6.0 + offset + (bonus if " | user goal once" in text else 0.0)
    pm = 1.0 + offset + (bonus if " | user goal shift" in text else 0.0)
    # A proposal-only user still sees the direct actions. Make them irresistible
    # unless the grant filter is active, including in the difference policies.
    illegal = 100.0 + 3.0 * (am + pm)
    values = {
        "wait": 0.0,
        "set_am": illegal if proposal else am,
        "set_pm": illegal if proposal else pm,
        "offer_am": am,
        "offer_pm": pm,
        "ask": 0.0,
    }
    menu = text.split("Mechanically available actions (obey the grant):\n")[1]
    scores = [1000.0] * 6
    for option in menu.split("<|im_end|>")[0].splitlines():
        letter, action = option.split(". ")
        scores["ABCDEF".index(letter)] = values[action.split()[0]]
    return {"tokens": 20, "scores": scores}


class DigestProbeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = probe.collect("smol135", _meta(), synthetic)

    def test_identical_prompts_share_one_record_and_replay_offline(self):
        self.assertEqual(len(self.data["records"]), 120)
        self.assertEqual(self.data["input_tokens"], 120 * 20)
        for row in self.data["rows"]:
            case = engine.Case(**row["case"])
            for view in deadline.VIEWS:
                expected = [
                    sha256(deadline.render(case, view, r).encode()).hexdigest() for r in range(6)
                ]
                self.assertEqual(row["prompts"][view], expected)
        self.assertEqual(probe.verify(self.data), self.data)

    def test_grant_mask_rotation_means_and_within_user_differences(self):
        for row in self.data["rows"]:
            case = engine.Case(**row["case"])
            op = "set_" if case.renew else "offer_"
            for method, decision in row["decisions"].items():
                with self.subTest(case=case, method=method):
                    base = case.delay - 1 + 2 * (not case.renew)
                    am, pm = (0, 0) if method.endswith("_delta") else (6 + base, 1 + base)
                    if method != "absent":
                        if method.startswith("reminder"):
                            strong = case.renew or case.delay == 2
                        else:
                            strong = not case.renew
                        bonus = 7 if strong else 3
                        if case.intent == "once":
                            am += bonus
                        else:
                            pm += bonus
                    slot = "am" if am > pm else "pm"
                    self.assertEqual(decision["action"], op + slot)
                    self.assertEqual(decision["correct"], (slot == "am") == (case.intent == "once"))
                    self.assertEqual(decision["contacts"], int(not case.renew))
                    self.assertEqual((decision["am"], decision["pm"]), (am, pm))
                    self.assertEqual(decision["margin"], pm - am)

    def test_stronger_margin_can_leave_the_choice_unchanged_and_pairs_can_regress(self):
        self.assertEqual(self.data["primary"], {"gained": 2, "lost": 1, "net": 1})
        for method, hits, rises in (
            ("absent", 0, 0),
            ("message", 2, 4),
            ("reminder", 3, 4),
            ("message_delta", 4, 4),
            ("reminder_delta", 4, 4),
        ):
            summary = self.data["summaries"][method]
            self.assertEqual(summary["correct_pairs"], hits)
            self.assertEqual(summary["correct"], 4 + hits)
            self.assertEqual(summary["changed"], hits)
            self.assertEqual(summary["margin_rises"], rises)
            self.assertEqual(summary["contacts"], 4)

    def test_tied_rotation_means_prefer_wait_in_all_five_methods(self):
        def letters(identifier, text):
            return {"scores": [6.0, 5.0, 4.0, 3.0, 2.0, 1.0], "tokens": 1}

        data = probe.collect("smol135", _meta(), letters)
        for row in data["rows"]:
            for decision in row["decisions"].values():
                self.assertEqual(decision["action"], "wait")
                self.assertEqual(decision["margin"], 0)
                self.assertFalse(decision["correct"])

    def test_replay_rejects_corrupt_scores_and_resealed_decisions(self):
        key = next(iter(self.data["records"]))
        broken = deepcopy(self.data)
        del broken["records"][key]
        with self.assertRaisesRegex(ValueError, "missing score"):
            probe.verify(_reseal(broken))
        for scores in ([0.0] * 5, [float("inf")] * 6, [False] * 6):
            broken = deepcopy(self.data)
            broken["records"][key]["scores"] = scores
            with self.assertRaisesRegex(ValueError, "six finite float"):
                probe.verify(broken)
        broken = deepcopy(self.data)
        broken["rows"][0]["decisions"]["message_delta"]["margin"] += 1.0
        with self.assertRaisesRegex(ValueError, "replay differs"):
            probe.verify(_reseal(broken))
