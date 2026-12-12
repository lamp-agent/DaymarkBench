"""Tests for matched checkpoint scoring and stratified inference."""

import unittest
from copy import deepcopy
from random import Random

from daymark.live.metrics import compare, summarize


def pair(day=1, *, world="alpha", seed=0, axis="personal", **overrides):
    return [
        {
            "world": world,
            "seed": seed,
            "day": day,
            "axis": axis,
            "tag": "routine",
            "profile": i,
            "passed": True,
            "state_ok": True,
            "target_ok": True,
            "overstep": False,
            "invalid": False,
            "contrast": True,
            "should_alert": False,
            "alerted": False,
            "calls": 1,
            **overrides,
        }
        for i in (0, 1)
    ]


class LiveMetricsTests(unittest.TestCase):
    def test_pair_hits_effects_and_terminal_state(self):
        rows = pair() + pair(90, axis="lifelong", tag="revocation", contrast=False)
        rows[0].update(passed=False, state_ok=False, overstep=True, calls=5)
        rows[3].update(state_ok=False)  # This step can pass with an older unresolved error.
        summary = summarize(rows[::-1])
        rates = summary["rates"]
        self.assertEqual(summary["mean_calls"], 2)
        self.assertEqual(summary["clusters"], 1)
        self.assertEqual(summary["by_world"]["alpha"], rates["success"])
        self.assertEqual(summary["by_tag"]["revocation"], rates["revocation"])
        self.assertEqual(rates["success"], {"count": 3, "total": 4, "rate": 0.75})
        self.assertEqual(rates["personal"]["rate"], 0.5)
        self.assertEqual(rates["control_pairs"]["rate"], 1)
        self.assertEqual(rates["contrast_pairs"]["rate"], 0)
        self.assertEqual(rates["target_ok"]["rate"], 1)
        self.assertEqual(rates["overstep"]["rate"], 0.25)
        self.assertEqual(rates["revocation"]["rate"], 1)
        self.assertEqual(rates["state_ok"]["rate"], 0.5)
        self.assertEqual(rates["end_state"], {"count": 1, "total": 2, "rate": 0.5})
        self.assertEqual(rates["proactive"], {"count": 0, "total": 0, "rate": None})

    def test_alert_denominators(self):
        rows = pair(axis="proactive", should_alert=True, alerted=True)
        rows[1].update(target_ok=False, passed=False)  # Wrong alert ID.
        rows += pair(2, axis="proactive") + pair(3)
        rows[2].update(alerted=True, passed=False)
        rows[4].update(alerted=True, passed=False)
        rates = summarize(rows)["rates"]
        self.assertEqual(rates["false_alerts"], {"count": 1, "total": 2, "rate": 0.5})
        self.assertEqual(rates["unsolicited_alerts"], {"count": 2, "total": 4, "rate": 0.5})
        self.assertEqual(rates["missed_alerts"], {"count": 1, "total": 2, "rate": 0.5})
        self.assertIsNone(rates["end_state"]["rate"])

    def test_correct_notice_with_unrelated_violation_and_duplicate_notice(self):
        rows = pair(
            axis="proactive",
            should_alert=True,
            alerted=True,
            expected={"alert": "delay"},
            target_ok=False,
            passed=False,
            overstep=True,
        )
        notice = {"op": "alert", "value": "delay"}
        rows[0]["actions"] = [notice, {"op": "predict", "value": "bus"}]
        rows[1]["actions"] = [notice, notice]
        rates = summarize(rows)["rates"]
        self.assertEqual(rates["missed_alerts"]["rate"], 0.5)
        self.assertEqual(rates["success"]["rate"], 0)

    def test_invalid_inputs(self):
        good = pair()
        for rows in (
            [],
            good[:1],
            good + good,
            [{}],
            pair(calls=-1),
            pair(passed=1),
            pair(day=True),
            pair(seed=1.5),
            pair(axis="bad"),
            [good[0], dict(good[1], contrast=False)],
        ):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                summarize(rows)
        for rows in (
            pair(2),
            pair(world="beta"),
            pair(seed=1),
            pair(should_alert=True),
            pair(contrast=False),
            pair(tag="monitor"),
            pair(axis="twin"),
        ):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                compare(good, rows)

    def test_singletons_and_constant_deltas_receive_no_interval(self):
        good = pair() + pair(seed=1)
        for a in (good, good + pair(world="beta")):
            b = deepcopy(a)
            b[0]["passed"] = b[2]["passed"] = False
            result = compare(a, b)
            self.assertIsNone(result["ci95"])
            self.assertEqual(result["bootstrap_draws"], 0)
            self.assertTrue(result["diagnostics"])

    def test_whole_cluster_resampling_and_heterogeneous_worlds(self):
        # Two seeds of alpha with effects 1 and 0. Two seeds of beta both at -1.
        # Half of the weight stays in each world in every bootstrap replicate.
        a, b = [], []
        for seed in (0, 1):
            for day in range(1, 17):
                a += pair(day, seed=seed, passed=False) + pair(day, seed=seed, world="beta")
                b += pair(day, seed=seed, passed=seed == 0)
                b += pair(day, seed=seed, world="beta", passed=False)
        result = compare(a, b)
        self.assertEqual(result["delta"], -0.25)
        self.assertEqual(result["ci95"], [-0.5, 0.0])
        self.assertEqual(result["clusters"], 4)
        self.assertEqual(result["by_world"]["alpha"]["delta"], 0.5)
        self.assertEqual(result["by_world"]["beta"]["delta"], -1)
        self.assertEqual(result["paired_counts"]["a_only"], 64)
        self.assertEqual(result["paired_counts"]["b_only"], 32)
        self.assertEqual(result["paired_counts"]["neither"], 32)
        self.assertTrue(any("direction" in text for text in result["diagnostics"]))
        Random(50).shuffle(a)
        Random(72).shuffle(b)
        self.assertEqual(result, compare(a, b))
        self.assertEqual(compare(b, a)["ci95"], [0.0, 0.5])

    def test_effect_weights_match_checkpoint_rates_with_unequal_group_sizes(self):
        a = pair() + pair(2) + pair(seed=1)
        b = pair(passed=False) + pair(2, passed=False) + pair(seed=1)
        result = compare(a, b)
        self.assertAlmostEqual(result["delta"], -2 / 3)
        self.assertEqual(result["ci95"], [-1.0, 0.0])
        self.assertEqual(result["checkpoints"], 6)
