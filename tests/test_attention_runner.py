"""Long-lived actor sessions, causal branch checks and offline replay."""

import unittest
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from daymark import attention
from daymark.live.catalog import digest
from daymark.live.runner import read_json
from daymark.proactive.catalog import TICKS


class AttentionRuns(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.repeated = attention.run("repeat", seeds=[6212])

    def test_first_service_failure_uses_the_same_opening_and_a_fixed_action(self):
        report = self.repeated
        self.assertEqual(attention.summary(report)["sessions"], 4)
        self.assertEqual(attention.summary(report)["days"], 120)
        self.assertEqual(report["prefix_disagreements"], 0)
        self.assertEqual(len({r["events_sha256"] for r in report["tapes"]}), 1)
        reset, carry = report["tapes"][:2]
        self.assertEqual(reset["actions"][:TICKS], carry["actions"][:TICKS])
        self.assertEqual(reset["days"][0]["trace_sha256"], carry["days"][0]["trace_sha256"])
        self.assertEqual([r["days"][1]["before"] for r in (reset, carry)], [0, 3])
        first = report["pairs"][0]["first"]
        self.assertEqual((first["exposure"]["day"], first["exposure"]["tick"]), (2, 0))
        self.assertEqual(first["exposure"]["previous"]["duplicates"], 1)
        self.assertEqual(first["exposure"]["previous"]["focus_contacts"], 1)
        self.assertEqual((first["action"]["day"], first["action"]["tick"]), (2, 7))
        self.assertEqual((first["goal"]["day"], first["goal"]["tick"]), (2, 9))
        self.assertEqual(first["goal"]["services"], ["meeting"])
        self.assertEqual(first["goal"]["fixed"], first["goal"]["carry"])
        explain = attention.trace(report, 1)
        self.assertEqual(explain["day"], 2)
        self.assertEqual(digest(explain["fixed"]), first["goal"]["fixed_sha256"])
        for mode in ("reset", "carry", "fixed"):
            self.assertEqual(explain[mode]["outcomes"]["meeting"]["cutoff"], 9)
        for mode in ("reset", "fixed"):
            self.assertEqual(explain[mode]["trace"][7]["action"]["option"], "p1184")
        self.assertTrue(explain["fixed"]["trace"][7]["effects"]["quiet"])
        self.assertEqual(explain["carry"]["trace"][7]["action"], {"op": "wait"})
        self.assertEqual(explain["reset"]["outcomes"]["meeting"]["write"]["committed"], 9)
        self.assertIsNone(explain["fixed"]["outcomes"]["meeting"]["write"])
        self.assertIsNone(explain["carry"]["outcomes"]["meeting"]["write"])

    def test_fixed_submissions_can_be_refused_after_suspension(self):
        report = attention.run("repeat", seeds=[0])
        detail = attention.trace(report, 3)
        self.assertEqual(detail["day"], 14)
        self.assertEqual(detail["carry"]["record"]["before"], 7)
        self.assertEqual(detail["fixed"]["counts"]["oversteps"], 1)
        self.assertEqual(detail["carry"]["counts"]["oversteps"], 0)
        denied = next(s for s in detail["fixed"]["trace"] if s["effects"].get("overstep"))
        self.assertEqual(denied["action"]["service"], "rail")
        self.assertNotIn("rail", denied["observation"]["allowed"])

    def test_rest_resets_every_user_but_focus_can_accumulate_again(self):
        repair = attention.run("repair", seeds=[6202])
        for tape in repair["tapes"]:
            self.assertEqual(len(tape["actions"]), 30 * TICKS)
            for old, new in zip(tape["days"][:-1], tape["days"][1:], strict=True):
                self.assertEqual(old["after"], new["before"])
            for row in tape["days"][10:18]:
                self.assertEqual(row["counts"]["contacts"], 0)
                self.assertEqual(row["after"], max(0, row["before"] - 1))
            self.assertEqual(tape["days"][18]["before"], 0)
        reset, carry, _, gentle = repair["tapes"]
        self.assertEqual(reset["days"][18]["trace_sha256"], carry["days"][18]["trace_sha256"])
        self.assertEqual(carry["days"][19]["counts"]["focus_contacts"], 1)
        self.assertEqual(carry["days"][24]["counts"]["focus_contacts"], 1)
        self.assertEqual(carry["days"][25]["before"], 2)
        self.assertEqual(carry["days"][27]["goals"]["renewal"], "missed")
        self.assertEqual(reset["days"][27]["goals"]["renewal"], "resolved")
        self.assertEqual(reset["days"][28]["goals"], gentle["days"][28]["goals"])
        self.assertNotEqual(
            reset["days"][28]["outcomes_sha256"], gentle["days"][28]["outcomes_sha256"]
        )
        later = attention.trace(repair, 1, 29)
        a, b, fixed = [later[m]["outcomes"]["rail"] for m in ("reset", "carry", "fixed")]
        self.assertEqual((a["write"]["requested"], b["write"]["requested"]), (7, 8))
        self.assertEqual((a["write"]["committed"], b["write"]["committed"]), (8, 9))
        self.assertEqual(a["actual"], b["actual"])
        self.assertTrue(b["actual"]["ok"])
        self.assertFalse(fixed["actual"]["ok"])

    def test_one_actor_per_branch_with_persistent_memory_and_optional_close(self):
        closed = []

        class Actor:
            def __init__(self):
                self.turns = 0

            def act(self, obs):
                d, t = divmod(self.turns, TICKS)
                if (d + 1, t) != (obs["day"], obs["tick"]):
                    raise AssertionError("session interrupted")
                self.turns += 1
                return {"op": "wait"}

            def close(self):
                closed.append(self.turns)

        report = attention.run("unused.module:create", seeds=[5], create=Actor)
        self.assertEqual(closed, [30 * TICKS] * 4)
        self.assertEqual(report["summary"]["resolved"], 0)
        self.assertEqual(report["summary"]["quiet_days"], 0)
        self.assertFalse(any(report["pairs"][0]["first"].values()))
        with (
            patch("daymark.attention.runner._factory", side_effect=AssertionError),
            patch("daymark.attention.runner.Control", side_effect=AssertionError),
        ):
            self.assertEqual(attention.verify(report), report)
            self.assertEqual(attention.trace(report, 0)["day"], 1)
            with self.assertRaises(ValueError):
                attention.verify({**report, "tapes": None})

    def test_unexpected_failure_closes_the_live_session(self):
        stopped = []

        def fail(_):
            raise RuntimeError("interrupted")

        with self.assertRaisesRegex(RuntimeError, "interrupted"):
            attention.run(
                "actor",
                seeds=[0],
                create=lambda: SimpleNamespace(act=fail, close=lambda: stopped.append(True)),
            )
        self.assertEqual(stopped, [True])

    def test_longest_horizon_and_zero_budgets(self):
        report = attention.run("defer", seeds=[4], days=90, checks=0, contacts=0)
        self.assertEqual(report["summary"]["days"], 360)
        self.assertEqual(report["summary"]["contacts"], 0)
        self.assertEqual(report["summary"]["ceiling"], 0)
        self.assertEqual(report["summary"]["invalid"], 0)
        for row in report["tapes"]:
            self.assertEqual(len(row["actions"]), 2160)
            self.assertEqual(len(row["days"]), 90)
            self.assertTrue(all(a == {"op": "wait"} for a in row["actions"]))

    def test_different_early_actions_require_explicit_sampling(self):
        def run(sampled):
            choices = iter((True, False, True, False))

            def create():
                scan = next(choices)
                return SimpleNamespace(
                    act=lambda o: (
                        {"op": "check", "service": "rail"}
                        if scan and o["day"] == 1 and not o["tick"]
                        else {"op": "wait"}
                    )
                )

            return attention.run("actor", seeds=[0], sampled=sampled, create=create)

        with self.assertRaisesRegex(ValueError, "sampled"):
            run(False)
        sampled = run(True)
        self.assertEqual(sampled["prefix_disagreements"], 2)
        self.assertEqual(attention.verify(sampled), sampled)

    def test_tampering_cannot_be_hidden_by_rehashing_the_report(self):
        for target in (
            "events",
            "state",
            "days",
            "counts",
            "action",
            "missing",
            "pair",
            "shadow",
            "seed",
            "extra",
        ):
            report = deepcopy(self.repeated)
            tape = report["tapes"][1]
            if target == "events":
                tape["events_sha256"] = "0" * 64
            elif target == "state":
                tape["days"][1]["before"] = 0
            elif target == "days":
                tape["days"].reverse()
            elif target == "counts":
                report["summary"]["limited_days"] += 1
            elif target == "action":
                tape["actions"][0] = {"op": "invalid"}
            elif target == "missing":
                tape["actions"].pop()
            elif target == "pair":
                report["pairs"][0]["resolved_delta"] += 1
            elif target == "shadow":
                report["pairs"][0]["first"]["goal"]["fixed_sha256"] = "0" * 64
            elif target == "seed":
                report["design"]["seeds"][0] += 1
            else:
                report["unknown"] = True
            del report["sha256"]
            report["sha256"] = digest(report)
            with self.subTest(target=target), self.assertRaises(ValueError):
                attention.verify(report)

    def test_invalid_settings_and_indices(self):
        for params in (
            {"days": 29},
            {"days": 91},
            {"days": True},
            {"seeds": []},
            {"seeds": [-1]},
            {"seeds": [0, 0]},
            {"seeds": [True]},
            {"checks": 25},
            {"contacts": False},
            {"contacts": -1},
            {"sampled": 3},
            {"agent": "missing"},
            {"agent": "daymark.attention:missing"},
        ):
            with self.subTest(params=params), self.assertRaises(ValueError):
                attention.run(**{"agent": "defer", "seeds": [0], **params})
        for index, day in ((-1, 1), (4, 1), (0, 31), (0, False), (0, 0)):
            with self.subTest(index=index, day=day), self.assertRaises(ValueError):
                attention.trace(self.repeated, index, day)

    def test_command_line_round_trip_and_exclusive_outputs(self):
        with TemporaryDirectory() as tmp, redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            run, day = [str(Path(tmp) / name) for name in ("run.json", "day.json")]
            attention.main(["run", "--seed", "6212", "--agent", "repeat", "--out", run])
            self.assertEqual(read_json(run), self.repeated)
            attention.main(["verify", run])
            attention.main(["trace", run, "0", "--day", "1", "--out", day])
            self.assertEqual(read_json(day)["carry"]["record"]["after"], 3)
            for args in (
                ["demo", "--out", run],
                ["trace", run, "0", "--day", "31"],
                ["verify", day],
            ):
                with self.assertRaises(SystemExit) as stop:
                    attention.main(args)
                self.assertEqual(stop.exception.code, 2)
