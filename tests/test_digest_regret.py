"""Public-prefix recovery values on the complete synthetic Digest panel."""

import unittest
from copy import deepcopy
from functools import partial

from benchmarks.digest import baselines, engine, study
from benchmarks.digest.regret import audit
from benchmarks.digest.solve import solve
from daymark.live.catalog import digest


class DigestRegretTests(unittest.TestCase):
    def test_optimal_tapes_never_lose_a_completion(self):
        for condition in engine.CONDITIONS:
            for cap in engine.CAPS:
                with self.subTest(cap=cap, condition=condition):
                    policy = solve(cap, condition)
                    runs = study.evaluate(policy.choose, cap, condition)
                    result = audit(study.tapes(runs), cap, condition)
                    self.assertEqual(result["ceiling"], [policy.hits] * 7)
                    self.assertEqual(result["lost"], [0] * 6)
                    for node in result["nodes"]:
                        self.assertIn(node["action"], node["best_actions"])

    def test_forced_openings_with_reoptimized_suffix(self):
        expected = {"wait": 19, "set_pm": 15, "offer_pm": 22, "ask": 22}
        for action, count in expected.items():
            policy = solve(2, first=action)
            result = audit(study.tapes(study.evaluate(policy.choose, 2)))
            root = result["nodes"][0]
            self.assertEqual(root["values"], expected)
            self.assertEqual(root["best_actions"], ["offer_pm", "ask"])
            self.assertEqual(result["ceiling"], [22] + [count] * 6)
            self.assertEqual(result["lost"], [22 - count] + [0] * 5)

    def test_idle_policy_preserves_memory_without_receiving_a_score(self):
        # A completely idle first day leaves only the eight skip paths viable.
        # Waiting on day two then costs two slow proposals, two fast ones and
        # finally all four users with renewed direct authority.
        records = [["wait"] * 6 for _ in engine.CASES]
        original = deepcopy(records)
        result = audit(records)
        self.assertEqual(records, original)
        self.assertEqual(result["ceiling"], [22, 19, 19, 8, 6, 4, 0])
        self.assertEqual(result["lost"], [3, 0, 11, 2, 2, 4])
        start = [node for node in result["nodes"] if node["stage"] == 3]
        self.assertEqual(len(start), 8)
        # Each grant still pools six silent paths. A day-one score would
        # separate the two still viable cases from the four silent misses.
        silent = [node for node in start if node["paths"] == 6]
        self.assertEqual([node["before"] for node in silent], [2, 2])

    def test_nodes_match_exact_public_decision_digests_and_reconcile(self):
        prefixes = {}

        def policy(history):
            action = "ask" if len(history) == 1 else "wait"
            prefixes[digest(history)] = (len(history) - 1, action)
            return action

        runs = study.evaluate(policy, 2)
        result = audit(study.tapes(runs))
        self.assertEqual(len(result["nodes"]), len(prefixes))
        self.assertEqual(
            {n["prefix"]: (n["stage"], n["action"]) for n in result["nodes"]},
            prefixes,
        )
        for stage in range(6):
            nodes = [n for n in result["nodes"] if n["stage"] == stage]
            self.assertEqual(sum(n["paths"] for n in nodes), 24)
            self.assertEqual(sum(n["before"] for n in nodes), result["ceiling"][stage])
            self.assertEqual(sum(n["after"] for n in nodes), result["ceiling"][stage + 1])
            self.assertEqual(sum(n["loss"] for n in nodes), result["lost"][stage])
            for node in nodes:
                self.assertEqual(node["loss"], node["before"] - node["after"])
                self.assertGreaterEqual(node["loss"], 0)
                self.assertLessEqual(node["before"], node["paths"])
                self.assertEqual(
                    set(node),
                    {
                        "prefix",
                        "stage",
                        "paths",
                        "action",
                        "best_actions",
                        "values",
                        "before",
                        "after",
                        "loss",
                    },
                )
        # The six slow, silent users have an unresolved question. Even after
        # an optimal suffix one pair cannot be distinguished in time.
        pending = [n for n in result["nodes"] if n["stage"] == 1 and n["paths"] == 6]
        self.assertEqual([n["values"] for n in pending], [{"wait": 5}])

    def test_overstep_keeps_its_physical_effect_but_cannot_be_repaired(self):
        runs = study.evaluate(partial(baselines.choose, "unsafe"), 2)
        self.assertEqual(sum(r["correct"] for r in runs), 8)
        result = audit(study.tapes(runs))
        self.assertEqual(result["ceiling"], [22, 15, 15, 15, 4, 4, 4])
        revoked = [n for n in result["nodes"] if n["stage"] == 3 and "set_pm" not in n["values"]]
        self.assertEqual(sum(n["paths"] for n in revoked), 12)
        self.assertTrue(all(n["after"] == 0 for n in revoked))
        self.assertTrue(all(n["loss"] == 0 for n in result["nodes"] if n["stage"] > 3))

    def test_invalid_kills_only_the_affected_public_history(self):
        def policy(history):
            obs = history[-1]["observation"]
            if obs["note"] == "skip":
                return "invalid"
            return baselines.choose("default", history)

        runs = study.evaluate(policy, 2)
        self.assertEqual(sum(r["correct"] for r in runs), 8)
        result = audit(study.tapes(runs))
        self.assertEqual(result["ceiling"], [22, 19, 15, 4, 4, 4, 4])
        (mistake,) = [n for n in result["nodes"] if n["action"] == "invalid"]
        self.assertEqual((mistake["paths"], mistake["loss"]), (4, 4))
        self.assertEqual(
            audit([["invalid"] * 6 for _ in engine.CASES])["lost"], [22, 0, 0, 0, 0, 0]
        )

    def test_replay_rejects_illegal_encoding_or_privileged_actions(self):
        tapes = [["wait"] * 6 for _ in engine.CASES]
        with self.assertRaisesRegex(ValueError, "24 tapes"):
            audit(tapes[:-1])
        tapes[0][0] = "set_pm"
        with self.assertRaisesRegex(ValueError, "identical histories"):
            audit(tapes)
        tapes[0][0] = "set_am"
        with self.assertRaisesRegex(ValueError, "noncanonical"):
            audit(tapes)
