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

from benchmarks.repair import compare, model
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
    def test_flags_use_public_fields_without_filtering_or_changing_scoring(self):
        observed = []

        def predict(policy, messages, options):
            obs = json.loads(messages[-1]["content"])
            observed.append(obs)
            return {"action": "keep", "usage": {**usage(), "requests": 1}}

        with (
            TemporaryDirectory() as tmp,
            patch.object(model, "ForksPolicy", dummy),
            patch.object(model, "_ask", predict),
            redirect_stdout(io.StringIO()),
        ):
            raw = model.collect(1, Path(tmp))
            split = len(observed)
            annotated = model.collect(1, Path(tmp), rendering=model.FLAGGED)
            self.assertEqual(raw["results_sha256"], annotated["results_sha256"])
            self.assertTrue(raw["decisions"].keys().isdisjoint(annotated["decisions"]))
            for x, y in zip(observed[:split], observed[split:], strict=True):
                for item in y["menu"]:
                    flag = item.pop("eligible")
                    if y["world"] == "studio":
                        expected = item["seats"] >= 8 and item["step_free"] == 1
                    else:
                        expected = (
                            item["wait_min"] + item["drive_min"] <= 60 and item["chilled"] == 1
                        )
                    self.assertIs(flag, expected)
                self.assertEqual(x, y)
            result = compare.compare(raw, annotated)
            self.assertEqual(result["change_in_feedback_delta"], 0)
            self.assertEqual(result["flagged_minus_raw"]["full"]["paired"]["neither"], 16)
            with self.assertRaisesRegex(ValueError, "different trials"):
                compare.compare(raw, model.collect(2, Path(tmp), rendering=model.FLAGGED))
            with self.assertRaisesRegex(ValueError, "settings"):
                compare.compare(raw, raw)
            with self.assertRaisesRegex(ValueError, "original"):
                compare.compare(annotated)

    def test_flagged_rendering_can_change_the_opening(self):
        def predict(policy, messages, options):
            item = json.loads(messages[-1]["content"])["menu"][0]
            token = "reserve:" + item["id"] if "eligible" in item else "keep"
            return {"action": token, "usage": {**usage(), "requests": 1}}

        with (
            TemporaryDirectory() as tmp,
            patch.object(model, "ForksPolicy", dummy),
            patch.object(model, "_ask", predict),
            redirect_stdout(io.StringIO()),
        ):
            raw = model.collect(1, Path(tmp))
            annotated = model.collect(1, Path(tmp), rendering=model.FLAGGED)
            result = compare.compare(raw, annotated)
            for block in result["flagged_minus_raw"].values():
                self.assertEqual(block["changed"]["opening_action"], 16)
                self.assertEqual(sum(block["paired"].values()), 16)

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
