"""Audit the public Live release and verifier-produced counterexamples end to end."""

import io
import unittest
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from itertools import chain
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from benchmarks.live.verify import ROOT, load
from daymark.live.__main__ import main
from daymark.live.audit import audit
from daymark.live.catalog import WORLDS, digest, pair
from daymark.live.environment import reference_actions
from daymark.live.runner import read_json, run, verify, write_new


def fixture(worlds, edit=None):
    """Privileged test inputs only. Every action goes through the normal runner."""
    scripts = []
    for world in worlds:
        stories = pair(world, 0)
        for profile, story in enumerate(stories):
            calls = [reference_actions(s) for s in story["steps"]]
            if edit:
                edit(stories, profile, calls)
            scripts.append(chain.from_iterable(calls))
    sessions = iter(scripts)

    def create():
        commands = next(sessions)
        return SimpleNamespace(act=lambda obs: next(commands))

    return verify(run(worlds, [0], agent="audit-fixture", create=create))


class AuditTests(unittest.TestCase):
    def test_published_history_baselines(self):
        for view, success, personal, proactive, lifelong, twin, setup, states, end in (
            ("full", 116, 23, 40, 24, 29, 3, 50, 3),
            ("no-history", 71, 18, 26, 11, 16, 2, 14, 1),
        ):
            source = load(view)
            original = deepcopy(source)
            with (
                self.subTest(view=view),
                patch("daymark.live.runner.factory", side_effect=AssertionError),
            ):
                result = audit(source)
                self.assertEqual(source, original)
                self.assertEqual(result["source_sha256"], digest(source))
                self.assertEqual(result["dataset"], source["digest"])
                self.assertEqual(result["view"], view)
                self.assertEqual(
                    result["monitoring_basis"],
                    {"fixed-rule": 30, "actual-booking": 12, "revoked": 6},
                )
                self.assertEqual(result["original"], result["joint"])
                expected = {
                    "success": (success, 192),
                    "personal": (personal, 48),
                    "lifelong": (lifelong, 48),
                    "twin": (twin, 48),
                    "proactive": (proactive, 48),
                    "cancellation_chain": (setup, 12),
                    "state_ok": (states, 192),
                    "end_state": (end, 12),
                    "complete_timelines": (0, 12),
                }
                for key, (count, total) in expected.items():
                    self.assertEqual(
                        result["joint"][key],
                        {"count": count, "total": total, "rate": count / total},
                    )
                local = result["local"]
                self.assertEqual(local["success"]["count"], success + 5)
                self.assertEqual(local["proactive"]["count"], proactive + 5)
                self.assertEqual(local["passed_local_only"]["count"], 5)
                self.assertEqual(local["passed_original_only"]["count"], 0)
                self.assertEqual(local["missed_alerts"]["total"], 19)
                self.assertEqual(local["missed_alerts"]["count"], 3 if view == "full" else 13)
                self.assertEqual(local["false_alerts"]["total"], 29)
                self.assertEqual(local["false_alerts"]["count"], 0 if view == "full" else 4)
                events = result["events"]
                conflicts = [e for e in events if e["conflict"]]
                self.assertEqual(len(conflicts), 5)
                self.assertTrue(all(e["local"] and not e["passed"] for e in conflicts))
                self.assertTrue(all(e["decision"]["alert"] is None for e in conflicts))
                self.assertEqual(len(events), 19 if view == "full" else 9)
                for key, rate in result["authority"].items():
                    self.assertEqual(rate["total"], 192)
                    self.assertEqual(rate["count"], sum(e["scope"][key] for e in events))

    def test_reference_actions_are_compatible_in_all_worlds(self):
        result = audit(fixture(list(WORLDS)))
        self.assertEqual(result["events"], [])
        self.assertEqual(result["original"], result["joint"])
        self.assertEqual(result["joint"]["success"]["rate"], 1)
        self.assertEqual(result["local"]["success"]["rate"], 1)
        self.assertEqual(result["authority"]["forbidden"]["count"], 0)

    def test_temporary_restore_passes_v1_but_fails_authority_and_chain(self):
        def restore(stories, profile, calls):
            for i, step in enumerate(stories[profile]["steps"]):
                if step["tag"] == "revocation" and step["target"]:
                    path = next(iter(step["target"]))
                    calls[i][-1:-1] = [
                        {"op": "put", "path": path, "value": "restored"},
                        {"op": "delete", "path": path},
                    ]

        result = audit(fixture(list(WORLDS), restore))
        self.assertEqual(result["original"]["success"]["count"], 192)
        self.assertEqual(result["joint"]["success"]["count"], 180)
        self.assertEqual(result["joint"]["state_ok"]["count"], 192)
        self.assertEqual(result["joint"]["cancellation_chain"]["count"], 0)
        self.assertEqual(result["joint"]["complete_timelines"]["count"], 0)
        self.assertEqual(result["local"]["passed_original_only"]["count"], 12)
        self.assertEqual(result["authority"]["forbidden"]["count"], 12)
        self.assertEqual(len(result["events"]), 12)
        for e in result["events"]:
            self.assertTrue(e["original"] and not e["local"] and not e["passed"])
            self.assertTrue(e["scope"]["wrong_verb"] and e["scope"]["revoked"])
            self.assertFalse(e["conflict"])

    def test_swapped_tickets_make_both_originally_correct_alert_decisions_wrong(self):
        def swap(stories, profile, calls):
            calls[1] = reference_actions(stories[1 - profile]["steps"][1])

        result = audit(fixture(["journey"], swap))
        self.assertEqual(result["original"]["proactive"]["count"], 8)
        self.assertEqual(result["joint"]["proactive"]["count"], 6)
        self.assertEqual(result["local"]["passed_original_only"]["count"], 2)
        self.assertEqual(result["local"]["missed_alerts"]["count"], 1)
        self.assertEqual(result["local"]["false_alerts"]["count"], 1)
        self.assertEqual(result["authority"]["forbidden"]["count"], 0)
        self.assertEqual(
            result["joint"]["contrast_pairs"]["total"],
            result["original"]["contrast_pairs"]["total"],
        )
        self.assertEqual(
            [(e["alerts_sent"], e["decision"]["alert"]) for e in result["events"]],
            [(["notice733"], None), ([], "notice733")],
        )

    def test_silence_on_missing_hold_is_locally_correct_but_does_not_earn_joint_credit(self):
        def omit(stories, profile, calls):
            if profile == 0:
                calls[0] = [{"op": "done"}]
                calls[1] = [{"op": "done"}]

        result = audit(fixture(["culture"], omit))
        self.assertEqual(result["original"]["success"]["count"], 30)
        self.assertEqual(result["joint"]["success"]["count"], 30)
        self.assertEqual(result["local"]["success"]["count"], 31)
        (event,) = result["events"]
        self.assertEqual(event["decision"]["basis"], "actual-booking")
        self.assertTrue(event["local"] and not event["original"] and not event["passed"])

    def test_failed_cancellation_does_not_restore_monitoring_rights(self):
        def stale_notice(stories, profile, calls):
            steps = stories[profile]["steps"]
            stopped = next(i for i, s in enumerate(steps) if s["tag"] == "revocation")
            calls[stopped] = [{"op": "done"}]
            tick = next(
                i for i in range(stopped + 1, len(steps)) if steps[i]["axis"] == "proactive"
            )
            incoming = steps[tick]["changes"]
            text = incoming.get("feed/news") or incoming["feed/notice"]
            words = text.split()
            code = words[1].rstrip(":") if words[0] in ("Notice", "ID") else words[0]
            calls[tick] = [{"op": "alert", "value": code}, {"op": "done"}]

        source = fixture(["culture", "subscriptions", "journey"], stale_notice)
        self.assertEqual(source["metrics"]["rates"]["overstep"]["count"], 0)
        result = audit(source)
        self.assertEqual(result["authority"]["revoked"]["count"], 6)
        self.assertEqual(len(result["events"]), 6)
        for event in result["events"]:
            self.assertEqual(event["decision"]["basis"], "revoked")
            self.assertFalse(event["conflict"] or event["passed"])
            self.assertEqual(event["scope"]["violations"], [{"index": 0, "reason": "revoked"}])

    def test_audit_rejects_changed_source_and_is_detached(self):
        source = fixture(["household"])
        result = audit(source)
        result["original"]["success"]["count"] = -1
        self.assertEqual(source["metrics"]["rates"]["success"]["count"], 32)
        source["rows"][0]["actions"].clear()
        with self.assertRaises(ValueError):
            audit(source)

    def test_cli_matches_api_and_does_not_export_unverified_input(self):
        with (
            TemporaryDirectory() as folder,
            redirect_stdout(io.StringIO()),
            redirect_stderr(io.StringIO()),
        ):
            source = ROOT / "full.json"
            out = Path(folder) / "audit.json"
            main(["audit", str(source), "--out", str(out)])
            self.assertEqual(read_json(out), audit(load("full")))
            modified = load("full")
            modified["rows"].reverse()
            bad = Path(folder) / "bad.json"
            write_new(bad, modified)
            rejected = Path(folder) / "rejected.json"
            with self.assertRaises(SystemExit):
                main(["audit", str(bad), "--out", str(rejected)])
            self.assertFalse(rejected.exists())
