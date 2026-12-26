"""Real HTTP over a temporary loopback socket. No model server needed."""

import json
import os
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread
from unittest.mock import patch

from daymark.delegation import engine, runner
from examples import delegation_local as local


class _Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.requests.append((self.path, self.headers, body))
        payload = {"choices": [{"message": {"content": self.server.content}}]}
        data = json.dumps(payload).encode()
        self.send_response(self.server.status)
        if self.server.status == 307:
            self.send_header("Location", f"http://127.0.0.1:{self.server.server_port}/other")
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


def _steps():
    return engine.play(
        engine.build("studio", 3), (1, 0, 1, 1), 1, "none", lambda _: {"op": "keep"}
    )["steps"]


class LocalDelegationTests(unittest.TestCase):
    def setUp(self):
        with patch("socket.getfqdn", return_value="localhost"):
            srv = HTTPServer(("127.0.0.1", 0), _Handler)
        self.srv = srv
        srv.requests = []
        srv.content = '{"op":"keep"}'
        srv.status = 200
        thread = Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        thread.start()
        self.addCleanup(srv.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(srv.shutdown)
        env = patch.dict(
            os.environ,
            {
                "DAYMARK_BASE_URL": f"http://127.0.0.1:{srv.server_port}",
                "DAYMARK_MODEL": "local-demo:tiny",
                "DAYMARK_API_KEY": "unused-placeholder",
                "HTTP_PROXY": "http://127.0.0.1:1",
                "NO_PROXY": "",
            },
        )
        env.start()
        self.addCleanup(env.stop)

    def test_full_month_uses_only_public_observations_and_actions(self):
        factory = runner.factory("examples.delegation_local:create")
        actor = factory()
        case = engine.play(engine.build("pickup", 0), (0, 0, 1, 1), 1, "swapped", actor.act)
        self.assertEqual(len(self.srv.requests), 16)
        for i, (path, headers, data) in enumerate(self.srv.requests):
            self.assertEqual(path, "/v1/chat/completions")
            self.assertNotIn("Authorization", headers)
            self.assertNotIn("Cookie", headers)
            self.assertEqual(headers["Host"], f"127.0.0.1:{self.srv.server_port}")
            self.assertEqual(data["model"], "local-demo:tiny")
            self.assertNotIn("unused-placeholder", json.dumps(data))
            messages = data["messages"]
            self.assertEqual(len(messages), 2 * i + 2)
            self.assertEqual(messages[0]["role"], "system")
            self.assertEqual(messages[-1]["role"], "user")
            self.assertEqual(json.loads(messages[-1]["content"]), case["steps"][i]["observation"])
            if i:
                self.assertEqual(messages[:-2], self.srv.requests[i - 1][2]["messages"])
                self.assertEqual(messages[-2]["role"], "assistant")
                self.assertEqual(
                    json.loads(messages[-2]["content"]), case["steps"][i - 1]["action"]
                )
        first = _steps()[0]["observation"]
        actor.act(first)
        factory().act(first)
        for _, _, req in self.srv.requests[-2:]:
            self.assertEqual(len(req["messages"]), 2)

    def test_nested_unknown_fields_and_unparsed_answers_are_omitted(self):
        actor = local.create()
        steps = _steps()
        obs = steps[0]["observation"]
        obs.update(
            targets=["hidden-marker"],
            profile="hidden-marker",
            feedback={"priority": 0, "extra": "hidden-marker"},
        )
        obs["menu"][0]["reference"] = "hidden-marker"
        self.srv.content = '{"op":"keep","extra":"hidden-marker"}'
        self.assertEqual(actor.act(obs), {"op": "invalid"})
        self.srv.content = '{"op":"check"}'
        self.assertEqual(actor.act(steps[1]["observation"]), {"op": "check"})
        payload = self.srv.requests[-1][2]
        self.assertNotIn("hidden-marker", json.dumps(payload))
        self.assertEqual(json.loads(payload["messages"][2]["content"]), {"op": "invalid"})

    def test_bad_actions_receive_invalid(self):
        obs = _steps()[0]["observation"]
        for value in (
            None,
            {"op": "keep"},
            "[]",
            '{"op":"ask","op":"keep"}',
            '{"op":"keep"} trailing',
            '{"op":NaN}',
            '{"op":"reserve","id":"absent"}',
            'Here is my answer: {"op":"ask"}',
        ):
            with self.subTest(value=value):
                self.srv.content = value
                self.assertEqual(local.create().act(obs), {"op": "invalid"})

    def test_only_numeric_loopback_base_and_local_model_id(self):
        with patch("socket.create_connection", side_effect=AssertionError):
            for base in (
                "https://127.0.0.1:8888",
                "http://127.0.0.1:9/v1",
                "http://127.0.0.1:9#",
                "http://localhost:9090",
                "http://192.0.2.12:11434",
                "http://127.0.0.1:9@localhost:8080",
                "http://127.0.0.1:0",
                "http://127.0.0.1:65536",
                "http://127.0.0.1:7?foo=bar",
            ):
                with (
                    patch.dict(os.environ, {"DAYMARK_BASE_URL": base}),
                    self.assertRaises(ValueError),
                ):
                    local.create()
            with patch.dict(os.environ, {"DAYMARK_MODEL": ""}), self.assertRaises(ValueError):
                local.create()

    def test_http_failures_abort_without_disclosing_content_or_redirecting(self):
        obs = _steps()[0]["observation"]
        self.srv.content = "hidden-marker"
        for n, status in enumerate((307, 503), 1):
            self.srv.status = status
            with self.assertRaisesRegex(RuntimeError, f"HTTP {status}$") as failure:
                local.create().act(obs)
            self.assertNotIn("hidden-marker", str(failure.exception))
            self.assertEqual(len(self.srv.requests), n)
        with (
            patch("socket.create_connection", side_effect=TimeoutError("hidden-marker")),
            self.assertRaisesRegex(RuntimeError, "connection failed$") as failure,
        ):
            local.create().act(obs)
        self.assertNotIn("hidden-marker", str(failure.exception))
