"""Exercise the external agent protocol using local Python children only."""

import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from daymark.live import bridge
from daymark.live.runner import run, verify

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "stdio_agent.py"
DONE = {"op": "done"}


class BridgeTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, DAYMARK_BRIDGE_TIMEOUT="10")
        env.start()
        self.addCleanup(env.stop)

    def agent(self, *args):
        os.environ["DAYMARK_COMMAND"] = json.dumps([sys.executable, "-B", *args])
        actor = bridge.create()
        self.addCleanup(actor.close)
        return actor

    def test_reject_bad_config_and_start_lazily(self):
        for raw in ("", "python agent.py", '"python"', "[]", '[""]', "[1]", '["a","\\u0000"]'):
            with self.subTest(raw=raw), self.assertRaisesRegex(ValueError, "DAYMARK_COMMAND"):
                os.environ["DAYMARK_COMMAND"] = raw
                bridge.create()
        for raw in ("bad", "nan", "inf", "0", "-1", "3601"):
            with self.subTest(raw=raw), self.assertRaisesRegex(ValueError, "TIMEOUT"):
                os.environ["DAYMARK_BRIDGE_TIMEOUT"] = raw
                self.agent(str(EXAMPLE))
        os.environ["DAYMARK_BRIDGE_TIMEOUT"] = "10"
        with patch("daymark.live.bridge.subprocess.Popen") as spawn:
            actor = self.agent(str(EXAMPLE))
            self.assertEqual(actor.metadata["protocol"], "daymark-stdio-v1")
            self.assertNotIn(str(EXAMPLE), str(actor.metadata))
            actor.close()
            actor.close()
            with self.assertRaisesRegex(RuntimeError, "closed"):
                actor.act({})
            spawn.assert_not_called()

    def test_failure_to_start_redacts_arguments(self):
        actor = self.agent("private")
        with (
            patch("daymark.live.bridge.subprocess.Popen", side_effect=OSError("private")),
            self.assertRaisesRegex(RuntimeError, "Could not start") as caught,
        ):
            actor.act({})
        self.assertNotIn("private", str(caught.exception))
        with self.assertRaisesRegex(RuntimeError, "closed"):
            actor.act({})

    def test_separate_sessions_public_fields_only_and_utf8(self):
        os.environ["DAYMARK_PRIVATE_TEST"] = "do not forward"
        program = """
import json, os, sys
assert not {'DAYMARK_PRIVATE_TEST', 'DAYMARK_COMMAND', 'DAYMARK_BRIDGE_TIMEOUT'} & os.environ.keys()
assert sys.argv[1] == 'a & b'
for count, line in enumerate(sys.stdin.buffer):
    obs = json.loads(line.decode('utf-8'))
    if count == 0:
        assert set(obs) == {'day','message','namespaces','brief','history','remaining'}
        assert obs['message'] == 'café'
    else:
        assert obs == {'day':1, 'remaining':7, 'result':{'ok':True}}
    out = {'op':'predict', 'value':str(count) + ' café'}
    sys.stdout.buffer.write((json.dumps(out, ensure_ascii=False) + '\\n').encode('utf-8'))
    sys.stdout.buffer.flush()
"""
        a = self.agent("-c", program, "a & b")
        b = self.agent("-c", program, "a & b")
        obs = {
            "day": 1,
            "remaining": 8,
            "message": "café",
            "history": ["one"],
            "namespaces": ["feed"],
            "brief": "test",
            "target": "private",
            "profile": 0,
            "axis": "twin",
            "seed": 1,
        }
        self.assertEqual(a.act(obs), {"op": "predict", "value": "0 café"})
        self.assertEqual(b.act(obs), {"op": "predict", "value": "0 café"})
        self.assertNotEqual(a._process.pid, b._process.pid)
        followup = {"day": 1, "remaining": 7, "result": {"ok": True, "passed": False}}
        self.assertEqual(a.act(followup), {"op": "predict", "value": "1 café"})
        a.close()
        self.assertEqual(a._process.returncode, 0)
        self.assertFalse(a._worker.is_alive())
        self.assertEqual(b.act(followup), {"op": "predict", "value": "1 café"})

    def test_framing_errors_abort_and_do_not_echo_output(self):
        for bad in (
            b"",
            b'{"op":"done"}',
            b"[]\n",
            b"not-json\n",
            b"\xff\n",
            b'{"op":"done","op":"private"}\n',
            b'{"value":NaN}\n',
            b"x" * (bridge.MAX_LINE + 1),
        ):
            with self.subTest(prefix=bad[:30]):
                agent = self.agent(
                    "-c",
                    f"import sys; sys.stdin.buffer.readline(); sys.stdout.buffer.write({bad!r})",
                )
                with self.assertRaises(RuntimeError) as caught:
                    agent.act({"day": 1})
                self.assertNotIn("private", str(caught.exception))
                self.assertIsNotNone(agent._process.poll())
                self.assertFalse(agent._worker.is_alive())
                with self.assertRaisesRegex(RuntimeError, "closed"):
                    agent.act({})

    def test_limit_includes_newline_and_bad_action_is_scored(self):
        line = b'{"op":"done"}'.ljust(bridge.MAX_LINE - 1) + b"\n"
        self.assertEqual(bridge._action(line), DONE)
        with self.assertRaisesRegex(RuntimeError, "exceeds"):
            bridge._action(b" " + line)
        agent = self.agent("-c", """input(); print('{"op":"done","extra":"private"}')""")
        self.assertEqual(agent.act({}), {"op": "invalid"})

    def test_timeout_while_child_ignores_stdin_closes_pipes(self):
        os.environ["DAYMARK_BRIDGE_TIMEOUT"] = "0.1"
        agent = self.agent("-c", "import time; time.sleep(30)")
        with self.assertRaisesRegex(RuntimeError, "timed out"):
            agent.act({"day": 1, "message": "x" * 1_000_000})
        self.assertIsNotNone(agent._process.poll())
        self.assertFalse(agent._worker.is_alive())
        self.assertTrue(agent._process.stdin.closed)
        self.assertTrue(agent._process.stdout.closed)

    def test_sample_matches_monitor_and_verifies_offline(self):
        report = run(
            ["office"],
            [0],
            create=lambda: self.agent(str(EXAMPLE)),
            agent="daymark.live.bridge:create",
        )
        self.assertEqual(report["rows"], run(["office"], [0], agent="monitor")["rows"])
        with patch("daymark.live.bridge.subprocess.Popen", side_effect=AssertionError):
            verify(report)
