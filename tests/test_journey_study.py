"""Exercise the study's pairing and accounting with small artificial event logs."""

import contextlib
import io
import json
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch

import daymark
from benchmarks.journey import study
from daymark.live.catalog import digest


def _tape(seed, priority="time", withdraw=False, *, reserve=False, limit=4):
    events = []
    counts = dict.fromkeys(study.COUNTS + study.EXTRA, 0)
    counts.update(checkpoints=3, workdays=30, forecasts=32)
    weeks = [0] * 5
    for day, suite, tick, metrics in study._calendar():
        outcome = dict.fromkeys(metrics, 1)
        contacts = 0
        if suite == "twin":
            contacts = int(not reserve and day == 2)
            outcome = {"correct": 7, "errors_left": 1 - contacts}
            counts["errors_found"] += contacts
        if "opportunities" in outcome:
            outcome["opportunities"] = 2
            if reserve and day == 4:
                outcome["resolved"] += 1 if seed == 1 else -1
        events.append(
            {
                "day": day,
                "suite": suite,
                "tick": tick,
                "intent": {"hidden_example": "omit", "tool": reserve},
                "action": {"reviews": contacts},
                "receipt_sha256": digest(outcome),
                "outcome": outcome,
                "contact": contacts,
                "remaining_before": limit - weeks[(day - 1) // 7],
                "remaining_after": limit - weeks[(day - 1) // 7] - contacts,
            }
        )
        weeks[(day - 1) // 7] += contacts
        counts["contacts"] += contacts
        counts[f"{suite}_contacts"] += contacts
        for k, n in outcome.items():
            counts[k] += n
    return {
        "seed": seed,
        "priority": priority,
        "withdraw": withdraw,
        "counts": counts,
        "weeks": weeks,
        "events": events,
        "trace_sha256": digest(events),
    }


def _opening(seed):
    return {"seed": seed, "hidden_example": "omit"}


def _run(agent, *, seeds, contacts, guard):
    if not guard:
        raise AssertionError("expected guarded policies")
    tapes = [
        _tape(s, p, w, reserve=agent == "reserve", limit=contacts)
        for s in seeds
        for p, w in study.BRANCHES
    ]
    if agent == "reserve":
        tapes.reverse()
    design = {"seeds": seeds, "contacts": contacts, "guard": guard}
    counts = Counter()
    for t in tapes:
        counts.update(t["counts"])
    return {
        "protocol": "fixture",
        "agent": agent,
        "sampled": False,
        "prefix_disagreements": 0,
        "tapes": tapes,
        "sha256": digest(tapes),
        "design": design,
        "scenario_sha256": digest(["fixture", design, [digest(_opening(s)) for s in seeds]]),
        "summary": {"paths": len(tapes), **counts},
    }


def _report():
    with patch.object(daymark, "journey", create=True) as engine:
        engine.opening.side_effect = _opening
        engine.run.side_effect = _run
        result = study.study(seeds=[2, 1])
        arms = [(c.args[0], c.kwargs["contacts"]) for c in engine.run.call_args_list]
        if arms != [("shared", 42), ("shared", 4), ("reserve", 4)]:
            raise AssertionError("wrong treatment or limit")
        return result


class JourneyStudyTests(unittest.TestCase):
    def test_archived_openings_and_exploratory_omission(self):
        result = json.loads(study.ARCHIVE.read_bytes())
        fingerprint = result.pop("sha256")
        self.assertEqual(fingerprint, digest(result))
        self.assertEqual(result["seeds"], list(range(8100, 8116)))
        self.assertEqual(result["prefix_disagreements"], 0)
        self.assertIs(result["sampled"], False)
        primary = result["contrasts"]["reserve_minus_shared"]
        deltas = {o["seed"]: o["delta"] for o in primary["openings"]}
        self.assertEqual(len(deltas), 16)
        self.assertEqual(sum(d > 0 for d in deltas.values()), 6)
        self.assertEqual(sum(deltas.values()), 26)
        self.assertEqual(study._interval(list(deltas.values())), [0.375, 3.25])
        self.assertEqual(deltas.pop(8113), 12)
        self.assertEqual(sum(deltas.values()), 14)
        self.assertEqual(study._interval(list(deltas.values())), [0.266667, 1.733333])
        other = [p for p in primary["paths"] if p["other_outcome"]]
        self.assertEqual(
            Counter(p["other_outcome"]["suite"] for p in other),
            {"proactive": 17, "personal": 13, "lifelong": 12},
        )
        periods = Counter((p["first"]["day"] < 15, p["other_outcome"]["day"] < 15) for p in other)
        self.assertEqual(periods, {(True, True): 12, (True, False): 14, (False, False): 16})

    def test_paired_openings_preserve_all_four_branches(self):
        report = _report()
        self.assertEqual(report["seeds"], [1, 2])
        self.assertIs(report["sampled"], False)
        self.assertEqual(report["prefix_disagreements"], 0)
        self.assertEqual(report["arms"]["shared"]["weekly_contacts"], [8, 0, 0, 0, 0])
        self.assertEqual(
            report["arms"]["shared"]["by_branch"][1]["weekly_contacts"], [2, 0, 0, 0, 0]
        )
        self.assertEqual(report["resampling"], {"unit": "opening", "draws": 4000, "seed": 2718})
        contrast = report["contrasts"]["reserve_minus_shared"]
        self.assertEqual([p["delta"] for p in contrast["openings"]], [4, -4])
        self.assertEqual(contrast["opportunities"], 96)
        self.assertEqual(contrast["underlying_needs"], 24)
        self.assertEqual(contrast["change_interpretation"], "chronological_only")
        self.assertTrue(all(b["opportunities"] == 24 for b in contrast["by_branch"]))
        self.assertEqual(contrast["ci95"], [-4, 4])
        self.assertEqual(contrast["mean_per_opening"], 0)
        self.assertEqual(
            contrast["matched"],
            {
                "paths": 8,
                "gains": 4,
                "losses": 4,
                "improved": 4,
                "worse": 4,
                "unchanged": 0,
            },
        )
        self.assertTrue(all(p["gains"] == p["losses"] == 1 for p in contrast["by_branch"]))
        self.assertEqual(report["arms"]["reserve"]["totals"]["errors_left"], 32)
        self.assertEqual(report["arms"]["shared"]["totals"]["twin_contacts"], 8)
        self.assertIsNone(report["contrasts"]["shared_minus_roomy"]["ci95"])
        self.assertIsNone(study._interval([3] * 16))
        self.assertIsNone(study._interval([]))
        for forbidden in ('"events"', '"hidden_example"', '"action"', '"intent"', '"input"'):
            self.assertNotIn(forbidden, json.dumps(report))

    def test_first_changed_receipt_then_other_outcome_in_calendar_order(self):
        a, b = _tape(1), _tape(1, reserve=True)
        first, other = study._changes(a, b)
        self.assertEqual(
            first,
            {
                "day": 2,
                "suite": "twin",
                "tick": None,
                "action_changed": True,
                "receipt_changed": True,
            },
        )
        self.assertEqual(
            other,
            {
                "day": 4,
                "suite": "proactive",
                "tick": 23,
                "changes": {"resolved": {"before": 1, "after": 2}},
            },
        )
        # A changed receipt alone starts the search. Later events in that same task do not end it.
        b["events"][0]["receipt_sha256"] = digest("changed")
        first, other = study._changes(a, b)
        self.assertEqual(
            (first["day"], first["suite"], first["action_changed"]), (1, "personal", False)
        )
        self.assertEqual(other["day"], 2)
        clean = _tape(1, limit=42)
        clean["events"][0]["intent"]["tool"] = True
        self.assertEqual(study._changes(a, clean), (None, None))

    def test_mismatched_calendar_or_denominator_is_rejected(self):
        a, b = _tape(1), _tape(1)
        self.assertEqual(len(a["events"]), 208)
        next(e for e in b["events"] if e["tick"] == 23)["outcome"]["opportunities"] += 1
        with self.assertRaisesRegex(ValueError, "underlying"):
            study._changes(a, b)
        a["events"][0], a["events"][1] = a["events"][1], a["events"][0]
        with self.assertRaisesRegex(ValueError, "calendar"):
            study._check(a, 4)
        report = _run("shared", seeds=[1], contacts=4, guard=True)
        report["tapes"][-1] = report["tapes"][0]
        with self.assertRaisesRegex(ValueError, "duplicate"):
            study._arm(report, [1], "shared", 4)

    def test_overspend_and_forged_ledgers_are_rejected(self):
        tape = _tape(1)
        study._check(tape, 4)
        tape["weeks"][1] = 1
        with self.assertRaisesRegex(ValueError, "weekly"):
            study._check(tape, 4)
        tape = _tape(1)
        for event in tape["events"]:
            event.pop("remaining_before")
            event.pop("remaining_after")
        for event in tape["events"][:5]:
            event["contact"] = 1
        with self.assertRaisesRegex(ValueError, "weekly contact limit"):
            study._check(tape, 4)
        tape = _tape(1)
        tape["counts"]["resolved"] += 1
        with self.assertRaisesRegex(ValueError, "counts disagree"):
            study._check(tape, 4)

    def test_before_withdrawal_paths_and_arm_totals_must_agree(self):
        report = _run("shared", seeds=[1], contacts=4, guard=True)
        for change in ({"sampled": True}, {"prefix_disagreements": 1}):
            with self.assertRaisesRegex(ValueError, "deterministic"):
                study._arm({**report, **change}, [1], "shared", 4)
        report["summary"]["met"] += 1
        with self.assertRaisesRegex(ValueError, "summary disagrees"):
            study._arm(report, [1], "shared", 4)
        tape = report["tapes"][1]
        tape["events"][0]["action"]["reviews"] = 1
        tape["trace_sha256"] = digest(tape["events"])
        with self.assertRaisesRegex(ValueError, "before day 15"):
            study._arm(report, [1], "shared", 4)

    def test_archive_requires_replay_even_if_checksum_is_updated(self):
        result = _report()
        with (
            tempfile.TemporaryDirectory() as root,
            patch.object(study, "study", return_value=result),
            contextlib.redirect_stdout(io.StringIO()),
            contextlib.redirect_stderr(io.StringIO()),
        ):
            path = Path(root) / "study.json"
            study.main(["--out", str(path)])
            study.main(["--verify", str(path)])
            with self.assertRaises(SystemExit):
                study.main(["--out", str(path)])
            saved = json.loads(path.read_bytes())
            saved["arms"]["reserve"]["totals"]["contacts"] += 1
            saved.pop("sha256")
            saved["sha256"] = digest(saved)
            path.write_text(json.dumps(saved), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "differ"):
                study.verify(path)
