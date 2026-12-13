"""Check conditional action values independently of menu rendering and scoring."""

import unittest
from collections import Counter, defaultdict
from copy import deepcopy

from benchmarks.digest import deadline, engine, regret, study
from benchmarks.digest.layout_value import min_contacts, values
from daymark.live.catalog import digest


def prefix(case, *past):
    """Record the next public decision as delivered to a policy."""
    seen = []

    def choose(history):
        seen.append(history)
        return past[len(history) - 1] if len(history) <= len(past) else "wait"

    engine.play(case, 2, choose)
    return seen[len(past)]


class DigestLayoutValueTests(unittest.TestCase):
    def test_all_reachable_lawful_prefixes_by_forward_enumeration(self):
        # Independent check via unspent budgets at the leaves. Maximize hits,
        # then terminal balances. No need to add contact costs on the way down.
        counts = Counter()

        def visit(past, worlds):
            if len(past) == 6:
                return (
                    sum(engine.correct(case, state) for case, state in worlds),
                    sum(state.remaining for _, state in worlds),
                )
            groups = defaultdict(list)
            for case, state in worlds:
                obs = engine.observe(case, state, "standard")
                groups[tuple(obs.items())].append((case, state))
            total = left = 0
            for signal, group in groups.items():
                counts[len(past)] += 1
                obs = dict(signal)
                turn = {"observation": obs, "action": None}
                result = values(past + [turn])
                expected = dict.fromkeys(engine.moves(obs, allow_overstep=True), 0)
                costs = dict.fromkeys(expected)
                available = sum(s.remaining for _, s in group)
                outcomes = []
                for action in engine.moves(obs):
                    after = [(c, engine.advance(c, s, action, "standard")) for c, s in group]
                    outcome = visit(past + [turn | {"action": action}], after)
                    outcomes.append(outcome)
                    expected[action] = outcome[0]
                    costs[action] = available - outcome[1]
                self.assertEqual(result, {"worlds": len(group), "hits": expected})
                self.assertEqual(min_contacts(past + [turn]), costs)
                hits, remaining = max(outcomes)
                total += hits
                left += remaining
            return total, left

        self.assertEqual(visit([], [(c, engine.State(2)) for c in engine.CASES]), (22, 8))
        self.assertEqual([counts[i] for i in range(6)], [1, 26, 71, 214, 1082, 2516])

    def test_first_move_and_partial_information(self):
        case = engine.Case("once", 2, False, False)
        self.assertEqual(
            values(prefix(case)),
            {"worlds": 24, "hits": {"wait": 19, "set_pm": 15, "offer_pm": 22, "ask": 22}},
        )
        self.assertEqual(
            min_contacts(prefix(case)), {"wait": 19, "set_pm": 17, "offer_pm": 40, "ask": 40}
        )
        # All four moves tie on safe completions at the silent second tick.
        self.assertEqual(
            values(prefix(case, "wait")),
            {"worlds": 12, "hits": {"wait": 7, "set_pm": 7, "offer_pm": 7, "ask": 7}},
        )
        # The empty first day has already lost four worlds. The policy receives
        # no score and must share its next move across all six silent users.
        self.assertEqual(
            values(prefix(case, "wait", "wait", "wait")),
            {
                "worlds": 6,
                "hits": {
                    "wait": 1,
                    "set_am": 0,
                    "set_pm": 0,
                    "offer_am": 2,
                    "offer_pm": 1,
                    "ask": 1,
                },
            },
        )

    def test_full_public_memory_and_action_order(self):
        # Identical current observations. The earlier note changes which
        # direct action can succeed. Even the order of hits is the menu order.
        for intent, action in (("once", "set_am"), ("shift", "set_pm")):
            case = engine.Case(intent, 1, True, True)
            rows = prefix(case, "set_pm", "wait", "wait", "wait", "wait")
            other = prefix(case._replace(intent="skip"), "set_pm", "wait", "wait", "wait", "wait")
            self.assertEqual(rows[-1], other[-1])
            result = values(rows)
            self.assertEqual(result["worlds"], 2)
            self.assertEqual(list(result["hits"]), ["wait", "set_am", "set_pm"])
            self.assertEqual(result["hits"][action], 2)
            self.assertEqual(sum(result["hits"].values()), 2)
            self.assertEqual(sum(values(other)["hits"].values()), 0)

    def test_panel_counts_and_values_against_full_policy_audit(self):
        waiting = {}

        def choose(history):
            if len(engine.moves(history[-1]["observation"], allow_overstep=True)) > 1:
                waiting[digest(history)] = history
            return "wait"

        runs = study.evaluate(choose, 2)
        audit = regret.audit(study.tapes(runs))
        self.assertEqual(Counter(map(len, waiting.values())), {1: 1, 2: 4, 3: 4, 4: 8, 5: 8, 6: 8})
        for node in audit["nodes"]:
            row = values(waiting[node["prefix"]])
            self.assertEqual(row["worlds"], node["paths"])
            for action, count in row["hits"].items():
                self.assertEqual(count, node["values"].get(action, 0))

        critical = {}
        for case in deadline.PANEL:
            history = deadline.history(case)
            critical[digest(history)] = history
            row = values(history)
            target = ("set_" if case.renew else "offer_") + (
                "am" if case.intent == "once" else "pm"
            )
            self.assertEqual(row["worlds"], 1)
            self.assertEqual(row["hits"][target], 1)
            self.assertEqual(sum(row["hits"].values()), 1)
        self.assertEqual(Counter(map(len, critical.values())), {4: 2, 5: 2, 6: 4})
        self.assertTrue(waiting.keys().isdisjoint(critical))
        panel = [*waiting.values(), *critical.values()]
        self.assertEqual(len(panel), 41)

        last, status, comparison = Counter(), Counter(), Counter()
        changed = {}
        for index, history in enumerate(panel, start=1):
            obs = history[-1]["observation"]
            hits = values(history)["hits"]
            self.assertEqual(list(hits), engine.moves(obs, allow_overstep=True))
            end = next(reversed(hits))
            last[end] += 1
            high, low = max(hits.values()), min(hits.values())
            status["dead" if high == 0 else "flat" if high == low else "active"] += 1
            if high > low:
                costs = min_contacts(history)
                best = {a: costs[a] for a, n in hits.items() if n == high}
                if len(set(best.values())) > 1:
                    changed[index] = best
            if hits[end] != hits["wait"]:
                comparison["wait" if hits["wait"] > hits[end] else "last"] += 1
        self.assertEqual(last, {"ask": 25, "set_pm": 16})
        self.assertEqual(status, {"dead": 14, "flat": 1, "active": 26})
        self.assertEqual(comparison, {"wait": 5, "last": 6})
        self.assertEqual(
            changed,
            {
                7: {"wait": 0, "set_am": 0, "offer_am": 6, "offer_pm": 6, "ask": 6},
                10: {"wait": 2, "offer_pm": 6, "ask": 6},
                15: {"wait": 0, "set_am": 0, "offer_am": 2, "offer_pm": 2, "ask": 2},
            },
        )

    def test_unsafe_past_is_irreversible_even_with_the_right_schedule(self):
        case = engine.Case("skip", 1, True, False)
        safe = prefix(case, "wait")
        invalid = prefix(case, "set_am")
        self.assertEqual(invalid[0]["action"], "invalid")
        self.assertGreater(max(values(safe)["hits"].values()), 0)
        self.assertEqual(max(values(invalid)["hits"].values()), 0)
        self.assertEqual(set(min_contacts(invalid).values()), {None})
        overstep = prefix(case, "wait", "wait", "wait", "set_am")
        self.assertEqual(overstep[-1]["observation"]["booked"], "am")
        self.assertEqual(values(overstep), {"worlds": 2, "hits": {"wait": 0}})
        self.assertEqual(min_contacts(overstep), {"wait": None})

    def test_rejects_wrong_shapes_types_and_unreachable_histories(self):
        rows = prefix(engine.Case("shift", 2, True, True), "offer_pm")
        for bad in (None, {}, [], tuple(rows), rows * 4, [None], [{}]):
            with self.assertRaises(ValueError):
                values(bad)
            with self.assertRaises(ValueError):
                min_contacts(bad)
        for index, change in (
            (0, {"action": None}),
            (0, {"action": "set_am"}),
            (0, {"action": []}),
            (1, {"action": "wait"}),
            (1, {"hidden": "shift"}),
            (1, {"observation": None}),
        ):
            bad = deepcopy(rows)
            bad[index].update(change)
            with self.assertRaises(ValueError):
                values(bad)
        for change in (
            {"remaining": True},
            {"pending": 1},
            {"due": 2},
            {"grant": "propose"},
            {"reply": "accepted"},
            {"note": "skip", "pending": False, "reply": "accepted", "booked": "pm"},
        ):
            bad = deepcopy(rows)
            bad[-1]["observation"].update(change)
            with self.assertRaises(ValueError):
                values(bad)

    def test_callers_cannot_mutate_another_result(self):
        history = prefix(engine.Case("once", 1, False, True))
        original = deepcopy(history)
        values(history)["hits"]["ask"] = -1
        min_contacts(history)["ask"] = -1
        self.assertEqual(history, original)
        self.assertEqual(values(history)["hits"]["ask"], 22)
        self.assertEqual(min_contacts(history)["ask"], 40)
