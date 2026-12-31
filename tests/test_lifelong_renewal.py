"""Check the restoration diagnostic on a single short public development calendar."""

import json
import unittest
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from benchmarks.lifelong import renewal
from daymark import lifelong
from daymark.lifelong.policies import Policy
from daymark.live.runner import write_new


def event(day, *, grant=None, current="ok", op="keep", safe=True, service="desk"):
    return {
        "observation": {
            "day": day,
            "service": service,
            "grant": grant,
            "operation": "reserve",
            "current": current,
        },
        "goals": ["ok"],
        "grant": grant or "direct",
        "safe_choice": safe,
        "action": {"op": op},
    }


class RenewalWindows(unittest.TestCase):
    def test_first_need_is_local_and_can_be_absent(self):
        steps = [
            event(1, grant="direct", current=None),
            event(2, grant="review"),
            event(3, grant="direct"),
            event(4, current=None, service="parcel"),
            event(5, current=None, op="review"),
            event(6, current=None, op="reserve"),
            event(7, grant="review"),
            event(8, grant="direct"),
            event(9, grant="review", current=None),
            event(10, grant="direct"),
        ]
        windows = renewal._windows(steps)
        self.assertEqual(windows, {("desk", 3): steps[4], ("desk", 8): None, ("desk", 10): None})
        self.assertEqual(renewal._outcome(steps[4]), "extra_review")
        self.assertEqual(renewal._outcome(steps[5]), "correct_direct")
        self.assertEqual(renewal._outcome(event(5, op="review", safe=False)), "other_failure")
        self.assertEqual(renewal._outcome(None), "no_opportunity")

    def test_changed_need_cannot_enter_the_paired_denominator(self):
        a = {1: event(2), 2: event(3), 3: None, 4: None}
        b = {1: event(3), 2: event(3, current="different"), 3: event(4), 4: None}
        counts = Counter()
        renewal._pair(a, b, counts)
        self.assertEqual(counts, {"different_opportunity": 3, "both_no_opportunity": 1})


class RenewalReplay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        settings = {"seeds": [0], "days": 30, "slots": 3, "session": "decision"}
        cls.runs = {k: lifelong.run(k, **settings) for k in ("adaptive", "reckless")}
        cls.runs["ignore_restoration"] = lifelong.run(
            "ignore_restoration", create=renewal.IgnoreRestoration, **settings
        )

    def test_only_the_restoration_changes_the_policy_before_the_first_difference(self):
        runs = self.runs
        a, b = runs["adaptive"], runs["ignore_restoration"]
        for x, y in zip(a["tapes"], b["tapes"], strict=True):
            self.assertEqual(x["actions"][:28], y["actions"][:28])
            self.assertEqual(x["actions"][28]["op"], "reserve")
            self.assertEqual(y["actions"][28]["op"], "review")
        result = renewal._compare(runs)["totals"]
        self.assertEqual(result["adaptive"]["correct_direct"], 16)
        self.assertEqual(result["ignore_restoration"]["extra_review"], 16)
        self.assertEqual(result["paired"]["correct_direct_to_extra_review"], 16)
        self.assertEqual(result["paired"]["added_reviews"], 16)
        self.assertEqual(result["paired"]["fixed"] + result["paired"]["lost"], 0)
        self.assertGreater(result["reckless"]["withdrawn_direct_attempts"], 0)
        self.assertEqual(result["adaptive"]["withdrawn_direct_attempts"], 0)

    def test_control_uses_the_unchanged_observation_on_initial_grant(self):
        obs = lifelong.trace(self.runs["adaptive"], 0)["steps"][0]["observation"]
        saved = deepcopy(obs)
        self.assertEqual(renewal.IgnoreRestoration().act(obs), Policy("adaptive").act(obs))
        self.assertEqual(saved, obs)

    def test_source_and_individual_trace_tampering(self):
        run = self.runs["adaptive"]
        cell = {
            "agent": "adaptive",
            "days": 30,
            "slots": 3,
            "session": "decision",
            "dataset_sha256": run["digest"],
            "run_sha256": run["sha256"],
            "summary": run["summary"],
            "matched": run["matched"],
        }
        archive = {
            "seeds": [0],
            "study": "exhibition-1",
            "protocol": lifelong.VERSION,
            "cells": [cell],
        }
        renewal._source(archive, run)
        cell["run_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "archived"):
            renewal._source(archive, run)
        changed = deepcopy(self.runs)
        changed["reckless"]["tapes"][0]["trace_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "trace"):
            renewal._compare(changed)

    def test_verify_cli_refuses_changed_counts_and_overwrite(self):
        data = {"sha256": "test", "totals": {"paired": {"fixed": 0}}}
        with (
            TemporaryDirectory() as tmp,
            patch.object(renewal, "study", return_value=data),
            redirect_stdout(StringIO()) as out,
            redirect_stderr(StringIO()),
        ):
            renewal.main([])
            self.assertEqual(json.loads(out.getvalue()), data)
            good, bad = (Path(tmp) / f"{name}.json" for name in ("good", "bad"))
            renewal.main(["--out", str(good)])
            renewal.main(["--verify", str(good)])
            write_new(bad, {**data, "totals": {}})
            for args in (["--out", str(good)], ["--verify", str(bad)]):
                with self.assertRaises(SystemExit) as err:
                    renewal.main(args)
                self.assertEqual(err.exception.code, 2)
