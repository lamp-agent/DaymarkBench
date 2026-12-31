"""Verify the actual wire contract with a bounded, deterministic local fixture."""

import copy
import io
import json
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from benchmarks.panel.identity import OLLAMA
from benchmarks.systems import study, transport
from daymark.delegation import engine
from daymark.live.catalog import digest
from examples.delegation_local import create

MODEL = {
    **OLLAMA,
    "server": "0.40.24",
    "format": "json",
    "options": transport.CONFIG,
    "system_sha256": digest(transport._SYSTEM),
    "think": False,
}


def hold(port, request):
    n = len(request["messages"])
    return {
        "choices": [{"message": {"content": '{"op":"keep"}'}}],
        "usage": {"prompt_tokens": n, "completion_tokens": 7},
    }


class WireTest(unittest.TestCase):
    def test_real_requests_and_recording(self):
        with (
            TemporaryDirectory() as temp,
            redirect_stdout(io.StringIO()),
            patch.object(transport, "metadata", return_value=MODEL),
            patch.object(transport, "completion", side_effect=hold) as calls,
        ):
            archive = study.collect("python", Path(temp) / "sessions")
            self.assertEqual(calls.call_count, 256)
            again = study.collect("python", Path(temp) / "sessions", resume=True)
            self.assertEqual(calls.call_count, 256)
        self.assertEqual(archive, again)
        self.assertEqual(len(study.replay(archive)["tapes"]), 16)
        for field in (
            "actions",
            "usage",
            "requests_sha256",
            "context",
            "time",
            "origin",
            "adapter",
        ):
            bad = copy.deepcopy(archive)
            if field == "actions":
                bad[field][0][0] = {"op": "ask"}
            elif field == "usage":
                bad[field][0][0][0] = 0
            elif field == "origin":
                del bad["model"]["provider"]
            elif field == "context":
                bad["usage"][0][0][0] = 16383
            elif field == "time":
                bad["usage"][0][0][2:] = [30, 10]
            else:
                bad[field] = "0" * 64
            del bad["sha256"]
            bad["sha256"] = digest(bad)
            with self.assertRaises(ValueError):
                study.replay(bad)

    def test_unplanned_requests_rejected_and_runtime_cannot_substitute(self):
        class Misleading:
            def __init__(self):
                self.actual = create()
                self.usage = self.actual.usage

            def act(self, obs):
                self.actual.act(obs)
                return {"op": "ask"}

        with transport.server(lambda req: hold(0, req)) as server:
            with self.assertRaisesRegex(RuntimeError, "409"):
                create()._request()
            actor = transport.CheckedSession(Misleading, server)
            with self.assertRaisesRegex(ValueError, "changed model action"):
                engine.play(engine.build("studio", 1), (0, 0, 1, 1), 1, "own", actor.act)

    def test_response_near_context_limit_aborts(self):
        response = {
            "done": True,
            "model": transport.MODEL,
            "prompt_eval_count": 16360,
            "eval_count": 3,
            "message": {"content": "{}"},
        }
        payload = {"messages": []}
        with patch.object(transport, "local", return_value=response):
            with self.assertRaisesRegex(ValueError, "truncation"):
                transport.completion(12345, payload)
            response.update(prompt_eval_count=222, done_reason="length")
            result = transport.completion(12345, payload)
        self.assertEqual(json.loads(json.dumps(result))["choices"][0]["message"]["content"], "")
