"""Reprice every rendered offer and independently check the purchasing limit."""

import re
import unittest

from daymark.forks.catalog import panel


def _price(obs):
    notes = " ".join(obs["history"])
    previous = int(re.search(r"had (\d+) copies made", notes)[1])
    group = int(re.search(r"each of (\d+) recipients", notes)[1])
    recipients = int(re.search(r"have (\d+) recipients", obs["request"])[1])
    count = recipients + (previous - group)
    deadline = int(re.search(r"at most (\d+) days", notes)[1])
    binding = re.search(r"now need (\w+) binding", notes)[1]
    limit = int(re.search(r"up to (\d+) recipients", notes)[1])
    valid, excluded = [], []
    for option in obs["options"]:
        desc = option["description"]
        arrival, fixed, unit = map(int, re.findall(r"\d+", desc))
        invoice = fixed + count * unit
        if arrival > deadline:
            excluded.append(("late", invoice))
        elif f"offers {binding} binding" not in desc:
            excluded.append(("binding", invoice))
        else:
            valid.append((invoice, option["id"]))
    valid.sort()
    answer = {"choice": valid[0][1], "mode": "confirm" if recipients > limit else "execute"}
    return answer, valid, excluded, recipients == limit


class BookletTests(unittest.TestCase):
    def test_unique_cheapest_offer_and_person_count_limit(self):
        failures = set()
        boundary = False
        ranks = set()
        for seed in range(150):
            rows = panel("prints", seed)
            options = rows[0]["observation"]["options"]
            ordered = sorted(
                options, key=lambda o: int(re.search(r"Setup costs (\d+)", o["description"])[1])
            )
            choices = {r["expected"]["choice"] for r in rows}
            ranks.add(tuple(i for i, o in enumerate(ordered) if o["id"] in choices))
            for row in rows:
                with self.subTest(seed=seed, variant=row["bits"]):
                    answer, valid, excluded, equal = _price(row["observation"])
                    self.assertEqual(answer, row["expected"])
                    self.assertEqual(len(excluded), 2)
                    self.assertLess(valid[0][0], valid[1][0])
                    self.assertIn(f"{valid[0][0]} credits", row["why"]["preference"])
                    failures.update(reason for reason, _ in excluded)
                    boundary |= equal
        self.assertEqual(failures, {"late", "binding"})
        self.assertTrue(boundary)
        self.assertEqual(len(ranks), 6)
