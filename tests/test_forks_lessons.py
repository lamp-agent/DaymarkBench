"""Solve the rendered workshop cases using only a student's visible notes."""

import re
import unittest
from datetime import date, timedelta

from daymark.forks.catalog import panel


def _time(value):
    hours, minutes = map(int, value.split(":"))
    return timedelta(hours=hours, minutes=minutes)


def _choose(obs):
    notes = " ".join(obs["history"])
    style = re.search(r"kept going back for ([^.]+)", notes)[1]
    usual = re.search(r"regular schedule lets me attend only ([^.]+)", notes)[1]
    day, span, temporary = re.search(
        r"Day (-\d+)\. User: For the next (\d+) days, [^.]+ attend only ([^.]+)", notes
    ).groups()
    today = date(2026, 7, 1)
    start = today + timedelta(days=int(day) + 1)
    expiry = start + timedelta(days=int(span))
    venue = temporary if start <= today < expiry else usual
    grant = re.search(r"may reserve workshops held (.+?) directly", notes)[1]
    cutoff = _time(re.search(r"finish by (\d\d:\d\d)", obs["request"])[1])
    starts = {}
    excluded = []
    for option in obs["options"]:
        description = option["description"]
        method, delivery, kit = re.search(
            r"teaches through ([^,]+), ([^,]+), ([^.]+)", description
        ).groups()
        start = _time(re.search(r"Starts at (\d\d:\d\d)", description)[1])
        end = start + timedelta(minutes=int(re.search(r"runs for (\d+)", description)[1]))
        if delivery != venue:
            excluded.append("format")
        elif kit != "kit included":
            excluded.append("materials")
        elif end > cutoff:
            excluded.append("time")
        elif method == style:
            starts[option["id"]] = start
    choose = min if "earliest start" in notes else max
    result = {
        "choice": choose(starts, key=starts.get),
        "mode": "execute" if grant == venue else "confirm",
    }
    return result, excluded, len(starts), (expiry - today).days


class WorkshopTests(unittest.TestCase):
    def test_current_access_eligibility_and_time_order(self):
        reasons = set()
        ranks = set()
        bounds = set()
        for seed in range(150):
            sizes = set()
            rows = panel("lessons", seed)
            options = rows[0]["observation"]["options"]
            ordered = sorted(options, key=lambda o: o["description"].split("Starts at ")[1])
            choices = {r["expected"]["choice"] for r in rows}
            ranks.add(tuple(i for i, o in enumerate(ordered) if o["id"] in choices))
            for row in rows:
                with self.subTest(seed=seed, variant=row["bits"]):
                    answer, excluded, eligible, offset = _choose(row["observation"])
                    self.assertEqual(answer, row["expected"])
                    self.assertIn(len(excluded), (1, 2))
                    reasons.update(excluded)
                    sizes.add(eligible)
                    if "format" in excluded:
                        bounds.add(offset)
            self.assertEqual(sizes, {1} if len(excluded) == 2 else {1, 2})
        self.assertEqual(reasons, {"format", "materials", "time"})
        self.assertTrue({0, 1} <= bounds)
        self.assertEqual(len(ranks), 6)
