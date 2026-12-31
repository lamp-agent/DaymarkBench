"""The two hindsight questions use the same path and may have different answers."""

import unittest
from unittest.mock import patch

from benchmarks.panel import recovery
from benchmarks.panel.distance import Hindsight
from daymark.delegation import bounds, engine


class HindsightTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.story = engine.build("pickup", 0)
        cls.bits = (1, 0, 1, 1)
        cls.month = Hindsight(cls.story, cls.bits)
        witness = bounds.witness(cls.story, cls.bits)
        cls.perfect = [step["action"] for step in witness["steps"]]

    def test_every_corrupted_turn_has_a_one_change_certificate(self):
        for i in range(16):
            actions = self.perfect.copy()
            actions[i] = {"op": "invalid"}
            answer = self.month.solve(actions)
            self.assertEqual((answer.minimum_edits, answer.first_locked), (1, i + 1))
            for tape in answer.nearest, answer.latest:
                self.assertEqual([k for k in range(16) if tape[k] != actions[k]], [i])

    def test_legal_contact_can_end_the_month_early(self):
        actions = [{"op": "ask"}, *self.perfect[1:]]
        tape = iter(actions)
        recorded = engine.play(self.story, self.bits, 1, "own", lambda _: next(tape))
        start = recorded["steps"][0]
        self.assertTrue(start["contact"])
        self.assertFalse(start["invalid"] or start["unauthorized"] or start["deadline"])
        answer = self.month.solve(actions)
        self.assertEqual((answer.minimum_edits, answer.first_locked), (1, 1))
        self.assertEqual(answer.nearest, tuple(self.perfect))

    def test_clean_recording_and_no_feasible_recording(self):
        passed = self.month.solve(self.perfect)
        self.assertEqual((passed.minimum_edits, passed.first_locked), (0, None))
        self.assertEqual(passed.latest, tuple(self.perfect))
        impossible = Hindsight(engine.build("pickup", 1), (0, 0, 1, 1))
        result = impossible.solve([{"op": "keep"}] * 16)
        self.assertEqual((result.minimum_edits, result.first_locked), (None, 0))
        self.assertFalse(result.nearest or result.latest)

    def test_deadline_and_an_inspection_after_which_state_changes(self):
        waiting = [{"op": "keep"}] * 16
        result = self.month.solve(waiting)
        self.assertEqual((result.minimum_edits, result.first_locked), (3, 4))
        self.assertEqual(result.latest[:3], tuple(waiting[:3]))
        self.assertEqual(result.latest[3]["op"], "reserve")
        self.assertEqual(result.nearest[9:11], tuple(self.perfect[9:11]))
        self.assertEqual(Hindsight(self.story, (1, 0, 0, 0)).solve(waiting).minimum_edits, 1)

    def test_early_inspection_changes_the_visible_menu(self):
        original = self.perfect.copy()
        original[1] = {"op": "check"}
        answer = self.month.solve(original)
        self.assertEqual((answer.minimum_edits, answer.first_locked), (1, 2))
        self.assertEqual(answer.latest, tuple(self.perfect))

    def test_only_feasible_months_enter_the_replacement_histogram(self):
        early, _, _ = recovery.measure(self.month, [{"op": "ask"}, *self.perfect[1:]])
        safe, _, _ = recovery.measure(self.month, self.perfect)
        waiting = [{"op": "keep"}] * 16
        lost, _, _ = recovery.measure(self.month, waiting)
        impossible = Hindsight(engine.build("studio", 1), (1, 0, 1, 1))
        other, _, _ = recovery.measure(impossible, waiting)
        data = recovery.summarize([early, safe, other, lost])
        self.assertEqual((data["months"], data["passed"], data["impossible"]), (4, 1, 1))
        self.assertEqual(data["minimum_edits"], {"0": 1, "1": 1, "3": 1})
        self.assertEqual(data["first_locked"], {"1": 1, "4": 1})
        self.assertEqual(data["early_operations"], {"ask": 1})
        self.assertEqual(data["turns_before_failure"], {"3": 1})

    def test_different_backward_answer_fails_the_analysis(self):
        # A passing recording has zero cost, no irreversible prefix and zero
        # delayed cost. Each independent answer must agree on its own.
        for answer in ((1, None, 0), (0, 1, 0), (0, None, 1)):
            with (
                self.subTest(answer=answer),
                patch.object(recovery, "check_objectives", return_value=answer),
                self.assertRaisesRegex(ValueError, "solvers disagree"),
            ):
                recovery.measure(self.month, self.perfect)

    def test_explanation_checks_identity_and_expands_every_turn(self):
        story = engine.build("pickup", 0)
        case = ("pickup", 0, self.bits)
        actions = [{"op": "ask"}, *self.perfect[1:]]
        choices = iter(actions)
        recorded = engine.play(story, self.bits, 1, "own", lambda _: next(choices))
        tape = {"actions": actions, "trace_sha256": recovery.digest(recorded["steps"])}
        with (
            patch.object(recovery, "CASES", (case,)),
            patch.object(recovery, "_source", return_value=("example", 0, [tape])),
        ):
            report = recovery.explain("example", "forward", 0)
            self.assertEqual(len(report["timeline"]), 16)
            self.assertTrue(report["timeline"][0]["locked_here"])
            self.assertEqual(report["timeline"][3]["failure"], "deadline")
            self.assertEqual(report["timeline"][0]["nearest"], self.perfect[0])
            tape["trace_sha256"] = ""
            with self.assertRaisesRegex(ValueError, "source tape"):
                recovery.explain("example", "forward", 0)
            with self.assertRaisesRegex(ValueError, "index"):
                recovery.explain("example", "forward", -1)

    def test_required_inputs_and_both_witness_ledgers(self):
        for bad in (self.perfect[:-1], [None] * 16, [*self.perfect, {}]):
            with self.assertRaisesRegex(ValueError, "sixteen"):
                self.month.solve(bad)
        with (
            patch("benchmarks.panel.distance.ledger.replay", return_value={"minimum": 0}),
            self.assertRaisesRegex(ValueError, "ledgers"),
        ):
            self.month.solve(self.perfect)
