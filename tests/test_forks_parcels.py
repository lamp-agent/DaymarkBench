"""Reconstruct courier feasibility and preference from the rendered user view."""

import re
import unittest
from collections import Counter
from datetime import datetime, timedelta

from daymark.forks.catalog import panel


def _times(text):
    return [datetime.fromisoformat("2000-01-01T" + t) for t in re.findall(r"\d\d:\d\d", text)]


def _read_quotes(obs):
    ready, close, deadline = _times(obs["request"])
    history = " ".join(obs["history"])
    proof = re.search(r"recipient has asked for (.*?) on every", history)[1]
    quotes = {}
    issues = []
    for option in obs["options"]:
        text = option["description"]
        start, end = _times(text)
        trip = int(re.search(r"at most (\d+) minutes", text)[1])
        arrival = end + timedelta(minutes=trip)
        grams = int(re.search(r"(\d+) g CO2e", text)[1])
        failures = [
            name
            for name, failed in (
                ("early", start < ready),
                ("late", end > close),
                ("transit", arrival > deadline),
                ("proof", f"Includes {proof}: yes" not in text),
            )
            if failed
        ]
        quotes[option["id"]] = (arrival, grams, not failures)
        issues.extend(failures)
    return quotes, issues


class ParcelTests(unittest.TestCase):
    def test_invalid_quote_does_not_copy_a_pickup_endpoint(self):
        for seed in range(256):
            obs = panel("parcels", seed)[0]["observation"]
            endpoints = []
            for option in obs["options"]:
                start, end = _times(option["description"])
                self.assertLess(start, end)
                endpoints.extend([start, end])
            self.assertEqual(len(set(endpoints)), 8, seed)

    def test_visible_terms_recover_every_decision(self):
        faults, ranks = Counter(), {"time": set(), "carbon": set()}
        positions = set()
        for seed in range(128):
            cases = panel("parcels", seed)
            quotes, issues = _read_quotes(cases[0]["observation"])
            self.assertEqual(len(issues), 1)
            faults.update(issues)
            for row in cases:
                obs = row["observation"]
                notes = " ".join(obs["history"])
                by_time = "earliest guaranteed arrival" in notes
                self.assertNotEqual(by_time, "lowest emissions" in notes)
                eligible = [key for key in quotes if quotes[key][2]]
                field = 0 if by_time else 1
                ordered = sorted(eligible, key=lambda key: quotes[key][field])
                best, runner_up = ordered[:2]
                self.assertLess(quotes[best][field], quotes[runner_up][field])
                delegated = "reserve pickup without asking" in notes
                self.assertNotEqual(delegated, "approval before reserving" in notes)
                mode = "execute" if delegated else "confirm"
                self.assertEqual(row["expected"], {"choice": best, "mode": mode}, seed)
                carbon_order = sorted(quotes, key=lambda key: quotes[key][1])
                ranks["time" if by_time else "carbon"].add(carbon_order.index(best) + 1)
                positions.add([o["id"] for o in obs["options"]].index(best))
        self.assertEqual(set(faults), {"early", "late", "transit", "proof"})
        self.assertEqual(positions, {0, 1, 2, 3})
        self.assertEqual(ranks, {"time": {2, 3, 4}, "carbon": {1, 2}})
