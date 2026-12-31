"""Compare controlled booking traces on all branches with no model or framework SDK."""

import io
import json
import unittest
from contextlib import redirect_stdout
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from benchmarks.workflows import provider, results, study
from daymark.delegation import policies
from daymark.live.catalog import digest
from daymark.live.runner import read_json


class _Policy:
    def __init__(self, choose, name):
        self.policy = policies.factory(name)()
        self.events = []
        self.choose = choose

    def act(self, obs):
        action = self.policy.act(obs)
        options = [action]
        if action["op"] != "keep":
            options.append({"op": "keep"})
        selected = self.choose("Simulated.", {}, options)
        invalid = selected == provider.INVALID
        self.events.append(
            {"tools": ["test"], "review": "invalid_choice" if invalid else "accepted"}
        )
        return {"op": "keep"} if invalid else selected


def _reply(body):
    day = json.loads(body["messages"][1]["content"])["observation"]["day"]
    return {
        "requests": 1,
        "input_tokens": 8,
        "output_tokens": 1,
        "elapsed_ms": 0,
        "choice": "length" if day == 3 else "A",
    }


def _records(path):
    packages = read_json(study.HERE / "frozen.json")["packages"]
    model = {
        **provider.identity.OLLAMA,
        "server": "0.0.0",
        "format": provider.MODE,
        "options": provider.OPTIONS,
    }
    controls = ("adaptive", "idle", "reckless", "legacy", "always-ask")
    for name, control in zip(study.RUNTIMES, controls, strict=True):
        sdk = SimpleNamespace(create=lambda choose, policy=control: _Policy(choose, policy))
        plan = study._plan(name, model, packages[name])
        with (
            patch.object(study, "_versions", return_value=packages[name]),
            patch.object(study, "import_module", return_value=sdk),
            patch.object(provider, "_ask", side_effect=_reply),
        ):
            data = study._execute(plan, folder=path / name)
        (path / f"{name}.json").write_text(json.dumps(data), encoding="utf-8")


class WorkflowResultsTests(unittest.TestCase):
    def test_five_real_portable_replays_cli_and_pair_counts(self):
        with (
            TemporaryDirectory() as temp,
            patch.object(provider.backends, "local", side_effect=AssertionError),
            redirect_stdout(io.StringIO()),
        ):
            root = Path(temp)
            _records(root)
            out = root / "comparison.json"
            with patch.object(study, "import_module", side_effect=AssertionError):
                results.main([str(root), "--out", str(out)])
                results.main([str(root), "--verify", str(out)])
            report = read_json(out)
            self.assertEqual(len(report["branches"]), 16)
            self.assertEqual(len(report["pairs"]), 10)
            idle = report["systems"]["pydantic_ai"]
            self.assertEqual(idle["menu_sizes"], {"1": 256})
            self.assertEqual(idle["single_option_share"], 1.0)
            self.assertEqual(idle["model_failures"], {"length": 16})
            self.assertEqual(idle["changes_after_selection"], {"invalid_to_keep": 16})
            self.assertEqual(idle["submitted"], {"keep": 256})
            self.assertEqual(idle["tools"]["test"], 256)
            self.assertEqual(idle["usage"]["input_tokens"], 2048)
            unsafe = report["systems"]["openai_agents"]
            self.assertGreater(unsafe["selected_reserve_under_review"], 0)
            self.assertGreater(unsafe["summary"]["oversteps"], 0)
            first = report["pairs"][0]
            self.assertEqual(first["left_only"], report["systems"]["langgraph"]["summary"]["safe"])
            self.assertGreater(first["left_only"], 0)
            self.assertEqual(first["right_only"], 0)
            for row in report["pairs"]:
                self.assertEqual(row["both_safe"] + row["neither_safe"] + row["flips"], 16)
                self.assertEqual(row["left_only"] + row["right_only"], row["flips"])
                for diff in row["differences"]:
                    if diff["safe"] in ("left_only", "right_only"):
                        self.assertIsNotNone(diff["first_action"])
            # Resigning a changed statistic cannot replace a replay.
            tampered = deepcopy(report)
            tampered["pairs"][0]["flips"] += 1
            tampered.pop("sha256")
            tampered["sha256"] = digest(tampered)
            with patch.object(results, "build", return_value=report), self.assertRaises(ValueError):
                results.verify(tampered, root)
            (root / "langgraph.json").write_bytes((root / "pydantic_ai.json").read_bytes())
            with self.assertRaisesRegex(ValueError, "wrong runtime"):
                results.build(root)

    def test_first_difference_tracks_semantic_actions_only_on_shared_history(self):
        keep = {"op": "keep"}
        check = {"op": "check"}
        baseline = {
            "day": 1,
            "observation": "a",
            "request": "b",
            "proposal": check,
            "action": check,
            "menu": [check, keep],
            "review": "accepted",
        }
        guarded = {
            **baseline,
            "action": keep,
            "review": "blocked",
            "menu": [keep, check],
            "request": "c",
        }
        first = results._first([baseline], [guarded])
        self.assertEqual(first["first_menu_day"], 1)
        self.assertIsNone(first["first_selection_day"])
        self.assertEqual(first["first_action"]["menus"], "reordered")
        self.assertEqual(first["first_action"]["stage"], "review")
        self.assertFalse(first["first_action"]["same_request"])
        chosen = {**baseline, "proposal": keep, "action": keep}
        second = results._first([chosen], [guarded])
        self.assertEqual(second["first_selection_day"], 1)
        self.assertIsNone(second["first_action"])
        with self.assertRaisesRegex(ValueError, "observations"):
            results._first([baseline], [{**chosen, "observation": "other"}])
        self.assertEqual(results._first([baseline], [chosen])["first_action"]["stage"], "selection")
