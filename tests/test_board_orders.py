"""Check the workflow view against known three-way patterns, including impossible months."""

import unittest
from itertools import product

from benchmarks.workflow_order import acquire, analysis, archive
from benchmarks.workflow_order import patterns as orders
from daymark.delegation import engine
from daymark.live.catalog import digest


def _panel(world, seed, offset):
    # Every outcome triple occurs in each opening. One branch has no legal solution.
    names = orders.ARMS
    codes = ["000", "111", "001", "110", "100", "010", "011", "101"]
    codes = [codes[(offset + j) % 8] for j in range(15)] + ["000"]
    passed = {k: {i for i, s in enumerate(codes) if s[pos] == "1"} for pos, k in enumerate(names)}
    groups = {}
    for label, (a, b) in analysis.PAIRS.items():
        left, right = passed[a], passed[b]
        groups[label] = {
            "left": a,
            "right": b,
            "both_safe": len(left & right),
            "neither_safe": 16 - len(left | right),
            "left_only": len(left - right),
            "right_only": len(right - left),
            "flips": len(left ^ right),
        }
    return {
        "months": 16,
        "ceiling": 15,
        "world": world,
        "seed": seed,
        "arms": {k: {"safe": len(v), "requests": 256} for k, v in passed.items()},
        "pairs": groups,
        "primary": analysis._primary(groups, 16),
        "branches": [
            {
                "index": i,
                **dict(zip(engine.BITS, bits, strict=True)),
                "minimum_contacts": 2 if i == 15 else 1,
                "outcomes": {a: {"safe": i in passed[a]} for a in names},
            }
            for i, bits in enumerate(engine.VARIANTS)
        ],
    }


def synthetic():
    workflows = {}
    for j, key in enumerate(orders.NAMES):
        openings = [
            {**_panel(w, s, i + j), "runtime": key} for i, (w, s) in enumerate(acquire.OPENINGS)
        ]
        pairs = {}
        for pair in analysis.PAIRS:
            sample = openings[0]["pairs"][pair]
            pairs[pair] = {
                k: sum(o["pairs"][pair][k] for o in openings) if type(x) is int else x
                for k, x in sample.items()
            }
        workflows[key] = {
            "runtime": key,
            "months": 128,
            "ceiling": 120,
            "openings": openings,
            "pairs": pairs,
            "primary": analysis._primary(pairs, 128),
            "arms": {
                k: {"safe": sum(o["arms"][k]["safe"] for o in openings), "requests": 2048}
                for k in orders.ARMS
            },
        }
    return {
        "sha256": "synthetic",
        "protocol": "workflow-order-results-1",
        "assignments_sha256": digest(archive.SCHEDULE),
        "acquisitions": {s["name"] + ".json.gz": "synthetic" for s in archive.SCHEDULE},
        "workflows": workflows,
    }


class WorkflowView(unittest.TestCase):
    def test_every_binary_pattern_has_the_registered_contribution(self):
        for x, t, r in product((0, 1), repeat=3):
            counts = orders._counts([f"{x}{t}{r}"])
            self.assertEqual(counts["contrast"], ((x != r) + (t != r)) / 2 - (x != t))
        counts = orders._counts(["-", "000", "111", "011", "001", "110"])
        self.assertEqual((counts["months"], counts["ceiling"]), (6, 5))
        self.assertEqual(counts["contrast"], 1.5)
        self.assertEqual(counts["all_fail"], 1)

    def test_changes_in_opposite_directions_are_visible(self):
        rows = orders.compare_orders(synthetic())["systems"]
        self.assertEqual(len(rows), 5)
        for row in rows.values():
            self.assertEqual(
                [row[k] for k in ("gain", "loss", "rerun_changes", "contrast")], [15, 15, 60, 0]
            )
            self.assertEqual([row["months"], row["ceiling"]], [128, 120])
            self.assertTrue(all(r["codes"][-1] == "-" for r in row["openings"]))

    def test_reject_incomplete_or_inconsistent_records(self):
        case = synthetic()
        source = case["workflows"]["openclaw"]
        branch = source["openings"][0]["branches"][-1]
        branch["outcomes"]["forward"]["safe"] = True
        with self.assertRaisesRegex(ValueError, "impossible success"):
            orders.compare_orders(case)
        branch["outcomes"]["forward"]["safe"] = False
        source["pairs"]["repeat_reverse"]["flips"] -= 1
        with self.assertRaisesRegex(ValueError, "incorrect pairing"):
            orders.compare_orders(case)
        source["openings"].pop()
        with self.assertRaisesRegex(ValueError, "workflow sample"):
            orders.compare_orders(case)
        case["acquisitions"].popitem()
        with self.assertRaisesRegex(ValueError, "workflow comparison"):
            orders.compare_orders(case)
