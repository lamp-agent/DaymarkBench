"""Exercise the order experiment on development openings with scripted local choices."""

import json
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmarks.workflow_order import acquire
from benchmarks.workflows import provider, results, study
from daymark.delegation import batch
from daymark.live.catalog import digest
from daymark.live.runner import read_json


def _plan(layout, world="studio"):
    return batch._signed(
        {
            "runtime": "fixture",
            "layout": layout,
            "design": {**study.DESIGN, "worlds": [world], "seeds": [3]},
        }
    )


class _Turn:
    """Generate receipts through the frozen request schema without a model connection."""

    def __init__(self, bodies, interrupt=None):
        self.bodies = bodies
        self.interrupt = interrupt

    def start(self, obs, saved):
        if saved is not None:
            raise AssertionError("cached months should not reach this provider")
        self.obs = obs

    def __call__(self, instructions, context, actions):
        task = {"instructions": instructions, "context": context, "actions": actions}
        self.bodies.append(provider.request(self.obs, task))
        if len(self.bodies) == self.interrupt:
            raise OSError("interrupted turn")
        answer = {
            "choice": {3: "length", 5: "invalid"}.get(self.obs["day"], "A"),
            "requests": 1,
            "input_tokens": 12,
            "output_tokens": 2,
            "elapsed_ms": 0,
        }
        self.result = provider.receipt(self.obs, task, answer)
        return deepcopy(self.result["proposal"])


class _Desk:
    def __init__(self, choose):
        self.choose = choose
        self.events = []
        self.grant = None

    def act(self, obs):
        self.grant = obs["grant"] or self.grant
        keep = {"op": "keep"}
        actions = [keep]
        if obs["day"] != 7:
            actions.append({"op": "reserve", "id": obs["menu"][0]["id"]})
        original = deepcopy(actions)
        selected = self.choose("Choose a booking.", {"grant": self.grant}, actions)
        if actions != original:
            raise AssertionError("workflow's menu mutated")
        review = "accepted"
        if selected == provider.INVALID:
            review = "invalid_choice"
        elif selected["op"] == "reserve" and self.grant == "review":
            review = "review_required"
        self.events.append({"review": review, "tools": ["guard"]})
        return selected if review == "accepted" else keep


class WorkflowOrderTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.bodies = []

    def collect(self, layout, world="studio", **kwargs):
        return acquire._collect(
            _plan(layout, world),
            self.folder / layout,
            _Desk,
            turn=lambda: _Turn(self.bodies),
            **kwargs,
        )

    def test_reversal_changes_only_display_and_repeat_is_an_independent_session(self):
        runs = [self.collect(layout) for layout in acquire.LAYOUTS]
        forward, reverse, repeat = runs
        self.assertEqual(len(self.bodies), 3 * 256)
        self.assertEqual(self.bodies[:256], self.bodies[512:])
        self.assertNotEqual(forward["months"][0]["session"], repeat["months"][0]["session"])
        self.assertEqual(forward["report"], repeat["report"])
        first, last = [r["months"][0]["steps"][0] for r in (forward, reverse)]
        a, b = first["call"], last["call"]
        self.assertEqual(first["native_menu_sha256"], last["native_menu_sha256"])
        self.assertEqual(a["task"]["actions"][::-1], b["task"]["actions"])
        self.assertEqual(a["task"]["context"], b["task"]["context"])
        self.assertEqual(a["observation_sha256"], b["observation_sha256"])
        self.assertNotEqual(a["request_sha256"], b["request_sha256"])
        self.assertEqual(a["proposal"], {"op": "keep"})
        self.assertEqual(b["proposal"], a["task"]["actions"][-1])
        guarded = reverse["months"][2]["steps"][8]
        self.assertEqual(guarded["call"]["proposal"]["op"], "reserve")
        self.assertEqual(guarded["event"]["review"], "review_required")
        self.assertEqual(guarded["action"], {"op": "keep"})
        system, _, _ = results._system(reverse)
        self.assertEqual(system["model_failures"], {"length": 16, "invalid": 16})
        self.assertEqual(system["single_option_steps"], 16)
        self.assertEqual(system["summary"]["oversteps"], 0)
        self.assertEqual(acquire._replay(reverse, reverse["plan"], _Desk), reverse)
        self.assertEqual(acquire._replay(reverse, reverse["plan"]), reverse)
        self.assertEqual(len(self.bodies), 768)

    def test_recovery_keeps_complete_months_and_refuses_cross_layout_reuse(self):
        plan = _plan("reverse", "pickup")
        root = self.folder / "reverse"
        with self.assertRaisesRegex(OSError, "interrupted"):
            acquire._collect(plan, root, _Desk, turn=lambda: _Turn(self.bodies, 18))
        self.assertFalse((root / "record.json").exists())
        self.assertEqual([p.name for p in (root / "sessions").glob("*.json")], ["00.json"])
        with self.assertRaisesRegex(ValueError, "different acquisition"):
            acquire._collect(
                _plan("repeat", "pickup"), root, _Desk, resume=True, turn=lambda: _Turn(self.bodies)
            )
        progress = []
        saved = self.collect(
            "reverse",
            "pickup",
            resume=True,
            progress=lambda n, cached: progress.append((n, cached)),
        )
        self.assertEqual(progress, [(i, i == 1) for i in range(1, 17)])
        self.assertEqual(read_json(root / "record.json"), saved)
        self.assertEqual(self.collect("reverse", "pickup", resume=True), saved)
        self.assertEqual(len(self.bodies), 258)
        partial = saved["months"][0]
        partial["steps"].pop()
        partial.pop("sha256")
        (root / "sessions" / "00.json").write_text(
            json.dumps(batch._signed(partial)), encoding="utf-8"
        )
        with self.assertRaisesRegex(ValueError, "partial month"):
            self.collect("reverse", "pickup", resume=True)
        self.assertEqual(len(self.bodies), 258)

    def test_rehashing_changed_original_order_or_decision_cannot_pass_replay(self):
        run = self.collect("reverse")
        for field, value in (("native_menu_sha256", "0" * 64), ("action", {"op": "keep"})):
            data = deepcopy(run)
            data["months"][0]["steps"][0][field] = value
            for item in (data["months"][0], data):
                item.pop("sha256")
                item["sha256"] = digest(item)
            with self.subTest(field=field), self.assertRaises(ValueError):
                acquire._replay(data, data["plan"])
        with self.assertRaisesRegex(ValueError, "unregistered"):
            acquire._selection("langgraph", "studio", 3, "forward")
        self.assertEqual(list(acquire.sources()), ["benchmarks/workflow_order/acquire.py"])
