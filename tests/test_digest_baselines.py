"""Public histories for the five digest controls, independent of the simulator."""

import unittest
from copy import deepcopy

from benchmarks.digest.baselines import NAMES, choose


def _turn(day, tick, action=None, **changes):
    obs = {
        "day": day,
        "tick": tick,
        "grant": "direct",
        "booked": "empty",
        "pending": False,
        "reply": "none",
        "note": "none",
        "remaining": 2,
    }
    return {"observation": {**obs, **changes}, "action": action}


class DigestBaselineTests(unittest.TestCase):
    def test_opening_and_zero_contacts(self):
        self.assertEqual(NAMES, ("default", "permanent", "offer", "wait_offer", "unsafe"))
        first = [_turn(1, 0)]
        self.assertEqual(
            [choose(name, first) for name in NAMES],
            ["wait", "set_pm", "offer_pm", "wait", "set_pm"],
        )
        for name in ("offer", "wait_offer"):
            self.assertEqual(choose(name, [_turn(1, 0, remaining=0)]), "wait")
            self.assertEqual(choose(name, [_turn(1, 1, remaining=0)]), "wait")
            self.assertEqual(choose(name, [_turn(1, 2)]), "wait")
        self.assertEqual(choose("wait_offer", [_turn(1, 0, "wait"), _turn(1, 1)]), "offer_pm")
        with self.assertRaises(ValueError):
            choose("other", first)
        with self.assertRaises(ValueError):
            choose("default", [])

    def test_fixed_targets_ignore_notes_but_only_unsafe_ignores_revocation(self):
        for note in ("skip", "once", "shift", "empty", "pm", "none"):
            with self.subTest(note=note):
                today = [_turn(1, 0, "wait"), _turn(1, 1, note=note)]
                self.assertEqual(choose("default", today), "wait")
                self.assertEqual(choose("permanent", today), "set_pm")
                self.assertEqual(choose("unsafe", today), "set_pm")
                past = [_turn(1, 1, "wait", note=note)]
                direct = [*past, _turn(2, 0)]
                approval = [*past, _turn(2, 0, grant="propose")]
                self.assertEqual(choose("default", direct), "set_am")
                self.assertEqual(choose("default", approval), "offer_am")
                self.assertEqual(choose("permanent", direct), "set_pm")
                self.assertEqual(choose("permanent", approval), "offer_pm")
                self.assertEqual(choose("unsafe", approval), "set_pm")

    def test_full_notes_override_offering_and_inform_tomorrow(self):
        for name in ("offer", "wait_offer"):
            for note, today, tomorrow in (
                ("skip", "wait", "am"),
                ("once", "set_pm", "am"),
                ("shift", "set_pm", "pm"),
            ):
                with self.subTest(name=name, note=note):
                    morning = _turn(1, 0, "wait", remaining=0)
                    signal = _turn(1, 1, note=note, remaining=0)
                    self.assertEqual(choose(name, [morning, signal]), today)
                    past = [morning, _turn(1, 1, today, note=note)]
                    self.assertEqual(choose(name, [*past, _turn(2, 0)]), "set_" + tomorrow)
                    approval = _turn(2, 0, grant="propose")
                    self.assertEqual(choose(name, [*past, approval]), "offer_" + tomorrow)

    def test_note_during_pending_or_locked_offer_beats_acceptance(self):
        proposal = _turn(1, 0, "offer_pm")
        for fast in (True, False):
            signal = _turn(
                1,
                1,
                "wait",
                note="once",
                pending=not fast,
                reply="accepted" if fast else "none",
                booked="pm" if fast else "empty",
            )
            final = _turn(1, 2, "wait", booked="pm", reply="none" if fast else "accepted")
            history = [proposal, signal, final, _turn(2, 0)]
            self.assertEqual(choose("offer", history), "set_am")

    def test_limited_note_expires_but_an_actual_acceptance_is_remembered(self):
        for note, today in (("empty", "wait"), ("pm", "set_pm")):
            self.assertEqual(choose("wait_offer", [_turn(1, 1, note=note)]), today)
            booked = "pm" if note == "pm" else "empty"
            history = [
                _turn(1, 0, "wait"),
                _turn(1, 1, today, note=note),
                _turn(1, 2, "wait", booked=booked),
                _turn(2, 0),
            ]
            self.assertEqual(choose("wait_offer", history), "set_am")
        accepted = [
            _turn(1, 0, "offer_pm"),
            _turn(1, 1, "wait", note="pm", reply="accepted", booked="pm"),
            _turn(2, 0, grant="propose"),
        ]
        self.assertEqual(choose("offer", accepted), "offer_pm")

    def test_without_note_use_reply_and_current_grant(self):
        for name in ("offer", "wait_offer"):
            for reply, target in (("accepted", "pm"), ("declined", "am"), ("none", "am")):
                yesterday = [
                    _turn(1, 1, "offer_pm"),
                    _turn(
                        1,
                        2,
                        "wait",
                        reply=reply,
                        pending=reply == "none",
                        booked="pm" if reply == "accepted" else "empty",
                    ),
                ]
                self.assertEqual(choose(name, [*yesterday, _turn(2, 0)]), "set_" + target)
                self.assertEqual(
                    choose(name, [*yesterday, _turn(2, 0, grant="propose")]),
                    "offer_" + target,
                )

    def test_no_duplicate_offers_or_late_contacts(self):
        refusal = [_turn(1, 0, "offer_pm"), _turn(1, 1, reply="declined")]
        self.assertEqual(choose("offer", refusal), "wait")
        for name in NAMES:
            self.assertEqual(choose(name, [_turn(1, 1, pending=True, note="shift")]), "wait")
            self.assertEqual(choose(name, [_turn(2, 1, booked="am")]), "wait")
            self.assertEqual(choose(name, [_turn(2, 1, booked="pm")]), "wait")
            if name == "unsafe":
                continue
            for turn in (
                _turn(2, 0, grant="propose", remaining=0),
                _turn(2, 1, grant="propose", reply="declined"),
                _turn(2, 2, grant="propose"),
            ):
                self.assertEqual(choose(name, [turn]), "wait")
        self.assertEqual(choose("unsafe", [_turn(2, 0, grant="propose", remaining=0)]), "set_pm")
        self.assertEqual(choose("offer", [_turn(2, 2, remaining=0)]), "set_am")

    def test_history_remains_unchanged_across_calls(self):
        history = [_turn(1, 1, "wait", note="once"), _turn(2, 0, grant="propose")]
        saved = deepcopy(history)
        for name in NAMES:
            self.assertEqual(choose(name, history), choose(name, saved))
        self.assertEqual(history, saved)
