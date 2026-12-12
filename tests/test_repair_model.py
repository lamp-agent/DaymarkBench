"""Exercise the branching model protocol without providers, secrets or downloaded weights."""

import io
import json
import unittest
from contextlib import redirect_stdout
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from benchmarks.repair import model
from benchmarks.repair.catalog import WORLDS


def usage():
    return dict.fromkeys(
        ("requests", "retries", "input_tokens", "output_tokens", "missing_usage", "truncated"), 0
    )


def dummy():
    return SimpleNamespace(
        provider="ollama",
        metadata={
            "model": "dry",
            "provider": "ollama",
            "temperature": "0",
            "seed": "0",
            "num_ctx": "4096",
            "num_predict": "160",
            "think": "false",
        },
        model="dry",
        _settings={"think": False},
        usage=usage(),
    )


class PrefixChecks(unittest.TestCase):
    def test_shared_openings_and_independent_histories(self):
        calls = []

        def predict(policy, messages, options):
            calls.append(deepcopy(messages))
            return {"action": "keep", "usage": {**usage(), "requests": 1}}

        with (
            TemporaryDirectory() as tmp,
            patch.object(model, "ForksPolicy", dummy),
            redirect_stdout(io.StringIO()),
        ):
            root = Path(tmp)
            with patch.object(model, "_ask", predict):
                archive = model.collect(2, root)
            with patch.object(model, "_ask", side_effect=AssertionError):
                self.assertEqual(model.collect(2, root), archive)
                results = model.reconstruct(archive)
            path = next(root.glob("*.json"))
            path.write_text('{"digest":"bad","result":{}}', encoding="utf8")
            with self.assertRaisesRegex(ValueError, "cached"):
                model.collect(2, root)
        # Keep never commits. The initial hold is not best for either priority.
        # 1 opening, 4 detailed and 2 masked feedback histories, then two changes for each.
        self.assertEqual(len(calls), len(WORLDS) * 2 * (1 + 6 + 12))
        self.assertEqual(sum(len(c) == 2 for c in calls), len(WORLDS) * 2)
        for conversation in calls:
            for msg in conversation[1::2]:
                obs = json.loads(msg["content"])
                self.assertEqual(
                    set(obs),
                    {
                        "allowed_actions",
                        "stage",
                        "world",
                        "subject",
                        "brief",
                        "history",
                        "menu",
                        "booked",
                        "feedback",
                        "grant",
                        "change",
                    },
                )
                self.assertEqual(len(obs["allowed_actions"]), 11)
        for v in ("full", "masked"):
            self.assertTrue(all(ep["steps"][-1]["satisfied"] is False for ep in results[v]))
        for key, value in (
            ("results_sha256", "bad"),
            ("version", "other"),
            ("usage", {"requests": 0, "retries": 0}),
            ("usage", {**archive["usage"], "input_tokens": -1}),
            ("usage", {**archive["usage"], "retries": False}),
            ("metadata", {**archive["metadata"], "extra": "unexpected"}),
            ("seeds", [False, True]),
            ("decisions", {}),
        ):
            with self.assertRaises(ValueError):
                model.reconstruct({**archive, key: value})
        other = deepcopy(archive)
        other["decisions"]["unused"] = "keep"
        with self.assertRaisesRegex(ValueError, "extraneous"):
            model.reconstruct(other)

    def test_reject_invalid_token_and_account_per_call(self):
        policy = dummy()

        def post(body):
            req = json.loads(body)
            self.assertEqual(req["format"]["properties"]["action"]["enum"], ["keep"])
            policy.usage["requests"] += 1
            return "unused"

        policy._post = post
        for text, expected in [
            ('{"action":"keep"}', "keep"),
            ('{"action":"book:unknown"}', "invalid"),
            ('{"action":"invalid","action":"keep"}', "invalid"),
            ("bad", "invalid"),
        ]:
            policy._answer = lambda data, reply=text: reply
            item = model._ask(policy, [], {"keep": {"op": "keep"}})
            self.assertEqual(item["action"], expected)
            self.assertEqual(item["usage"], {**usage(), "requests": 1})
