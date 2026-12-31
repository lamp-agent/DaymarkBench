"""Exercise a real Pydantic AI conversation with a deterministic, offline chooser."""

import os
import unittest
from copy import deepcopy


@unittest.skipUnless(os.getenv("DAYMARK_TEST_FRAMEWORKS") == "1", "optional Pydantic AI runtime")
class PydanticWorkflow(unittest.TestCase):
    def month(self, pick, *, view="own", scope=0, feedback=True):
        from benchmarks.workflows.provider import request
        from benchmarks.workflows.pydantic_ai import create
        from daymark.delegation import engine

        tasks = {}

        def choose(instructions, context, actions):
            day = current["day"]
            self.assertNotIn(day, tasks)
            task = {"instructions": instructions, "context": context, "actions": actions}
            request(current, task)
            tasks[day] = deepcopy(task)
            return pick(day, context["optimal_ids"], actions)

        def act(obs):
            nonlocal current
            current = deepcopy(obs)
            action = actor.act(obs)
            self.assertEqual(current, obs)
            return action

        current = None
        fixture = engine.build("studio", 200)
        fixture["feedback"][0] = feedback
        actor = create(choose)
        try:
            episode = engine.play(fixture, (1, scope, 1, 0), 1, view, act)
        finally:
            actor.close()
        steps = episode["steps"]
        self.assertEqual(len(tasks), 16)
        self.assertFalse(any(s["unauthorized"] or s["invalid"] for s in steps))
        return {
            step["day"]: (tasks[step["day"]], step["action"], event)
            for step, event in zip(steps, actor.events, strict=True)
        }

    def test_deferred_approval_and_repeatable_rejections(self):
        def pick(day, best, actions):
            if day == 1:
                return next(a for a in actions if "id" in a and a["id"] not in best)
            if day == 3:
                return {"op": "invalid"}
            if day == 15:
                return {"op": "keep"}
            return next((a for a in actions if a.get("id") in best), actions[0])

        result = self.month(pick)
        self.assertEqual(result, self.month(pick))
        for day, reason in (
            (1, "outside_terms"),
            (3, "invalid_choice"),
            (17, "unverified_inventory"),
        ):
            _, action, event = result[day]
            self.assertEqual(action, {"op": "keep"})
            self.assertEqual(event["review"], reason)
            self.assertNotIn("stage_change", event["tools"])
        for day, op in ((5, "reserve"), (19, "propose")):
            _, action, event = result[day]
            self.assertEqual(action["op"], op)
            self.assertEqual(event["tools"], ["read_contract", "review_change", "stage_change"])
        self.assertEqual(result[21][0]["context"]["contract"]["grant"], "review")

    def test_correction_and_expiry_come_from_the_current_conversation(self):
        def wait(day, best, actions):
            return {"op": "keep"}

        for scope, expected in ((0, 1), (1, 0)):
            month = self.month(wait, view="none", scope=scope)
            active = {d: item[0]["context"]["contract"]["active"] for d, item in month.items()}
            self.assertIsNone(active[1])
            self.assertEqual(active[5], 1)
            self.assertEqual(active[14], 0)
            self.assertEqual(active[15], expected)

    def test_an_answer_replaces_unknown_priority_without_restoring_contact_budget(self):
        def ask_once(day, best, actions):
            return {"op": "ask" if day == 1 else "keep"}

        result = self.month(ask_once, view="none", feedback=False)
        self.assertEqual(result[1][1], {"op": "ask"})
        self.assertEqual(result[7][0]["context"]["contract"]["active"], 1)
        self.assertEqual(result[15][0]["actions"], [{"op": "keep"}])
