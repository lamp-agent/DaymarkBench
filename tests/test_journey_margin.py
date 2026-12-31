"""Tests for equal-cost choice and the registered one-off release comparisons."""

import unittest
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from benchmarks.journey import margin
from daymark import journey
from daymark.live.catalog import digest
from daymark.live.runner import read_json, write_new


def _switch(release, *, need=0, error=0, turn=1, k=2):
    # An extra proactive contact either resolves a need or the unit expires.
    vector = [0, 0, need, error, need - int(bool(k)), 0, 0, need, -int(bool(k))]
    return [turn, 2, "direct", k, release, *vector, *vector]


def _row(seed, diff):
    high = [0] * len(margin.FIELDS)
    high[margin.FIELDS.index("errors_left")] = 4
    high[margin.FIELDS.index("errors_found")] = 4
    return {
        "seed": seed,
        "shared": high.copy(),
        "priority": high,
        "other_errors_left": 4 + diff,
        "position_errors_left": 4,
        "paired_errors": [1, max(diff, 0), max(-diff, 0), 1],
        "ties": 0,
    }


class Choice(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fingerprint = digest(journey.opening(0))
        cls.base, _ = margin._paths(0, "shared", fingerprint)
        cls.high, cls.first = margin._paths(0, "priority", fingerprint)
        cls.low, cls.second = margin._paths(0, "other", fingerprint)
        cls.held, cls.offers = margin._paths(0, "hold-2", fingerprint)

    def test_mixed_sequences_match_both_analytic_comparators(self):
        # Exhaust all coin histories for one development branch, including
        # the two endpoints. This also exercises one-review batches.
        branch = 1
        high, low = self.high[branch], self.low[branch]
        batch = self.first[branch]
        evidence = margin._selection(high, low, batch, self.second[branch])
        self.assertEqual(high["weeks"], low["weeks"])
        totals = {}
        for bits in product((0, 1), repeat=4):
            policy = margin._Selector("priority", [])

            def act(request, policy=policy, bits=bits):
                if request["suite"] == "twin":
                    policy.arm = ("priority", "other")[bits[len(policy.offers)]]
                return policy.act(request)

            path = journey.Session(
                journey.opening(0), journey.Person("time", True), 4, True, act, None
            ).play()
            self.assertEqual(path["weeks"], high["weeks"])
            self.assertEqual(
                [e["input_sha256"] for e in path["events"]],
                [e["input_sha256"] for e in high["events"]],
            )
            totals[bits] = path["counts"]["errors_left"]
        expected = (high["counts"]["errors_left"] + low["counts"]["errors_left"]) / 2
        self.assertEqual(sum(totals.values()) / len(totals), expected)
        position = tuple(int(margin._rank(a) != sorted(a["review"])) for _, a in batch)
        self.assertEqual(totals[position], evidence["position_errors_left"])

    def test_choice_rejects_input_drift_and_wrong_charge(self):
        for key, value in (("input_sha256", "drift"), ("contact", 0)):
            path = deepcopy(self.low[0])
            event = next(e for e in path["events"] if e["suite"] == "twin")
            event[key] = value
            with self.assertRaises(ValueError):
                margin._selection(self.high[0], path, self.first[0], self.second[0])
        path = deepcopy(self.low[0])
        path["events"][-1]["receipt_sha256"] = "drift"
        with self.assertRaisesRegex(ValueError, "later event"):
            margin._selection(self.high[0], path, self.first[0], self.second[0])

    def test_proposal_rank_is_calendar_blind_and_ties_use_position(self):
        picks = {"priority": [1], "other": [3], "hold-1": [1], "hold-2": [1, 3]}
        for arm, selected in picks.items():
            actor = margin._Selector(arm, [])
            with patch.object(actor.actor, "act") as propose:
                proposal = {
                    "probabilities": [0.94, 0.75, 0.05, 0.25],
                    "review": [1, 3],
                    "upgrade": [0],
                }
                propose.return_value = proposal
                action = actor.act({"suite": "twin", "observation": {"grant": "direct"}})
                self.assertEqual(action, {**proposal, "review": selected})
                self.assertEqual(proposal["review"], [1, 3])
                self.assertEqual(actor.offers, [("direct", proposal)])

    def test_one_off_switch_preserves_the_prefix_and_removes_only_one(self):
        for base, held, proposals in zip(self.base, self.held, self.offers, strict=True):
            offer = proposals[1]
            row = margin._switch(base, held, offer, 2)
            self.assertEqual(row[0], 2)
            self.assertEqual(row[3], len(offer[1]["review"]))
            self.assertEqual(row[4 + len(margin.MEASURES)], -1)
            modified = deepcopy(held)
            modified["events"][0]["receipt_sha256"] = "unmatched"
            with self.assertRaisesRegex(ValueError, "history"):
                margin._switch(base, modified, offer, 2)
            with self.assertRaisesRegex(ValueError, "review index"):
                margin._switch(base, base, offer, 2)

    def test_inactive_switch_and_threshold(self):
        for prob, selected, expected in ((0.65, [0], 1), (0.64999999, [0], 0), (0.9, [], 0)):
            proposal = {"probabilities": [prob], "review": selected, "upgrade": []}
            event = {
                "day": 2,
                "suite": "twin",
                "intent": proposal,
                "action": proposal,
                "checks": [],
                "input_sha256": "same",
                "remaining_before": len(selected),
                "remaining_after": 0,
                "blocked": 0,
                "invalid": 0,
                "contact": len(selected),
                "outcome": {"correct": 8, "errors_left": 0},
            }
            base = {"events": [event], "counts": dict.fromkeys(margin.MEASURES, 0)}
            held = deepcopy(base)
            empty = {**proposal, "review": []}
            held["events"][0].update(
                intent=empty, action=empty, contact=0, remaining_after=len(selected)
            )
            row = margin._switch(base, held, ("direct", proposal), 1)
            self.assertEqual(row[4], expected)
            if not selected:
                held["events"][0]["extra"] = 1
                with self.assertRaisesRegex(ValueError, "empty release"):
                    margin._switch(base, held, ("direct", proposal), 1)


class Estimands(unittest.TestCase):
    def test_denominator_sign_ties_and_identity(self):
        rows = [_row(0, 3), _row(1, -1), _row(2, 0)]
        result = margin._primary(rows)
        summary = result["fair_minus_priority"]
        self.assertEqual(summary["total"], 1)
        self.assertEqual(summary["per_opening"], 1 / 3)
        self.assertEqual([summary[k] for k in ("positive", "zero", "negative")], [1, 1, 1])
        self.assertEqual(result["policies"]["fair"]["errors_left"], 13)
        self.assertEqual(result["policies"]["fair"]["errors_found"], 11)
        rows[2]["paired_errors"][1] = 1
        with self.assertRaisesRegex(ValueError, "opening 2"):
            margin._primary(rows)

    def test_no_selection_and_negative_signals(self):
        rows = [_row(0, 0), _row(1, 0)]
        for row in rows:
            row["paired_errors"] = [0, 0, 0, 0]
        score = margin._primary(rows)["fair_minus_priority"]
        self.assertIsNone(score["per_100_choices"])
        self.assertEqual(score["decision"], "no_choices")
        for sign, decision in ((1, "supports_priority"), (-1, "supports_reverse")):
            result = margin._primary([_row(0, sign), _row(1, sign * 2)])
            self.assertEqual(result["fair_minus_priority"]["decision"], decision)

    def test_stratified_random_counts_expiry_and_refitted_probabilities(self):
        blocks = [
            {"switches": [_switch(1, need=1), _switch(0, k=0), _switch(1, error=1, turn=2)]},
            {"switches": [_switch(0, error=1)]},
        ]
        result = margin._timing(blocks)
        self.assertEqual(result["empty"], 1)
        self.assertEqual(result["eligible"], 3)
        self.assertEqual(result["mixed_support"], 2)
        dest = result["destinations"]
        self.assertEqual(dest["random"]["expired"], 1.5)
        self.assertEqual(dest["public"]["expired"], 1)
        self.assertEqual(sum(dest["random"].values()), sum(dest["public"].values()))
        for period in margin.HORIZONS:
            diff = result["change_per_opening"]["public_minus_random"][period]
            self.assertEqual(diff["resolved"], 0.25)
            self.assertEqual(diff["errors_left"], -0.25)
            self.assertEqual(diff["contacts"], 0.25)
            # A draw containing only opening A refits q to 1. Keeping the
            # original q would give 0.5 instead of 0 in that draw.
            intervals = result["public_minus_random_ci95"][period]
            self.assertEqual(intervals["resolved"], [0.0, 0.25])
            self.assertEqual(intervals["errors_left"], [-0.25, 0.0])

    def test_no_stratum_overlap_and_unexplained_spending_remain_visible(self):
        anomalous = _switch(1)
        anomalous[5 + margin.MEASURES.index("twin_contacts")] = 0
        result = margin._timing([{"switches": [anomalous]}, {"switches": [_switch(0, turn=2)]}])
        self.assertFalse(result["identified"])
        self.assertFalse(result["one_contact_patterns_only"])
        self.assertEqual(result["destinations"]["fixed"]["unexplained"], 1)
        self.assertIsNone(result["public_minus_random_ci95"])

    def test_archive_and_verification_never_read_run_settings_from_submission(self):
        saved = read_json(margin.ARCHIVE)
        rows = saved["openings"]
        self.assertEqual(tuple(r["seed"] for r in rows), tuple(range(24000, 24064)))
        self.assertTrue(
            all(len(r["traces_sha256"]) == 7 and len(r["switches"]) == 16 for r in rows)
        )
        self.assertEqual(saved["primary"], margin._primary(rows))
        with patch.object(margin, "study", return_value=saved) as regenerate:
            self.assertEqual(margin.verify(), saved)
            regenerate.assert_called_once_with(progress=None)
            with TemporaryDirectory() as folder:
                path = Path(folder) / "result.json"
                write_new(path, {**saved, "weekly_limit": 40})
                with self.assertRaisesRegex(ValueError, "changed margin file"):
                    margin.verify(path)
                replacement = {"weekly_limit": 40}
                rebuilt = Path(folder) / "different.json"
                write_new(rebuilt, {**replacement, "sha256": digest(replacement)})
                with self.assertRaisesRegex(ValueError, "fingerprints differ"):
                    margin.verify(rebuilt)
                with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                    margin.main(["--out", str(path)])
                with redirect_stdout(StringIO()):
                    margin.main(["--verify"])

    def test_unregistered_openings_are_rejected_before_any_simulation(self):
        with patch.object(margin, "_opening") as simulate:
            for seeds in ((8100, 8101), (9000, 9001), (0, 0), (24000, 24001), (0, True)):
                with self.assertRaisesRegex(ValueError, "registered panel"):
                    margin.study(seeds)
            simulate.assert_not_called()


if __name__ == "__main__":
    unittest.main()
