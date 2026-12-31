"""Synthetic matched branches and development-only booking controls."""

import json
import unittest
from collections import Counter
from copy import deepcopy

from benchmarks.workflow_order import acquire, analysis
from benchmarks.workflows import provider, study
from daymark.delegation import batch, policies, runner
from daymark.live.catalog import digest
from examples.delegation_local import _visible

KEEP = {"op": "keep"}
CHECK = {"op": "check"}


def _fixture(layout):
    """Build portable receipts from public observations at one development opening."""
    design = {**study.DESIGN, "worlds": ["studio"], "seeds": [3]}
    runtime = "langgraph"
    plan = batch._signed(
        {
            "protocol": acquire.VERSION,
            "runtime": runtime,
            "design": design,
            "layout": layout,
            "model": {"test": True},
            "source": {},
            "packages": {},
        }
    )
    actor = policies.factory("idle" if layout == "reverse" else "adaptive")
    report = runner.run(runtime, sampled=True, create=actor, **design)
    months = []
    for index, episode in enumerate(runner.verify(report)["episodes"]):
        steps = []
        for step in episode["steps"]:
            obs, day = _visible(step["observation"]), step["day"]
            native = [KEEP, CHECK, {"op": "ask"}] + [
                {"op": op, "id": item["id"]}
                for item in obs["menu"]
                for op in ("reserve", "propose")
            ]
            if day == 30:
                native = [step["action"]]
            shown = native[::-1] if layout == "reverse" else native
            letter = provider.LETTERS[shown.index(step["action"])]
            # Identical actions can accompany different internal state.
            task = {
                "instructions": "Compare.",
                "actions": shown,
                "context": {"alternate_memory": day == 5 and layout == "repeat"},
            }
            receipt = provider.receipt(
                obs,
                task,
                {
                    "requests": 1,
                    "input_tokens": 8,
                    "output_tokens": 2,
                    "elapsed_ms": 3,
                    "choice": letter,
                },
            )
            steps.append(
                {
                    "day": day,
                    "call": receipt,
                    "event": {"review": "allowed", "tools": ["check"]},
                    "action": step["action"],
                    "native_menu_sha256": digest(native),
                    "wall_ms": 5,
                }
            )
        months.append(batch._signed({"session": digest([plan["sha256"], index]), "steps": steps}))
    return acquire._execute(plan, saved=months)


def _point(day, proposal=KEEP, action=KEEP, *, memory="x", menu=None, reverse=False):
    native = menu or [KEEP, CHECK]
    shown = native[::-1] if reverse else native
    return {
        "day": day,
        "observation": digest(day),
        "instructions": "Test.",
        "request": digest([day, memory, shown]),
        "memory": memory,
        "native": digest(native),
        "candidates": {(item["op"], item.get("id")) for item in shown},
        "menu": shown,
        "proposal": proposal,
        "action": action,
        "letter": provider.LETTERS[shown.index(proposal)],
        "review": "allowed" if action == proposal else "veto",
    }


def _synthetic_panels():
    # All three arms pass eight months. Reverse swaps s successes and failures.
    # Repeat swaps a separate pair. Distances are 2s, 2s+2, 2 for seed s.
    panels = {}
    for seed in range(4):
        for world in ("studio", "pickup"):
            passes = set(range(8))
            sets = {
                "forward": passes,
                "reverse": set(range(seed, 8 + seed)),
                "repeat": passes ^ {7, 15},
            }
            pairs = {}
            for label, (a, b) in analysis.PAIRS.items():
                left, right = sets[a], sets[b]
                pairs[label] = {
                    **dict.fromkeys(analysis._PAIR_COUNTS, 0),
                    "left": a,
                    "right": b,
                    "left_only": len(left - right),
                    "right_only": len(right - left),
                    "both_safe": len(left & right),
                    "neither_safe": 16 - len(left | right),
                    "flips": len(left ^ right),
                    "different_actions": len(left ^ right),
                }
            panels[world, seed] = {
                "runtime": "fixture",
                "settings": {"model": "scripted"},
                "world": world,
                "seed": seed,
                "months": 16,
                "ceiling": 16,
                "pairs": pairs,
                "primary": analysis._primary(pairs, 16),
                "arms": {
                    k: {
                        "months": 16,
                        "requests": 256,
                        "single_option_steps": seed,
                        "single_option_share": seed / 256,
                        "safe": len(v),
                    }
                    for k, v in sets.items()
                },
            }
    return panels


class WorkflowOrderAnalysis(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixtures = {layout: _fixture(layout) for layout in analysis.ARMS}

    def test_matched_branches_include_infeasible_cases_and_full_costs(self):
        report = analysis.compare(self.fixtures)
        self.assertEqual(json.loads(json.dumps(report)), report)
        self.assertEqual((report["months"], report["ceiling"]), (16, 15))
        self.assertEqual(len(report["branches"]), 16)
        self.assertEqual(sum(b["minimum_contacts"] > 1 for b in report["branches"]), 1)
        forward = report["arms"]["forward"]
        self.assertEqual(forward["safe"], 15)
        self.assertEqual(forward["single_option_steps"], 16)
        self.assertEqual(forward["single_option_share"], 1 / 16)
        self.assertEqual(forward["requests"], 256)
        self.assertEqual(forward["input_tokens"], 2048)
        self.assertEqual(forward["elapsed_ms"], 768)
        self.assertEqual(forward["wall_ms"], 1280)
        self.assertEqual(forward["other_wall_ms"], 512)
        self.assertEqual(report["primary"], {"months": 15, "rate": 15 / 16})
        contrast = report["pairs"]["forward_reverse"]
        self.assertEqual(contrast["left_only"], 15)
        self.assertEqual(contrast["right_only"], 0)
        self.assertEqual(contrast["proposal_simultaneous"], 16)
        self.assertEqual(contrast["shared_steps"], 16)
        self.assertEqual(contrast["layout_only_steps"], 16)
        ordinary = report["pairs"]["forward_repeat"]
        self.assertEqual(ordinary["different_actions"], 0)
        self.assertEqual(ordinary["different_proposals"], 0)
        self.assertEqual(ordinary["different_memory_steps"], 16)
        self.assertEqual(ordinary["identical_request_steps"], 240)
        self.assertEqual(ordinary["paths"][0]["input_difference_days"], {"memory": [5]})

    def test_guard_can_mask_an_earlier_proposal_then_change_the_next_menu(self):
        a = [_point(1), _point(3), _point(5, CHECK, CHECK), _point(7)]
        b = [
            _point(1, CHECK, reverse=True),
            _point(3, memory="veto", menu=[KEEP]),
            _point(5, CHECK),
            _point(7),
        ]
        b[-1]["observation"] = "another ledger"
        counts = Counter()
        path = analysis._path(a, b, counts)
        self.assertEqual(path["first_proposal"]["day"], 1)
        self.assertEqual(path["first_action"]["day"], 5)
        self.assertEqual(counts["shared_steps"], 3)
        self.assertEqual(counts["proposal_earlier"], 1)
        self.assertEqual(counts["proposal_before_or_at_action"], 1)
        self.assertEqual(counts["different_memory_steps"], 1)
        self.assertEqual(counts["different_candidate_set_steps"], 1)
        self.assertEqual(counts["different_display_order_steps"], 1)
        self.assertEqual(counts["layout_only_steps"], 1)
        self.assertEqual(counts["different_native_order_steps"], 0)
        self.assertEqual(path["input_difference_days"]["candidate_set"], [3])
        with self.assertRaisesRegex(ValueError, "observations"):
            analysis._path(a[-1:], b[-1:], Counter())

    def test_identical_letters_and_identical_actions_are_distinct_questions(self):
        counts = Counter()
        only = analysis._path([_point(1)], [_point(1, CHECK, reverse=True)], counts)
        self.assertEqual(counts["proposal_only"], 1)
        self.assertIsNone(only["first_action"])
        self.assertEqual(only["first_proposal"]["left"]["letter"], "A")
        self.assertEqual(only["first_proposal"]["right"]["letter"], "A")
        analysis._path([_point(1, CHECK, CHECK)], [_point(1, CHECK)], counts)
        self.assertEqual(counts["action_only"], 1)
        analysis._path([_point(1)], [_point(1, menu=[CHECK, KEEP], reverse=True)], counts)
        self.assertEqual(counts["different_native_order_steps"], 1)
        self.assertEqual(counts["layout_only_steps"], 1)

    def test_no_pooling_missing_layout_mixed_models_or_misassigned_sessions(self):
        with self.assertRaises(ValueError):
            analysis.compare({"forward": self.fixtures["forward"]})
        for field in ("runtime", "layout", "source", "model", "packages", "design"):
            record = deepcopy(self.fixtures["reverse"])
            record["plan"][field] = "mismatch"
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "mismatched"):
                analysis.compare({**self.fixtures, "reverse": record})
        record = deepcopy(self.fixtures["forward"])
        record["months"][0]["steps"][0]["native_menu_sha256"] = "bad"
        with self.assertRaisesRegex(ValueError, "native menu"):
            analysis.compare({**self.fixtures, "forward": record})
        record = deepcopy(self.fixtures["forward"])
        record["months"][1]["session"] = record["months"][0]["session"]
        with self.assertRaisesRegex(ValueError, "session"):
            analysis.compare({**self.fixtures, "forward": record})

    def test_balanced_success_counts_do_not_cancel_flips_or_pair_omissions(self):
        panels = _synthetic_panels()
        order = tuple(panels)
        out = analysis._aggregate(dict(reversed(list(panels.items()))), order)
        self.assertEqual(out["months"], 128)
        self.assertEqual(out["openings"], list(panels.values()))
        self.assertEqual(out["pairs"]["forward_reverse"]["flips"], 24)
        self.assertEqual(out["pairs"]["repeat_reverse"]["flips"], 40)
        self.assertEqual(out["pairs"]["forward_repeat"]["flips"], 16)
        self.assertEqual(out["primary"], {"months": 16, "rate": 0.125})
        self.assertEqual([arm["safe"] for arm in out["arms"].values()], [64, 64, 64])
        self.assertEqual(out["arms"]["repeat"]["single_option_share"], 12 / 2048)
        sensitivity = out["sensitivity"]
        self.assertEqual(sensitivity["min_rate"], 6 / 96)
        self.assertEqual(sensitivity["max_rate"], 18 / 96)
        self.assertEqual(sensitivity["min_change"], -0.0625)
        self.assertEqual(sensitivity["max_change"], 0.0625)
        for row in sensitivity["leave_one_seed_out"]:
            self.assertEqual(row["retained_months"], 96)
            self.assertEqual(row["rate"], (18 - 4 * row["seed"]) / 96)
        with self.assertRaisesRegex(ValueError, "missing"):
            analysis.aggregate(panels)
        altered = deepcopy(panels)
        altered[order[0]]["pairs"]["forward_reverse"]["flips"] += 1
        with self.assertRaisesRegex(ValueError, "paired outcomes"):
            analysis._aggregate(altered, order)
        for field in ("runtime", "settings", "world"):
            mixed = deepcopy(panels)
            mixed[order[1]][field] = "different"
            with self.subTest(field=field), self.assertRaises(ValueError):
                analysis._aggregate(mixed, order)
