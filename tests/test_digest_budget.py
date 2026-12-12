"""Cross-check all budget-limited solutions with a scalar DP using no vector pruning."""

import unittest
from collections import defaultdict
from fractions import Fraction
from functools import lru_cache
from itertools import product

from benchmarks.digest import budget, sensitivity
from benchmarks.digest.engine import CASES, State, advance, correct, moves, observe
from benchmarks.digest.study import replay, summarize
from daymark.live.catalog import digest
from daymark.live.runner import read_json


def scalar(cap):
    """Different recurrence. Store minimum cost for each *exact* completion count."""

    def signal(c, s):
        return tuple(observe(c, s, "standard").items())

    @lru_cache(None)
    def table(rows, first=None):
        case, state = rows[0]
        if state.day == 3:
            return {sum(correct(c, s) for c, s in rows): 0}
        costs = {}
        for action in [first] if first else moves(dict(signal(case, state))):
            groups = defaultdict(list)
            charge = 0
            for c, s in rows:
                final = advance(c, s, action, "standard")
                charge += s.remaining - final.remaining
                groups[signal(c, final) if final.day != 3 else ()].append((c, final))
            subtotal = {0: charge}
            for peers in groups.values():
                fresh = {}
                for (count, cost), (extra, increment) in product(
                    subtotal.items(), table(tuple(peers)).items()
                ):
                    n = count + extra
                    fresh[n] = min(fresh.get(n, 1000), cost + increment)
                subtotal = fresh
            for n, total in subtotal.items():
                costs[n] = min(costs.get(n, 1000), total)
        return costs

    start = tuple((case, State(cap)) for case in CASES)
    out = {opening: table(start, opening) for opening in ("wait", "set_pm", "offer_pm", "ask")}
    out["any"] = table(start)
    out["early"] = {}
    for opening in ("ask", "offer_pm"):
        for n, cost in out[opening].items():
            out["early"][n] = min(out["early"].get(n, 1000), cost)
    table.cache_clear()
    return out


class BudgetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.release = budget.study()
        cls.panels = cls.release["panels"]

    def test_full_vector_file(self):
        self.assertEqual(digest(read_json(budget.RESULTS)), digest(self.release))
        self.assertEqual([len(p["archive"]) for p in self.panels], [552, 584])
        self.assertEqual([len(p["pareto_vectors"]) for p in self.panels], [187, 203])

    def test_scalar_vs_vector_at_every_budget(self):
        count = 0
        for p in self.panels:
            cap = p["cap"]
            for name, costs in scalar(cap).items():
                for b in range(24 * cap + 1):
                    expected = max(
                        ((n, -cost) for n, cost in costs.items() if cost <= b), default=None
                    )
                    row = budget.lookup(p["curves"][name], b)
                    actual = (row["success"], -row["contacts"]) if row else None
                    self.assertEqual(expected, actual, (cap, name, b))
                    count += 1
        self.assertEqual(count, 732)

    def test_archive_references(self):
        for p in self.panels:
            for name, curve in p["curves"].items():
                for b, r in curve.items():
                    self.assertEqual(int(b), r["contacts"])
                    self.assertEqual(len(r["witnesses"]), len(r["allocations"]))
                    for ref, outcome in zip(r["witnesses"], r["allocations"]):
                        witness = p["archive"][ref]
                        self.assertEqual(witness["vector"], [int(b), *outcome])
                        self.assertEqual(sum(outcome), r["success"])
                        self.assertEqual(min(outcome), r["least"])
                        if name == "early":
                            self.assertIn(witness["opening"], ("ask", "offer_pm"))
                        elif name != "any":
                            self.assertEqual(name, witness["opening"])

    def test_threshold_and_tie_break(self):
        for p, threshold, cost in zip(self.panels, (36, 37), (39, 38)):
            self.assertEqual(p["first_strict_win"], threshold)
            self.assertEqual(p["maximin"]["allocations"], [[7, 7, 7]])
            self.assertEqual(p["maximin"]["contacts"], cost)
            self.assertEqual(budget.lookup(p["curves"]["early"], 23), None)
        p = self.panels[0]
        self.assertEqual(budget.lookup(p["curves"]["any"], 40)["allocations"], [[8, 7, 7]])
        self.assertEqual(
            {tuple(v[1:]) for v in p["pareto_vectors"] if v[0] == 40 and sum(v[1:]) == 22},
            {(8, 6, 8), (8, 7, 7), (8, 8, 6)},
        )

    def test_malformed_witness(self):
        for code in ("1", "x" * 144, ["0"] * 144, "6" * 144):
            with self.assertRaises(ValueError):
                budget.unpack(code)
        for name in ("early", "wait"):
            p = self.panels[0]
            w = budget.lookup(p["curves"][name], 40)["witnesses"][0]
            sample = p["archive"][w]
            runs = replay(budget.unpack(sample["tape"]), 2)
            self.assertEqual(summarize(runs)["contacts"], sample["vector"][0])

    def test_expected_vs_hard(self):
        data = read_json(sensitivity.RESULTS)
        self.assertEqual(data["example"], sensitivity.transfer())
        for p, expected in zip(self.panels, data["panels"]):
            self.assertEqual(expected, sensitivity.analyze(p))
            # Enumerate all one- and two-policy mixtures independently of the hull.
            for name, hull in expected["envelopes"].items():
                curve = p["curves"][name]
                options = [(int(b), x["success"]) for b, x in curve.items()]
                for b in range(24 * p["cap"] + 1):
                    feasible = [y for x, y in options if x <= b]
                    for (x1, y1), (x2, y2) in product(options, repeat=2):
                        if x1 < b < x2:
                            feasible.append(Fraction(y1 * (x2 - b) + y2 * (b - x1), x2 - x1))
                    self.assertEqual(max(feasible, default=None), sensitivity.value(hull, b))
        self.assertEqual(data["panels"][0]["expected_by_budget"][24]["any"], "138/7")

    def test_worst_prior_certificate_and_fixed_policy(self):
        for p, expected in zip(self.panels, ("43", "91/2")):
            vectors = p["pareto_vectors"]
            proof = sensitivity.robustness(vectors)
            self.assertEqual(proof["upper_bound"], expected)
            for v in vectors:
                _a, b, c = sensitivity.stressed(v)
                self.assertLessEqual(Fraction(b + c, 2), Fraction(expected))
            for v in proof["mixture"]:
                self.assertIn(v, vectors)
            self.assertEqual(min(map(Fraction, proof["mixture_scores"])), Fraction(expected))
        report = read_json(sensitivity.RESULTS)["example"]
        self.assertTrue(all(not s["missed_successes"] for curve in report.values() for s in curve))
        self.assertEqual([s["excess_at_equal_success"] for s in report["fast"]], [0, 0, 12, 12, 12])
        self.assertEqual(list(report["standard"][2]["by_intent"].values()), [8, 7, 7])
