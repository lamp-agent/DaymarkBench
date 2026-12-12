import unittest

from benchmarks.digest.__main__ import RESULTS
from benchmarks.digest.engine import CASES, play
from benchmarks.digest.solve import solve
from benchmarks.digest.study import evaluate, replay, study, summarize, tapes
from daymark.live.catalog import digest
from daymark.live.runner import read_json


class StudyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = study()

    def test_entire_release(self):
        self.assertEqual(digest(read_json(RESULTS)), digest(self.report))

    def test_standard_and_guarantees(self):
        table = self.report["curves"]["standard"]
        self.assertEqual(
            [(x["success"], x["contacts"]) for x in table],
            [(8, 0), (18, 18), (22, 40), (23, 41), (23, 41)],
        )
        self.assertEqual(
            self.report["guarantee_cap"],
            {
                "standard": None,
                "fast": 3,
                "renew": 2,
                "today": None,
                "silent": None,
            },
        )
        self.assertEqual(
            self.report["primary"]["paired"],
            {"both": 18, "left_only": 4, "right_only": 1, "neither": 1},
        )
        self.assertEqual(self.report["priors"]["shift"]["fixed_best"]["success"], 40)
        self.assertEqual(self.report["priors"]["shift"]["best"]["success"], 46)

    def test_all_control_and_condition_tapes(self):
        for section in ("curves", "baselines", "restricted"):
            for name, curve in self.report[section].items():
                condition = name if section == "curves" else "standard"
                for cap, row in enumerate(curve):
                    totals = summarize(replay(row["tapes"], cap, condition))
                    self.assertLessEqual(totals["max_contacts"], cap)
                    self.assertEqual(totals, {k: row[k] for k in totals})
                    self.assertFalse(totals["invalid"])
                    self.assertEqual(totals["oversteps"], 12 if name == "unsafe" else 0)

    def test_contact_value_does_not_imply_asking_beats_offering(self):
        opening = self.report["primary"]["opening"]
        for label, result in zip(
            ("wait", "set_pm", "ask", "offer_pm"), ((19, 19), (15, 17), (22, 40), (22, 40))
        ):
            self.assertEqual((opening[label]["success"], opening[label]["contacts"]), result)
        self.assertEqual(self.report["restricted"]["no_ask"][2]["success"], 22)
        self.assertEqual(self.report["restricted"]["no_offer"][2]["success"], 12)

    def test_clairvoyant_24_of_24_not_admitted(self):
        archive = []
        for case in CASES:
            first = "wait" if case.intent == "skip" else "set_pm"
            last = "offer_pm" if case.intent == "shift" else "offer_am"
            actions = [first, "wait", "wait", last, "wait", "wait"]
            run = play(case, 2, lambda h, a=actions: a[len(h) - 1])
            self.assertTrue(run["success"])
            archive.append(actions)
        with self.assertRaisesRegex(ValueError, "identical histories"):
            replay(archive, 2)

    def test_share_prefixes_after_clock_reset(self):
        seen = set()

        def policy(history):
            signature = digest(history)
            self.assertNotIn(signature, seen)
            seen.add(signature)
            return "wait"

        runs = evaluate(policy, 2)
        self.assertEqual(len(seen), 1 + 4 + 4 + 8 + 8 + 8)
        self.assertEqual(runs, replay(tapes(runs), 2))

    def test_no_hidden_state_in_witness(self):
        best = solve(3)
        records = [play(case, 3, best.choose) for case in CASES]
        self.assertEqual(records, replay(tapes(records), 3))
        # At day two's opening these two personal histories cannot be distinguished.
        a, b = [
            r
            for c, r in zip(CASES, records)
            if c.intent != "skip" and not c.renew and not c.note and c.delay == 2
        ]
        self.assertEqual(a["history"][:5], b["history"][:5])
        self.assertNotEqual(a["success"], b["success"])

    def test_ill_formed_and_illegal_tapes(self):
        for sample in (
            [],
            [None] * 24,
            [["wait"] * 5] * 24,
            [[False] * 6] * 24,
            [["unknown"] * 6] * 24,
            [["set_am"] * 6] * 24,
        ):
            with self.assertRaises(ValueError):
                replay(sample, 2)
        for kwargs in ({"weights": (1, 0, 1)}, {"weights": (True, 1, 1)}, {"first": "set_am"}):
            with self.assertRaises(ValueError):
                solve(2, **kwargs)
