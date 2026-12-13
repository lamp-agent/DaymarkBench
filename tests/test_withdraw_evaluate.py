"""Exercise the local policy interface with synthetic records and offline aggregates."""

import json
import unittest
from dataclasses import FrozenInstanceError, fields
from fractions import Fraction as F
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from benchmarks.withdraw import evaluate, metrics, policy, source, study
from daymark.live.runner import read_json
from examples.withdraw import forecast


def fixture():
    records = []
    for arm in policy.ARMS:
        for label, mistake in (("high", True), ("low", False), ("other", False)):
            for s in (1, 2, 3, 4):
                records.append(
                    source.Lesson(
                        "private-" + arm + label,
                        "room-" + arm,
                        10,
                        s,
                        arm,
                        False,
                        (1, 1, 1, 1),
                        (F(int(not mistake)),) * 4,
                    )
                )
    return records


def reference(rows):
    return study.build({k: metrics.collect(rows, k) for k in policy.SCENARIOS})


class AgentTests(unittest.TestCase):
    def test_opaque_view_evaluated_once_per_input(self):
        calls = set()

        def agent(view):
            self.assertIs(type(view), policy.View)
            self.assertEqual(
                {f.name for f in fields(view)},
                {"session", "year", "arm", "practice", "history", "context", "weight"},
            )
            self.assertEqual(view.session, 4)
            self.assertEqual([p.session for p in view.history], [1, 2, 3])
            self.assertNotIn(view, calls)
            calls.add(view)
            with self.assertRaises(FrozenInstanceError):
                view.arm = "other"
            return view.history[0].misses / 4

        records = fixture()
        measured = evaluate.collect(records, agent)
        self.assertEqual(len(calls), 6)
        report = evaluate.build("sample:forecast", measured, reference(records))
        self.assertNotIn("private-", json.dumps(report))
        self.assertNotIn("room-", json.dumps(report))
        result = report["summary"]["pooled"]
        self.assertEqual(result["n"], 9)
        self.assertEqual(result["brier"]["agent"], 0)
        m = result["strict"]["agent"]
        self.assertAlmostEqual(m["borrowed"], 2 / 3)
        self.assertEqual((m["groups"], m["hits"], m["uniform"]), (3, 3, 1))
        self.assertEqual(m["oracle"], 3)

    def test_constant_policy_cannot_beat_random_check(self):
        records = fixture()
        raw = evaluate.collect(records, lambda v: F(2, 3))
        score = evaluate.build("sample:forecast", raw, reference(records))["summary"]["pooled"]
        match = score["strict"]["agent"]
        self.assertEqual(match["delta"], 0)
        self.assertEqual(match["hits"], match["uniform"])
        self.assertAlmostEqual(score["brier"]["agent"], 1 / 3)

    def test_reject_nonprobabilities(self):
        for bad in (True, False, None, {}, [0], "1", float("nan"), float("inf"), -0.001, F(11, 10)):
            with self.subTest(value=bad), self.assertRaises(ValueError):
                evaluate.collect(fixture(), lambda view, x=bad: x)

    def test_midpoint_at_nontrivial_weight(self):
        view = policy.View(4, 10, "control", (0, 1, 0, 1), (policy.Past(2, 3, 3),), F(1, 5), "1")
        self.assertEqual(forecast(view), F(1, 2))

    def test_published_identities_offline(self):
        with (
            patch.object(evaluate, "import_module", side_effect=AssertionError),
            patch.object(source, "load", side_effect=AssertionError),
        ):
            report = read_json(evaluate.RESULTS)
            summary = evaluate.midpoint(report, read_json(study.RESULTS))
            self.assertEqual(
                report["lower_in_every_arm_and_pooled"],
                {"context": True, "memory": False, "tuned": False},
            )
            for r in summary.values():
                scores = r["strict"]
                self.assertEqual(scores["tuned"]["hits"], scores["agent"]["hits"])
                self.assertAlmostEqual(
                    scores["tuned"]["delta"], 2 * scores["agent"]["delta"], places=8
                )
            self.assertAlmostEqual(summary["pooled"]["brier"]["agent"], 0.21130472735)
            self.assertLess(summary["vanilla"]["reduction"]["tuned"], 0)

    def test_label_is_never_executed_from_an_artifact(self):
        data = read_json(evaluate.RESULTS)
        demo = evaluate.build(
            "nonexistent.policy:forecast", data["arithmetic"], read_json(study.RESULTS)
        )
        with patch.object(evaluate, "import_module", side_effect=AssertionError):
            self.assertEqual(evaluate.verify(demo), demo)
            with self.assertRaises(ValueError):
                evaluate.midpoint(demo, read_json(study.RESULTS))
        for name in ("..thing:forecast", "x:choose", "module", "test:forecast:forecast"):
            with self.assertRaises(ValueError):
                evaluate._label(name)

    def test_reject_modified_moments_and_counts(self):
        for key in ("agent", "context", "memory", "tuned"):
            with self.subTest(key=key):
                data = read_json(evaluate.RESULTS)["arithmetic"]
                data["pooled"][key]["moments"][1] += 1000
                with self.assertRaises(ValueError):
                    evaluate.build("sample:forecast", data, read_json(study.RESULTS))
        data = read_json(evaluate.RESULTS)["arithmetic"]
        data["pooled"]["agent"]["strict"]["n"] += 1
        with self.assertRaises(ValueError):
            evaluate.build("sample:forecast", data, read_json(study.RESULTS))

    def test_cli_requires_explicit_policy_and_source(self):
        with (
            patch("builtins.print"),
            patch("sys.stderr"),
            patch.object(source, "load", side_effect=AssertionError),
            patch.object(evaluate, "import_module", side_effect=AssertionError),
            TemporaryDirectory() as tmp,
        ):
            evaluate.main(["--verify"])
            target = Path(tmp, "new.json")
            for args in (
                ["--verify", "--fetch"],
                ["--verify", "--agent", "sample:forecast"],
                ["--out", str(target)],
                ["--source", tmp, "--out", str(target)],
            ):
                with self.assertRaises(SystemExit):
                    evaluate.main(args)
            self.assertFalse(target.exists())
