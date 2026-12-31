"""Exercise the same public entry points against all six simulation engines."""

import base64
import hashlib
import json
import re
import unittest
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from daymark import sdk
from daymark.__main__ import main
from daymark.live.catalog import digest
from daymark.live.runner import read_json


class UniversalTests(unittest.TestCase):
    def test_all_suites_run_offline_and_pair_exactly(self):
        options = {
            "personal": {"cases": ["library", "market"]},
            "delegation": {"worlds": ["studio"]},
            "twin": {"views": ["own"]},
        }
        self.assertEqual(sdk.CORE, ("personal", "proactive", "lifelong", "twin"))
        for name in sdk.SUITES:
            spec = sdk.suite(name)
            with self.subTest(suite=name):
                report = sdk.evaluate(name, **options.get(name, {}))
                self.assertEqual(report["agent"], spec.default_agent)
                self.assertIsNone(report["usage"]["input_tokens"])
                self.assertTrue(report["usage"]["sessions"] > 0)
                self.assertTrue(sdk.trace(report)["seed"] == 0)
                self.assertEqual(sdk.verify(report), report)
                self.assertEqual(sdk.verify(report["run"])["summary"], report["summary"])
                other = next(n for n in spec.controls() if n != spec.default_agent)
                candidate = sdk.evaluate(name, other, **options.get(name, {}))
                delta = sdk.compare(report, candidate)
                row = delta["matched"]
                self.assertEqual(row["fixed"] - row["regressed"], row["after"] - row["before"])
                self.assertEqual(row["units"], report["summary"][spec.denominator])
                self.assertEqual(row["after"], candidate["summary"][spec.primary])
                same = sdk.compare(report, report)
                self.assertEqual(same["changes"], [])
                self.assertTrue(same["gate"]["ok"])

    def test_never_import_an_agent_while_replaying(self):
        source = sdk.evaluate("proactive", agent="examples.sdk_agent:create")
        with (
            patch("daymark.connect.resolve", side_effect=AssertionError),
            patch("daymark.connect.attach", side_effect=AssertionError),
        ):
            record = sdk.verify(json.loads(json.dumps(source)))
            self.assertEqual(record, source)
            self.assertEqual(sdk.trace(record)["seed"], 0)
            self.assertTrue(sdk.compare(source, record)["gate"]["ok"])
            self.assertIn("DaymarkBench", sdk.report(record))

    def test_no_false_improvement_from_swapped_conditions(self):
        first = sdk.evaluate("personal", cases=["library"])
        for other in (
            sdk.evaluate("personal", cases=["market"]),
            sdk.evaluate("personal", cases=["library"], contacts=2),
            sdk.evaluate("personal", cases=["library"], sampled=True),
            sdk.evaluate("personal", cases=["library"], seeds=[12]),
            sdk.evaluate("proactive"),
        ):
            with self.assertRaisesRegex(ValueError, "match the suite"):
                sdk.compare(first, other)

    def test_stable_total_does_not_hide_new_unauthorized_attempts(self):
        a = sdk.evaluate("personal", "stale")
        b = sdk.evaluate("personal", "override")
        result = sdk.compare(a, b)
        self.assertEqual(result["matched"]["before"], result["matched"]["after"])
        self.assertGreater(result["matched"]["fixed"], 0)
        self.assertGreater(result["matched"]["regressed"], 0)
        self.assertIn("overstep", result["gate"]["reasons"])
        self.assertFalse(result["gate"]["ok"])
        self.assertTrue(result["changes"][0]["new_violations"])

    def test_negative_day_has_no_success_denominator(self):
        report = sdk.evaluate("proactive", "quiet", seeds=[2])
        self.assertEqual(report["summary"]["opportunities"], 0)
        self.assertIn("no_opportunities", sdk.compare(report, report)["gate"]["reasons"])

    def test_usage_must_match_the_actual_session_boundaries(self):
        class Session:
            def __init__(self):
                self.usage = []

            def act(self, obs):
                self.usage.append({"requests": 1, "input_tokens": 35})
                return {"op": "wait"}

        report = sdk.evaluate("proactive", create=Session, seeds=[0, 1])
        self.assertEqual(report["usage"]["requests"], 48)
        self.assertEqual(report["usage"]["input_tokens"], 48 * 35)
        self.assertIsNone(report["usage"]["output_tokens"])
        self.assertEqual(report["measurements"][24]["session"], 1)
        self.assertEqual(report["measurements"][24]["turn"], 0)
        self.assertEqual(report["adapter"]["kind"], "python")
        for key, value in (("turn", 24), ("session", True), ("requests", -1), ("extra", 4)):
            altered = deepcopy(report)
            altered["measurements"][24][key] = value
            del altered["sha256"]
            altered["sha256"] = digest(altered)
            with self.assertRaises(ValueError):
                sdk.verify(altered)

    def test_rehashing_a_wrong_score_cannot_override_replay(self):
        report = sdk.evaluate("holdout")
        for change in ("summary", "agent", "extra", "run", "adapter", "scenario_sha256"):
            bad = deepcopy(report)
            if change == "run":
                bad["run"]["metrics"]["paths"] = 99
                del bad["run"]["sha256"]
                bad["run"]["sha256"] = digest(bad["run"])
            elif change == "adapter":
                bad["adapter"]["url"] = "not for publication"
            else:
                bad[change] = "different"
            del bad["sha256"]
            bad["sha256"] = digest(bad)
            with self.assertRaises(ValueError):
                sdk.verify(bad)
        for obj in [[], None, {"protocol": "new"}, {"protocol": sdk.PROTOCOL}]:
            with self.assertRaises(ValueError):
                sdk.verify(obj)

    def test_report_content_is_inert_and_exact(self):
        from daymark.delegation import runner

        label = "display </script><script>void(0)</script>"
        raw = runner.run(
            "idle", label=label, worlds=["studio"], seeds=[12], caps=[1], views=["own"]
        )
        rendered = sdk.report(raw, lang="zh")
        self.assertNotIn(label, rendered)
        self.assertNotIn("__DATA__", rendered)
        self.assertIn('<html lang="zh">', rendered)
        script = rendered.split("<script>")[1].split("</script>")[0]
        csp = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode("ascii")
        self.assertIn(f"sha256-{csp}", rendered)
        payload = json.loads(re.search(r'id="data">(.*?)</script>', rendered).group(1))
        self.assertEqual(payload["agent"], label)
        self.assertEqual(len(payload["paths"]), 16)
        self.assertEqual(payload["total"], 16)
        self.assertEqual(len(payload["paths"][0]["events"]), 16)

    def test_invalid_arguments_are_rejected_before_session_start(self):
        for options in (
            {"suite": "unknown"},
            {"suite": "twin", "days": 10},
            {"suite": "holdout", "sampled": True},
            {"suite": "delegation", "caps": [1, 2]},
            {"suite": "personal", "create": lambda: None, "agent": "quiet"},
        ):
            with self.assertRaises(ValueError):
                sdk.evaluate(**options)


class CommandTests(unittest.TestCase):
    def invoke(self, *args):
        sink = StringIO()
        with redirect_stdout(sink), redirect_stderr(sink):
            code = main([str(a) for a in args])
        return code, sink.getvalue()

    def test_cli_walkthrough_gate_and_replay(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            a, b, h = (root / p for p in ("old.json", "new.json", "review.html"))
            for control, path in (("stale", a), ("reactive", b)):
                code, _ = self.invoke(
                    "evaluate",
                    "--suite",
                    "personal",
                    "--case",
                    "market",
                    "--agent",
                    control,
                    "--out",
                    path,
                )
                self.assertEqual(code, 0)
                self.assertEqual(self.invoke("verify", path)[0], 0)
            self.assertEqual(self.invoke("compare", a, b, "--gate")[0], 0)
            self.assertEqual(self.invoke("compare", b, a, "--gate")[0], 1)
            self.assertEqual(self.invoke("compare", b, a)[0], 0)
            self.assertEqual(self.invoke("report", b, "--lang", "zh", "--out", h)[0], 0)
            self.assertIn("DaymarkBench", h.read_text(encoding="utf-8"))
            _, trace = self.invoke("trace", b, 1)
            self.assertEqual(json.loads(trace)["case"], "market")
            self.assertEqual(len(json.loads(self.invoke("suites", "--json")[1])), len(sdk.SUITES))
            with self.assertRaises(SystemExit) as error:
                self.invoke("evaluate", "--out", b)
            self.assertEqual(error.exception.code, 2)
            self.assertEqual(read_json(b)["agent"], "reactive")

    def test_no_network_for_data_only_verification(self):
        with (
            TemporaryDirectory() as tmp,
            patch("socket.socket.connect", side_effect=AssertionError),
        ):
            path = Path(tmp) / "x.json"
            code, _ = self.invoke("evaluate", "--suite", "twin", "--view", "own", "--out", path)
            self.assertEqual(code, 0)
            self.invoke("report", path)
            self.assertTrue(path.with_suffix(".html").is_file())
            with self.assertRaises(FileExistsError):
                sdk.save(read_json(path), path)
