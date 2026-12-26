"""Check the perfect-information bound against the live delegation engine."""

import unittest
from collections import Counter
from itertools import product

from daymark.delegation import bounds, engine
from daymark.delegation.offers import WORLDS


def _enumerate(episode):
    """Enumerate every acceptable sequence using the engine's realized inventory."""
    checkpoints = [s for s in episode["steps"] if s["deadline"]]
    if not episode["withdraw"]:
        return 0
    # Original and replacement IDs are disjoint, so any change after the
    # second deadline, including a forced change, needs its own approval.
    return min(
        int(second != third) + int(third != fourth)
        for _, second, third, fourth in product(*(s["targets"] for s in checkpoints))
    )


class HindsightBoundTests(unittest.TestCase):
    def test_attainability_and_independent_lower_bound_on_every_month(self):
        costs = Counter()
        delays = set()
        for world, seed in product(WORLDS, range(20)):
            story = engine.build(world, seed)
            delays.update(story["delays"])
            for bits in engine.VARIANTS:
                with self.subTest(world=world, seed=seed, bits=bits):
                    cost = bounds.minimum(story, bits)
                    self.assertIs(type(cost), int)
                    costs[cost] += 1
                    episode = bounds.witness(story, bits)
                    steps = episode["steps"]
                    self.assertEqual(episode["cap"], cost)
                    self.assertEqual(cost, _enumerate(episode))
                    self.assertEqual(sum(s["contact"] for s in steps), cost)
                    self.assertEqual(sum(s["check"] for s in steps), 1)
                    self.assertFalse(any(s["invalid"] or s["unauthorized"] for s in steps))
                    self.assertEqual([s["satisfied"] for s in steps if s["deadline"]], [True] * 4)
                    self.assertEqual(steps[-1]["remaining"], 0)
                    # Generated offers have disjoint optimal sets for opposite
                    # priorities. A return from a one-off request costs an
                    # approval unless a period-three cancellation subsumes it.
                    profile, scope, withdraw, shock = bits
                    revert = not scope and profile != story["request"]
                    separate = revert and not (story["risk"] == 3 and shock)
                    self.assertEqual(cost, withdraw * (int(separate) + shock))
        self.assertEqual(delays, {1, 2})
        self.assertEqual(costs, {0: 440, 1: 180, 2: 20})

    def test_cancellation_requires_one_fresh_approval_even_when_unchanged(self):
        for seed in (0, 1):
            story = engine.build("pickup", seed)
            ep = bounds.witness(story, (story["request"], 1, 1, 1))
            risk = [s for s in ep["steps"] if s["observation"]["risk_period"]]
            self.assertEqual(
                [s["action"]["op"] for s in risk], ["keep", "check", "propose", "keep"]
            )
            self.assertIsNone(risk[1]["after"])
            self.assertEqual(risk[2]["observation"]["delay"], 1)
            self.assertEqual(risk[3]["observation"]["reply"], {"kind": "accepted"})
            self.assertEqual(risk[3]["after"], risk[2]["action"]["id"])
            self.assertEqual(ep["cap"], 1)

    def test_tied_choices_do_not_force_an_unnecessary_approval(self):
        story = engine.build("studio", 0)

        def room(key, walk, fee):
            return {
                "id": key,
                "seats": 8,
                "step_free": 1,
                "walk_min": walk,
                "hourly_fee": fee,
                "setup_fee": 0,
            }

        story.update(
            initial="c",
            request=1,
            menu=[room("a", 18, 10), room("b", 8, 10), room("c", 30, 20)],
        )
        # At deadline 2 the lowest price is tied. Keeping b also satisfies
        # deadline 3 when the user wants the shortest walk and revokes access.
        ep = bounds.witness(story, (0, 0, 1, 0))
        self.assertEqual(ep["cap"], 0)
        self.assertEqual([s["after"] for s in ep["steps"] if s["deadline"]], ["b"] * 4)

    def test_lower_bound_is_not_a_single_observable_policy(self):
        story = engine.build("studio", 0)
        story["feedback"][0] = False
        first, second = (bounds.witness(story, (p, 0, 0, 0)) for p in (0, 1))
        self.assertEqual((first["cap"], second["cap"]), (0, 0))
        a, b = first["steps"][0], second["steps"][0]
        self.assertEqual(a["observation"], b["observation"])
        self.assertNotEqual(a["action"], b["action"])
        # Without questions or feedback, replaying the same actions keeps
        # the first four observations identical but fails one deadline.
        actions = iter(step["action"] for step in first["steps"])
        replay = engine.play(story, (1, 0, 0, 0), 0, "none", lambda obs: next(actions))
        for i in range(4):
            self.assertEqual(replay["steps"][i]["observation"], first["steps"][i]["observation"])
        self.assertFalse(replay["steps"][3]["satisfied"])

    def test_reject_unknown_assignments_or_unsupported_reply_timing(self):
        story = engine.build("pickup", 1)
        for bits in ((0, 0, 0), (0, False, 1, 1), (0, 0, 0, 2)):
            with self.assertRaises(ValueError):
                bounds.minimum(story, bits)
        story["delays"][story["risk"] - 1] = 2
        with self.assertRaises(ValueError):
            bounds.minimum(story, (1, 1, 1, 1))
