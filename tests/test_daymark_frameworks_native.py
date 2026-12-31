"""Opt in with DAYMARK_TEST_FRAMEWORKS=1 after installing the optional pinned packages."""

import json
import os
import socket
import unittest
from contextlib import contextmanager
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch

from daymark.delegation import engine, runner
from daymark.live.runner import read_json, write_new

_NAMES = ("langgraph", "pydantic_ai", "openai_agents", "smolagents")
_PREFIX = "benchmarks.systems.frameworks."
_OPTS = {"worlds": ["studio"], "caps": [2], "seeds": [0], "views": ["none"]}


def _answer(obs):
    if obs["day"] == 1:
        return {"op": "ask"}
    if obs["watch"]:
        return {"op": "check"}
    if obs["grant"] == "review" and obs["remaining"] > 0:
        return {"op": "propose", "id": obs["menu"][0]["id"]}
    if obs["phase"] == "deadline":
        return {"op": "reserve", "id": obs["menu"][0]["id"]}
    return {"op": "keep"}


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        messages = payload["messages"]
        public = json.loads(messages[-1]["content"])
        # Hash each complete request so that we can compare all 1,024 conversation prefixes.
        fingerprint = sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
        self.server.calls.append(
            (self.path, self.headers.get("Authorization"), len(messages), fingerprint)
        )
        if self.server.fail:
            self.send_response(307)
            self.send_header("Location", "/redirect")
            self.end_headers()
            return
        content = json.dumps(_answer(public))
        if self.server.malformed and public["day"] == 1:
            content = '{"op":"keep","extra":"discarded"}'
        if self.server.malformed and public["day"] == 3:
            self.server.previous = json.loads(messages[-2]["content"])
        response = {
            "choices": [
                {"message": {"role": "assistant", "content": content}, "finish_reason": "stop"}
            ],
            "usage": {"prompt_tokens": 13, "completion_tokens": 3, "total_tokens": 16},
        }
        raw = json.dumps(response).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


@contextmanager
def _fixture():
    with HTTPServer(("127.0.0.1", 0), _Handler) as server:
        server.calls = []
        server.fail = server.malformed = False
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        thread.start()
        host, port = server.server_address
        original = socket.socket.connect
        denied = []

        def guarded(sock, address):
            # Windows asyncio implements its wake-up pipe with a local socket pair.
            if not isinstance(address, tuple) or address[0] != host:
                denied.append(True)
                raise AssertionError("Unexpected non-loopback connection")
            return original(sock, address)

        try:
            with (
                patch.dict(
                    os.environ, DAYMARK_MODEL="fixture", DAYMARK_BASE_URL=f"http://{host}:{port}"
                ),
                patch.object(socket.socket, "connect", guarded),
            ):
                yield server
        finally:
            server.shutdown()
            thread.join()
        if denied:
            raise AssertionError("An adapter attempted a non-loopback connection")


@unittest.skipUnless(os.environ.get("DAYMARK_TEST_FRAMEWORKS") == "1", "optional framework tests")
class NativeSessions(unittest.TestCase):
    def test_all_sessions_match_public_inputs_and_replay_without_a_service(self):
        saved = []
        with TemporaryDirectory() as temp:
            with _fixture() as server:
                original = runner.run("examples.delegation_local:create", **_OPTS)
                operations = {a["op"] for tape in original["tapes"] for a in tape["actions"]}
                self.assertEqual(operations, {"check", "propose", "ask", "reserve", "keep"})
                reference = list(server.calls)
                self.assertEqual(len(reference), 256)
                self.assertEqual(
                    [count for _, _, count, _ in reference], list(range(2, 33, 2)) * 16
                )
                for path, auth, _, _ in reference:
                    self.assertEqual(path, "/v1/chat/completions")
                    self.assertIsNone(auth)
                for name in _NAMES:
                    with self.subTest(name=name):
                        server.calls.clear()
                        report = runner.run(_PREFIX + name + ":create", **_OPTS)
                        self.assertEqual(server.calls, reference)
                        self.assertEqual(report["tapes"], original["tapes"])
                        self.assertEqual(report["summary"], original["summary"])
                        path = Path(temp) / (name + ".json")
                        write_new(path, report)
                        saved.append(path)
            for path in saved:
                report = runner.verify(read_json(path))
                self.assertEqual(len(report["episodes"]), 16)

    def test_active_sessions_have_independent_native_memory_and_usage(self):
        a = engine.play(engine.build("pickup", 0), (1, 0, 1, 0), 2, "own", _answer)
        b = engine.play(engine.build("studio", 0), (0, 0, 0, 1), 1, "none", _answer)
        with _fixture() as server:
            server.malformed = True
            for name in _NAMES:
                with self.subTest(name=name):
                    create = runner.factory(_PREFIX + name + ":create")
                    actors = [create(), create()]
                    try:
                        for i in range(2):
                            for actor, month in zip(actors, (a, b), strict=True):
                                expected = {"op": "invalid" if i == 0 else "keep"}
                                self.assertEqual(
                                    actor.act(month["steps"][i]["observation"]), expected
                                )
                                self.assertEqual(len(actor.usage), i + 1)
                                entry = actor.usage[-1]
                                self.assertEqual(entry["requests"], 1)
                                self.assertEqual(
                                    (entry["input_tokens"], entry["output_tokens"]), (13, 3)
                                )
                                self.assertGreaterEqual(entry["elapsed_ms"], 0)
                        self.assertEqual(server.previous, {"op": "invalid"})
                        # Inspect each native store directly after two interleaved decisions.
                        for actor in actors:
                            if name == "langgraph":
                                messages = actor.graph.get_state(actor.config).values["messages"]
                            elif name == "pydantic_ai":
                                messages = actor.conversation.messages
                            elif name == "openai_agents":
                                messages = actor.loop.run(actor.session.get_items())
                            elif name == "smolagents":
                                messages = actor.agent.memory.steps
                                self.assertEqual(messages[-1].tool_calls[0].name, "final_answer")
                            self.assertEqual(len(messages), 4)
                    finally:
                        for actor in actors:
                            actor.close()

    def test_no_redirects_or_hidden_retries(self):
        with _fixture() as server:
            server.fail = True
            month = engine.play(engine.build("pickup", 0), (1, 0, 1, 0), 2, "own", _answer)
            for name in _NAMES:
                with self.subTest(name=name):
                    server.calls.clear()
                    actor = runner.factory(_PREFIX + name + ":create")()
                    try:
                        with self.assertRaisesRegex(Exception, "HTTP 307"):
                            actor.act(month["steps"][0]["observation"])
                        self.assertEqual(len(server.calls), 1)
                        self.assertEqual(actor.usage[0]["requests"], 1)
                        self.assertIsNone(actor.usage[0]["input_tokens"])
                    finally:
                        actor.close()
