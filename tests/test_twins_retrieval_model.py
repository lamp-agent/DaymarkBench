"""Offline, fully synthetic tests of the history retrieval experiment."""

import unittest
from copy import deepcopy
from hashlib import sha256
from random import Random
from unittest.mock import patch

from benchmarks.twins import orientation_model as full
from benchmarks.twins import retrieval_model as model

PRODUCTS = tuple(range(701, 741))
ORDER = sorted(PRODUCTS, key=lambda p: sha256(f"daymark-context-v1:{p}".encode()).digest())
TARGETS, CONTEXT = ORDER[:20], ORDER[20:]


def _panel(n=10):
    rng = Random(53)
    return [
        {"person": i, "product": j, "cents": 199 + rng.randrange(3), "earlier": rng.randrange(2)}
        for i in range(n)
        for j in PRODUCTS
    ]


def _branching():
    # For every fold the root splits 128 training people into two groups of
    # 64. Both candidate questions split each group into exactly 32 and 32.
    rows = _panel(160)
    left, right, root = CONTEXT[:3]
    for row in rows:
        group = row["person"] // 5
        x, a, b = group % 2, (group // 2) % 2, (group // 4) % 2
        j = row["product"]
        if j in TARGETS:
            y = x if j != TARGETS[-1] else (a if not x else b)
        else:
            y = {root: x, left: a, right: b}.get(j, 0)
        row.update(cents=199, earlier=y)
    return rows


def _run(rows):
    return {(s, b): (scores, paths) for s, b, scores, paths in model.forecasts(rows)}


class ReplayTests(unittest.TestCase):
    def test_read_only_after_query_and_branch_on_observation(self):
        events = []

        def choose(keys, history):
            self.assertIsInstance(keys, tuple)
            self.assertIsInstance(history, tuple)
            self.assertEqual(keys, (3, 7, 9))
            events.append(("select", len(history)))
            if not history:
                return 7
            self.assertEqual(history, (model.Record(7, 120, 1),))
            with self.assertRaises(AttributeError):
                history[0].earlier = 0
            return 9 if history[0].earlier else 3

        def read(key):
            events.append(("read", key))
            return {7: (120, 1), 9: (199, 0)}[key]

        self.assertEqual(model.replay([3, 7, 9], choose, read, 0), ())
        trace = model.replay([3, 7, 9], choose, read, 2)
        self.assertEqual(events, [("select", 0), ("read", 7), ("select", 1), ("read", 9)])
        self.assertEqual(trace, ((7, 120, 1), (9, 199, 0)))

    def test_rejects_unavailable_keys_before_reading(self):
        reads = []

        def read(key):
            reads.append(key)
            return 120, 1

        for invalid in (77, True, None, "1"):
            with self.assertRaisesRegex(ValueError, "context key"):
                model.replay([1, 2], lambda keys, trail, key=invalid: key, read, 1)
        with self.assertRaisesRegex(ValueError, "distinct"):
            model.replay([1, 1], None, read, 1)
        with self.assertRaisesRegex(ValueError, "budget"):
            model.replay([1, 2], None, read, 3)
        self.assertEqual(reads, [])
        with self.assertRaisesRegex(ValueError, "only once"):
            model.replay([1, 2], lambda keys, trail: keys[0], read, 2)
        self.assertEqual(reads, [1])


class RetrievalTests(unittest.TestCase):
    def test_gain_uses_vector_distance_group_weights_and_support(self):
        outcomes = ([0.0, 0.0, 0.0, 1.0], [1.0, 1.0, 1.0, -1.0])
        labels = [0, 0, 0, 1]
        self.assertEqual(model._gain(labels, outcomes, range(4)), 3 / 16 * (1 + 4))
        self.assertEqual(model._gain(labels, outcomes, range(3)), 0.0)
        self.assertIsNone(model._gain(labels, outcomes, range(4), minimum=2))
        self.assertIsNone(model._gain([0] * 31 + [1] * 33, [], range(64), minimum=32))
        self.assertEqual(model._gain([0] * 32 + [1] * 32, [], range(64), minimum=32), 0.0)

    def test_adaptive_branches_on_answer_then_falls_back(self):
        rows = _branching()
        trial = _run(rows)
        left, right, root = CONTEXT[:3]
        for b in (0, 1):
            self.assertEqual(trial["ranked", b][1], trial["adaptive", b][1])
            for pair in zip(trial["ranked", b][0], trial["adaptive", b][0], strict=True):
                self.assertEqual(*pair)
        # Both participants share a fold and the initial ranking. Root answer
        # zero selects left, answer one selects right. The static tie goes left.
        for person in (0, 5):
            self.assertEqual(trial["ranked", 2][1][person, 0], (root, left))
        self.assertEqual(trial["adaptive", 2][1][0, 0], (root, left))
        self.assertEqual(trial["adaptive", 2][1][5, 0], (root, right))
        self.assertEqual(trial["adaptive", 4][1][5, 0], (root, right, left, CONTEXT[3]))

        def changed(budget):
            ranked, adaptive = trial["ranked", budget][0], trial["adaptive", budget][0]
            return any(
                ranked[i] != adaptive[i] for i, row in enumerate(rows) if row["product"] in TARGETS
            )

        self.assertTrue(changed(2))
        # Once they query the same set, model outputs agree even in a different order.
        self.assertFalse(changed(4))

    def test_response_conditioning_uses_whole_prefix_and_ignores_price(self):
        rows = _branching()
        people = full._panel(rows)
        training = [items for p, items in people.items() if p % 5]
        _, (model0, _) = model._fit_fold(training, (TARGETS, CONTEXT))
        left, right, root = CONTEXT[:3]
        for price in (100, 999):
            seen = (model.Record(root, price, 1),)
            self.assertEqual(model0.adaptive(model0.context, seen), right)
        members = model0._members(((root, 1), (right, 0), (left, 1)))
        expected = tuple(
            i
            for i, person in enumerate(training)
            if person[root].earlier and not person[right].earlier and person[left].earlier
        )
        self.assertEqual(len(members), 16)
        self.assertEqual(members, expected)

    def test_uses_full_training_fold_regression_after_selecting_a_branch(self):
        rows = _branching()
        trial = _run(rows)
        people = full._panel(rows)
        training = [items for p, items in people.items() if p % 5]
        q = full._priors(training)
        cols = {j: [items[j].earlier - q[j, 199] for items in training] for j in PRODUCTS}
        for strategy in ("fixed", "ranked", "adaptive"):
            for budget in (0, 1, 2, 4, 8):
                scores, paths = trial[strategy, budget]
                path = paths[5, 0]
                selected = [j for j in CONTEXT if j in path]
                fits = full._fit(cols, selected, TARGETS) if budget else {}
                x = [people[5][j].earlier - q[j, 199] for j in selected]
                for t in TARGETS:
                    expected = q[t, 199] + full._dot(x, fits.get(t, []))
                    self.assertEqual(scores[people[5][t].index], expected)

    def test_nested_paths_and_row_aligned_scores(self):
        rows = _panel()
        frozen = deepcopy(rows)
        trial = _run(rows)
        self.assertEqual(rows, frozen)
        self.assertEqual(len(trial), 15)
        for strategy in ("fixed", "ranked", "adaptive"):
            previous = {}
            for budget in (0, 1, 2, 4, 8):
                scores, paths = trial[strategy, budget]
                self.assertEqual(len(scores), len(rows))
                self.assertTrue(all(type(v) is float for v in scores))
                self.assertEqual(len(paths), 20)
                for key, path in paths.items():
                    candidates = CONTEXT if key[1] == 0 else TARGETS
                    self.assertEqual(len(path), budget)
                    self.assertEqual(len(set(path)), budget)
                    self.assertTrue(set(path) <= set(candidates))
                    prefix = previous.get(key, ())
                    self.assertEqual(path[: len(prefix)], prefix)
                    if strategy == "fixed":
                        self.assertEqual(path, tuple(candidates[:budget]))
                previous = paths
        # Changing evaluation-only fields and input order changes no forecast.
        order = list(range(len(rows)))
        Random(49).shuffle(order)
        changed = [{**rows[i], "later": i % 2, "predictions": {"other": 1}} for i in order]
        for strategy, budget, scores, paths in model.forecasts(changed):
            original, expected_paths = trial[strategy, budget]
            self.assertEqual(paths, expected_paths)
            self.assertEqual(scores, [original[i] for i in order])

    def test_hidden_context_target_half_and_same_fold_peer_are_excluded(self):
        rows = _panel()
        trial = _run(rows)
        used = set().union(*(paths[0, 0] for _, paths in trial.values()))
        self.assertLess(len(used), len(CONTEXT))
        target_rows = []
        for i, row in enumerate(rows):
            j = row["product"]
            if row["person"] == 0 and j in TARGETS:
                row["earlier"] ^= 1
                target_rows.append(i)
            elif row["person"] == 5 or (row["person"] == 0 and j not in used):
                row["earlier"] ^= 1
                row["cents"] += 200
        for strategy, budget, scores, paths in model.forecasts(rows):
            expected, before = trial[strategy, budget]
            self.assertEqual(paths[0, 0], before[0, 0])
            self.assertEqual([scores[i] for i in target_rows], [expected[i] for i in target_rows])

    def test_regressions_cached_and_one_sided_ties_stable(self):
        rows = _panel()
        for r in rows:
            r.update(earlier=1, cents=100)
        with patch.object(model, "_regress", wraps=model._regress) as regression:
            trial = _run(rows)
        # One set per budget, fold and direction shared across users and policies.
        self.assertLessEqual(regression.call_count, 5 * 2 * 5)
        for budget in (0, 1, 2, 4, 8):
            self.assertEqual(trial["fixed", budget], trial["ranked", budget])
            self.assertEqual(trial["fixed", budget], trial["adaptive", budget])
        self.assertEqual(set(trial["fixed", 0][0]), {0.9})
