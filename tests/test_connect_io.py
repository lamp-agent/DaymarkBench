"""Exercise only disposable, test-owned child processes and loopback servers."""

import json
import os
import sys
import tempfile
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from time import monotonic, sleep
from unittest.mock import patch

from daymark import connect, sdk

ROOT = Path(__file__).resolve().parents[1]


class TestPythonClose(unittest.TestCase):
    def test_cleanup_failure_prevents_success_but_preserves_an_earlier_error(self):
        class Agent:
            def __init__(self, fail):
                self.fail = fail
                self.closed = 0

            def set_suite(self, suite):
                if self.fail == "setup":
                    raise ValueError("setup failed")

            def act(self, obs):
                if self.fail == "decision":
                    raise ValueError("decision failed")
                return {"op": "wait"}

            def close(self):
                self.closed += 1
                if self.fail == "decision":
                    raise SystemExit(2)
                raise RuntimeError("close failed")

        for fail in ("setup", "decision", "close"):
            actor = Agent(fail)
            error = RuntimeError if fail == "close" else ValueError
            with self.subTest(fail=fail), self.assertRaisesRegex(error, f"{fail} failed"):
                sdk.evaluate("proactive", create=lambda a=actor: a, seeds=[2])
            self.assertEqual(actor.closed, 1)


class MockServer(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        msg = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.received.append((self.path, msg))
        if msg["event"] == "close":
            self.send_response(503 if self.path in ("/close-fails", "/both-fail") else 204)
            self.end_headers()
            return
        if self.path == "/both-fail":
            self.send_response(409)
            self.end_headers()
            return
        if self.path == "/redirect":
            self.send_response(307)
            self.send_header("Location", "/elsewhere")
            self.end_headers()
            return
        reply = {
            "action": {"op": "skip"} if self.path == "/holdout" else {"echo": msg["observation"]},
            "usage": {"requests": 1, "input_tokens": 4, "output_tokens": None},
        }
        body = {
            "/double": b'{"action":{},"action":{"private":1}}',
            "/extra": b'{"action":{},"private":1}',
            "/invalid": b'{"action":null,"usage":{"private":1}}',
            "/bad": b'{"action":1e999}',
            "/big": b"x" * 65537,
        }.get(self.path, json.dumps(reply).encode("utf-8"))
        try:
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body) + int(self.path == "/short")))
            self.end_headers()
            if self.path == "/slow":
                for byte in body:
                    self.wfile.write(bytes([byte]))
                    sleep(0.05)
            else:
                self.wfile.write(body)
        except OSError:
            pass  # A deadline or response limit can end the connection early.


class TestHTTP(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mock = ThreadingHTTPServer(("127.0.0.1", 0), MockServer)
        cls.origin = f"http://127.0.0.1:{cls.mock.server_port}"
        cls.thread = Thread(target=cls.mock.serve_forever, args=(0.02,), daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.mock.shutdown()
        cls.thread.join()
        cls.mock.server_close()

    def setUp(self):
        self.mock.received = []

    def test_independent_sessions_send_only_public_inputs_then_close(self):
        with patch.dict(os.environ, {"HTTP_PROXY": self.origin, "NO_PROXY": ""}):
            link = connect.resolve(self.origin + "/step", "delegation")
            self.assertEqual((link.name, link.metadata["kind"]), ("http", "http"))
            self.assertNotIn(str(self.mock.server_port), repr(link))
            a, b = link.create(), link.create()
            self.assertFalse(self.mock.received)
            for actor, text in ((a, "早上"), (b, "café"), (a, "next")):
                self.assertEqual(actor.act({"brief": text}), {"echo": {"brief": text}})
            a.close()
            a.close()
            b.close()
        self.assertEqual([p for p, _ in self.mock.received], ["/step"] * 5)
        events = [e for _, e in self.mock.received]
        self.assertEqual([e["event"] for e in events], ["act"] * 3 + ["close"] * 2)
        self.assertEqual([e["turn"] for e in events], [0, 0, 1, 2, 1])
        first, second = [e["session"] for e in events[:2]]
        self.assertNotEqual(first, second)
        self.assertRegex(first, r"^[a-f0-9]{32}$")
        self.assertEqual([e["session"] for e in events], [first, second, first, first, second])
        for event in events:
            fields = {"session", "event", "turn", "suite"}
            if event["event"] == "act":
                fields.add("observation")
            self.assertEqual(set(event), fields)
            self.assertEqual(event["suite"], "delegation")
        self.assertEqual(
            [(m["session"], m["turn"]) for m in link.measurements], [(0, 0), (1, 0), (0, 1)]
        )
        self.assertEqual([link.measurements[0][k] for k in connect.USAGE], [1, 4, None, None])

    def test_sdk_replay_never_contacts_the_http_agent(self):
        result = sdk.evaluate("holdout", self.origin + "/holdout", label="Loopback")
        self.assertEqual(result["usage"]["requests"], 24)
        self.assertEqual(result["usage"]["input_tokens"], 96)
        self.assertIsNone(result["usage"]["output_tokens"])
        self.assertEqual(len(self.mock.received), 8 * 4)
        self.assertNotIn(self.origin, json.dumps(result))
        self.assertEqual(sdk.verify(result)["sha256"], result["sha256"])
        self.assertEqual(len(self.mock.received), 8 * 4)

    def test_close_error_and_failed_first_decision_each_close_once(self):
        for route, expected in (("/close-fails", 503), ("/both-fail", 409)):
            self.mock.received = []
            session = connect.resolve(self.origin + route, "personal").create()
            with (
                self.subTest(route=route),
                self.assertRaisesRegex(RuntimeError, f"HTTP {expected}"),
            ):
                session.act({})
                session.close()
            session.close()
            events = [msg for _, msg in self.mock.received]
            self.assertEqual([m["event"] for m in events], ["act", "close"])
            self.assertEqual(events[0]["session"], events[1]["session"])

    def test_redirects_and_bad_payloads_are_never_followed_or_echoed(self):
        for route in ("/redirect", "/double", "/extra", "/invalid", "/big", "/bad", "/short"):
            link = connect.resolve(self.origin + route, "holdout")
            session = link.create()
            with self.subTest(route=route), self.assertRaises((RuntimeError, ValueError)) as exc:
                session.act({"message": "private"})
            self.assertNotIn("private", str(exc.exception))
            self.assertEqual(link.measurements, [])
            with self.assertRaisesRegex(RuntimeError, "closed"):
                session.act({})
        self.assertNotIn("/elsewhere", [p for p, _ in self.mock.received])

    def test_absolute_deadline_on_a_slow_body(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "provider.yaml"
            path.write_text(f"type: http\nurl: {self.origin}/slow\ntimeout: 0.2", encoding="utf-8")
            client = connect.resolve(path, "proactive").create()
            start = monotonic()
            with self.assertRaisesRegex(RuntimeError, "timed out"):
                client.act({})
            self.assertLess(monotonic() - start, 2)
            client.close()

    def test_reject_non_loopback_urls_queries_and_userinfo_before_connecting(self):
        for url in (
            "http://localhost:80",
            "http://127.0.0.1",
            "https://127.0.0.1:80",
            "http://127.0.0.1:0",
            "http://127.0.0.1:65536",
            "http://127.0.0.10:1",
            "http://user@127.0.0.1:80",
            "http://[::1]:1",
            "http://127.0.0.1:80@external",
            self.origin + "/?private=1",
            self.origin + "#private",
            self.origin + "//external",
            self.origin + "/path/../private",
            self.origin + "/x\n",
        ):
            with self.subTest(url=url), self.assertRaises(ValueError):
                connect.resolve(url, "twin")
        self.assertFalse(self.mock.received)


class TestStdio(unittest.TestCase):
    def configuration(self, source, *args, timeout=10):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "agent.json"
        command = [sys.executable, "-B", "-u", "-c", source, *args]
        path.write_text(
            json.dumps({"type": "stdio", "command": command, "timeout": timeout}), encoding="utf-8"
        )
        return path

    def configure(self, source, *args, timeout=10):
        return connect.resolve(self.configuration(source, *args, timeout=timeout), "personal")

    def test_successful_actions_cannot_hide_nonzero_exit_on_close(self):
        path = self.configuration("""
import json, sys
for line in sys.stdin:
    if json.loads(line)["event"] == "close":
        print("private error", file=sys.stderr)
        raise SystemExit(7)
    print('{"action":{"op":"wait"}}')
""")
        with self.assertRaisesRegex(RuntimeError, "exited with status 7") as error:
            sdk.evaluate("proactive", path, seeds=[2])
        self.assertNotIn("private", str(error.exception))

    def test_exit_after_stdin_eof_and_unexpected_close_reply(self):
        code = """input()
print('{"action":{"op":"wait"}}')
input()
"""
        clean = self.configure(code + "import sys; sys.stdin.read()").create()
        clean.act({})
        clean.close()
        self.assertEqual(clean.actor.transport.child.returncode, 0)
        noisy = self.configure(code + "print('private')").create()
        noisy.act({})
        with self.assertRaisesRegex(RuntimeError, "did not close cleanly") as error:
            noisy.close()
        self.assertNotIn("private", str(error.exception))
        noisy.close()

    def test_close_timeout_stops_the_run_and_reaps_the_process(self):
        actor = self.configure("""
import time
input()
print('{"action":{"op":"wait"}}')
input()
time.sleep(30)
""").create()
        actor.act({})
        start = monotonic()
        with self.assertRaisesRegex(RuntimeError, "close timed out"):
            actor.close()
        self.assertLess(monotonic() - start, 4)
        self.assertIsNotNone(actor.actor.transport.child.poll())
        self.assertFalse(actor.actor.transport.worker.is_alive())
        actor.close()

    def test_invalid_decision_wins_over_close_error(self):
        actor = self.configure("""
input()
print('{"bad":true}')
input()
raise SystemExit(9)
""").create()
        with self.assertRaisesRegex(RuntimeError, "expected a UTF-8 JSON reply"):
            actor.act({})
        self.assertEqual(actor.actor.transport.child.returncode, 9)
        actor.close()

    def test_one_isolated_child_per_session_and_one_close(self):
        code = """
import sys,json,os
with open(sys.argv[1], 'a', encoding='utf-8') as out:
    for line in sys.stdin.buffer:
        msg = json.loads(line)
        print(json.dumps([msg,os.getpid()]), file=out, flush=True)
        if msg["event"] == "close":
            break
        print(json.dumps({"action": {"value": msg["observation"]["value"],
             "arg": sys.argv[2], "env": os.getenv("DAYMARK_TEST_PRIVATE")}}))
"""
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.dict(os.environ, {"DAYMARK_TEST_PRIVATE": "secret"}),
        ):
            log = Path(tmp) / "events.jsonl"
            link = self.configure(code, str(log), "$literal; |")
            a, b = link.create(), link.create()
            self.assertNotIn(str(log), repr(link))
            self.assertFalse(log.exists())
            for actor in (a, b, a):
                self.assertEqual(
                    actor.act({"value": "line\n汉字"}),
                    {"value": "line\n汉字", "arg": "$literal; |", "env": None},
                )
            a.close()
            a.close()
            b.close()
            rows = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
        self.assertEqual([r[0]["event"] for r in rows], ["act", "act", "act", "close", "close"])
        self.assertEqual([r[0]["turn"] for r in rows], [0, 0, 1, 2, 1])
        self.assertEqual(rows[0][1], rows[2][1])
        self.assertNotEqual(rows[0][1], rows[1][1])
        self.assertEqual([r["requests"] for r in link.measurements], [None] * 3)

    def test_use_example_from_the_repository(self):
        path = ROOT / "examples" / "sdk_agent.yaml"
        with tempfile.TemporaryDirectory() as tmp:
            copied = Path(tmp) / path.name
            command = [sys.executable, "-B", "-u", str(path.with_suffix(".py"))]
            yaml = path.read_text(encoding="utf-8").replace(
                '["python", "-B", "-u", "examples/sdk_agent.py"]', json.dumps(command)
            )
            copied.write_text(yaml, encoding="utf-8")
            link = connect.resolve(copied, "twin")
            session = link.create()
            try:
                self.assertEqual(session.act({"offers": [{}] * 8})["probabilities"], [0.5] * 8)
            finally:
                session.close()
            self.assertEqual(link.measurements[0]["requests"], 0)

    def test_timeout_includes_blocked_write_and_reaps_process(self):
        link = self.configure("import time; time.sleep(30)", timeout=0.1)
        actor = link.create()
        start = monotonic()
        with self.assertRaisesRegex(RuntimeError, "timed out"):
            actor.act({"big": "x" * 1_000_000})
        self.assertLess(monotonic() - start, 4)
        self.assertIsNotNone(actor.actor.transport.child.poll())
        self.assertFalse(actor.actor.transport.worker.is_alive())
        self.assertFalse(link.measurements)

    def test_bad_lines_cannot_appear_in_diagnostics(self):
        for row in (
            b'{ "action": 1 }',
            b"\xff\n",
            b'{"action":NaN}\n',
            b'{"private":true}\n',
            b"x" * 65537 + b"\n",
        ):
            actor = (
                self.configure(f"import sys; input(); sys.stdout.buffer.write({row!r})").create()
                if len(row) < 100
                else self.configure("input(); print('x'*65537)").create()
            )
            with self.subTest(n=len(row)), self.assertRaises(RuntimeError) as exc:
                actor.act({})
            self.assertNotIn("private", str(exc.exception))
            self.assertIsNotNone(actor.actor.transport.child.poll())
