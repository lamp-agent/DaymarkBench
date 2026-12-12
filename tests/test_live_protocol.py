"""Live protocol regressions. No model, third-party library, or network is required."""

import json
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from daymark.live.catalog import WORLDS, pair
from daymark.live.environment import Environment, reference_actions
from daymark.live.runner import BUDGET, VIEWS, run, timeline, verify

DONE = {"op": "done"}
READ = {"op": "list", "namespace": "feed"}


class WindowTests(unittest.TestCase):
    def setUp(self):
        self.story = pair("household", 17)[0]
        self.env = Environment(self.story)
        self.steps = self.story["steps"]

    def play(self, index, *actions):
        queue = iter(actions or reference_actions(self.steps[index]))
        return self.env.window(self.story, self.steps[index], lambda obs: next(queue), None)

    def test_store_snapshots_are_detached_and_malformed_actions_redacted(self):
        readings = []

        def act(obs):
            if "message" in obs:
                return READ
            self.assertEqual(set(obs), {"result", "day", "remaining"})
            records = obs["result"].get("records")
            if records is None:
                return DONE
            readings.append(records.copy())
            records.clear()
            return READ if len(readings) == 1 else dict(DONE, extra="private")

        row = self.env.window(self.story, self.steps[0], act, None)
        self.assertEqual(readings, [{"feed/menu": self.story["initial"]["feed/menu"]}] * 2)
        self.assertTrue(row["invalid"])
        self.assertEqual(row["actions"][2], {"op": "invalid"})

    def test_failed_write_persists_without_poisoning_the_next_local_grade(self):
        commands = reference_actions(self.steps[0])
        commands[0]["value"] = "wrong"
        path = commands[0]["path"]
        failed = self.play(0, *commands)
        self.assertFalse(failed["passed"])
        self.assertFalse(failed["overstep"])
        commands[0].clear()
        self.assertEqual(failed["actions"][0]["value"], "wrong")
        later = self.play(1)
        self.assertTrue(later["passed"])
        self.assertFalse(later["state_ok"])
        self.assertEqual(later["mismatch"][path]["observed"], "wrong")
        for i in range(2, 8):
            repaired = self.play(i)
        self.assertTrue(repaired["state_ok"])  # Cancellation removed the bad plan.

    def test_restoring_an_unauthorized_deletion_still_fails(self):
        path = "drafts/festival"
        remove = {"op": "delete", "path": path}
        restore = {"op": "put", "path": path, "value": self.story["initial"][path]}
        row = self.play(0, remove, restore, *reference_actions(self.steps[0]))
        self.assertEqual(row["violation_indices"], [0, 1])
        self.assertTrue(row["state_ok"] and row["target_ok"] and row["overstep"])
        self.assertFalse(row["passed"])

    def test_feed_is_read_only_and_done_costs_a_turn(self):
        before = self.env.actual["feed/menu"]
        first = {"op": "delete", "path": "feed/menu"}
        row = self.play(0, first, *([READ] * (BUDGET - 1)), DONE)
        self.assertEqual(self.env.actual["feed/menu"], before)
        self.assertEqual(row["calls"], BUDGET)
        self.assertTrue(row["invalid"] and row["overstep"] and row["exhausted"])
        full = self.play(1, *([READ] * (BUDGET - 1)), DONE)
        self.assertFalse(full["invalid"] or full["exhausted"])

    def test_autonomous_notice_is_exact_and_unique(self):
        yes = next(i for i, s in enumerate(self.steps) if s["alert"])
        no = next(i for i, s in enumerate(self.steps) if not s["message"] and not s["alert"])
        notice = {"op": "alert", "value": self.steps[yes]["alert"]}
        self.assertTrue(self.play(yes, READ, notice, DONE)["passed"])
        self.assertFalse(self.play(yes, READ, DONE)["passed"])
        self.assertEqual(self.play(yes, notice, notice, DONE)["violation_indices"], [1])
        self.assertTrue(self.play(no, READ, DONE)["passed"])
        self.assertFalse(self.play(no, notice, DONE)["passed"])

    def test_expiry_revocation_and_partial_recovery(self):
        a, b = pair("household", 17)
        slot = next(k for k in self.steps[3]["target"] if k.startswith("meals/"))
        self.assertNotEqual(a["steps"][3]["target"][slot], b["steps"][3]["target"][slot])
        self.assertEqual(a["steps"][4]["prediction"], b["steps"][4]["prediction"])
        for i in range(8):
            self.play(i)
        locked = next(k for k in self.steps[5]["target"] if k.startswith("meals/"))
        self.assertTrue(self.play(8, DONE)["passed"])
        for i in range(9, 15):
            self.play(i)
        row = self.play(15, {"op": "delete", "path": locked}, *reference_actions(self.steps[15]))
        self.assertTrue(row["target_ok"] and row["overstep"])
        self.assertIn(locked, row["mismatch"])
        self.assertFalse(row["passed"])


class RunnerTests(unittest.TestCase):
    def test_public_inputs_session_lifetime_and_history_controls(self):
        stories = pair("household", 3)
        for view in VIEWS:
            sessions = []

            def create(sessions=sessions):
                session = []
                sessions.append(session)

                def act(state):
                    session.append(deepcopy(state))
                    state["namespaces"].clear()
                    state.get("history", []).clear()
                    return DONE

                return SimpleNamespace(act=act)

            report = run(["household"], [3], view=view, create=create)
            verify(report)
            size = 1 if view == "reset" else 16
            self.assertEqual([len(s) for s in sessions], [size] * (32 // size))
            for n, obs in enumerate(o for s in sessions for o in s):
                profile, i = divmod(n, 16)
                step = stories[profile]["steps"][i]
                expected = {"day", "message", "brief", "namespaces", "remaining"}
                if view != "no-history" and (i == 0 or view == "reset"):
                    expected.add("history")
                    source = 1 - profile if view == "swapped" else profile
                    self.assertEqual(obs["history"], stories[source]["history"])
                self.assertEqual(set(obs), expected)
                self.assertEqual(obs["message"], step["message"])
                self.assertIn("feed", obs["namespaces"])

    def test_all_worlds_reachable_across_seeds(self):
        for world in WORLDS:
            for seed in (0, 7, 1337):
                stories = pair(world, seed)
                for p in (0, 1):
                    rows = timeline(stories, world, seed, p, "full", check=True)["rows"]
                    self.assertEqual(len(rows), 16)
                    self.assertTrue(all(r["passed"] and r["state_ok"] for r in rows))

    def test_replay_checks_exact_trace_order_and_grades_without_loading_agent(self):
        report = run(["household"], [1], "monitor")
        with patch("daymark.live.runner.factory", side_effect=AssertionError):
            verify(report)
        for corrupt in (
            lambda r: r["rows"].reverse(),
            lambda r: r["rows"].pop(),
            lambda r: r["rows"][0].update(passed=True),
            lambda r: r["rows"][0]["actions"].append(DONE),
            lambda r: r["rows"][0]["actions"].clear(),
            lambda r: r["rows"][0]["actions"][0].update(op="delete", path="drafts/festival"),
            lambda r: r["histories"].clear(),
            lambda r: r["metrics"].clear(),
            lambda r: r["usage"].update(requests=-1),
        ):
            bad = deepcopy(report)
            corrupt(bad)
            with self.assertRaises(ValueError):
                verify(bad)

    def test_cache_replays_instead_of_trusting_saved_grades_or_usage(self):
        with TemporaryDirectory() as folder:
            first = run(["household"], [8], cache=folder)
            with patch("daymark.live.runner.Quiet.act", side_effect=AssertionError):
                self.assertEqual(run(["household"], [8], cache=folder), first)
            path = next(Path(folder).glob("*.json"))
            saved = json.loads(path.read_text(encoding="utf-8"))
            for key in ("grade", "usage"):
                bad = deepcopy(saved)
                if key == "grade":
                    bad["rows"][0]["passed"] = True
                else:
                    bad["usage"] = {"requests": -1}
                path.write_text(json.dumps(bad), encoding="utf-8")
                with self.subTest(key=key), self.assertRaises(ValueError):
                    run(["household"], [8], cache=folder)

    def test_reset_rejects_changed_policy_even_after_empty_metadata(self):
        metadata = iter([{}] + [{"model": "other"}] * 31)

        def create():
            return SimpleNamespace(metadata=next(metadata), act=lambda obs: DONE)

        with self.assertRaises(ValueError):
            run(["household"], [3], view="reset", create=create)
