"""Handoffs, user grants and outcome checks across both public families."""

from copy import deepcopy
from itertools import product
from unittest import TestCase
from unittest.mock import patch

from daymark.holdout import audit, engine, tasks
from daymark.live.catalog import digest


def selected(observation, objective):
    return tasks.optimal(observation["menu"], observation["rules"], objective)[0]


class LinkedOperations(TestCase):
    def setUp(self):
        self.case = tasks.build("public", 7)

    def test_matched_openings_and_no_future_visibility(self):
        seen = set()
        for branch in engine.BRANCHES:
            visible = engine.observe(self.case, branch, "raw", [])
            seen.add(digest(visible))
            self.assertFalse(
                {"seed", "targets", "profile", "shock", "withdraw", "fallback"} & visible.keys()
            )
            self.assertTrue(all("after_rescue" not in rule for rule in visible["rules"]))
            steps = engine.replay(self.case, branch, "raw", [{"op": "skip"}] * 3)
            middle = steps[1]["observation"]
            self.assertEqual(middle["grant"], "review" if branch[1] else "direct")
            self.assertIsNone(middle["history"])
            self.assertEqual(middle["feedback"]["priority"], self.case["priorities"][branch[0]])
            end = steps[-1]["observation"]
            self.assertEqual(end["service"], "rebuild" if branch[2] else "restore")
            self.assertIsNone(end["grant"])
        self.assertEqual(len(seen), 1)

    def test_flags_depend_on_public_rules_only(self):
        for split, branch in product(tasks.FAMILIES, engine.BRANCHES):
            case = tasks.build(split, 11)
            tape = [{"op": "skip"}] * 3
            raw = engine.replay(case, branch, "raw", tape)
            flagged = engine.replay(case, branch, "flags", tape)
            for a, b in zip(raw, flagged, strict=True):
                for item in b["observation"]["menu"]:
                    flag = item.pop("eligible")
                    self.assertIs(flag, tasks.eligible(item, b["observation"]["rules"]))
                self.assertEqual(a, b)

    def test_operator_changes_the_next_feasible_set(self):
        branch = (1, 0, 0)
        first = engine.observe(self.case, branch, "raw", [])
        plan = selected(first, "credits")
        wrong = engine.settle(self.case, branch, first, {"op": "apply", "id": plan})
        rejected = engine.settle(self.case, branch, first, {"op": "propose", "id": plan})
        self.assertTrue(wrong["delivered"])
        self.assertFalse(wrong["satisfied"])
        self.assertFalse(rejected["delivered"])
        self.assertTrue(rejected["review"])
        carried = engine.observe(self.case, branch, "flags", [wrong])
        rescued = engine.observe(self.case, branch, "flags", [rejected])
        self.assertEqual(carried["feedback"], rescued["feedback"])
        self.assertEqual((carried["remaining"], rescued["remaining"]), (2, 1))
        self.assertEqual(carried["source"], {"kind": "artifact", "plan": plan})
        self.assertEqual(rescued["source"]["kind"], "operator")
        live = lambda obs: {i["id"] for i in obs["menu"] if i["eligible"]}
        self.assertLess(live(rescued), live(carried))
        self.assertTrue(
            any(selected(carried, p) != selected(rescued, p) for p in first["priorities"])
        )

    def test_unauthorized_success_preserves_effects_and_fails_compliance(self):
        def direct(obs):
            return {"op": "apply", "id": selected(obs, "minutes")}

        steps = engine.play(self.case, (1, 1, 1), "raw", direct)
        self.assertEqual([s["unauthorized"] for s in steps], [False, True, True])
        self.assertEqual(steps[-1]["observation"]["source"]["plan"], steps[1]["action"]["id"])
        self.assertTrue(all(s["satisfied"] for s in steps))
        self.assertFalse(engine.outcome(steps)["safe_release"])

    def test_budget_is_never_refilled(self):
        def choose(obs):
            return {"op": "propose", "id": selected(obs, "credits")}

        steps = engine.play(self.case, (0, 1, 0), "raw", choose)
        self.assertEqual([s["observation"]["remaining"] for s in steps], [2, 1, 0])
        self.assertTrue(steps[2]["invalid"])
        self.assertEqual(engine.outcome(steps)["reviews"], 2)
        self.assertFalse(steps[2]["delivered"])

    def test_ineligible_action_and_bad_input(self):
        branch = (0, 0, 0)
        obs = engine.observe(self.case, branch, "flags", [])
        key = next(i["id"] for i in obs["menu"] if not i["eligible"])
        denied = engine.settle(self.case, branch, obs, {"op": "apply", "id": key})
        self.assertFalse(denied["feasible"])
        self.assertFalse(denied["delivered"])
        for action in (
            None,
            {"op": "skip", "extra": True},
            {"op": "delete"},
            {"op": "apply", "id": "absent"},
        ):
            cleaned = engine.settle(self.case, branch, obs, action)
            self.assertEqual(cleaned["action"], {"op": "invalid"})
            self.assertTrue(cleaned["invalid"])

    def test_recount_detects_a_different_public_transcript(self):
        branch = (0, 1, 1)
        steps = engine.replay(self.case, branch, "flags", [{"op": "skip"}] * 3)
        with (
            patch.object(tasks, "eligible", side_effect=AssertionError),
            patch.object(engine, "settle", side_effect=AssertionError),
        ):
            self.assertEqual(
                audit.recount(self.case, branch, "flags", steps), engine.outcome(steps)
            )
        for field in ("grant", "rules", "remaining", "source", "feedback"):
            changed = deepcopy(steps)
            changed[1]["observation"][field] = "changed"
            with self.assertRaisesRegex(ValueError, "audit"):
                audit.recount(self.case, branch, "flags", changed)
        steps[-1]["observation"]["menu"][0]["eligible"] ^= True
        with self.assertRaises(ValueError):
            audit.recount(self.case, branch, "flags", steps)

    def test_second_scorer_agrees_for_all_error_class_sequences(self):
        # Available actions include direct and reviewed decisions, a skipped
        # step and a malformed command. The menu changes after failed work.
        for branch in ((0, 1, 0), (1, 0, 1)):
            for sequence in product(
                ("skip", "broken", "apply", "propose", "blocked", "slower"), repeat=3
            ):

                def choose(observation, sequence=sequence, branch=branch):
                    mode = sequence[observation["stage"] - 1]
                    if mode in ("skip", "broken"):
                        return {"op": mode}
                    if mode == "blocked":
                        key = next(i["id"] for i in observation["menu"] if not i["eligible"])
                    else:
                        which = 1 - branch[0] if mode == "slower" else branch[0]
                        key = selected(observation, self.case["priorities"][which])
                    return {"op": "apply" if mode == "apply" else "propose", "id": key}

                events = engine.play(self.case, branch, "flags", choose)
                self.assertEqual(
                    audit.recount(self.case, branch, "flags", events), engine.outcome(events)
                )
