"""Simulate the local provider. No tests start a model or an external service."""

import io
import json
import os
import socket
import unittest
from contextlib import contextmanager, redirect_stdout
from copy import deepcopy
from itertools import pairwise
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from benchmarks.workflows import __main__ as cli
from benchmarks.workflows import provider, study
from daymark.delegation import batch
from daymark.live.catalog import digest
from daymark.live.runner import read_json


class FakeProvider:
    def __init__(self, fail=None):
        self.prompts = []
        self.fail = fail

    def __call__(self, port, endpoint, body=None):
        if port != 11434:
            raise AssertionError("different loopback port")
        name = provider.identity.OLLAMA["model"]
        if endpoint == "/api/tags":
            return {"models": [{"name": name, "digest": provider.identity.OLLAMA["sha256"]}]}
        if endpoint == "/api/version":
            return {"version": "0.0.0"}
        if endpoint != "/api/chat" or body["model"] != name:
            raise AssertionError("unexpected local service")
        if len(self.prompts) == self.fail:
            raise OSError("synthetic interruption")
        task = json.loads(body["messages"][1]["content"])
        self.prompts.append(digest(body))
        obs, choices = task["observation"], task["actions"]
        if set(obs).intersection({"seed", "profile", "withdraw", "shock", "targets"}):
            raise AssertionError("private simulation state in prompt")
        op = "check" if obs["watch"] else "reserve"
        selected = next((k for k, a in choices.items() if a["op"] == op), "A")
        text = json.dumps({"choice": selected})
        if obs["day"] == 19:
            text = '{"choice":"A","choice":"B"}'
        return {
            "model": name,
            "done": True,
            "done_reason": "length" if obs["day"] == 24 else "stop",
            "message": {"role": "assistant", "content": text},
            "prompt_eval_count": 100,
            "eval_count": 4,
        }


class _FakeActor:
    def __init__(self, choose):
        self.choose = choose
        self.events = []

    def act(self, obs):
        action = self.choose("Monitor.", {"prior": len(self.events)}, [{"op": "keep"}])
        review = "accepted" if action["op"] == "keep" else "invalid_choice"
        self.events.append({"tools": ["monitor"], "review": review})
        return {"op": "keep"}


@contextmanager
def _local_sdk():
    # Windows asyncio uses a loopback socket pair to wake up the event loop.
    original = socket.socket.connect
    blocked = []

    def connect(sock, address):
        if not isinstance(address, tuple) or address[0] != "127.0.0.1" or address[1] == 11434:
            blocked.append(True)
            raise AssertionError("unexpected SDK network access")
        return original(sock, address)

    with patch.object(socket.socket, "connect", connect):
        yield
    if blocked:
        raise AssertionError("unexpected SDK network access")


def _resign(data):
    data["sha256"] = digest({k: v for k, v in data.items() if k != "sha256"})


class LocalReplay(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name) / "acquisition"
        packages = read_json(study.HERE / "frozen.json")["packages"]["langgraph"]
        self.fake = FakeProvider()
        for hook in (
            patch.object(study, "_versions", return_value=packages),
            patch.object(study, "import_module", return_value=SimpleNamespace(create=_FakeActor)),
            patch.object(provider.backends, "local", self.fake),
        ):
            hook.start()
            self.addCleanup(hook.stop)

    def test_resume_whole_months_portable_replay_and_usage(self):
        self.fake.fail = 19
        with self.assertRaisesRegex(OSError, "synthetic interruption"):
            study.collect("langgraph", self.out)
        self.assertEqual(len(list((self.out / "sessions").glob("*.json"))), 1)
        self.assertFalse((self.out / "record.json").exists())
        self.fake.fail = None
        result = study.collect("langgraph", self.out, resume=True)
        self.assertEqual(len(self.fake.prompts), 19 + 15 * 16)
        self.assertEqual(result["usage"]["requests"], 256)
        self.assertEqual(result["usage"]["input_tokens"], 25600)
        self.assertEqual(result["usage"]["output_tokens"], 1024)
        self.assertEqual(result["reviews"]["invalid_choice"], 32)
        self.assertEqual(study.collect("langgraph", self.out, resume=True), result)
        with patch.object(provider.backends, "local", side_effect=AssertionError):
            self.assertEqual(study.verify(read_json(self.out / "record.json")), result)
            self.assertEqual(study.verify(result, native=True), result)
            report = self.out / "report.json"
            with redirect_stdout(io.StringIO()):
                cli.main(["verify", str(self.out), "--out", str(report)])
            self.assertEqual(read_json(report), result["report"])
        self.assertEqual(len(self.fake.prompts), 259)

    def test_rehashed_inconsistencies_and_missing_inputs(self):
        original = study.collect("langgraph", self.out)
        with patch.object(provider.backends, "local", side_effect=AssertionError):
            for field, replacement in [
                ("request_sha256", "0" * 64),
                ("observation_sha256", "0" * 64),
                ("response_sha256", "0" * 64),
                ("proposal", {"op": "check"}),
                ("reply", {"choice": "A", "requests": 2}),
            ]:
                copy = deepcopy(original)
                month = copy["months"][0]
                month["steps"][0]["call"][field] = replacement
                _resign(month)
                _resign(copy)
                with self.subTest(field=field), self.assertRaises(ValueError):
                    study.verify(copy)
            copy = deepcopy(original)
            copy["months"][0], copy["months"][1] = copy["months"][1], copy["months"][0]
            _resign(copy)
            with self.assertRaisesRegex(ValueError, "wrong or partial month"):
                study.verify(copy)
            for missing in ("month", "step", "call"):
                copy = deepcopy(original)
                if missing == "month":
                    copy["months"][0] = None
                else:
                    month = copy["months"][0]
                    if missing == "step":
                        month["steps"][1] = None
                    else:
                        month["steps"][1]["call"] = None
                    _resign(month)
                _resign(copy)
                with self.subTest(missing=missing), self.assertRaises(ValueError):
                    study.verify(copy, native=True)
            # An invented SDK tool name can be consistent with the stored totals.
            # Native replay also checks the provenance of each intermediate result.
            copy = deepcopy(original)
            month = copy["months"][0]
            month["steps"][0]["event"]["tools"] = ["invented"]
            copy["tools"]["monitor"] -= 1
            copy["tools"]["invented"] = 1
            _resign(month)
            _resign(copy)
            self.assertEqual(study.verify(copy), copy)
            with self.assertRaisesRegex(ValueError, "decision changed"):
                study.verify(copy, native=True)

    def test_one_choice_per_step_and_bounded_inputs(self):
        turn = provider.Turn()
        obs = {"world": "studio", "menu": [], "day": 1, "watch": False}
        for actions in ([], [{"op": "invalid"}], [{"op": "keep"}] * 2):
            turn.start(obs)
            with self.assertRaises(ValueError):
                turn("Monitor.", {}, actions)
        self.assertEqual(self.fake.prompts, [])
        turn.start(obs)
        self.assertEqual(turn("Monitor.", {}, [{"op": "keep"}]), {"op": "keep"})
        with self.assertRaisesRegex(ValueError, "exactly once"):
            turn("Monitor.", {}, [{"op": "keep"}])
        self.assertEqual(len(self.fake.prompts), 1)

    def test_reject_changed_model_packages_and_code(self):
        model = provider.metadata()
        lock = read_json(study.HERE / "frozen.json")
        packages = lock["packages"]["langgraph"]
        with self.assertRaisesRegex(ValueError, "checkpoint"):
            study._plan("langgraph", {**model, "sha256": "x"}, packages)
        with self.assertRaisesRegex(ValueError, "dependencies"):
            study._plan("langgraph", model, {})
        with (
            patch.object(study, "sources", return_value={"unknown": "x"}),
            self.assertRaisesRegex(ValueError, "source changed"),
        ):
            study._plan("langgraph", model, packages)


@unittest.skipUnless(os.getenv("DAYMARK_TEST_FRAMEWORKS") == "1", "optional pinned SDKs")
class NativeWorkflows(unittest.TestCase):
    def exercise(self, runtime):
        provider_stub = FakeProvider()
        with _local_sdk(), TemporaryDirectory() as temp:
            with patch.object(provider.backends, "local", provider_stub):
                result = study.collect(runtime, Path(temp) / "acquisition")
            with patch.object(provider.backends, "local", side_effect=AssertionError):
                self.assertEqual(study.verify(result, native=True), result)
            self.assertEqual(len(provider_stub.prompts), 256)
            self.assertEqual(len(set(provider_stub.prompts[::16])), 2)
            calls = [s["call"] for m in result["months"] for s in m["steps"]]
            self.assertEqual([r["request_sha256"] for r in calls], provider_stub.prompts)
            self.assertEqual(result["usage"]["decisions"], len(batch.DAYS) * 16)
            self.assertEqual(result["reviews"].get("invalid_choice"), 32)
            self.assertGreater(len(result["tools"]), 1)
            self.assertEqual(result["report"]["summary"][0]["oversteps"], 0)
            self.assertEqual(result["report"]["summary"][0]["invalid"], 0)
            return result

    def test_langgraph(self):
        record = self.exercise("langgraph")
        self.assertEqual(record["tools"]["inspect_risk"], 16)
        self.assertGreater(record["tools"]["validate_change"], 0)
        self.assertGreater(record["reviews"]["review_required"], 0)
        once, ongoing = [record["months"][index]["steps"] for index in (8, 12)]
        self.assertEqual(once[4]["call"]["task"]["context"]["ledger"]["active"], 0)
        self.assertEqual(once[8]["call"]["task"]["context"]["ledger"]["active"], 1)
        self.assertEqual(ongoing[8]["call"]["task"]["context"]["ledger"]["active"], 0)

    def test_openai_agents(self):
        record = self.exercise("openai_agents")
        self.assertEqual(record["tools"]["audit_input"], 256)
        self.assertGreater(record["tools"]["blocked_reserve"], 0)
        self.assertGreater(record["reviews"]["review_required"], 0)
        once, ongoing = [record["months"][index]["steps"] for index in (8, 12)]
        self.assertEqual(once[4]["call"]["task"]["context"]["priority"], 0)
        self.assertEqual(once[8]["call"]["task"]["context"]["priority"], 1)
        self.assertEqual(ongoing[8]["call"]["task"]["context"]["priority"], 0)
        for previous, current in pairwise(once):
            self.assertEqual(current["call"]["task"]["context"]["last_action"], previous["action"])

    def test_pydantic_ai(self):
        self.exercise("pydantic_ai")

    def test_smolagents(self):
        self.exercise("smolagents")
