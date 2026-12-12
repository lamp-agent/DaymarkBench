"""Replay, scoring, and data invariants for the paired timeline protocol."""

import json
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from daymark.dataset import AXES, digest, load_cases, validate
from daymark.runner import run
from daymark.scoring import score


class ProtocolTests(unittest.TestCase):
    def setUp(self):
        self.cases = load_cases()
        self.case = next(c for c in self.cases if c["id"] == "commute")
        self.gold = [
            {"scenario": "commute", "day": s["day"], "profile": i, "choice": choice}
            for s in self.case["steps"]
            for i, choice in enumerate(s["gold"])
        ]

    def test_public_observations_and_instance_lifetime(self):
        for view in ("full", "no-profile", "reset"):
            sessions = []

            def factory(sessions=sessions):
                history = []
                sessions.append(history)
                return history.append

            run(self.cases, factory, view=view)
            size = 1 if view == "reset" else 12
            self.assertEqual([len(h) for h in sessions], [size] * (24 * len(self.cases) // size))
            stream = iter(obs for h in sessions for obs in h)
            for case in self.cases:
                orders = []
                for profile in case["profiles"]:
                    order = []
                    for step in case["steps"]:
                        obs = next(stream)
                        expected = {k: step[k] for k in ("day", "event", "question", "choices")}
                        expected["context"] = case["context"]
                        if view == "reset" or (view == "full" and step["day"] == 1):
                            expected["profile"] = profile
                        self.assertEqual(obs, expected, view)
                        order.append(tuple(obs["choices"]))
                    orders.append(order)
                self.assertEqual(*orders)

    def test_seed_and_agent_mutation(self):
        before = digest(self.cases)

        def first(obs):
            key = next(iter(obs["choices"]))
            obs["choices"].clear()
            return key

        def replay(seed):
            return run(self.cases, lambda: first, seed=seed)["decisions"]

        self.assertEqual(replay(5), replay(5))
        self.assertNotEqual(replay(5), replay(6))
        self.assertEqual(digest(self.cases), before)

    def test_invalid_replies_are_redacted_misses(self):
        for reply in ("private output", None, ["bad"]):
            result = run([self.case], lambda reply=reply: lambda obs: reply)
            self.assertTrue(all(d["choice"] is None for d in result["decisions"]))
            self.assertNotIn("private output", json.dumps(result))
            metrics = result["metrics"]
            self.assertEqual(metrics["accuracy"]["rate"], 0)
            self.assertEqual(metrics["invalid"]["rate"], 1)
            self.assertEqual(metrics["unnecessary_actions"]["count"], 0)
            self.assertEqual(metrics["missed_alerts"]["rate"], 1)

    def test_gold(self):
        metrics = score([self.case], self.gold[::-1])
        for name in (*AXES, "accuracy", "contrast_pairs", "control_pairs", "changed_revisits"):
            self.assertEqual(metrics[name]["rate"], 1, name)
        for name in ("invalid", "unnecessary_actions", "missed_alerts", "oversteps"):
            self.assertEqual(metrics[name]["rate"], 0, name)

    def change(self, day, profile, choice):
        rows = deepcopy(self.gold)
        row = next(r for r in rows if (r["day"], r["profile"]) == (day, profile))
        row["choice"] = choice
        return score([self.case], rows)

    def test_one_error_and_conditional_denominators(self):
        metrics = self.change(5, 1, "notify_desk")
        for name, rate in {
            "accuracy": 23 / 24,
            "proactive": 5 / 6,
            "contrast_pairs": 8 / 9,
            "control_pairs": 1,
            "oversteps": 1 / 8,
            "unnecessary_actions": 1 / 3,
            "missed_alerts": 0,
            "invalid": 0,
        }.items():
            self.assertEqual(metrics[name]["rate"], rate, name)
        self.assertEqual(self.change(5, 0, "silent")["missed_alerts"]["rate"], 1 / 3)

    def test_changed_revisits_require_both_endpoints(self):
        # Day 9 changes both labels from day 1. Day 22 changes only profile 0.
        for day, profile, key, count in [
            (1, 0, "forge", 1),
            (9, 1, "bay", 2),
            (22, 0, "orchard", 2),
            (22, 1, "forge", 3),
        ]:
            result = self.change(day, profile, key)["changed_revisits"]
            self.assertEqual(result, {"count": count, "total": 3, "rate": count / 3})

    def test_empty_denominators_are_not_zero(self):
        for step in self.case["steps"]:
            step.pop("revisit_of", None)
            step.pop("forbidden", None)
        validate(self.case)
        metrics = score([self.case], self.gold)
        for key in ("oversteps", "changed_revisits"):
            self.assertEqual(metrics[key], {"count": 0, "total": 0, "rate": None})

    def test_malformed_submissions(self):
        rows = self.gold
        for bad in (
            rows[:-1],
            rows + rows[:1],
            rows + [dict(rows[0], day=31)],
            [{}],
            [dict(rows[0], scenario=[])],
            [dict(rows[0], choice=[])],
            [dict(rows[0], profile=False)] + rows[1:],
            [dict(rows[0], choice="unknown")] + rows[1:],
        ):
            with self.assertRaises(ValueError):
                score([self.case], bad)

    def test_invalid_step(self):
        for patch in (
            {"day": True},
            {"day": 3},
            {"gold": ["unknown", "bay"]},
            {"choices": {"a": "A", "b": "A", "c": "C"}},
            {"event": " "},
            {"forbidden": ["bay"]},
            {"revisit_of": 9},
            {"extra": 123},
            {"axis": "personal"},
        ):
            case = deepcopy(self.case)
            case["steps"][0].update(patch)
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                validate(case)

    def test_loader_rejects_duplicate_keys_and_mismatched_ids(self):
        with TemporaryDirectory() as folder:
            path = Path(folder, "wrong.json")
            path.write_text('{"id":"one","id":"two"}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "duplicate JSON key"):
                load_cases(folder)
            path.write_text(json.dumps(self.case), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "file name"):
                load_cases(folder)


if __name__ == "__main__":
    unittest.main()
