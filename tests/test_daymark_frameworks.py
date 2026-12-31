"""Local transport and bookkeeping for the optional framework adapters."""

import json
import os
import unittest
from unittest.mock import patch

from benchmarks.systems.frameworks import common
from daymark.delegation import engine


def observation():
    month = engine.play(engine.build("studio", 0), (0, 1, 1, 1), 1, "own", lambda _: {"op": "keep"})
    return month["steps"][0]["observation"]


class FrameworkContract(unittest.TestCase):
    def setUp(self):
        env = patch.dict(
            os.environ, {"DAYMARK_BASE_URL": "http://127.0.0.1:12345", "DAYMARK_MODEL": "fixture"}
        )
        env.start()
        self.addCleanup(env.stop)

    def test_only_explicit_loopback_and_model(self):
        for url in (
            "",
            "http://localhost:8888",
            "http://127.0.0.1:0",
            "http://127.0.0.1:12345/v1",
            "http://127.0.0.1:65536",
            "https://127.0.0.1:8888",
            "http://127.0.0.1:8888@example.org",
        ):
            with (
                self.subTest(url=url),
                patch.dict(os.environ, DAYMARK_BASE_URL=url),
                self.assertRaises(ValueError),
            ):
                common.Session()
        with patch.dict(os.environ, DAYMARK_MODEL=""), self.assertRaises(ValueError):
            common.Session()

    def test_untrusted_content_cannot_select_tools_or_escape_into_history(self):
        for payload in (
            b"wrong",
            b"[]",
            b'{"choices":[{"message":{"content":8}}]}',
            b'{"choices":[{"message":{"content":"{}","content":"{}"}}]}',
            json.dumps(
                {
                    "choices": [
                        {
                            "message": {
                                "content": '{"op":"keep"}',
                                "tool_calls": [{"name": "ignored"}],
                            }
                        }
                    ]
                }
            ).encode(),
            json.dumps(
                {"choices": [{"message": {"content": '{"op":"check","op":"keep"}'}}]}
            ).encode(),
            json.dumps(
                {"choices": [{"message": {"content": '{"op":"reserve","id":"unknown"}'}}]}
            ).encode(),
        ):
            with self.subTest(payload=payload):
                self.assertEqual(common._reply(payload, observation(), {}), {"op": "invalid"})

    def test_first_turn_count_token_absence_and_no_retries(self):
        obs = observation()
        actor = common.Session()

        def decide(prompt):
            turns = [("system", common.SYSTEM), ("user", prompt)]
            with self.assertRaisesRegex(RuntimeError, "unexpected conversation"):
                actor.complete([turns[0], ("user", "other session")])
            result = actor.complete(turns)
            with self.assertRaisesRegex(RuntimeError, "Only one model call"):
                actor.complete(turns)
            return result

        actor.decide = decide
        raw = {
            "usage": {"prompt_tokens": False, "completion_tokens": -7},
            "choices": [{"message": {"content": '{"op":"keep"}'}}],
        }
        with patch.object(actor, "_request", return_value=json.dumps(raw).encode()) as request:
            self.assertEqual(actor.act(obs), {"op": "keep"})
            request.assert_called_once()
        (row,) = actor.usage
        self.assertEqual(row["requests"], 1)
        self.assertIsNone(row["input_tokens"])
        self.assertIsNone(row["output_tokens"])
        self.assertGreaterEqual(row["elapsed_ms"], 0)
        with self.assertRaisesRegex(RuntimeError, "fresh session"):
            actor.act(obs)
        actor.close()
        with self.assertRaisesRegex(RuntimeError, "fresh session"):
            actor.act({**obs, "day": 3})
