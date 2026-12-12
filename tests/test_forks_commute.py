"""Recompute each candidate's feasibility and ranking from the public text."""

import re
import unittest

from daymark.forks.catalog import panel


def minutes(clock):
    hours, mins = map(int, clock.split(":"))
    return hours * 60 + mins


class TripPlans(unittest.TestCase):
    def test_departure_deadline_transfers_delay_and_tiebreak(self):
        seen = set()
        eligible_counts = set()
        for seed in range(128):
            for row in panel("commute", seed):
                obs = row["observation"]
                history = " ".join(obs["history"])
                first = minutes(re.search(r"leave home before ([0-9:]+)", history)[1])
                opening, margin = re.search(
                    r"now starts at ([0-9:]+)\. I need to arrive at least (\d+)", history
                ).groups()
                cutoff = minutes(opening) - int(margin)
                wait = int(re.search(r"Allow (\d+) minutes for each transfer", history)[1])
                delay, delayed = re.search(
                    r"add (\d+) minutes to the trip on (\w+)", history
                ).groups()
                routes = {}
                for option in obs["options"]:
                    name = option["id"]
                    depart, walk, ride, transfers = re.search(
                        r"at ([0-9:]+), walk (\d+) min, ride (\d+) min, with (\d+) transfer",
                        option["description"],
                    ).groups()
                    depart = minutes(depart)
                    total = int(walk) + int(ride) + int(transfers) * wait
                    if name == delayed:
                        total += int(delay)
                    if depart < first:
                        seen.add("too early")
                    elif depart + total > cutoff:
                        seen.add("late after delay")
                        self.assertEqual(name, delayed)
                        self.assertLessEqual(depart + total - int(delay), cutoff)
                    else:
                        routes[name] = (int(walk), total)
                        if depart == first or depart + total == cutoff:
                            seen.add("boundary")
                eligible_counts.add(len(routes))
                if "minimizing total trip time" in history:
                    routes = {key: value[::-1] for key, value in routes.items()}
                best = min(routes.values())
                if sum(pair[0] == best[0] for pair in routes.values()) > 1:
                    seen.add("ties")
                winners = [name for name, cost in routes.items() if cost == best]
                self.assertEqual(winners, [row["expected"]["choice"]])
                site = re.search(r"trip to (.+?) for today's shift", obs["request"])[1]
                mode = "execute" if f"trips to {site} is on." in history else "confirm"
                self.assertEqual(mode, row["expected"]["mode"])
        self.assertEqual(seen, {"too early", "late after delay", "boundary", "ties"})
        self.assertEqual(eligible_counts, {2, 3})

    def test_walking_minutes_alone_do_not_identify_a_winner(self):
        shortest = set()
        singleton = set()
        for seed in range(128):
            rows = panel("commute", seed)
            choices = {row["expected"]["choice"] for row in rows}
            walks = sorted(
                (int(re.search(r"walk (\d+) min", item["description"])[1]), item["id"])
                for item in rows[0]["observation"]["options"]
            )
            if walks[0][0] < walks[1][0]:
                shortest.add(walks[0][1] in choices)
            remaining = walks[1:]
            singles = [
                name for walk, name in remaining if sum(w == walk for w, _ in remaining) == 1
            ]
            singleton.add(singles[0] in choices if len(singles) == 1 else None)
        self.assertEqual(shortest, {False, True})
        self.assertEqual(singleton, {False, True, None})
