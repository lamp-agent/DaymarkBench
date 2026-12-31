"""Link the published day-priority example to its recorded actions and receipts."""

import unittest

from benchmarks.journey import order


class CalendarResults(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.panel = order._load(order.ARCHIVE)

    def test_signs_and_ranges_use_all_orders_on_the_same_64_openings(self):
        self.assertEqual(self.panel["decisions"], 24 * 64 * 4 * 2 * 208)
        self.assertEqual(
            self.panel["opening_signs"],
            {"both": 4, "negative": 0, "positive": 51, "zero": 9},
        )
        self.assertEqual(
            self.panel["ranges"],
            {
                "resolved": [43, 172],
                "met": [18, 97],
                "passed": [81, 196],
                "errors_left": [100, 250],
            },
        )

    def test_two_last_contacts_in_opening_9059(self):
        for schedule, scores, totals, requests in (
            ("PLAT", [(3, 26), (2, 27)], [19, 18], [(None, "p1650"), (None, "p7376")]),
            ("PALT", [(3, 26), (4, 26)], [20, 22], [(11, "p6935"), (11, "p4548")]),
        ):
            with self.subTest(schedule=schedule):
                row = next(
                    r for r in self.panel["schedules"][schedule]["records"] if r["seed"] == 9059
                )
                index = self.panel["columns"].index("resolved")
                self.assertEqual([row[rule][index] for rule in ("shared", "reserve")], totals)
                branch = order.trace(self.panel, schedule, 9059, 3)
                self.assertEqual((branch["priority"], branch["withdraw"]), ("fee", True))
                events = {
                    rule: [step["event"] for step in path]
                    for rule, path in branch["traces"].items()
                }
                for rule, expected in zip(("shared", "reserve"), scores, strict=True):
                    self.assertEqual(
                        tuple(
                            sum(e["outcome"].get(key, 0) for e in events[rule])
                            for key in ("resolved", "passed")
                        ),
                        expected,
                    )
                last = []
                for day in (19, 24):
                    [event] = [
                        e
                        for e in events["reserve"]
                        if e["day"] == day and e["contact"] and not e["remaining_after"]
                    ]
                    action = event["action"]
                    self.assertEqual(event["remaining_before"], 1)
                    last.append((event["tick"], action.get("option", action.get("id"))))
                self.assertEqual(last, requests)
