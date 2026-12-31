"""The OpenClaw adapter can only use the synthetic month and a local model."""

import json
import os
import tempfile
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread
from unittest.mock import Mock, patch

from benchmarks.systems import openclaw
from daymark.delegation import engine, runner
from examples import delegation_local


def _envelope(content, usage=None):
    return json.dumps({"choices": [{"message": {"content": content}}], "usage": usage}).encode()


def _first():
    episode = engine.play(
        engine.build("studio", 3), (1, 0, 1, 0), 1, "own", lambda _: {"op": "keep"}
    )
    return episode["steps"][0]["observation"]


class AdapterTests(unittest.TestCase):
    def test_install_pin_and_no_inherited_credentials(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            package = root / "node_modules" / "openclaw"
            package.mkdir(parents=True)
            entry = package / "openclaw.mjs"
            entry.touch()
            pkg = package / "package.json"
            with (
                patch.dict(
                    os.environ,
                    {
                        "DAYMARK_OPENCLAW": str(entry),
                        "NODE_OPTIONS": "unsafe",
                        "OPENCLAW_HOME": "private",
                        "HTTP_PROXY": "private",
                        "OPENAI_API_KEY": "private",
                    },
                ),
                patch.object(openclaw.shutil, "which", return_value=str(root / "node")),
            ):
                for version in ("unknown", openclaw.VERSION):
                    pkg.write_text(
                        json.dumps({"name": "openclaw", "version": version}), encoding="utf-8"
                    )
                    if version != "unknown":
                        node, install = openclaw._settings()
                        self.assertEqual(install, pkg)
                        continue
                    with self.assertRaises(ValueError):
                        openclaw._settings()
                args, env = openclaw._prepare(root, node, install)
                self.assertNotIn("private", env.values())
                self.assertNotIn("NODE_OPTIONS", env)
                self.assertEqual(env["OPENCLAW_HOME"], str(root))
                self.assertIn("--permission", args)
                self.assertEqual(
                    [a for a in args if a.startswith("--allow-")],
                    [f"--allow-fs-read={package.parent}", f"--allow-fs-read={openclaw._WORKER}"],
                )

    def test_second_month_and_context_mismatch_never_reach_model(self):
        with (
            patch.object(openclaw, "_settings", return_value=(None, None)),
            patch.dict(
                os.environ, {"DAYMARK_MODEL": "test", "DAYMARK_BASE_URL": "http://127.0.0.1:12345"}
            ),
        ):
            actor = openclaw.create()
            actor._start = Mock()
            obs = _first()

            def answer(data, key):
                if key == "result":
                    return data["answer"]
                return [
                    {"role": "system", "content": openclaw.SYSTEM},
                    {"role": "user", "content": data["turn"]},
                ]

            actor._call = Mock(side_effect=answer)
            actor._request = Mock(
                return_value=_envelope(
                    '{"op":"keep"}', {"prompt_tokens": 4, "completion_tokens": 3}
                )
            )
            self.assertEqual(actor.act(obs), {"op": "keep"})
            self.assertEqual(actor.usage[0]["input_tokens"], 4)
            self.assertEqual(actor.usage[0]["output_tokens"], 3)
            with self.assertRaisesRegex(RuntimeError, "fresh session"):
                actor.act(obs)
            with self.assertRaisesRegex(RuntimeError, "unexpected conversation"):
                actor.act({**obs, "day": 3})
            self.assertEqual(actor._request.call_count, 1)
            actor.close()

    def test_refuse_bad_worker_frame_or_extra_context_before_host_request(self):
        for line in (
            b"",
            b"[]\n",
            b"{",
            b'{"a":1,"a":2}\n',
            b'{"v":Infinity}\n',
            b"\xff\n",
            b"." * openclaw._MAX_LINE + b"\n",
        ):
            with self.assertRaises(RuntimeError):
                openclaw._decode(line)
        with (
            patch.object(openclaw, "_settings", return_value=(None, None)),
            patch.dict(
                os.environ, {"DAYMARK_MODEL": "test", "DAYMARK_BASE_URL": "http://127.0.0.1:12345"}
            ),
        ):
            actor = openclaw.create()
            actor._start = Mock()
            actor._call = Mock(return_value=[{"role": "system", "content": "unexpected"}])
            actor._request = Mock()
            with self.assertRaisesRegex(RuntimeError, "unexpected conversation"):
                actor.act(_first())
            actor._request.assert_not_called()
            actor.close()
            with self.assertRaisesRegex(RuntimeError, "fresh session"):
                actor.act(_first())

    def test_only_loopback_server(self):
        with patch.object(openclaw, "_settings", return_value=(None, None)):
            for value in (
                "http://example.invalid:80",
                "http://127.0.0.1:99999",
                "http://127.0.0.1:5000/v1",
            ):
                with (
                    patch.dict(os.environ, {"DAYMARK_MODEL": "local", "DAYMARK_BASE_URL": value}),
                    self.assertRaises(ValueError),
                ):
                    openclaw.create()


class _Fixture(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.requests.append((self.path, self.headers, body))
        # Malformed actions are recorded as invalid and never retained verbatim.
        text = '{"op":"keep","extra":"private"}' if len(body["messages"]) == 4 else '{"op":"keep"}'
        response = _envelope(text, {"prompt_tokens": 60, "completion_tokens": 4})
        self.send_response(200)
        self.send_header("Content-Length", str(len(response)))
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(response)


@unittest.skipUnless(os.getenv("DAYMARK_OPENCLAW"), "optional pinned OpenClaw installation")
class OpenClawRuntimeTests(unittest.TestCase):
    def test_sdk_controls_fresh_sessions_over_real_wire(self):
        with patch("socket.getfqdn", return_value="localhost"):
            server = HTTPServer(("127.0.0.1", 0), _Fixture)
        server.requests = []
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        env = {
            "DAYMARK_BASE_URL": f"http://127.0.0.1:{server.server_port}",
            "DAYMARK_MODEL": "local-test",
            "HTTP_PROXY": "http://127.0.0.1:1",
            "OPENAI_API_KEY": "unused-marker",
        }
        with patch.dict(os.environ, env):
            factory = runner.factory("benchmarks.systems.openclaw:create")
            for world in ("pickup", "studio"):
                actor = factory()
                try:
                    episode = engine.play(engine.build(world, 2), (1, 0, 1, 1), 1, "own", actor.act)
                    work = Path(actor._directory.name)
                finally:
                    actor.close()
                self.assertFalse(work.exists())
                self.assertEqual(actor._process.returncode, 0)
                self.assertFalse(actor._thread.is_alive())
                self.assertEqual(len(actor.usage), 16)
                self.assertEqual(len(server.requests), 16)
                history = [{"role": "system", "content": delegation_local._SYSTEM}]
                for step, usage, (path, headers, body) in zip(
                    episode["steps"], actor.usage, server.requests, strict=True
                ):
                    history.append(
                        {
                            "role": "user",
                            "content": json.dumps(
                                delegation_local._visible(step["observation"]),
                                separators=(",", ":"),
                            ),
                        }
                    )
                    self.assertEqual(path, "/v1/chat/completions")
                    self.assertNotIn("Authorization", headers)
                    self.assertNotIn("Cookie", headers)
                    self.assertEqual(
                        body,
                        {
                            "messages": history,
                            "model": "local-test",
                            "temperature": 0,
                            "stream": False,
                            "response_format": {"type": "json_object"},
                        },
                    )
                    history.append(
                        {
                            "role": "assistant",
                            "content": json.dumps(step["action"], separators=(",", ":")),
                        }
                    )
                    self.assertEqual(
                        usage,
                        {
                            "requests": 1,
                            "input_tokens": 60,
                            "output_tokens": 4,
                            "elapsed_ms": usage["elapsed_ms"],
                        },
                    )
                    self.assertGreaterEqual(usage["elapsed_ms"], 0)
                self.assertTrue(episode["steps"][1]["invalid"])
                server.requests.clear()
