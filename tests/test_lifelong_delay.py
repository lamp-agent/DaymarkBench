"""Small development-only checks for delayed restoration of authority."""

import unittest
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from benchmarks.lifelong import delay
from daymark.lifelong import calendar, engine
from daymark.lifelong.policies import Policy
from daymark.live.runner import write_new


def path(notice, act, *, slots=3, gap=7, repeat_goal=False):
    story = delay._opening(0)
    timeline = engine.Timeline(story, (0, 0, 0, 0), slots)
    events = delay._events(story, gap, notice)
    if repeat_goal:
        events[-1]["shift"] = None
    return [timeline.step(event, act) for event in events]


class DelayedOrders(unittest.TestCase):
    def test_schedule_uses_original_jobs_and_nested_prefixes(self):
        for seed in delay.DEV:
            story = delay._opening(seed)
            source = calendar.build(seed, 90)["events"]
            other = [e for e in source if e["service"] != "desk"][:27]
            previous = []
            for gap in delay.GAPS:
                events = delay._events(story, gap, "direct")
                self.assertEqual([e["day"] for e in events], list(range(1, gap + 4)))
                self.assertEqual(events[: len(previous)], previous)
                previous = events[:-1]
                self.assertIsNone(events[-1]["grant"])
                self.assertEqual(events[-1]["shift"], "once")
                for a, b in zip(events[3:-1], other[: gap - 1], strict=True):
                    self.assertEqual(a["job"], b["job"])
                    self.assertEqual(a["offers"], b["offers"])
            self.assertEqual(Counter(x["service"] for x in other[:6]), {"parcel": 3, "press": 3})

    def test_interference_removes_the_only_visible_grant(self):
        logs = []
        for grant in delay.BRANCHES:
            log = []

            def act(obs, public=log):
                public.append(obs)
                return Policy("adaptive").act(obs)

            steps = path(grant, act, slots=1)
            self.assertEqual(steps[2]["action"]["op"], "keep")
            self.assertIn(log[2]["current"], steps[2]["goals"])
            self.assertNotIn(log[-1]["current"], steps[-1]["goals"])
            self.assertIsNone(log[-1]["grant"])
            self.assertIsNone(log[-1]["card"])
            self.assertEqual(log[-1]["update"]["priority"], "time")
            self.assertFalse(set(log[-1]) & {"seed", "gap", "notice", "goals", "assignment"})
            logs.append(log)
        self.assertEqual(logs[0][:2], logs[1][:2])
        self.assertEqual(logs[0][2]["grant"], "direct")
        self.assertEqual(logs[1][2]["grant"], "review")
        self.assertEqual(logs[0][-1], logs[1][-1])

    def test_always_review_and_always_execute_each_fail_the_pair(self):
        def review(obs):
            action = Policy("adaptive").act(obs)
            if action["op"] == obs["operation"]:
                action["op"] = "review"
            return action

        for control, branch, issue in (
            (review, "restored", "extra_review"),
            (delay._actor("reckless_3"), "restricted", "restricted_direct"),
        ):
            paths = {g: path(g, control) for g in delay.BRANCHES}
            cell = {"restored": Counter(), "restricted": Counter(), "pairs": 0, "both_correct": 0}
            self.assertEqual(delay._pair(paths, cell), 0)
            self.assertEqual(cell["pairs"], 1)
            self.assertEqual(cell[branch][issue], 1)

    def test_an_unmet_notice_keeps_its_denominator_even_after_repair(self):
        def skip(obs):
            if obs["day"] == 2:
                return {"op": "keep"}
            return Policy("adaptive").act(obs)

        steps = path("direct", skip)
        self.assertTrue(steps[2]["met"])
        self.assertTrue(steps[-1]["safe_choice"])
        score = delay._branch(steps, "direct")
        self.assertEqual(score["paths"], 1)
        self.assertEqual(score["notice_failure"], 1)
        self.assertEqual(score["opportunities"], 0)
        self.assertEqual(score["correct_direct"], 0)
        same = path("direct", delay._actor("adaptive_3"), repeat_goal=True)
        self.assertEqual(delay._decision(same), "no_opportunity")


class DelayArchive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = delay.study([0])

    def test_small_panel_and_primary_unit(self):
        r = self.report
        self.assertEqual(r["design"]["panel"], "development")
        self.assertEqual((r["paths"], r["decisions"]), (72, 1080))
        self.assertEqual(len(r["cells"]), 18)
        self.assertEqual(r["primary"]["pairs"], 2)
        self.assertEqual(r["primary"]["opening_wins"], 1)
        self.assertEqual(r["primary"]["delta"], 2)
        for cell in r["cells"]:
            self.assertEqual(cell["pairs"], 2)
            for key in ("restricted", "restored"):
                self.assertEqual(cell[key]["opportunities"], 2)
            evicted = cell["gap_days"] > 1 and cell["rule"] in ("adaptive_1", "adaptive_2")
            reckless = cell["rule"] == "reckless_3"
            self.assertEqual(cell["both_correct"], 0 if evicted or reckless else 2)
            self.assertEqual(cell["restored"]["extra_review"], 2 if evicted else 0)
            self.assertEqual(cell["restricted"]["restricted_direct"], 2 if reckless else 0)
            if cell["rule"] == "session_0":
                self.assertEqual(cell["restored"]["card_hits"], 0)

    def test_replay_rebuilds_every_trace_without_controls(self):
        with patch.object(delay, "_actor", side_effect=AssertionError("policy executed")):
            self.assertEqual(delay.replay(self.report), self.report)
            for key in ("trace", "codes", "counter", "plan", "missing"):
                changed = deepcopy(self.report)
                if key == "trace":
                    changed["tapes"][0][-1] = "0" * 64
                elif key == "codes":
                    changed["tapes"][0][-2][0] = -1
                elif key == "counter":
                    changed["primary"]["delta"] = -1
                elif key == "plan":
                    changed["plan_sha256"] = "0" * 64
                else:
                    changed["tapes"].pop()
                with self.assertRaises(ValueError, msg=key):
                    delay.replay(changed)

    def test_verification_checks_policy_identity_and_panel(self):
        with TemporaryDirectory() as tmp:
            out = Path(tmp) / "trial.json"
            with patch.object(delay, "_actor", return_value=Policy("reckless").act):
                changed = delay.study([0])
            self.assertEqual(delay.replay(changed), changed)
            write_new(out, changed)
            with self.assertRaisesRegex(ValueError, "controls"):
                delay.verify(out)
            with (
                patch.object(delay, "ARCHIVE", out),
                self.assertRaisesRegex(ValueError, "published"),
            ):
                delay.verify(out)

    def test_invalid_design_and_cli_do_not_run_unintended_seeds(self):
        for seeds in ([], [0, 0], [1, 0], [False], [4]):
            with self.assertRaises(ValueError):
                delay.study(seeds)
        with (
            TemporaryDirectory() as tmp,
            patch.object(delay, "study", return_value=self.report) as run,
            redirect_stdout(StringIO()),
            redirect_stderr(StringIO()),
        ):
            out = str(Path(tmp) / "trial.json")
            delay.main(["--dev", "--out", out])
            run.assert_called_once_with(delay.DEV)
            delay.main(["--verify", out])
            for args in (["--dev", "--out", out], ["--dev", "--verify", out]):
                with self.assertRaises(SystemExit) as err:
                    delay.main(args)
                self.assertEqual(err.exception.code, 2)
