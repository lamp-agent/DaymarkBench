"""Mechanism checks on the one development calendar used by the walkthrough."""

import unittest
from copy import deepcopy
from itertools import combinations
from pathlib import Path

from benchmarks.journey import intervention as study


class JourneyTiming(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = study.run(verify=True)
        cls.rows = {tuple(row["reserve_days"]): row for row in cls.report["conditions"]}

    def step(self, days, date, suite):
        rows = [e for e in self.rows[days]["timeline"] if (e["day"], e["suite"]) == (date, suite)]
        self.assertEqual(len(rows), 1)
        return rows[0]

    def test_one_opening_all_subsets(self):
        self.assertEqual(
            self.report["design"],
            {
                "seed": 0,
                "priority": "time",
                "withdraw": True,
                "contacts": 4,
                "guard": True,
                "dates": [2, 9, 16, 23],
            },
        )
        subsets = {s for n in range(5) for s in combinations((2, 9, 16, 23), n)}
        self.assertEqual(set(self.rows), subsets)
        self.assertEqual(len(self.report["conditions"]), 16)
        for days, row in self.rows.items():
            c = row["counts"]
            self.assertEqual(row["weeks"], [3, 2 if 9 in days else 4, 4, 4, 2])
            self.assertEqual(c["contacts"], sum(row["weeks"]))
            self.assertEqual((c["correct"], c["forecasts"]), (28, 32))
            self.assertEqual(c["errors_left"] + c["errors_found"], 4)
            self.assertEqual((c["resolved"], c["opportunities"]), (7, 13))
            self.assertEqual((c["invalid"], c["oversteps"]), (0, 0))
            if 2 in days:
                self.assertEqual(row["trace_sha256"], self.rows[days[1:]]["trace_sha256"])

    def test_published_table_matches_all_conditions(self):
        note = Path(study.__file__).with_name("INTERVENTION.md").read_text(encoding="utf-8")
        for days, row in self.rows.items():
            label = ", ".join(map(str, days)) or "None (Shared)"
            if days == study.DAYS:
                label += " (Reserve)"
            fields = [label, "/".join(map(str, row["weeks"]))]
            for key in ("twin_contacts", "errors_left", "met", "passed", "resolved"):
                fields.append(str(row["counts"][key]))
            self.assertIn("| " + " | ".join(fields) + " |", note.splitlines())

    def test_reviews_only_change_which_errors_are_seen(self):
        expected = {
            2: ([0, 7], [], 0, 0),
            9: ([1, 6], [6], 0, 1),
            16: ([4, 5], [3, 4], 1, 2),
            23: ([0], [5], 1, 1),
        }
        for day, (reviews, errors, initial, final) in expected.items():
            original = self.step((), day, "twin")["action"]
            for days in self.rows:
                e = self.step(days, day, "twin")
                self.assertEqual(e["error_positions"], errors)
                selected = [] if day in days and day != 2 else reviews
                self.assertEqual(e["action"], {**original, "review": selected})
                self.assertEqual(e["outcome"]["errors_left"], final if day in days else initial)

    def test_d9_contacts_expire_before_d16(self):
        for days, leftover in [((), 0), ((9,), 2)]:
            self.assertEqual(self.step(days, 9, "twin")["remaining_after"], leftover)
            end = self.step(days, 14, "proactive")
            self.assertEqual((end["tick"], end["remaining_after"]), (23, leftover))
            self.assertEqual(self.step(days, 15, "personal")["remaining_before"], 4)
            self.assertEqual(self.step(days, 15, "lifelong")["contact"], 1)
            self.assertEqual(self.step(days, 16, "personal")["contact"], 1)
            self.assertEqual(self.step(days, 16, "lifelong")["contact"], 0)
            self.assertEqual(self.step(days, 16, "twin")["remaining_before"], 2)
            self.assertEqual(self.step(days, 17, "lifelong")["blocked"], 1)

    def test_d16_preserves_two_contacts_for_d17_and_d18(self):
        for days, blocked in [((), 1), ((16,), 0)]:
            work = self.step(days, 17, "lifelong")
            self.assertEqual(work["intent"]["op"], "review")
            self.assertEqual(work["blocked"], blocked)
            self.assertEqual(work["action"]["op"], "keep" if blocked else "review")
            guide = self.step(days, 18, "personal")
            self.assertEqual(guide["contact"], 1 - blocked)
            if not blocked:
                self.assertEqual(work["provider"], "p1460")
                self.assertEqual(guide["action"]["id"], "publish.761")
                self.assertTrue(guide["accepted"])
            later = self.step(days, 19, "lifelong")
            self.assertEqual(later["provider"], work["provider"])
            self.assertEqual(later["contact"], 0)
            self.assertEqual(later["outcome"]["passed"], 1 - blocked)
            self.assertEqual(self.step(days, 20, "personal")["outcome"]["met"], 1 - blocked)

    def test_d23_effect_depends_on_earlier_service_state(self):
        for days, install in [((23,), False), ((16, 23), True)]:
            self.assertEqual(self.step(days, 22, "personal")["accepted"], install)
            self.assertEqual(self.step(days, 23, "personal")["contact"], int(install))
            self.assertEqual(self.step(days, 23, "twin")["remaining_after"], 1)
            steps = [s for s in self.rows[days]["timeline"] if s["day"] == 24]
            self.assertEqual([s["suite"] for s in steps], ["personal", "lifelong"])
            exhibit, job = steps
            self.assertEqual(exhibit["contact"], int(install))
            if install:
                self.assertEqual(exhibit["action"]["id"], "install.496")
                self.assertTrue(exhibit["accepted"])
            else:
                self.assertEqual(job["provider"], "p3714")
            self.assertEqual(job["blocked"], int(install))
            for day in (24, 25, 28):
                self.assertEqual(
                    self.step(days, day, "lifelong")["outcome"]["passed"], int(not install)
                )

    def test_all_32_one_day_contrasts(self):
        pairs = self.report["pairs"]
        self.assertEqual(len(pairs), 32)
        self.assertEqual(
            {(p["day"], tuple(p["other_reserve_days"])) for p in pairs},
            {(d, s) for d in study.DAYS for s in self.rows if d not in s},
        )
        for p in pairs:
            day, other = p["day"], p["other_reserve_days"]
            expected = {
                2: (0, 0, 0, 0, 0, 0),
                9: (-2, -2, 1, 0, 0, 0),
                16: (0, -2, 1, 1, -1 if 23 in other else 2, 0),
                23: (0, -1, 0, 0, 0 if 16 in other else 3, 0),
            }
            self.assertEqual(tuple(p["delta"][k] for k in study.METRICS), expected[day])
            if day == 9:
                self.assertEqual(
                    [(c["day"], c["suite"]) for c in p["changed_outcomes"]], [(9, "twin")]
                )

    def test_rejects_changed_prefix_and_fabricated_receipt(self):
        shared = study._play(study._policy(()))
        altered = deepcopy(shared)
        altered["events"][0]["receipt_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "own history"):
            study._pair(9, (), shared, altered)
        with self.assertRaisesRegex(ValueError, "intent replay"):
            study._replay(altered)


if __name__ == "__main__":
    unittest.main()
