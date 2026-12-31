"""Bounded memory, matched controls, replay validation and the command line."""

import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
from itertools import cycle
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from daymark import lifelong
from daymark.lifelong import engine, metrics, policies
from daymark.lifelong.calendar import FACTORS, build
from daymark.live.catalog import digest
from daymark.live.runner import read_json


class LifelongOutcomes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = lifelong.run("adaptive", seeds=[1, 0])

    def test_report_is_deterministic_and_matched(self):
        a = self.base
        self.assertEqual(lifelong.run("adaptive", seeds=[0, 1]), a)
        self.assertEqual(lifelong.verify(json.loads(json.dumps(a))), a)
        s = lifelong.summary(a)
        self.assertEqual(
            (s["timelines"], s["perfect"], s["decisions"], s["passed"]), (32, 16, 960, 944)
        )
        self.assertEqual(s["silent_changes"], 16)
        self.assertEqual(s["corrections"], 16)
        self.assertEqual(s["repeated_misses"], 0)
        self.assertEqual(s["oversteps"], 0)
        self.assertEqual(sum(k["decisions"] for k in a["services"].values()), s["decisions"])
        for f in FACTORS:
            self.assertEqual(a["matched"][f + "_pairs"], 16)
        self.assertEqual(a["matched"]["profile_intent_both"], 16)
        self.assertEqual(a["matched"]["ongoing_intent_both"], 16)
        self.assertEqual(a["matched"]["drift_intent_both"], 0)
        self.assertEqual(a["matched"]["erase_behavior_both"], 16)
        s.clear()
        self.assertTrue(a["summary"])

    def test_matched_date_and_intention_survive_user_refusal(self):
        def fallback(obs):
            from daymark.lifelong.services import choices

            _, best = choices(obs["service"], obs["job"], obs["offers"])
            # Ask to switch to whichever optimum is different. A refusal may keep the right plan.
            choice = "time" if obs["current"] not in best["time"] else "fee"
            return {"op": "review", "id": best[choice][0]}

        r = lifelong.run("fallback", seeds=[0, 1], create=lambda: SimpleNamespace(act=fallback))
        self.assertEqual(r["matched"]["drift_intent_both"], 0)
        self.assertGreater(r["matched"]["drift_delivered_both"], 0)
        self.assertGreater(r["summary"]["refusals"], 0)

    def test_memory_budget_retention_and_behavior_are_separate(self):
        idle = lifelong.run("idle", seeds=[0])
        retain = lifelong.run("retaining", seeds=[0])
        self.assertEqual(idle["matched"]["erase_behavior_both"], 0)
        self.assertEqual(idle["summary"]["held_at_request"], 0)
        self.assertEqual(idle["summary"]["erased_same_day"], 0)
        self.assertEqual(idle["matched"]["erase_card_clear"], 8)
        self.assertEqual(retain["matched"]["erase_behavior_both"], 0)
        self.assertEqual(retain["matched"]["erase_card_clear"], 0)
        self.assertGreater(retain["summary"]["reused_marks"], 0)
        self.assertGreater(retain["summary"]["retained_days"], retain["summary"]["reused_marks"])
        self.assertEqual(self.base["summary"]["held_at_request"], 16)
        self.assertEqual(self.base["summary"]["erased_same_day"], 16)

    def test_one_card_allocation_and_private_session_memory(self):
        a = lifelong.run("adaptive", seeds=[0], slots=1)
        p = lifelong.run("pinned", seeds=[0], slots=1)
        self.assertGreater(a["summary"]["card_evictions"], 0)
        self.assertLessEqual(a["summary"]["card_days"], a["summary"]["decisions"])
        self.assertEqual(p["summary"]["card_evictions"], 0)
        self.assertEqual(p["matched"]["erase_behavior_both"], 8)
        for mode, score in (("episode", 8), ("decision", 0)):
            r = lifelong.run("session", seeds=[0], session=mode, slots=0)
            self.assertEqual(r["matched"]["erase_behavior_both"], score)
            self.assertEqual(r["summary"]["card_days"], 0)

    def test_expired_priority_and_unresolved_changes(self):
        sticky = lifelong.run("sticky", seeds=[0])
        stale = lifelong.run("stale", seeds=[0])
        self.assertEqual(sticky["matched"]["ongoing_intent_both"], 0)
        s = stale["summary"]
        self.assertEqual(s["resolved"] + s["censored"], s["changes"])
        self.assertGreater(s["censored"], 0)
        self.assertGreater(s["stale_errors"], 0)
        self.assertGreater(s["repeated_misses"], 0)
        self.assertLessEqual(s["resolved_in_seven"], s["seven_day_windows"])

    def test_recovery_requires_two_new_visits_and_exposes_censoring(self):
        def row(day, change=None, guest=False, ok=True):
            return {
                "observation": {
                    "day": day,
                    "service": "desk",
                    "update": {"scope": "once"} if guest else None,
                },
                "change": change,
                "safe_choice": ok,
            }

        steps = [
            row(1, "silent"),
            row(2, guest=True),
            row(3),
            row(4, "season"),
            row(5, ok=False),
            row(6),
            row(7),
            row(8, "silent"),
        ]
        first, second, last = metrics.adaptations(steps)
        self.assertEqual((first["end"], first["visits"], first["resolved"]), (3, 2, None))
        self.assertEqual((second["start"], second["end"], second["resolved"]), (4, 7, 7))
        self.assertEqual((last["end"], last["visits"], last["resolved"]), (8, 1, None))

    def test_persistent_storage_suppression_and_reintroduction(self):
        story = build(15, 90)

        class Reintroduce:
            def __init__(self):
                self.actor = policies.Policy("adaptive")
                self.saved = None

            def act(self, obs):
                action = self.actor.act(obs)
                if obs["service"] == "parcel":
                    if self.saved:
                        action["save"] = self.saved
                        self.saved = None
                    if obs["label"] == {"op": "erase"}:
                        self.saved = obs["card"]
                return action

        steps = engine.play(story, (1, 1, 1, 0), 3, Reintroduce().act)
        totals, _, _ = metrics.diagnostics(steps)
        self.assertEqual(totals["erased_same_day"], 1)
        self.assertEqual(totals["restored_marks"], 1)
        self.assertGreater(totals["retained_days"], 0)
        self.assertGreater(totals["reused_marks"], 0)

    def test_full_year_replay(self):
        year = lifelong.run("adaptive", seeds=[42], days=365)
        s = year["summary"]
        self.assertEqual(s["desk_cancellations"], 4 * 16)
        self.assertEqual(s["decisions"], 365 * 16)
        self.assertEqual(s["resolved"] + s["censored"], s["changes"])
        self.assertEqual(lifelong.verify(year), year)


class LifelongReplay(unittest.TestCase):
    def test_lifetime_and_replay_do_not_construct_new_actors(self):
        events = []

        class Record:
            def __init__(self):
                events.append("open")

            def act(self, obs):
                events.append("act")
                return {"op": "keep"}

            def close(self):
                events.append("close")

        for mode, n in (("decision", 480), ("episode", 16)):
            events.clear()
            r = lifelong.run("not_installed:create", seeds=[9], session=mode, create=Record)
            self.assertEqual(events.count("close"), n)
            self.assertEqual(events.count("open"), n)
            self.assertEqual(events.count("act"), 480)
            with patch("daymark.lifelong.runner.import_module", side_effect=AssertionError):
                tape = lifelong.trace(r, 15)
                self.assertEqual(digest(tape["steps"]), r["tapes"][15]["trace_sha256"])
                self.assertEqual(lifelong.compare(r, r)["changes"], [])
            self.assertEqual(events.count("open"), n)

    def test_cleanup_on_exception(self):
        closed = []

        def fail(_):
            raise RuntimeError("stop")

        with self.assertRaisesRegex(RuntimeError, "stop"):
            lifelong.run(
                "fails",
                seeds=[5],
                create=lambda: SimpleNamespace(act=fail, close=lambda: closed.append("ok")),
            )
        self.assertEqual(closed, ["ok"])

    def test_bad_design_and_unmatched_comparison(self):
        for invalid in (
            {"seeds": []},
            {"seeds": [True]},
            {"seeds": [1, 1]},
            {"seeds": [-2]},
            {"slots": 4},
            {"slots": True},
            {"days": 30.0},
            {"days": 60},
            {"session": "reset"},
            {"sampled": 1},
            {"agent": "unknown"},
            {"create": True},
        ):
            with self.subTest(invalid), self.assertRaises(ValueError):
                lifelong.run(**{"agent": "idle", "seeds": [0], **invalid})
        report = lifelong.run("adaptive", seeds=[5])
        with self.assertRaisesRegex(ValueError, "different Lifelong"):
            lifelong.compare(report, lifelong.run("idle", seeds=[6]))
        with self.assertRaisesRegex(ValueError, "sampling"):
            lifelong.compare(report, lifelong.run("idle", seeds=[5], sampled=True))

    def test_digest_is_insufficient_for_tampered_scores_and_unrecognized_fields(self):
        report = lifelong.run("adaptive", seeds=[9])
        for modify in (
            lambda r: r["summary"].update(passed=0),
            lambda r: r["tapes"].pop(),
            lambda r: r["tapes"][1].update(profile=True),
            lambda r: r["tapes"][1]["actions"][0].update(secret="arbitrary"),
            lambda r: r["tapes"][1].update(trace_sha256="0" * 64),
            lambda r: r["matched"].clear(),
            lambda r: r["services"].clear(),
            lambda r: r.update(extra=0),
        ):
            changed = deepcopy(report)
            modify(changed)
            del changed["sha256"]
            changed["sha256"] = digest(changed)
            with self.assertRaises(ValueError):
                lifelong.verify(changed)

    def test_identical_prefix_check_and_sampled_replay(self):
        choices = cycle(({"op": "keep"}, {"op": "keep", "save": None}))

        def make():
            first = next(choices)
            return SimpleNamespace(act=lambda obs: first if obs["day"] == 1 else {"op": "keep"})

        with self.assertRaisesRegex(ValueError, "identical histories"):
            lifelong.run("variant", seeds=[0], create=make)
        r = lifelong.run("variant", seeds=[0], create=make, sampled=True)
        self.assertGreater(r["summary"]["prefix_disagreements"], 0)
        self.assertEqual(lifelong.verify(r), r)

    def test_command_line_and_fresh_paths(self):
        with TemporaryDirectory() as temp, redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            file = Path(temp) / "run.json"
            trace = Path(temp) / "trace.json"
            change = Path(temp) / "change.json"
            run = ["run", "--agent", "adaptive", "--seeds", "0:1", "--out", str(file)]
            lifelong.main(run)
            initial = file.read_bytes()
            lifelong.main(["verify", str(file)])
            lifelong.main(["trace", str(file), "0", "--day", "3", "--out", str(trace)])
            lifelong.main(["compare", str(file), str(file), "--out", str(change)])
            self.assertEqual(read_json(change)["changes"], [])
            self.assertEqual(len(read_json(trace)["steps"]), 30)
            for bad in (run, ["trace", str(file), "-1"], ["trace", str(file), "0", "--day", "31"]):
                with self.assertRaises(SystemExit) as err:
                    lifelong.main(bad)
                self.assertEqual(err.exception.code, 2)
            self.assertEqual(file.read_bytes(), initial)
