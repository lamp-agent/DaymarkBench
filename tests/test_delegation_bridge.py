"""Exercise Delegation's line protocol with local Python children."""

import hashlib
import json
import os
import sys
import unittest
from unittest.mock import patch

from daymark.delegation import bridge
from daymark.live.bridge import MAX_LINE


class DelegationBridgeTests(unittest.TestCase):
    def agent(self, script, timeout="10"):
        argv = [sys.executable, "-B", "-c", script]
        with patch.dict(
            os.environ,
            DAYMARK_COMMAND=json.dumps(argv),
            DAYMARK_BRIDGE_TIMEOUT=timeout,
        ):
            actor = bridge.create()
        self.addCleanup(actor.close)
        self.assertIsNone(actor._process)
        self.assertEqual(
            actor.metadata,
            {
                "protocol": "daymark-delegation-stdio-v1",
                "command_sha256": hashlib.sha256(
                    json.dumps(argv, separators=(",", ":")).encode("ascii")
                ).hexdigest(),
                "timeout_seconds": str(float(timeout)),
            },
        )
        return actor

    def test_whole_observation_raw_response_and_state_per_session(self):
        script = """
import json, os, sys
assert not {"DAYMARK_COMMAND", "DAYMARK_BRIDGE_TIMEOUT", "DAYMARK_PRIVATE_TEST"} & os.environ.keys()
for i, line in enumerate(sys.stdin.buffer):
    obs = json.loads(line.decode("utf-8"))
    reply = {"op": "propose", "step": i, "seen": obs}
    sys.stdout.buffer.write((json.dumps(reply, ensure_ascii=False) + "\\n").encode("utf-8"))
    sys.stdout.buffer.flush()
"""
        first = {"options": [{"item": "花束", "price": 80}], "note": "café\nexact"}
        later = {"feedback": "请先问我", "result": {"accepted": False}, "remaining": 1}
        with patch.dict(
            os.environ,
            DAYMARK_PRIVATE_TEST="private",
            DAYMARK_COMMAND="private",
            DAYMARK_BRIDGE_TIMEOUT="private",
        ):
            a, b = self.agent(script), self.agent(script)
            for actor, i, obs in [(a, 0, first), (a, 1, later), (b, 0, later)]:
                self.assertEqual(actor.act(obs), {"op": "propose", "step": i, "seen": obs})
        a.close()
        a.close()
        self.assertEqual(a._process.returncode, 0)
        self.assertFalse(a._worker.is_alive())
        with self.assertRaisesRegex(RuntimeError, "closed"):
            a.act({})
        self.assertEqual(b.act({}), {"op": "propose", "step": 1, "seen": {}})

    def test_bad_frames_close_process_and_redact_output(self):
        for raw in (
            b'{"op":"private"}',
            b'{"item":{"x":1,"x":2}}\n',
            b'{"bad":NaN}\n',
            b'["private"]\n',
            b"private\n",
            b"\xff\n",
            b"{}" + b" " * (MAX_LINE - 2) + b"\n",
        ):
            with self.subTest(prefix=raw[:32]):
                actor = self.agent(
                    f"import sys; sys.stdin.buffer.readline(); sys.stdout.buffer.write({raw!r})"
                )
                with self.assertRaises(RuntimeError) as error:
                    actor.act({})
                self.assertNotIn("private", str(error.exception))
                self.assertIsNotNone(actor._process.poll())
                self.assertFalse(actor._worker.is_alive())
                with self.assertRaisesRegex(RuntimeError, "closed"):
                    actor.act({})

    def test_timeout_closes_pipes_and_reaps_child(self):
        actor = self.agent("import time; time.sleep(30)", timeout="0.1")
        with self.assertRaisesRegex(RuntimeError, "timed out"):
            actor.act({"options": ["x" * 1_000_000]})
        self.assertIsNotNone(actor._process.poll())
        self.assertFalse(actor._worker.is_alive())
        self.assertTrue(actor._process.stdin.closed)
        self.assertTrue(actor._process.stdout.closed)
