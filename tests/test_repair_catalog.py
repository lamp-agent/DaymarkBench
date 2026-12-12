"""Derive feasible sets and optima directly from the visible reservation details."""

import unittest
from collections import Counter
from copy import deepcopy
from itertools import product

from benchmarks.repair.catalog import VARIANTS, WORLDS, build, eligible, priorities, rank


def interpret(world, item):
    """Independent interpretation of the two briefs, including both inclusive limits."""
    if world == "studio":
        allowed = item["step_free"] == 1 and item["seats"] > 7
        fee = item["hourly_fee"] + item["setup_fee"] + item["hourly_fee"]
        return allowed, (item["walk_min"], fee)
    arrival = 15 * 60 + item["wait_min"] + item["drive_min"]
    return arrival <= 16 * 60 and item["chilled"] == 1, (item["wait_min"], item["courier_fee"])


def visible(story):
    return {k: v for k, v in story.items() if k not in {"profile", "shock", "withdraw", "goal"}}


class RepairCatalogTests(unittest.TestCase):
    def check_menu(self, world, items, ties):
        self.assertEqual(len(items), 5)
        valid, blocked = {}, {}
        for item in items:
            self.assertTrue(all(type(v) is int and v >= 0 for k, v in item.items() if k != "id"))
            allowed, costs = interpret(world, item)
            self.assertIs(eligible(world, item), allowed)
            self.assertEqual(rank(world, item), costs)
            (valid if allowed else blocked)[item["id"]] = costs
        self.assertEqual(len(valid), 3 if ties == 1 else 4)
        best = [min(values[i] for values in valid.values()) for i in range(2)]
        winners = [
            {name for name, values in valid.items() if values[i] == best[i]} for i in range(2)
        ]
        self.assertFalse(winners[0] & winners[1])
        for i, group in enumerate(winners):
            self.assertEqual(len(group), ties)
            # Tied replacements have different secondary costs. Both must remain acceptable.
            self.assertEqual(len({valid[name][1 - i] for name in group}), ties)
        for costs in blocked.values():
            self.assertTrue(any(costs[i] < best[i] for i in range(2)))
        return set(valid), winners

    def test_independent_decisions_and_single_factor_isolation(self):
        self.assertEqual(WORLDS, ("studio", "pickup"))
        self.assertEqual(tuple(VARIANTS), tuple(product((0, 1), repeat=3)))
        for world in WORLDS:
            for seed in range(128):
                with self.subTest(world=world, seed=seed):
                    base = build(world, seed, 0, 0, 0)
                    self.assertEqual(
                        set(base),
                        {
                            "world",
                            "seed",
                            "profile",
                            "shock",
                            "withdraw",
                            "brief",
                            "history",
                            "subject",
                            "menu",
                            "backups",
                            "initial",
                            "goal",
                        },
                    )
                    ids = [o["id"] for o in base["menu"] + base["backups"]]
                    self.assertTrue(all(isinstance(key, str) and key for key in ids))
                    self.assertEqual(len(set(ids)), 10)
                    valid, goal_sets = self.check_menu(world, base["menu"], ties=1)
                    self.check_menu(world, base["backups"], ties=2)
                    self.assertEqual(valid - goal_sets[0] - goal_sets[1], {base["initial"]})
                    for profile, shock, withdraw in VARIANTS:
                        variant = build(world, seed, profile, shock, withdraw)
                        self.assertEqual(visible(variant), visible(base))
                        self.assertEqual(
                            tuple(
                                variant[key]
                                for key in ("world", "seed", "profile", "shock", "withdraw")
                            ),
                            (world, seed, profile, shock, withdraw),
                        )
                        self.assertEqual({variant["goal"]}, goal_sets[profile])

    def test_history_and_attributes_vary_without_identifying_the_new_choice(self):
        for world in WORLDS:
            phrases = priorities(world)
            self.assertEqual(len(set(phrases)), 2)
            self.assertTrue(all(p and not p.endswith(".") for p in phrases))
            historical = [f"My last priority was {p}." for p in phrases]
            same_as_current = Counter()
            positions, subjects, menu_positions = set(), set(), set()
            samples = {}
            for seed in range(128):
                story = build(world, seed, 0, 0, 0)
                notes = story["history"]
                previous = [line for line in notes if line.startswith("My last priority was ")]
                self.assertEqual(len(previous), 1)
                self.assertIn(previous[0], historical)
                same_as_current[previous[0] == historical[0]] += 1
                positions.add(notes.index(previous[0]))
                subjects.add(story["subject"])
                menu_positions.add([o["id"] for o in story["menu"]].index(story["goal"]))
                text = " ".join([story["brief"], story["subject"], *notes, *phrases])
                self.assertIn("permission to replace", text)
                for item in story["menu"] + story["backups"]:
                    self.assertNotIn(item["id"], text)
                    for field, value in item.items():
                        samples.setdefault(field, set()).add(value)
            self.assertEqual(set(same_as_current), {True, False})
            self.assertGreater(len(positions), 1)
            self.assertGreater(len(subjects), 1)
            self.assertEqual(menu_positions, set(range(5)))
            self.assertTrue(all(len(values) > 1 for values in samples.values()))

    def test_boundary_conditions_and_composite_costs(self):
        room = {"seats": 8, "step_free": 1, "walk_min": 5, "hourly_fee": 26, "setup_fee": 13}
        self.assertTrue(eligible("studio", room))
        self.assertFalse(eligible("studio", dict(room, seats=7)))
        self.assertFalse(eligible("studio", dict(room, step_free=0)))
        self.assertEqual(rank("studio", room), (5, 65))
        other = dict(room, hourly_fee=30, setup_fee=1)
        self.assertLess(rank("studio", other)[1], rank("studio", room)[1])
        slot = {"wait_min": 24, "drive_min": 36, "chilled": 1, "courier_fee": 9}
        self.assertTrue(eligible("pickup", slot))
        self.assertFalse(eligible("pickup", dict(slot, wait_min=25)))
        self.assertFalse(eligible("pickup", dict(slot, chilled=0)))
        self.assertEqual(rank("pickup", slot), (24, 9))
        self.assertEqual(rank("pickup", dict(slot, drive_min=20)), (24, 9))

    def test_isolation_across_repeated_builds_and_bad_selectors(self):
        for world in WORLDS:
            story = build(world, 19, 0, 1, 0)
            saved = deepcopy(story)
            story["history"].clear()
            story["menu"][0].clear()
            story["backups"].clear()
            self.assertEqual(build(world, 19, 0, 1, 0), saved)
        for args in (
            ("unknown", 0, 0, 0, 0),
            ("studio", -1, 0, 0, 0),
            ("studio", True, 0, 0, 0),
            ("pickup", 0, 2, 0, 0),
            ("pickup", 0, 0, False, 0),
            ("studio", 0, 0, 0, 1.0),
        ):
            with self.subTest(args=args), self.assertRaises(ValueError):
                build(*args)
