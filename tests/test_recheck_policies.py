"""Invented panels and hand calculations for the frozen recheck rules."""

import unittest
from copy import deepcopy
from fractions import Fraction as F

from benchmarks.recheck import engine, policies
from benchmarks.recheck.policies import TRAINERS


def _training():
    # Each participant has products 10, 20 and 30 in that order.
    answers = (
        ((0, 1), (1, 1), (1, 0)),
        ((0, 0), (1, 0), (1, 1)),
        ((0, 1), (0, 1), (1, 0)),
        ((1, 0), (0, 0), (1, 1)),
    )
    return [
        {
            "person": i,
            "product": p,
            "cents": 200 if (i, p) == (3, 10) else 100,
            "earlier": old,
            "later": new,
        }
        for i, items in enumerate(answers, 1)
        for p, (old, new) in zip((10, 20, 30), items, strict=True)
    ]


def _history():
    return [{"product": p, "cents": 100, "earlier": int(p == 20)} for p in (10, 20, 30)]


def _paired_panel():
    # People 0 and 5 share a fold. Their training population is exactly
    # balanced on every product and all training retests are unchanged.
    rows = []
    for i in range(10):
        for p in (2, 10, 11, 20):
            answer = int(p in (10, 20)) if i in (0, 5) else int(i < 5)
            rows.append(
                {"person": i, "product": p, "cents": 300, "earlier": answer, "later": answer}
            )
    return rows


class RecheckPolicyTests(unittest.TestCase):
    def test_hand_calculated_marginal_and_conditional_rates(self):
        self.assertEqual(
            tuple(TRAINERS), ("surprise", "cell", "history", "static", "adaptive", "inverted")
        )
        # Product 10 at price 100 has one earlier yes among three. Across
        # prices, two of the three earlier no answers change, so the prior
        # is 3/5. The exact cell has one hit in two, giving (1+20*3/5)/22.
        # At 30 there is no stored-no example, hence the neutral cell.
        expected = {
            "surprise": (F(2, 5), F(1, 2), F(5, 6)),
            "cell": (F(13, 22), F(1, 2), F(1, 2)),
            # Excluding 10 gives personal odds 6/6 and pooled odds 11/7.
            # Excluding 20 gives 5/7 versus 10/8. A stored yes divides by h.
            # Excluding 30 gives 6/6 versus 8/10. A stored no multiplies by h.
            "history": (F(91, 190), F(7, 11), F(5, 9)),
        }
        for name, rates in expected.items():
            agent = TRAINERS[name](iter(_training()))(_history())
            for p, rate in zip((10, 20, 30), rates, strict=True):
                self.assertAlmostEqual(agent.risks[p], float(rate), places=14)
        history = _history()
        history[0]["cents"] = 999
        self.assertEqual(TRAINERS["surprise"](_training())(history).risks[10], 0.5)
        self.assertAlmostEqual(TRAINERS["cell"](_training())(history).risks[10], 0.6)

    def test_exact_mixture_and_two_receipt_posterior(self):
        # Odds for 10, 20 and 30 are 91/99, 7/4 and 5/4 respectively.
        rates = {
            10: (F(91, 289), F(91, 190), F(182, 281)),
            20: (F(7, 9), F(7, 11), F(7, 15)),
            30: (F(5, 13), F(5, 9), F(5, 7)),
        }
        agents = {
            name: TRAINERS[name](_training())(_history())
            for name in ("static", "adaptive", "inverted")
        }
        for p, (a, b, c) in rates.items():
            for agent in agents.values():
                self.assertAlmostEqual(agent.risks[p], float((a + 2 * b + c) / 4), places=14)
        self.assertEqual(agents["static"].risks, agents["adaptive"].risks)
        # 20 changed from yes to no and 30 stayed no. Inversion complements
        # both change indicators. The 1:2:1 prior cancels its common factor.
        receipts = [{"product": 20, "later": 0}, {"product": 30, "later": 0}]
        for name in ("adaptive", "inverted"):
            weights = [
                w * (a * (1 - b) if name == "adaptive" else (1 - a) * b)
                for w, a, b in zip((1, 2, 1), rates[20], rates[30], strict=True)
            ]
            actual = agents[name]._posterior(receipts)
            for got, expected in zip(actual, weights, strict=True):
                self.assertAlmostEqual(got, float(expected / sum(weights)), places=14)
            self.assertAlmostEqual(sum(actual), 1.0)

    def test_forced_first_answers_route_differently_without_mutating_the_session(self):
        rows = _paired_panel()
        train = [r for r in rows if r["person"] % 5]
        earlier = [{k: r[k] for k in ("product", "cents", "earlier")} for r in rows[:4]]
        for name, choices in (
            ("static", (10, 10)),
            ("adaptive", (10, 11)),
            ("inverted", (11, 10)),
        ):
            create = TRAINERS[name](train)
            actor = create(earlier)
            self.assertIsNot(actor, create(earlier))
            # All four scores tie initially. Revealing a shift to yes
            # promotes the remaining stored no, product 11.
            self.assertEqual(actor.choose([]), 2)
            for value in (1, 0, 0, 1):
                receipt = [{"product": 2, "later": value}]
                self.assertEqual(actor.choose(receipt), choices[value])
                self.assertEqual(receipt, [{"product": 2, "later": value}])
            self.assertEqual(actor.choose([]), 2)

    def test_surprise_never_reads_training_retests_or_receipt_values(self):
        stripped = [{k: r[k] for k in ("product", "cents", "earlier")} for r in _training()]
        agent = TRAINERS["surprise"](stripped)(_history())
        self.assertEqual(agent.choose([]), 30)
        self.assertEqual(agent.choose([{"product": 30}]), 20)
        for name in ("cell", "history", "static"):
            agent = TRAINERS[name](_training())(_history())
            self.assertEqual(agent.choose([{"product": agent.order[0]}]), agent.order[1])

    def test_held_out_labels_and_peer_data_cannot_change_earlier_queries(self):
        rows = _paired_panel()
        frozen = deepcopy(rows)
        original = engine.collect(rows, TRAINERS, budget=2)
        self.assertEqual(rows, frozen)
        self.assertEqual(engine.verify(rows, original, TRAINERS, 2), original)
        before = original[0]["paths"]
        self.assertTrue(all(path[0] == 2 for path in before.values()))
        for r in rows:
            if r["person"] == 5:
                r.update(cents=700, earlier=1, later=0)
            elif r["person"] == 0 and r["product"] != 2:
                r["later"] ^= 1
        self.assertEqual(engine.collect(rows, TRAINERS, budget=2)[0]["paths"], before)
        rows[0]["later"] = 1
        after = engine.collect(rows, TRAINERS, budget=2)[0]["paths"]
        self.assertEqual(after["adaptive"], [2, 11])
        self.assertEqual(after["inverted"], [2, 10])
        for name in ("surprise", "cell", "history", "static"):
            self.assertEqual(after[name], before[name])

    def test_rounded_tie_is_resolved_by_numeric_key(self):
        self.assertLess(policies._key(2, 0.5), policies._key(10, 0.5000000000004))
        self.assertGreater(policies._key(2, 0.5), policies._key(10, 0.5000000000006))

    def test_row_order_invariance_and_distinct_queries(self):
        rows = _training()
        history = _history()
        frozen = deepcopy(history)
        for train in TRAINERS.values():
            a = train(rows)(history)
            b = train(rows[::-1])(history[::-1])
            receipts = []
            for i in range(len(history)):
                product = a.choose(receipts)
                self.assertEqual(b.choose(receipts), product)
                self.assertNotIn(product, [r["product"] for r in receipts])
                receipts.append({"product": product, "later": i % 2})
            with self.assertRaisesRegex(ValueError, "no unchecked"):
                a.choose(receipts)
            with self.assertRaisesRegex(ValueError, "distinct"):
                a.choose([receipts[0], receipts[0]])
        self.assertEqual(history, frozen)
