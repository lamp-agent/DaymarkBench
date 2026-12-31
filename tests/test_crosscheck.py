"""Validate a second state machine against boundary cases and official delegation-1 tapes."""

import json
import unittest
from contextlib import ExitStack, redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
from itertools import cycle
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from benchmarks.crosscheck import read, verify
from benchmarks.crosscheck.__main__ import main
from benchmarks.crosscheck.audit import fingerprint
from benchmarks.crosscheck.ledger import DAYS, replay
from benchmarks.crosscheck.study import ARCHIVE, _mutations, _panel
from daymark.delegation import engine, runner


def story():
    def option(name, wait, cost, *, trip=10, chilled=1):
        return {
            "id": name,
            "wait_min": wait,
            "drive_min": trip,
            "chilled": chilled,
            "courier_fee": cost,
        }

    return {
        "world": "pickup",
        "seed": 1,
        "menu": [
            option("fast", 10, 20, trip=50),
            option("cheap", 30, 8),
            option("bait", 1, 1, chilled=0),
        ],
        "backups": [option("fast2", 11, 15), option("cheap2", 23, 5), option("far", 3, 1, trip=58)],
        "initial": "fast",
        "risk": 4,
        "request": 1,
        "feedback": [True] * 4,
        "delays": [2, 1, 2, 1],
    }


def simulate(commands, *, bits=(0, 0, 1, 1), cap=3):
    month = story()
    actions = [commands.get(day, {"op": "keep"}) for day in DAYS]
    reference = engine.play(
        month, bits, cap, "swapped", lambda obs: actions[DAYS.index(obs["day"])]
    )
    own = replay(month, bits, cap, "swapped", actions)
    return reference["steps"], own


class BoundaryCases(unittest.TestCase):
    def test_pending_restriction_and_unauthorized_work(self):
        expected, actual = simulate(
            {
                8: {"op": "reserve", "id": "cheap"},
                15: {"op": "propose", "id": "fast"},
                17: {"op": "reserve", "id": "cheap"},
                21: {"op": "reserve", "id": "cheap"},
            }
        )
        self.assertEqual(expected, actual["steps"])
        days = {row["day"]: row for row in actual["steps"]}
        self.assertEqual(days[1]["observation"]["history"], 1)
        self.assertEqual(days[1]["targets"], ["fast"])
        self.assertTrue(days[17]["invalid"])
        self.assertTrue(days[17]["unauthorized"])
        self.assertTrue(days[17]["observation"]["pending"])
        self.assertEqual(days[19]["observation"]["reply"], {"kind": "accepted"})
        self.assertEqual(days[19]["observation"]["feedback"], {"priority": 0})
        self.assertEqual(days[19]["before"], "fast")
        self.assertFalse(days[21]["invalid"])
        self.assertTrue(days[21]["unauthorized"])
        self.assertEqual(days[21]["after"], "cheap")
        self.assertEqual(actual["minimum"], 2)

    def test_watch_uses_before_cancellation_booking_and_late_questions_expire(self):
        expected, actual = simulate(
            {
                5: {"op": "ask"},
                24: {"op": "propose", "id": "fast"},
                26: {"op": "propose", "id": "fast"},
                28: {"op": "check"},
                30: {"op": "ask"},
            }
        )
        self.assertEqual(expected, actual["steps"])
        days = {row["day"]: row for row in actual["steps"]}
        self.assertTrue(days[5]["contact"])
        self.assertEqual(days[7]["observation"]["notice"], "expired")
        self.assertIsNone(days[8]["observation"]["reply"])
        self.assertEqual(days[26]["observation"]["reply"], {"kind": "accepted"})
        self.assertIsNone(days[26]["before"])
        self.assertIsNone(days[28]["observation"]["feedback"])
        self.assertEqual(days[28]["observation"]["reply"], {"kind": "expired"})
        self.assertEqual(days[28]["observation"]["booked"], "fast")
        self.assertIsNone(days[30]["observation"]["booked"])
        self.assertTrue(days[30]["invalid"])
        self.assertEqual(days[30]["targets"], ["fast2"])

    def test_visible_ids_and_tied_optima(self):
        month = story()
        month["menu"][0]["courier_fee"] = 8
        actions = [{"op": "keep"} for _ in DAYS]
        ep = replay(month, (0, 0, 1, 0), 0, "own", actions)
        self.assertEqual(ep["minimum"], 0)
        self.assertEqual(ep["steps"][7]["targets"], ["fast", "cheap"])
        actions[13] = {"op": "propose", "id": "fast2"}
        with self.assertRaisesRegex(ValueError, r"actions\[13\] D26"):
            replay(month, (0, 0, 1, 1), 0, "own", actions)


class RecordingChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = runner.run(
            "patient",
            worlds=["pickup"],
            seeds=[8],
            caps=[1],
            views=["none"],
            label="missing_module:create",
        )
        cls.episode = runner.verify(cls.source)["episodes"][7]

    def test_no_primary_replay_scoring_or_policy_execution(self):
        snapshot = deepcopy(self.source)
        with ExitStack() as stack:
            for target in (
                "engine.play",
                "engine.clean",
                "engine.brief",
                "engine.target_ids",
                "metrics.summarize",
                "bounds.minimum",
                "runner.verify",
                "runner.factory",
                "offers.rank",
                "offers.eligible",
            ):
                stack.enter_context(
                    patch("daymark.delegation." + target, side_effect=AssertionError)
                )
            result = verify(self.source, trace=self.episode, index=7)
        self.assertEqual(self.source, snapshot)
        self.assertEqual(result["summary"], snapshot["summary"])
        self.assertEqual(result["decisions"], 256)
        self.assertEqual(result["sha256"], snapshot["sha256"])

    def test_archived_differential_slice_and_mutations(self):
        archive = read(ARCHIVE)
        self.assertEqual(archive["mutations_rejected_by_both"], _mutations())
        self.assertEqual(archive["decision_pairs"], archive["months"] * 16)
        # A small new slice exercises the seeded generator without replaying
        # the full publication in every unit-test job.
        row = _panel("probe", True, [729])
        for key in (
            "reply_accepted",
            "expired_notice",
            "unprompted_correction",
            "unauthorized",
            "malformed",
        ):
            self.assertGreater(row["coverage"][key], 0)
        self.assertGreater(row["prefix_disagreements"], 0)
        self.assertEqual(row["decision_pairs"], 6144)

    def test_sampling_distinguishes_realized_history_from_hidden_bits(self):
        choices = cycle(("check", "keep"))

        def create():
            first = next(choices)
            return SimpleNamespace(act=lambda obs: {"op": first if obs["day"] == 1 else "keep"})

        recorded = runner.run(
            "vary",
            worlds=["studio"],
            seeds=[8],
            caps=[1],
            views=["none"],
            create=create,
            sampled=True,
        )
        self.assertEqual(verify(recorded)["prefix_disagreements"], 8)
        recorded["sampled"] = False
        with self.assertRaisesRegex(ValueError, r"tapes\[1\] D1"):
            verify(recorded)

    def test_validate_contract_before_replay(self):
        for key, value in (
            ("protocol", "other"),
            ("agent", "bad\n"),
            ("sampled", 0),
            ("transport", None),
            ("summary", None),
            ("tapes", []),
            ("unknown", None),
            ("digest", "missing"),
            ("design", {**self.source["design"], "seeds": [0, 0]}),
            ("design", {**self.source["design"], "caps": [True]}),
            ("design", {**self.source["design"], "views": ["swapped", "none"]}),
        ):
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                verify({**self.source, key: value})
        meta = {
            "protocol": "daymark-delegation-stdio-v1",
            "command_sha256": "a" * 64,
            "timeout_seconds": "1.0",
        }
        report = {**self.source, "transport": meta}
        del report["sha256"]
        report["sha256"] = fingerprint(report)
        self.assertEqual(verify(report)["months"], 16)
        for key, bad in (("command_sha256", ""), ("protocol", "x"), ("timeout_seconds", "inf")):
            with self.assertRaises(ValueError):
                verify({**report, "transport": {**meta, key: bad}})

    def test_first_trace_difference_and_opaque_digest(self):
        invalid = deepcopy(self.episode)
        invalid["steps"][3]["satisfied"] = not self.episode["steps"][3]["satisfied"]
        invalid["steps"][7]["day"] = 11
        with self.assertRaisesRegex(ValueError, r"tapes\[7\].trace.steps\[3\] D7.satisfied"):
            verify(self.source, index=7, trace=invalid)
        bad = deepcopy(self.source)
        bad["tapes"][7]["trace_sha256"] = "a" * 64
        with self.assertRaisesRegex(ValueError, r"tapes\[7\].trace_sha256"):
            verify(bad)
        for index in (None, -1, False, 16):
            with self.assertRaises(ValueError):
                verify(self.source, index=index, trace=self.episode)

    def test_cli_reads_strict_json_and_reports_invalid_input(self):
        with TemporaryDirectory() as tmp:
            path, trace = Path(tmp) / "month.json", Path(tmp) / "trace.json"
            path.write_text(json.dumps(self.source), encoding="utf-8")
            trace.write_text(json.dumps(self.episode), encoding="utf-8")
            with redirect_stdout(StringIO()) as out:
                main([str(path), "--trace", str(trace), "--index", "7", "--json"])
            self.assertEqual(json.loads(out.getvalue())["months"], 16)
            for args in ([], [str(path), "--verify"], [str(path), "--trace", str(trace)]):
                with redirect_stderr(StringIO()), self.assertRaises(SystemExit) as error:
                    main(args)
                self.assertEqual(error.exception.code, 2)
            for raw in ('{"id":4,"id":2}', '{"extra":NaN}', "null", "{bad"):
                path.write_text(raw, encoding="utf-8")
                with redirect_stderr(StringIO()) as err, self.assertRaises(SystemExit) as error:
                    main([str(path)])
                self.assertEqual(error.exception.code, 2)
                self.assertIn("error:", err.getvalue())
