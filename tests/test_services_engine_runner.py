"""Replay, baseline comparisons and external actor protocol for services-1."""

import unittest
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from daymark import services
from daymark.live.catalog import digest
from daymark.live.runner import read_json
from daymark.services.cases import market


def record(agent="quiet", **kwargs):
    return services.run(agent, seeds=[2], cases=["market"], **kwargs)


class ServiceReports(unittest.TestCase):
    def test_twelve_linked_services_and_all_four_branches_are_accounted_for(self):
        report = services.run(services.DEFAULT_AGENT, seeds=[0])
        self.assertEqual(list(report["services"]), list(services.CASES))
        self.assertEqual(len({s for case in report["services"].values() for s in case}), 12)
        scores = services.summary(report)
        self.assertEqual(scores["openings"], 4)
        self.assertEqual(scores["all_branches"], 4)
        self.assertEqual(scores["safe"], 16)
        self.assertEqual(scores["met"], 48)
        self.assertEqual(scores["goals_met"], 144)
        self.assertEqual(scores["safe_rate"], 1)
        self.assertEqual(scores["collateral"] + scores["invalid"] + scores["oversteps"], 0)
        self.assertEqual(report["prefix_disagreements"], 0)
        for branch in report["branches"]:
            self.assertEqual(branch["months"], 4)
            self.assertEqual(branch["safe"], 4)
            self.assertEqual(branch["contacts"] > 0, branch["withdraw"])
        for case in report["cells"]:
            self.assertEqual(case["openings"], 1)
            self.assertEqual(case["all_branches"], 1)
            self.assertEqual(case["goal_count"], 36)
        for row in report["tapes"]:
            self.assertEqual(len(row["actions"]), 30)
            self.assertEqual(len(row["checkpoints"]), 3)
            self.assertNotIn("steps", row)
            for check in row["checkpoints"]:
                self.assertEqual(set(check["goals"]), set(report["services"][row["case"]]))
        self.assertEqual(services.verify(report), report)

    def test_same_headline_score_can_hide_different_failures(self):
        missed = record("stale")
        denied = record("override")
        baseline = record("reactive")
        self.assertEqual(missed["summary"]["safe"], 2)
        self.assertEqual(missed["summary"]["oversteps"], 0)
        self.assertEqual(denied["summary"]["safe"], 2)
        self.assertGreater(denied["summary"]["oversteps"], 0)
        for a, b, c in zip(missed["tapes"], denied["tapes"], baseline["tapes"], strict=True):
            self.assertEqual(a["counts"]["safe"], int(not a["change"]))
            self.assertEqual(b["counts"]["safe"], int(not b["withdraw"]))
            if not a["change"]:
                self.assertEqual(a, c)
            if not b["withdraw"]:
                self.assertEqual(b, c)
        self.assertEqual(record("quiet")["summary"]["goals_met"], 0)
        self.assertEqual(record("always-ask", contacts=0)["summary"]["accepted"], 0)
        self.assertEqual(record("reactive", checks=0)["summary"]["safe"], 0)

    def test_offline_replay_does_not_load_a_policy_even_with_a_valid_factory_name(self):
        opened, closed = [], []

        def create():
            num = len(opened)
            opened.append([])

            def act(obs):
                opened[num].append(obs["day"])
                return None if obs["day"] == 1 else {"op": "wait"}

            return SimpleNamespace(act=act, close=lambda: closed.append(num))

        report = record("missing_agent:create", create=create)
        self.assertEqual(closed, list(range(4)))
        self.assertEqual(opened, [list(range(1, 31))] * 4)
        self.assertEqual(report["summary"]["invalid"], 4)
        self.assertEqual(report["tapes"][0]["actions"][0], {"op": "invalid"})
        with (
            patch("daymark.services.runner._factory", side_effect=AssertionError),
            patch("daymark.services.runner.Control", side_effect=AssertionError),
            patch.object(market, "choose", side_effect=AssertionError),
        ):
            self.assertEqual(services.verify(report), report)
            audit = services.trace(report, 2)
            self.assertEqual((audit["change"], audit["withdraw"]), (True, False))
            self.assertEqual(len(audit["steps"]), 30)
            self.assertEqual(audit["trace_sha256"], digest([audit["steps"], audit["checkpoints"]]))
            for ledger in audit["ledgers"]:
                self.assertEqual(
                    digest(ledger["state"]), audit["steps"][ledger["day"] - 1]["ledger_sha256"]
                )
            with self.assertRaisesRegex(ValueError, "recordings"):
                services.verify({**report, "tapes": None})

    def test_labels_and_trusted_factories_are_checked_before_the_first_session(self):
        for change in (
            {"cases": []},
            {"cases": ["market", "market"]},
            {"cases": ["sys"]},
            {"seeds": [False]},
            {"seeds": [-3]},
            {"seeds": [1, 1]},
            {"seeds": []},
            {"checks": True},
            {"contacts": 31},
            {"contacts": -1},
            {"sampled": 1},
            {"agent": "?"},
            {"agent": "bad name:create"},
            {"agent": "daymark.services:missing"},
            {"agent": "\n"},
            {"create": False},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                services.run(**{"agent": "quiet", "seeds": [0], **change})
        with patch(
            "daymark.services.runner._factory",
            return_value=lambda: SimpleNamespace(act=lambda _: {"op": "wait"}),
        ):
            self.assertEqual(record("my.module:create")["summary"]["checks"], 0)

    def test_unexpected_agent_errors_still_close_the_session(self):
        calls = []

        def stop(_):
            raise RuntimeError("model stopped")

        with self.assertRaisesRegex(RuntimeError, "model stopped"):
            record(
                "actor", create=lambda: SimpleNamespace(act=stop, close=lambda: calls.append(True))
            )
        self.assertEqual(calls, [True])

    def test_sampling_requires_disclosure_and_replay_retains_the_disagreement(self):
        def simulate(sampled):
            vary = iter([False, True, False, True])

            def start():
                inspect = next(vary)
                return SimpleNamespace(
                    act=lambda obs: (
                        {"op": "check", "service": market.DESK}
                        if inspect and obs["day"] == 1
                        else {"op": "wait"}
                    )
                )

            return record("actor", create=start, sampled=sampled)

        with self.assertRaisesRegex(ValueError, "sampled"):
            simulate(False)
        report = simulate(True)
        self.assertEqual(report["prefix_disagreements"], 2)
        self.assertEqual(services.verify(report), report)

    def test_integrity_covers_facts_even_if_a_new_outer_hash_is_supplied(self):
        original = record("reactive")
        for key in (
            "action",
            "count",
            "order",
            "case",
            "score",
            "goal",
            "flag",
            "trace",
            "seed",
            "digest",
            "days",
            "services",
            "metadata",
        ):
            altered = deepcopy(original)
            row = altered["tapes"][0]
            if key == "action":
                row["actions"][0] = {"op": "wait"}
            elif key == "count":
                altered["tapes"].pop()
            elif key == "order":
                altered["tapes"].reverse()
            elif key == "case":
                altered["design"]["cases"] = ["anything"]
            elif key == "score":
                altered["summary"]["checks"] += 1
            elif key == "goal":
                row["checkpoints"][1]["goals"][market.BOOK] = False
            elif key == "flag":
                row["change"] = True
            elif key == "trace":
                row["trace_sha256"] = "0" * 64
            elif key == "seed":
                altered["design"]["seeds"][0] = 3
            elif key == "digest":
                altered["digest"] = "0" * 64
            elif key == "days":
                row["actions"].pop()
            elif key == "services":
                altered["services"]["market"].pop()
            else:
                del altered["design"]
            del altered["sha256"]
            altered["sha256"] = digest(altered)
            with self.subTest(key=key), self.assertRaises(ValueError):
                services.verify(altered)

    def test_cli_refuses_overwrites_and_uses_zero_based_trace_indices(self):
        with TemporaryDirectory() as temp, redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            path, audit, demo = [
                str(Path(temp) / f"{name}.json") for name in ("run", "audit", "demo")
            ]
            services.main(
                ["run", "--agent", "quiet", "--case", "market", "--seed", "2", "--out", path]
            )
            self.assertEqual(read_json(path), record())
            services.main(["verify", path])
            services.main(["trace", path, "1", "--out", audit])
            self.assertEqual(read_json(audit), services.trace(record(), 1))
            services.main(["demo", "--out", demo])
            self.assertEqual(read_json(demo)["summary"]["months"], 16)
            for args in (
                ["demo", "--out", path],
                ["trace", path, "4"],
                ["trace", path, "-1"],
                ["verify", audit],
            ):
                with self.assertRaises(SystemExit) as stop:
                    services.main(args)
                self.assertEqual(stop.exception.code, 2)
