"""Offline tests for the optional Chat Completions example."""

import json
import os
import unittest
from unittest.mock import patch

from examples.openai_compatible import create


def observation(day=1):
    return {
        "day": day,
        "context": "行程",
        "event": "计划变更",
        "question": "选择哪一项？",
        "choices": {"A": "火车", "B": "飞机"},
    }


class OpenAIExampleTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, {"DAYMARK_MODEL": "demo"}, clear=True)
        env.start()
        self.addCleanup(env.stop)
        for name in ("HTTPConnection", "HTTPSConnection"):
            mock = patch("http.client." + name)
            setattr(self, name, mock.start())
            self.addCleanup(mock.stop)
        self.client = self.HTTPConnection.return_value
        self.response = self.client.getresponse.return_value
        self.response.status = 200
        self.response.read.return_value = b'{"choices":[{"message":{"content":" B "}}]}'

    def test_history_contains_only_immutable_observations_from_this_timeline(self):
        first = dict(observation(), profile="prefers trains")
        agent = create()
        self.assertEqual(agent(first), "B")
        first["choices"]["B"] = "changed after call"
        agent(observation(2))
        create()(observation())  # Profile ablation on a new timeline.

        calls = self.client.request.call_args_list
        self.HTTPConnection.assert_called_with("127.0.0.1", 11434, timeout=120)
        self.assertEqual(calls[0].args, ("POST", "/v1/chat/completions"))
        self.assertNotIn("Authorization", calls[0].kwargs["headers"])
        bodies = [json.loads(call.kwargs["body"]) for call in calls]
        self.assertEqual(bodies[0]["model"], "demo")
        snapshots = [json.loads(body["messages"][1]["content"]) for body in bodies]
        self.assertEqual(snapshots[0]["history"], [])
        self.assertEqual(snapshots[1]["history"], [dict(observation(), profile="prefers trains")])
        self.assertEqual(snapshots[1]["current"], observation(2))
        self.assertEqual(snapshots[2], {"history": [], "current": observation()})
        self.assertEqual([m["role"] for m in bodies[1]["messages"]], ["system", "user"])

    def test_https_authorization_and_invalid_key_passthrough(self):
        os.environ.update(DAYMARK_BASE_URL="https://example.org/api/", DAYMARK_API_KEY="demo-key")
        client = self.HTTPSConnection.return_value
        response = client.getresponse.return_value
        response.status = 200
        response.read.return_value = b'{"choices":[{"message":{"content":"A or B"}}]}'
        self.assertEqual(create()(observation()), "A or B")
        call = client.request.call_args
        self.assertEqual(call.args, ("POST", "/api/chat/completions"))
        self.assertEqual(call.kwargs["headers"]["Authorization"], "Bearer demo-key")
        self.HTTPConnection.assert_not_called()

    def test_invalid_configuration(self):
        for url in ("http://example.org/v1", "http://localhost.example.org", "https://u:p@host"):
            with self.subTest(url=url), self.assertRaisesRegex(ValueError, "DAYMARK_BASE_URL"):
                os.environ["DAYMARK_BASE_URL"] = url
                create()
        del os.environ["DAYMARK_MODEL"]
        with self.assertRaisesRegex(ValueError, "DAYMARK_MODEL"):
            create()

    def test_errors_omit_response_bodies_and_secrets(self):
        os.environ["DAYMARK_API_KEY"] = "demo-key"
        agent = create()
        self.response.status = 307
        with self.assertRaisesRegex(RuntimeError, "HTTP 307"):
            agent(observation())
        self.response.read.assert_not_called()
        self.response.status = 200
        self.response.read.return_value = b'{"error":"demo-key"}'
        with self.assertRaisesRegex(RuntimeError, "^Invalid Chat Completions response$"):
            agent(observation())
        self.client.request.side_effect = OSError("demo-key")
        with self.assertRaisesRegex(RuntimeError, "^Chat Completions request failed$"):
            agent(observation())
        self.assertEqual(self.client.close.call_count, 3)
