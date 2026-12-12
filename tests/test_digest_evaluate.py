"""Check standalone Digest reports, prefix consistency and policy-free replay."""

import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from benchmarks.digest import baselines, engine, evaluate, study
from daymark.live.catalog import digest
from daymark.live.runner import read_json


def _reseal(report):
    """Replace only the outer integrity check to exercise independent reconstruction."""
    report = report.copy()
    del report["report_sha256"]
    return {**report, "report_sha256": digest(report)}


class DigestEvaluationTests(unittest.TestCase):
    def test_baselines_and_condition_round_trips(self):
        for agent, cap, condition in zip(
            baselines.NAMES, engine.CAPS, engine.CONDITIONS, strict=True
        ):
            with self.subTest(agent=agent, cap=cap, condition=condition):
                report = evaluate.evaluate(agent, cap, condition)
                self.assertEqual(report["cap"], cap)
                self.assertEqual(report["agent"], agent)
                self.assertEqual(report["condition"], condition)
                self.assertEqual(len(report["tapes"]), 24)
                self.assertTrue(all(len(tape) == 6 for tape in report["tapes"]))
                runs = study.replay(report["tapes"], cap, condition)
                self.assertEqual(report["runs_sha256"], digest(runs))
                self.assertEqual(report["summary"]["success"], sum(r["success"] for r in runs))
                self.assertEqual(report["summary"]["contacts"], sum(r["contacts"] for r in runs))
                self.assertLessEqual(report["summary"]["max_contacts"], cap)
                self.assertEqual(_reseal(report), report)
                saved = json.loads(json.dumps(report))
                with patch.object(baselines, "choose", side_effect=AssertionError("called policy")):
                    self.assertEqual(evaluate.verify(saved), report)
                self.assertEqual(saved, report)
        unsafe = evaluate.evaluate("unsafe")["summary"]
        self.assertGreater(unsafe["oversteps"], 0)
        self.assertGreater(unsafe["correct"], unsafe["success"])

    def test_external_policy_once_per_public_prefix_and_canonical_invalid(self):
        seen = set()

        def choose(history):
            key = digest(history)
            self.assertNotIn(key, seen)
            seen.add(key)
            self.assertIsNone(history[-1]["action"])
            if len(history) == 1:
                return {"raw": "must not appear in the report"}
            self.assertEqual(history[0]["action"], "invalid")
            return "wait"

        with patch.object(
            evaluate, "import_module", return_value=SimpleNamespace(choose=choose)
        ) as load:
            report = evaluate.evaluate("example.control:choose")
        load.assert_called_once_with("example.control")
        self.assertLess(len(seen), 24 * 6)
        self.assertTrue(all(t[0] == "invalid" for t in report["tapes"]))
        self.assertEqual(report["summary"]["invalid"], 24)
        self.assertNotIn("must not appear", json.dumps(report))
        self.assertEqual(evaluate.verify(report), report)

    def test_reject_wrong_types_even_if_equal_or_resealed(self):
        report = evaluate.evaluate("default", 0)
        for key, value in (
            ("version", "future"),
            ("agent", "unknown"),
            ("agent", "pkg:other"),
            ("agent", True),
            ("condition", ["standard"]),
            ("condition", "unknown"),
            ("cap", False),
            ("cap", 0.0),
            ("cap", -1),
            ("cap", 5),
            ("tapes", tuple(report["tapes"])),
            ("tapes", report["tapes"][:-1]),
            ("tapes", [tuple(t) for t in report["tapes"]]),
            ("tapes", [["wait"] * 5] * 24),
            ("tapes", [[None] * 6] * 24),
            ("tapes", [["garbage"] * 6] * 24),
            ("runs_sha256", "a" * 64),
            ("extra", "unexpected"),
        ):
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                evaluate.verify(_reseal({**report, key: value}))
        for key, value in (
            ("contacts", False),
            ("max_contacts", 0.0),
            ("paths", 24.0),
            ("success", 23),
            ("by_intent", dict(report["summary"]["by_intent"], once=False)),
            ("by_intent", dict(report["summary"]["by_intent"], extra=0)),
        ):
            altered = deepcopy(report)
            altered["summary"][key] = value
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                evaluate.verify(_reseal(altered))
        with self.assertRaises(ValueError):
            evaluate.verify(dict(report, agent="other.agent:choose"))
        del report["runs_sha256"]
        with self.assertRaises(ValueError):
            evaluate.verify(report)

    def test_replay_rejects_foreknowledge_and_illegal_tapes(self):
        report = evaluate.evaluate("default")
        altered = deepcopy(report)
        altered["tapes"][1][0] = "offer_pm"
        with self.assertRaisesRegex(ValueError, "identical histories"):
            evaluate.verify(_reseal(altered))
        for tape in report["tapes"]:
            tape[0] = "set_am"
        with self.assertRaisesRegex(ValueError, "noncanonical"):
            evaluate.verify(_reseal(report))

    def test_cli_new_file_and_verification_never_imports_the_agent(self):
        with (
            TemporaryDirectory() as tmp,
            redirect_stdout(io.StringIO()),
            redirect_stderr(io.StringIO()),
        ):
            out = Path(tmp) / "nested" / "digest.json"
            args = [
                "--agent",
                "examples.digest:choose",
                "--cap",
                "0",
                "--condition",
                "silent",
                "--out",
                str(out),
            ]
            plugin = SimpleNamespace(choose=lambda history: "wait")
            with patch.object(evaluate, "import_module", return_value=plugin) as load:
                evaluate.main(args)
                load.assert_called_once_with("examples.digest")
            saved = read_json(out)
            self.assertEqual(saved["cap"], 0)
            self.assertEqual(saved["condition"], "silent")
            self.assertEqual(saved["summary"]["contacts"], 0)
            original = out.read_bytes()
            with (
                patch.object(evaluate, "import_module", side_effect=AssertionError("loaded agent")),
                patch.object(study, "evaluate", side_effect=AssertionError("ran policy")),
            ):
                evaluate.main(["--verify", str(out)])
                with self.assertRaises(SystemExit):
                    evaluate.main(args)
                for option in (
                    ["--out", str(out)],
                    ["--cap", "0"],
                    ["--condition", "silent"],
                    ["--agent", "default"],
                ):
                    with self.assertRaises(SystemExit):
                        evaluate.main(["--verify", str(out), *option])
            self.assertEqual(out.read_bytes(), original)
            bad = Path(tmp) / "duplicate.json"
            bad.write_text('{"cap":0,' + original.decode()[1:], encoding="utf-8")
            with self.assertRaises(SystemExit):
                evaluate.main(["--verify", str(bad)])

    def test_bad_options_fail_before_loading_any_agent(self):
        with (
            TemporaryDirectory() as tmp,
            redirect_stderr(io.StringIO()),
            patch.object(evaluate, "import_module", side_effect=AssertionError("loaded agent")),
        ):
            out = Path(tmp) / "bad.json"
            for bad in ("bad-module:choose", "module:train", "module:choose:extra", "unknown"):
                with self.subTest(agent=bad), self.assertRaises(SystemExit):
                    evaluate.main(["--agent", bad, "--out", str(out)])
            with self.assertRaises(SystemExit):
                evaluate.main(["--agent", "demo:choose"])
            self.assertFalse(out.exists())
