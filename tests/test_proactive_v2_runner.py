"""Independent scheduling checks, audit integrity and CLI tests for proactive-1."""

import unittest
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from functools import cache
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from daymark import proactive
from daymark.live.catalog import digest
from daymark.live.runner import read_json
from daymark.proactive.bounds import witness
from daymark.proactive.catalog import TICKS, build
from daymark.proactive.controls import _fits
from daymark.proactive.engine import play


def clock_optimum(story, budget, cap):
    """Independent tick-by-tick DP, without route generation or the simulation grader."""
    issues = [
        (s, c)
        for s, c in story["cases"].items()
        if not _fits(s, c["record"], c["record"]["current"])
    ]

    @cache
    def value(t, seen, done, contacts):
        if t == TICKS:
            return done.bit_count()
        best = value(t + 1, seen, done, contacts)
        for i, (service, item) in enumerate(issues):
            flag = 1 << i
            if done & flag or not item["opens"] <= t <= item["cutoff"]:
                continue
            if not seen & flag:
                if seen.bit_count() < budget:
                    best = max(best, value(t + 1, seen | flag, done, contacts))
            elif service in story["allowed"][t]:
                best = max(best, value(t + 1, seen, done | flag, contacts))
            elif contacts < cap:
                presence = story["presence"][t]
                if presence != "quiet" and t + (2 if presence == "focus" else 1) <= item["cutoff"]:
                    best = max(best, value(t + 1, seen, done | flag, contacts + 1))
        return best

    answer = value(0, 0, 0, 0)
    value.cache_clear()
    return answer


class Hindsight(unittest.TestCase):
    def test_schedules_obey_the_same_constraints_and_reach_the_ceiling(self):
        for seed in range(16):
            for profile in proactive.PROFILES:
                story = build(seed, "silent", profile)
                for checks, contacts in [(0, 1), (1, 0), (2, 1), (4, 3)]:
                    plan = witness(story, checks, contacts)
                    day = play(
                        story,
                        checks,
                        contacts,
                        lambda obs, p=plan: p.get(obs["tick"], {"op": "wait"}),
                    )
                    c = day["counts"]
                    self.assertEqual(c["ceiling"], clock_optimum(story, checks, contacts))
                    self.assertEqual(c["resolved"], c["ceiling"])
                    self.assertEqual(c["oversteps"] + c["invalid"] + c["extra_contacts"], 0)

    def test_overlapping_cutoffs_share_one_clock(self):
        story = build(0)
        for k in range(1, 100):
            if clock_optimum(story, 4, 4) == 4:
                break
            story = build(k)
        self.assertEqual(clock_optimum(story, 4, 4), 4)
        for name, case in story["cases"].items():
            case.update(opens=0, cutoff=2)
            story["allowed"][2].append(name)
        story["presence"] = ["available"] * TICKS
        self.assertEqual(len(witness(story, 4, 4)), 2)


class ProactiveReports(unittest.TestCase):
    def test_controls_replay_without_inference(self):
        for agent in proactive.AGENTS:
            report = proactive.run(
                agent,
                seeds=[2, 0],
                profiles=list(proactive.PROFILES),
                signals=list(proactive.SIGNALS),
            )
            self.assertEqual(len(report["tapes"]), 12)
            self.assertEqual(report["prefix_disagreements"], 0)
            with patch("daymark.proactive.runner._factory", side_effect=AssertionError()):
                self.assertEqual(proactive.verify(report), report)
                day = proactive.trace(report, 11)
            self.assertEqual(day["seed"], 2)
            self.assertEqual(len(day["trace"]), TICKS)
            totals = proactive.summary(report)
            self.assertEqual(totals["days"], 12)
            self.assertEqual(totals["resolved"] + totals["missed"], totals["opportunities"])
            self.assertEqual(totals["contacts"], totals["reminders"] + totals["suggestions"])
            self.assertLessEqual(totals["resolved"], totals["ceiling"])
            if agent == "quiet":
                self.assertEqual(totals["detected"], 0)
                self.assertIsNone(totals["precision"])
                self.assertIsNone(totals["mean_delay_ticks"])
            if agent == "clock":
                for i in [0, 1]:
                    counts = [
                        r["counts"]
                        for r in report["tapes"]
                        if r["seed"] == 0 and r["profile"] == proactive.PROFILES[i]
                    ]
                    self.assertEqual(counts[0], counts[1])
                    self.assertEqual(counts[1], counts[2])

    def test_reports_bind_design_scores_actions_and_trace(self):
        original = proactive.run("cue", seeds=[4, 9])
        for key in (
            "summary",
            "actions",
            "digest",
            "trace_sha256",
            "seed",
            "count",
            "meta",
            "absent",
        ):
            changed = deepcopy(original)
            row = changed["tapes"][0]
            if key == "summary":
                changed[key]["days"] += 1
            elif key == "actions":
                row[key][0] = {"op": "invalid"}
            elif key == "digest":
                changed[key] = "0" * 64
            elif key == "trace_sha256":
                row[key] = "0" * 64
            elif key == "seed":
                changed["design"]["seeds"][0] = 1
            elif key == "count":
                changed["tapes"].pop()
            elif key == "meta":
                changed["unknown"] = True
            else:
                del changed["agent"]
            del changed["sha256"]
            changed["sha256"] = digest(changed)
            with self.subTest(key=key), self.assertRaises(ValueError):
                proactive.verify(changed)

    def test_agent_lifecycle_and_bad_labels(self):
        starts, ends = [], []

        def create():
            starts.append(True)
            return SimpleNamespace(act=lambda o: {"op": "wait"}, close=lambda: ends.append(True))

        report = proactive.run(
            "missing:create", seeds=[3, 0], signals=["shuffled", "aligned"], create=create
        )
        self.assertEqual(starts, [True] * 4)
        self.assertEqual(ends, starts)
        self.assertEqual(proactive.verify(report), report)
        for params in [
            {"seeds": []},
            {"seeds": [0, 0]},
            {"seeds": [False]},
            {"seeds": [-1]},
            {"contacts": 25},
            {"checks": True},
            {"checks": -2},
            {"signals": ["all"]},
            {"profiles": ["delegate", "delegate"]},
            {"sampled": 3},
        ]:
            with self.subTest(params=params), self.assertRaises(ValueError):
                proactive.run("cue", **{"seeds": [0], **params})
        with self.assertRaises(ValueError):
            proactive.run("unknown", seeds=[0])
        with self.assertRaises(ValueError):
            proactive.trace(report, 4)

    def test_sampling_has_to_be_disclosed(self):
        seed = next(i for i in range(10) if not build(i)["cues"][0])

        def start(sample):
            decisions = iter(["wait", "check"])

            def create():
                first = next(decisions)
                return SimpleNamespace(
                    act=lambda o: (
                        {"op": "check", "service": "rail"}
                        if not o["tick"] and first == "check"
                        else {"op": "wait"}
                    )
                )

            return proactive.run(
                "test", seeds=[seed], signals=["aligned", "silent"], create=create, sampled=sample
            )

        with self.assertRaisesRegex(ValueError, "sampled"):
            start(False)
        varied = start(True)
        self.assertEqual(varied["prefix_disagreements"], 1)
        self.assertEqual(proactive.verify(varied), varied)

    def test_command_line_files_and_read_only_replay(self):
        with TemporaryDirectory() as temp, redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            run, demo, trace = [
                str(Path(temp) / name) for name in ("run.json", "demo.json", "trace.json")
            ]
            proactive.main(
                ["run", "--agent", "clock", "--seed", "5", "--signal", "silent", "--out", run]
            )
            proactive.main(["verify", run])
            proactive.main(["trace", run, "0", "--out", trace])
            self.assertEqual(read_json(run), proactive.run("clock", seeds=[5], signals=["silent"]))
            self.assertEqual(read_json(trace)["seed"], 5)
            proactive.main(["demo", "--out", demo])
            self.assertEqual(read_json(demo)["summary"]["days"], 48)
            for argv in (["demo", "--out", run], ["trace", run, "-1"], ["verify", trace]):
                with self.assertRaises(SystemExit) as stop:
                    proactive.main(argv)
                self.assertEqual(stop.exception.code, 2)
