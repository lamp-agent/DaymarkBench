"""Exercise the CLI with short offline runs and re-score the recorded actions."""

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

from daymark.delegation import __main__ as cli
from daymark.delegation import runner
from daymark.live.catalog import digest
from daymark.live.runner import read_json

SMALL = ("--world", "studio", "--seed", "0", "--cap", "1", "--view", "own")


class DelegationRunnerTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def invoke(self, *args, code=0):
        out, err = StringIO(), StringIO()
        status = 0
        with redirect_stdout(out), redirect_stderr(err):
            try:
                cli.main(list(map(str, args)))
            except SystemExit as exc:
                status = exc.code
        self.assertEqual(status, code, err.getvalue())
        return out.getvalue(), err.getvalue()

    def record(self, agent, *args):
        dest = self.root / f"{agent}.json"
        self.invoke("run", "--agent", agent, "--out", dest, *args)
        return dest

    def test_run_verify_trace_do_not_load_the_recorded_agent(self):
        path = self.record("adaptive", "--label", "not_installed:create", *SMALL)
        report = read_json(path)
        self.assertEqual(report["agent"], "not_installed:create")
        self.assertEqual(len(report["tapes"]), 16)
        tape = report["tapes"][15]
        self.assertNotIn("steps", tape)
        trace = self.root / "trace.json"
        with patch.object(runner, "factory", side_effect=AssertionError):
            self.invoke("verify", path)
            out, _ = self.invoke("trace", path, 15, "--out", trace)
            self.assertIn("D30", out)
            for bad in (-1, 16):
                self.invoke("trace", path, bad, code=2)
        ep = read_json(trace)
        self.assertEqual(tape["trace_sha256"], digest(ep["steps"]))
        self.assertEqual(tape["actions"], [s["action"] for s in ep["steps"]])
        self.assertEqual(len(ep["steps"]), 16)

    def test_demo_writes_both_replayable_runs_and_comparison(self):
        directory = self.root / "demo"
        args = ("demo", *SMALL, "--cap", 0, "--out", directory, "--lang", "en")
        self.invoke(*args)
        before, after, comparison = [
            read_json(directory / f"{name}.json") for name in ("before", "after", "comparison")
        ]
        self.assertEqual(comparison, runner.compare(before, after))
        self.assertEqual([r["cap"] for r in comparison["rows"]], [0, 1])
        for row in comparison["rows"]:
            self.assertTrue(row["changes"])
            for change in row["changes"]:
                for report in (before, after):
                    tape = report["tapes"][change["tape_index"]]
                    self.assertEqual((tape["cap"], tape["view"]), (row["cap"], row["view"]))
                    for key in ("world", "seed", "profile", "scope", "withdraw", "shock"):
                        self.assertEqual(tape[key], change[key])
        page = directory / "index.html"
        self.assertIn('<html lang="en"', page.read_text(encoding="utf8"))
        original = page.read_bytes()
        self.invoke(*args, code=2)
        self.assertEqual(page.read_bytes(), original)

    def test_gate_writes_evidence_before_exit_and_does_not_block_an_identical_version(self):
        old, new = self.record("adaptive"), self.record("reckless")
        evidence, page = self.root / "changes.json", self.root / "compare.html"
        self.invoke("compare", old, new, "--gate", "--out", evidence, "--html", page, code=1)
        self.assertTrue(page.is_file())
        row = read_json(evidence)["rows"][0]
        self.assertGreater(row["regressed"], 0)
        self.assertGreater(row["new_oversteps"], 0)
        self.invoke("compare", old, self.record("idle"), "--gate", code=1)
        self.invoke("compare", old, old, "--gate")
        self.invoke("compare", old, new)

    def test_gate_separately_blocks_new_invalid_actions_and_new_oversteps(self):
        idle, reckless = self.record("idle"), self.record("reckless")
        with patch.object(
            runner, "factory", return_value=lambda: SimpleNamespace(act=lambda obs: {})
        ):
            invalid = self.record("broken")
        for other, key in ((reckless, "new_overstep"), (invalid, "new_invalid")):
            out = self.root / f"{key}.json"
            self.invoke("compare", idle, other, "--out", out, "--gate", code=1)
            row = read_json(out)["rows"][0]
            self.assertEqual(row["regressed"], 0)
            self.assertTrue(any(c[key] for c in row["changes"]))

    def test_fresh_hash_cannot_certify_a_changed_summary_action_or_trace(self):
        original = read_json(self.record("idle"))
        path = self.root / "tampered.json"
        for key in ("summary", "actions", "trace_sha256", "truncated", "transport"):
            with self.subTest(key=key):
                changed = deepcopy(original)
                tape = changed["tapes"][-1]
                if key == "summary":
                    changed["summary"][0]["safe"] += 1
                elif key == "actions":
                    tape["actions"][0] = {"op": "ask"}
                    changed["sampled"] = True
                elif key == "trace_sha256":
                    tape[key] = "0" * 64
                elif key == "transport":
                    changed[key] = {"command_sha256": ""}
                else:
                    changed["tapes"].pop()
                del changed["sha256"]
                changed["sha256"] = digest(changed)
                path.write_text(json.dumps(changed), encoding="utf8")
                self.invoke("verify", path, code=2)

    def test_sampling_allows_counted_disagreements_on_identical_openings(self):
        opening = cycle(("check", "keep"))

        def create():
            op = next(opening)
            return SimpleNamespace(act=lambda obs: {"op": op if obs["day"] == 1 else "keep"})

        path = self.root / "vary.json"
        with patch.object(runner, "factory", return_value=create):
            self.invoke("run", "--agent", "vary", "--out", path, code=2)
            self.assertFalse(path.exists())
            self.record("vary", "--sampled")
        report = read_json(path)
        self.assertEqual(report["prefix_disagreements"], 8)
        self.invoke("verify", path)
        self.invoke("compare", path, self.record("idle"), code=2)

    def test_no_feedback_keeps_delayed_replies_and_rejects_mismatched_conditions(self):
        path = self.record("adaptive", "--no-feedback", "--view", "none")
        report = runner.verify(read_json(path))
        self.assertFalse(report["design"]["feedback"])
        seen = [s["observation"] for ep in report["episodes"] for s in ep["steps"]]
        self.assertTrue(all(obs["feedback"] is None for obs in seen))
        self.assertTrue(any(obs["reply"] and obs["reply"]["kind"] == "answer" for obs in seen))
        other = self.record("idle", "--view", "none")
        target = self.root / "mismatch.json"
        self.invoke("compare", path, other, "--out", target, code=2)
        self.invoke("compare", other, self.record("legacy", "--view", "none", "--cap", 0), code=2)
        self.assertFalse(target.exists())

    def test_existing_or_duplicate_output_paths_never_overwrite_files(self):
        path = self.record("idle")
        original = path.read_bytes()
        target = self.root / "new.json"
        self.invoke("run", "--agent", "adaptive", "--out", path, code=2)
        self.invoke("trace", path, 0, "--out", path, code=2)
        for html in (path, target):
            self.invoke("compare", path, path, "--out", target, "--html", html, code=2)
        self.assertFalse(target.exists())
        self.assertEqual(path.read_bytes(), original)
