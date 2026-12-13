"""Synthetic scoring checks with item expansion, history permutations and review draws."""

import unittest
from copy import deepcopy
from dataclasses import replace
from fractions import Fraction as F
from itertools import permutations

from benchmarks.withdraw import metrics
from benchmarks.withdraw.policy import ARMS, Forecast, Past, View
from benchmarks.withdraw.source import Lesson

ONE = (1, 0, 0, 0)
TWO = (1, 0, 1, 0)
FOUR = (1, 1, 1, 1)
HIGH = ((1, 4, 4), (3, 0, 0))
LOW = ((1, 4, 0), (3, 0, 0))
S = 10**12


def _mean(xs):
    entries = list(xs)
    return sum(entries, F()) / len(entries)


def _forecast(name, misses, *, room="A", practice=TWO, past=HIGH, q=F(1, 2)):
    history = tuple(Past(*row) for row in past)
    view = View(4, 10, "control", practice, history, q, "context")
    return Forecast(room, name, view, misses)


def _wave(batch):
    return metrics._wave(batch, {"population": len(batch) + 2, "absent": 1, "empty": 1})


def _risk(target, donor):
    history = donor.view.history
    return (4 * target.view.context + sum(h.misses for h in history)) / (
        4 + sum(h.items for h in history)
    )


def _loss(target, risk):
    # Expand binary outcomes. Squaring a residual against the mean outcome
    # would discard the within-learner variance.
    return _mean((int(i < target.misses) - risk) ** 2 for i in range(sum(target.view.practice)))


def _brute(cells):
    own, peer, context = [], [], []
    hits = uniform = oracle = F()
    for cell in cells:
        # A complete derangement makes every other donor equally likely for
        # each target. Keep individual losses until after averaging donors.
        orders = list(permutations(cell))
        swaps = [p for p in orders if all(x is not y for x, y in zip(p, cell, strict=True))]
        for i, target in enumerate(cell):
            own.append(_loss(target, _risk(target, target)))
            context.append(_loss(target, target.view.context))
            peer.append(_mean(_loss(target, _risk(target, p[i])) for p in swaps))

        def value(case):
            return F(case.misses, sum(case.view.practice))

        # Randomize tie order explicitly and award only one check per group.
        hits += _mean(value(max(p, key=lambda x: _risk(x, x))) for p in orders)
        uniform += _mean(value(p[0]) for p in orders)
        oracle += max(value(x) for x in cell)
    return {
        "own": _mean(own),
        "borrowed": _mean(peer),
        "delta": _mean(peer) - _mean(own),
        "context": _mean(context),
        "hits": hits,
        "uniform": uniform,
        "oracle": oracle,
    }


def _lessons(arms=ARMS):
    return [
        Lesson(arm + tag, arm, 10, session, arm, False, FOUR, (F(credit),) * 4)
        for arm in arms
        for tag, credit in (("-a", 0), ("-b", 1))
        for session in (1, 2, 3, 4)
    ]


class LearnerLossTests(unittest.TestCase):
    def test_equal_people_then_equal_classrooms_and_fixed_deletions(self):
        # The three-person room improves. The singleton room gets worse.
        # Equal-class and equal-learner summaries therefore have opposite signs.
        cases = [
            _forecast("a", 1, practice=ONE),
            _forecast("b", 3, practice=FOUR),
            _forecast("c", 1, practice=ONE),
            _forecast("d", 0, practice=FOUR, room="B"),
        ]
        data = metrics._read_wave(_wave(cases))
        self.assertEqual((data["items"], data["misses"], data["n"]), (10, 5, 4))
        self.assertEqual(data["zero"], 11 / 16)
        self.assertEqual(data["context"], 1 / 4)
        self.assertEqual(data["memory"], 7 / 32)
        self.assertEqual(data["recent"], 1 / 4)
        self.assertEqual(data["tuned"], 1 / 4)
        self.assertEqual(data["delta"], 1 / 32)
        self.assertEqual((data["positive"], data["classes"]), (1, 2))
        self.assertAlmostEqual(data["balanced"], -1 / 12)
        self.assertAlmostEqual(data["min_drop"], -5 / 16)
        self.assertAlmostEqual(data["max_drop"], 7 / 48)

    def test_empty_and_cold_observations(self):
        empty = metrics._read_wave(_wave([]))
        self.assertEqual((empty["population"], empty["empty"], empty["absent"]), (2, 1, 1))
        for key in (*metrics.METHODS, "delta", "balanced", "min_drop", "max_drop"):
            self.assertIsNone(empty[key])
        cold = [_forecast("a", 1, past=()), _forecast("b", 1, past=((2, 0, 0),))]
        wave = metrics._read_wave(_wave(cold))
        self.assertEqual(wave["cold"], 2)
        self.assertEqual(wave["delta"], 0)
        self.assertIsNone(wave["min_drop"])
        for strict in (True, False):
            result = metrics._read_pairs(metrics._pairs(cold, strict))
            self.assertEqual((result["n"], result["groups"], result["pairs"]), (0, 0, 0))
            self.assertIsNone(result["borrowed"])
            self.assertIsNone(result["delta"])
            self.assertEqual((result["hits"], result["uniform"], result["oracle"]), (0, 0, 0))


class MatchedHistoryTests(unittest.TestCase):
    def test_explicit_derangements_and_review_draws(self):
        # A and B tie for highest risk despite differing history. D missed
        # the third session. E and J had no past opportunities. F has the
        # same number of correct answers in other slots. I is in another room.
        cases = [
            _forecast("a", 2),
            _forecast("b", 0, past=((1, 2, 2), (3, 2, 2))),
            _forecast("c", 1, past=LOW),
            _forecast("d", 2, past=((1, 4, 3),)),
            _forecast("e", 2, past=((1, 0, 0), (3, 0, 0))),
            _forecast("f", 2, practice=(0, 1, 0, 1)),
            _forecast("g", 3, room="B", practice=FOUR, past=LOW, q=F(1, 3)),
            _forecast("h", 1, room="B", practice=FOUR, q=F(1, 3)),
            _forecast("i", 2, room="C"),
            _forecast("j", 2, past=()),
        ]
        for strict, size, pairs in ((True, 3, 4), (False, 4, 7)):
            cells = [cases[:size], cases[6:8]]
            self.assertEqual(metrics.groups(cases, strict), cells)
            raw = metrics._pairs(cases, strict)
            self.assertEqual(raw, metrics._pairs(cases[::-1], strict))
            result = metrics._read_pairs(raw)
            self.assertEqual((result["groups"], result["n"], result["pairs"]), (2, size + 2, pairs))
            for key, expected in _brute(cells).items():
                self.assertAlmostEqual(result[key], float(expected), places=9, msg=key)
            self.assertEqual(result["hits"], 0.75)
            self.assertEqual(result["oracle"], 1.75)

    def test_identical_risks_make_own_and_borrowed_losses_equal(self):
        batch = [_forecast(str(i), i % 3) for i in range(5)]
        out = metrics._read_pairs(metrics._pairs(batch, True))
        self.assertEqual(out["own"], out["borrowed"])
        self.assertEqual(out["hits"], out["uniform"])
        self.assertEqual(out["delta"], 0)
        self.assertEqual(out["pairs"], 10)

    def test_swaps_require_same_context(self):
        with self.assertRaises(ValueError):
            metrics._pairs([_forecast("a", 1), _forecast("b", 0, q=F(1, 4))], True)

    def test_alternate_score_applies_to_forecasts_and_ranked_checks(self):
        # The two warm cases have opposite histories. The cold case must not
        # enter either arm of a swap or the check budget.
        batch = [
            _forecast("a", 2, past=HIGH),
            _forecast("b", 0, past=LOW),
            _forecast("cold", 2, past=()),
        ]

        def empirical(view):
            self.assertIsInstance(view, View)
            return F(sum(h.misses for h in view.history), sum(h.items for h in view.history))

        record = metrics._read_pairs(metrics._pairs(batch, True, score=empirical))
        self.assertEqual(record["n"], 2)
        self.assertEqual((record["own"], record["borrowed"]), (0, 1))
        self.assertEqual((record["hits"], record["uniform"]), (1, 0.5))
        reversed_risk = metrics._read_pairs(
            metrics._pairs(batch, True, score=lambda v: 1 - empirical(v))
        )
        self.assertEqual(reversed_risk["delta"], -1)
        self.assertEqual(reversed_risk["hits"], 0)
        for key in ("n", "context", "uniform", "oracle"):
            self.assertEqual(reversed_risk[key], record[key])
        for invalid in (F(-1, 5), F(4, 3), False, 0.5):
            with self.assertRaises(ValueError):
                metrics._pairs(batch, True, score=lambda _, p=invalid: p)

    def test_release_of_attendance_constraint_can_add_the_first_peer(self):
        batch = [_forecast("a", 0, past=LOW), _forecast("b", 2, past=((1, 4, 4),))]
        strict = metrics._read_pairs(metrics._pairs(batch, True))
        relaxed = metrics._read_pairs(metrics._pairs(batch, False))
        self.assertEqual((strict["groups"], relaxed["groups"]), (0, 1))
        self.assertIsNone(strict["delta"])
        self.assertEqual(relaxed["delta"], 0.5)


class AggregateReplayTests(unittest.TestCase):
    def test_three_arms_and_absent_arm(self):
        observations = _lessons()
        data = metrics.collect(observations, "half")
        self.assertEqual(data, metrics.collect(observations[::-1], "half"))
        self.assertEqual(data, metrics.collect(observations, "full"))
        self.assertEqual(data, metrics.collect(observations, "zero"))
        summary = metrics.summarize(data)
        pooled = summary["pooled"]
        self.assertEqual(pooled["rounds"]["4"]["delta"], 15 / 64)
        self.assertEqual((pooled["strict"]["groups"], pooled["strict"]["pairs"]), (3, 3))
        self.assertEqual(pooled["strict"]["delta"], 0.75)
        self.assertEqual(pooled["strict"]["hits"], 3)
        self.assertEqual(pooled["strict"]["uniform"], 1.5)
        self.assertEqual(
            metrics.passed(summary),
            {"consistent_memory": True, "consistent_personal": True, "consistent_checks": True},
        )
        reduced = metrics.summarize(metrics.collect(_lessons(ARMS[:2]), "half"))
        self.assertGreater(reduced["pooled"]["rounds"]["4"]["delta"], 0)
        self.assertIsNone(reduced[ARMS[-1]]["strict"]["delta"])
        self.assertFalse(any(metrics.passed(reduced).values()))

    def test_ties_in_one_arm_prevent_passing(self):
        rows = [replace(x, credit=(F(0),) * 4) if x.arm == ARMS[0] else x for x in _lessons()]
        summary = metrics.summarize(metrics.collect(rows, "half"))
        self.assertGreater(summary["pooled"]["strict"]["delta"], 0)
        result = metrics.passed(summary)
        self.assertTrue(result["consistent_memory"])
        self.assertFalse(result["consistent_personal"])
        self.assertFalse(result["consistent_checks"])

    def test_no_arms_cannot_establish_consistency(self):
        with self.assertRaises(ValueError):
            metrics.passed({})

    def test_malformed_or_inconsistent_moments(self):
        for bad in ([0, 0], [1, 0, True], [0, 0, 1], [-1, S, 0], [S, 0, S], [S, S, 0]):
            with self.assertRaises(ValueError):
                metrics._loss(bad, 1)
        for key, value in (
            ("empty", 2),
            ("cold", 2),
            ("classes", 0),
            ("positive", 2),
            ("items", 5),
            ("misses", 3),
            ("class_sum", S // 4),
            ("deletion", [0, 0]),
        ):
            wave = _wave([_forecast("e", 4, practice=FOUR)])
            wave[key] = value
            with self.assertRaises(ValueError, msg=key):
                metrics._read_wave(wave)
        wave = _wave([_forecast("a", 2), _forecast("b", 2, room="B")])
        for edit in ({"positive": 0}, {"deletion": [-S, -1]}):
            with self.assertRaises(ValueError):
                metrics._read_wave(wave | edit)

    def test_number_of_pairs_depends_on_group_sizes(self):
        # Five learners in two groups determine group sizes 2 and 3.
        batch = [_forecast(str(i), 0, room="A" if i < 2 else "B") for i in range(5)]
        row = metrics._pairs(batch, True)
        self.assertEqual(metrics._read_pairs(row)["pairs"], 4)
        for bad in (2, 3, 5, 10):
            with self.assertRaises(ValueError, msg=str(bad)):
                metrics._read_pairs(row | {"pairs": bad})

    def test_reviews_cannot_exceed_matched_misses(self):
        batch = [
            _forecast(str(i), 2 if i == 0 else 0, room="A" if i < 2 else "B") for i in range(5)
        ]
        row = metrics._pairs(batch, True)
        self.assertEqual(metrics._read_pairs(row)["uniform"], 0.5)
        for edit in (
            {"uniform": S},
            {"uniform": S // 4},
            {"oracle": 5 * S // 4},
            {"hits": S + 1},
            {"peer_cross": S + 1},
            {"groups": 3},
        ):
            with self.assertRaises(ValueError, msg=str(edit)):
                metrics._read_pairs(row | edit)

    def test_pooled_sums_first_update_and_eligibility(self):
        data = metrics.collect(_lessons(), "half")
        for path, replacement in (
            (("strict", "hits"), 2 * S),
            (("strict", "peer_cross"), 0),
            (("rounds", "4", "cold"), 1),
            (("rounds", "4", "weights"), {"context": 5, "1": 1, "40": 0, "12": 0, "4": 0}),
            (("rounds", "2", "moments", "tuned"), [3 * S, 0, 0]),
            (("rounds", "2", "moments", "recent"), [3 * S, 0, 0]),
        ):
            sample = deepcopy(data)
            node = sample["pooled"]
            for key in path[:-1]:
                node = node[key]
            node[path[-1]] = replacement
            with self.assertRaises(ValueError, msg=str(path)):
                metrics.summarize(sample)
