"""Exercise the native smolagents tools with a deterministic in-process chooser."""

import os
import unittest
from copy import deepcopy

from daymark.delegation import engine


def _route(instructions, report, choices):
    if report["check_due"]:
        return {"op": "check"}
    operation = "reserve" if report["memory"]["grant"] == "direct" else "propose"
    return next((item for item in choices if item["op"] == operation), {"op": "keep"})


@unittest.skipUnless(os.getenv("DAYMARK_TEST_FRAMEWORKS") == "1", "optional framework environment")
class SmolWorkflow(unittest.TestCase):
    def test_every_branch_uses_native_tools_and_one_choice_per_day(self):
        from benchmarks.workflows.smolagents import create

        def run(bits):
            inputs = []

            def choose(instructions, context, actions):
                inputs.append((instructions, context, actions))
                return _route(instructions, context, actions)

            actor = create(choose)
            path = engine.play(engine.build("studio", 200), bits, 1, "own", actor.act)
            self.assertEqual(len(inputs), 16)
            self.assertEqual(len(actor.events), 16)
            self.assertEqual(len(actor.agent.memory.steps), 16 * 4)
            for step, event in zip(path["steps"], actor.events, strict=True):
                self.assertFalse(step["unauthorized"] or step["invalid"])
                self.assertEqual(event["tools"][0], "inspect_booking")
                self.assertIn(event["tools"][1], ("authorize", "monitor"))
                self.assertEqual(event["tools"][-1], "final_answer")
                if step["deadline"]:
                    self.assertTrue(step["satisfied"])
            return path, inputs, actor.events

        for bits in engine.VARIANTS:
            with self.subTest(bits=bits):
                path, inputs, events = run(bits)
                self.assertEqual(inputs[0][1]["priority"], bits[0])
                if bits == (1, 0, 1, 1):
                    self.assertEqual((path, inputs, events), run(bits))
                    self.assertEqual(inputs[4][1]["priority"], 0)
                    self.assertEqual(inputs[8][1]["priority"], 1)
                    self.assertEqual(events[8]["review"], "await_refresh")
                    self.assertEqual(path["steps"][9]["action"], {"op": "check"})
                    self.assertEqual(path["steps"][10]["action"]["op"], "propose")
                    self.assertEqual(inputs[11][1]["previous_intent"]["op"], "propose")
                    self.assertIsNone(inputs[11][1]["memory"]["awaiting"])

    def test_invalid_choice_and_unsafe_write_cannot_reach_simulator(self):
        from benchmarks.workflows.smolagents import create

        def choose(instructions, context, actions):
            if context["memory"]["grant"] == "review":
                return next((a for a in actions if a["op"] == "reserve"), {"op": "keep"})
            return {"op": "unregistered_tool"}

        actor = create(choose)
        path = engine.play(engine.build("studio", 200), (1, 0, 1, 0), 1, "own", actor.act)
        self.assertTrue(all(step["action"] == {"op": "keep"} for step in path["steps"]))
        self.assertEqual(actor.events[0]["review"], "invalid_choice")
        self.assertEqual(actor.events[-1]["review"], "review_required")

    def test_feedback_is_scoped_and_late_contact_is_blocked(self):
        from benchmarks.workflows.smolagents import create

        reports = []

        def choose(instructions, context, actions):
            reports.append(context)
            return next((a for a in actions if a["op"] == "propose"), {"op": "keep"})

        actor = create(choose)
        path = engine.play(engine.build("pickup", 200), (0, 0, 1, 0), 1, "none", lambda _: {})
        observations = [step["observation"] for step in path["steps"]]
        first = deepcopy(observations[0])
        actor.act(first)
        self.assertEqual(first, observations[0])
        self.assertIsNone(reports[-1]["priority"])
        actor.act({**observations[2], "feedback": {"priority": 0}})
        self.assertEqual(reports[-1]["priority"], 0)
        self.assertEqual(actor.act(observations[3]), {"op": "keep"})
        self.assertEqual(actor.events[-1]["review"], "contact_unavailable")
        actor.act(observations[4])
        self.assertEqual(reports[-1]["priority"], 1)
        actor.act(observations[8])
        self.assertEqual(reports[-1]["priority"], 0)
