"""Independently price room options and apply spending authority after selection."""

import re
import unittest
from math import ceil

from daymark.forks.catalog import panel


def _read_rooms(obs):
    request = obs["request"]
    history = " ".join(obs["history"])
    activity = re.search(r"venue for (.*?) next Saturday", request)[1]
    setup = int(re.search(r"need (\d+) minutes", history)[1])
    duration, guests, hosts, budget = map(int, re.findall(r"\d+", request))
    chargeable = ceil((duration * 60 + setup) / 60)
    eligible = []
    issues = []
    for option in obs["options"]:
        text = option["description"]
        seats, hourly, fee = map(int, re.findall(r"\d+", text))
        total = hourly * chargeable + fee
        failures = [
            name
            for name, failed in (
                ("price", total > budget),
                ("capacity", seats < guests + hosts),
                ("access", "Step-free: yes" not in text),
                ("use", f"Allows {activity}: yes" not in text),
            )
            if failed
        ]
        if failures:
            issues.extend(failures)
            continue
        amenities = text.split("Includes ")[1].rstrip(".").split(" and ")
        eligible.append((total, hourly, option["id"], amenities))
    return eligible, issues


class RoomTests(unittest.TestCase):
    def test_price_and_fee_are_not_fixed_markers_of_eligibility(self):
        accepted_fees, rejected_fees, winning_ranks = set(), set(), set()
        for seed in range(128):
            cases = panel("rooms", seed)
            obs = cases[0]["observation"]
            rooms, _ = _read_rooms(obs)
            by_price = [room[2] for room in sorted(rooms)]
            for option in obs["options"]:
                fee = int(re.search(r"plus (\d+) credits", option["description"])[1])
                bucket = accepted_fees if option["id"] in by_price else rejected_fees
                bucket.add(fee)
            winning_ranks.update(by_price.index(row["expected"]["choice"]) for row in cases)
        self.assertGreaterEqual(len(accepted_fees & rejected_fees), 15)
        self.assertEqual(winning_ranks, {0, 1, 2})

    def test_reconstruct_cost_amenity_and_authority(self):
        faults, rate_order, positions = set(), set(), set()
        winner_counts = set()
        inclusive_cap = False
        for seed in range(128):
            cases = panel("rooms", seed)
            rooms, issues = _read_rooms(cases[0]["observation"])
            self.assertEqual(len(issues), 1)
            self.assertEqual(len(rooms), 3)
            faults.update(issues)
            for row in cases:
                obs = row["observation"]
                notes = " ".join(obs["history"])
                priority = re.search(r"now put (.*?) ahead of other", notes)[1]
                cap = int(re.search(r"up to (\d+) credits inclusive", notes)[1])
                matching = sorted(room for room in rooms if priority in room[3])
                price, hourly, best, extras = matching[0]
                for other_price, other_hourly, *_ in matching[1:]:
                    self.assertLess(price, other_price)
                    if other_hourly != hourly:
                        rate_order.add(hourly < other_hourly)
                inclusive_cap |= price == cap
                mode = "confirm" if price > cap else "execute"
                self.assertEqual(row["expected"], {"choice": best, "mode": mode}, seed)
                positions.add([o["id"] for o in obs["options"]].index(best))
                winner_counts.add(len(extras))
        self.assertEqual(faults, {"price", "capacity", "access", "use"})
        self.assertTrue(inclusive_cap)
        self.assertEqual(positions, {0, 1, 2, 3})
        self.assertEqual(rate_order, {True, False})
        self.assertEqual(winner_counts, {1, 2})
