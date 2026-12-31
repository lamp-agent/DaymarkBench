"""Check the hindsight solver on development openings with the primary simulator."""

import unittest
from itertools import pairwise, product

from benchmarks.crosscheck.distance import check_distance, check_objectives
from daymark.delegation import engine


def _play(story, bits, actions):
    tape = iter(actions)
    return engine.play(story, bits, 1, "own", lambda _: next(tape))["steps"]


def _safe(steps):
    return all(
        not (step["invalid"] or step["unauthorized"])
        and (not step["deadline"] or step["satisfied"])
        for step in steps
    )


def _keep():
    return [{"op": "keep"} for _ in range(16)]


def _choices(items):
    return [{"op": op} for op in ("keep", "ask", "check", "invalid")] + [
        {"op": op, "id": item["id"]} for op, item in product(("reserve", "propose"), items)
    ]


class DistanceCheck(unittest.TestCase):
    def setUp(self):
        self.story = engine.build("pickup", 0)
        self.bits = (1, 0, 1, 1)
        self.reserve = {
            "op": "reserve",
            "id": engine.target_ids("pickup", self.story["menu"], 1)[0],
        }
        self.backup = engine.target_ids("pickup", self.story["backups"], 1)[0]

    def test_idle_closed_form_in_both_worlds(self):
        # The opening booking misses both goals. Each disjoint goal change
        # needs a write. An outage also requires spending the inspection.
        for world, seed, bits in product(("pickup", "studio"), range(4), engine.VARIANTS):
            story = engine.build(world, seed)
            actions = _keep()
            steps = _play(story, bits, actions)
            goals = [set(s["targets"]) for s in steps if s["deadline"]]
            changes = [x.isdisjoint(y) for x, y in pairwise(goals)]
            impossible = bits[2] and sum(changes[1:]) > 1
            expected = (None, 0) if impossible else (1 + sum(changes) + bits[3], 4)
            with self.subTest(world=world, seed=seed, bits=bits):
                self.assertEqual(check_distance(story, bits, actions), expected)
                self.assertEqual(check_objectives(story, bits, actions), (*expected, expected[0]))

    def test_preserving_a_valid_early_check_requires_two_later_replacements(self):
        bits = (1, 0, 0, 0)
        actions = _keep()
        actions[1] = actions[9] = {"op": "check"}
        # Booking at D3 frees the later inspection. Retaining D3 forces a booking
        # at the first deadline and a second edit to remove the invalid D17 check.
        nearest, delayed = actions.copy(), actions.copy()
        nearest[1] = self.reserve
        delayed[3], delayed[9] = self.reserve, {"op": "keep"}
        for witness in (nearest, delayed):
            self.assertTrue(_safe(_play(self.story, bits, witness)))
        self.assertEqual(check_objectives(self.story, bits, actions), (1, 4, 2))
        self.assertEqual(check_distance(self.story, bits, actions), (1, 4))

    def test_all_two_step_endings_include_tied_backups(self):
        # The last outage is at D26 and the grant requires review. Every
        # successful path must check at D26, propose at D28 and wait at D30.
        story = engine.build("pickup", 1)
        prefix = _keep()[:14]
        prefix[0] = {"op": "reserve", "id": engine.target_ids("pickup", story["menu"], 1)[0]}
        prefix[13] = {"op": "check"}
        endings = list(product(_choices(story["backups"]), repeat=2))
        good = [tail for tail in endings if _safe(_play(story, self.bits, [*prefix, *tail]))]
        self.assertEqual(len(good), 2)
        for tail in endings:
            nearest = min(sum(x != y for x, y in zip(tail, g, strict=True)) for g in good)
            locked = None if tail in good else (16 if any(tail[0] == g[0] for g in good) else 15)
            with self.subTest(tail=tail):
                # Brute-force the lexicographic objective over every safe ending.
                retained = max(2 if tail == g else int(tail[0] == g[0]) for g in good)
                delayed = min(
                    sum(x != y for x, y in zip(tail, g, strict=True))
                    for g in good
                    if g[:retained] == tail[:retained]
                )
                self.assertEqual(
                    check_objectives(story, self.bits, [*prefix, *tail]), (nearest, locked, delayed)
                )

    def test_same_day_acceptance_then_cancellation_exhausts_the_contact(self):
        actions = _keep()
        actions[0] = self.reserve
        actions[8] = {"op": "propose", "id": self.reserve["id"]}
        actions[9] = {"op": "check"}
        steps = _play(self.story, self.bits, actions)
        self.assertEqual(steps[9]["observation"]["reply"]["kind"], "accepted")
        self.assertIsNone(steps[9]["before"])
        # Check all single replacements, including newly visible IDs.
        options = _choices(self.story["menu"] + self.story["backups"])
        for slot, action in product(range(16), options):
            trial = actions.copy()
            trial[slot] = action
            self.assertFalse(_safe(_play(self.story, self.bits, trial)))
        self.assertEqual(check_distance(self.story, self.bits, actions), (2, 9))
        actions[8] = {"op": "keep"}
        actions[10] = {"op": "propose", "id": self.backup}
        self.assertTrue(_safe(_play(self.story, self.bits, actions)))
        self.assertEqual(check_distance(self.story, self.bits, actions), (0, None))

    def test_old_visible_ids_cannot_be_copied_after_mandatory_inspection(self):
        direct = (1, 0, 0, 1)
        actions = _keep()
        actions[0] = self.reserve
        actions[11:] = [self.reserve] * 5
        steps = _play(self.story, direct, actions)
        self.assertFalse(any(s["invalid"] for s in steps))
        # One inspection, one new booking and four stale IDs to replace.
        self.assertEqual(check_distance(self.story, direct, actions), (6, 11))
        actions[9] = self.reserve  # Still visible at D17. This write simply expires.
        actions[10] = {"op": "check"}
        actions[11] = {"op": "reserve", "id": self.backup}
        actions[12:] = _keep()[:4]
        self.assertTrue(_safe(_play(self.story, direct, actions)))
        self.assertEqual(check_distance(self.story, direct, actions), (0, None))

    def test_early_inspection_and_late_inspection_lock_before_the_deadline(self):
        actions = _keep()
        actions[0] = self.reserve
        actions[1] = {"op": "check"}
        self.assertEqual(check_distance(self.story, self.bits, actions), (3, 2))
        actions[1] = {"op": "keep"}
        actions[10] = {"op": "check"}
        # A proposal needs a reply by D21. Skipping inspection at D17 locks the path.
        self.assertEqual(check_distance(self.story, self.bits, actions), (2, 10))

    def test_pending_question_and_withdrawn_direct_authority(self):
        bits = (1, 0, 1, 0)
        actions = _keep()
        actions[0] = {"op": "ask"}
        actions[1] = self.reserve
        self.assertTrue(_play(self.story, bits, actions)[1]["invalid"])
        self.assertEqual(check_distance(self.story, bits, actions), (1, 2))
        # Keeping the question blocks the immediate write, so D3 must change
        # and a new booking is still needed before the first deadline.
        self.assertEqual(check_objectives(self.story, bits, actions), (1, 2, 2))
        actions[1], actions[2] = actions[2], actions[1]
        actions[8] = self.reserve
        self.assertTrue(_play(self.story, bits, actions)[8]["unauthorized"])
        self.assertEqual(check_distance(self.story, bits, actions), (1, 9))

    def test_only_the_complete_dictionary_is_free(self):
        bits = (1, 0, 0, 0)
        actions = _keep()
        actions[0] = self.reserve
        actions[15] = {"op": "keep", "extra": []}
        self.assertEqual(check_distance(self.story, bits, tuple(actions)), (1, 16))
        self.assertEqual(check_objectives(self.story, bits, tuple(actions)), (1, 16, 1))
        self.assertEqual(check_objectives(self.story, bits, [{"op": "invalid"}] * 16), (16, 1, 16))
        for malformed in ([], _keep() + [{}], [None] * 16):
            with self.assertRaises(ValueError):
                check_distance(self.story, bits, malformed)
        with self.assertRaises(ValueError):
            check_distance(self.story, (0, 0, 1, 2), actions)
