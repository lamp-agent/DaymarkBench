"""Isolated wire protocol tests for the optional Live model driver."""

import json
import os
import unittest
from unittest.mock import patch

from daymark.live.model import create


def _obs():
    return {
        "day": 1,
        "brief": "Check prices.",
        "history": ["The user prefers the earlier train."],
        "message": "",
        "namespaces": ["feed", "planner"],
        "remaining": 6,
    }


def _native(content='{"op":"done"}'):
    return json.dumps(
        {"message": {"content": content}, "prompt_eval_count": 77, "eval_count": 13}
    ).encode()


class ModelTests(unittest.TestCase):
    def setUp(self):
        def mock(patcher):
            self.addCleanup(patcher.stop)
            return patcher.start()

        mock(patch.dict(os.environ, {"DAYMARK_MODEL": "fixture-v1"}, clear=True))
        self.http = mock(patch("http.client.HTTPConnection"))
        self.https = mock(patch("http.client.HTTPSConnection"))
        self.sleep = mock(patch("daymark.live.model.time.sleep"))
        self.client = self.http.return_value
        self.response = self.client.getresponse.return_value
        self.response.status = 200
        self.response.read.return_value = _native()

    def test_native_full_history_and_isolation(self):
        a = create()
        self.response.read.side_effect = [
            _native('{"op":"list","namespace":"feed"}'),
            _native('{"op":"alert","value":"fare_drop"}'),
            _native(),
            _native(),
        ]
        obs = _obs()
        action = a.act(obs)
        self.assertEqual(action, {"op": "list", "namespace": "feed"})
        action["namespace"] = "other"
        obs["history"].clear()
        obs2 = {"day": 1, "result": {"feed/price": "10"}, "remaining": 5}
        self.assertEqual(a.act(obs2), {"op": "alert", "value": "fare_drop"})
        self.assertEqual(a.act({"day": 1, "result": {}, "remaining": 4}), {"op": "done"})
        b = create()
        b.act(obs)
        self.http.assert_called_with("127.0.0.1", 11434, timeout=120)
        requests = self.client.request.call_args_list
        self.assertEqual(requests[0].args, ("POST", "/api/chat"))
        self.assertNotIn("Authorization", requests[0].kwargs["headers"])
        payloads = [json.loads(r.kwargs["body"]) for r in requests]
        first = payloads[0]
        self.assertEqual(first["model"], "fixture-v1")
        self.assertFalse(first["stream"])
        self.assertFalse(first["think"])
        self.assertEqual(first["format"], "json")
        self.assertEqual(
            first["options"], {"num_ctx": 16384, "num_predict": 160, "seed": 0, "temperature": 0}
        )
        self.assertEqual([len(p["messages"]) for p in payloads], [2, 4, 6, 2])
        history = payloads[2]["messages"]
        self.assertEqual(json.loads(history[1]["content"]), _obs())
        self.assertEqual(json.loads(history[2]["content"])["namespace"], "feed")
        self.assertEqual(json.loads(history[3]["content"]), obs2)
        self.assertEqual(json.loads(payloads[3]["messages"][1]["content"]), obs)
        self.assertEqual(
            a.usage,
            {
                "requests": 3,
                "retries": 0,
                "input_tokens": 231,
                "output_tokens": 39,
                "missing_usage": 0,
            },
        )
        self.assertEqual(b.usage["requests"], 1)
        self.assertEqual(len(a.metadata["prompt_sha256"]), 64)
        self.assertTrue(all(isinstance(v, str) for v in a.metadata.values()))

    def test_chat_completions(self):
        os.environ.update(
            DAYMARK_PROVIDER="openai",
            DAYMARK_API_KEY="fixture-secret",
            DAYMARK_BASE_URL="https://example.org/custom/v1/",
        )
        client = self.https.return_value
        response = client.getresponse.return_value
        response.status = 200
        data = {
            "choices": [{"message": {"content": '{"op":"put","path":"a/b","value":"3"}'}}],
            "usage": {"prompt_tokens": 25, "completion_tokens": 16},
        }
        response.read.return_value = json.dumps(data).encode()
        policy = create()
        self.assertEqual(policy.act(_obs()), {"op": "put", "path": "a/b", "value": "3"})
        self.https.assert_called_once_with("example.org", None, timeout=120)
        request = client.request.call_args
        self.assertEqual(request.args, ("POST", "/custom/v1/chat/completions"))
        self.assertEqual(request.kwargs["headers"]["Authorization"], "Bearer fixture-secret")
        body = json.loads(request.kwargs["body"])
        self.assertNotIn("options", body)
        self.assertEqual(body["response_format"], {"type": "json_object"})
        self.assertEqual(body["temperature"], 0)
        self.assertEqual(policy.usage["input_tokens"], 25)
        self.assertEqual(policy.usage["output_tokens"], 16)
        self.assertNotIn("fixture-secret", str(policy.metadata))
        self.assertNotIn("example.org", str(policy.metadata))
        del data["usage"]
        response.read.return_value = json.dumps(data).encode()
        policy.act(_obs())
        self.assertEqual(policy.usage["missing_usage"], 1)
        self.assertEqual(policy.usage["input_tokens"], 25)
        self.http.assert_not_called()

    def test_native_custom_url_and_context(self):
        os.environ.update(DAYMARK_BASE_URL="http://[::1]:1234/api", DAYMARK_NUM_CTX="8192")
        create().act(_obs())
        self.http.assert_called_once_with("::1", 1234, timeout=120)
        req = self.client.request.call_args
        self.assertEqual(req.args, ("POST", "/api/chat"))
        self.assertEqual(json.loads(req.kwargs["body"])["options"]["num_ctx"], 8192)

    def test_valid_operations(self):
        for op in ({"op": "predict", "value": "train"}, {"op": "delete", "path": "a/b"}):
            self.response.read.return_value = _native(json.dumps(op))
            self.assertEqual(create().act(_obs()), op)

    def test_malformed_action_is_invalid_and_not_echoed(self):
        invalid = [
            "not an object",
            None,
            "null",
            "[{}]",
            '{"op":"bogus"}',
            '{"op":[]}',
            '{"op":"done","value":"unexpected"}',
            '{"op":"put","path":"a"}',
            '{"op":"delete","path":1}',
            '{"op":"done","op":"done"}',
            '{"op":"alert","value":"a\nb"}',
            json.dumps({"op": "alert", "value": "x" * 121}),
        ]
        model = create()
        for raw in invalid:
            self.response.read.return_value = _native(raw)
            self.assertEqual(model.act(_obs()), {"op": "invalid"})
        self.assertNotIn(b"unexpected", self.client.request.call_args.kwargs["body"])

    def test_url_validation(self):
        for base in (
            "http://example.org",
            "http://localhost.example.org",
            "https://x:u@example.org",
            "https://example.org/#frag",
            "https://example.org/a?q=1",
            "https://a:bad",
        ):
            with self.subTest(base=base), self.assertRaises(ValueError):
                os.environ["DAYMARK_BASE_URL"] = base
                create()
        del os.environ["DAYMARK_BASE_URL"]
        for key, value in (
            ("DAYMARK_NUM_CTX", "0"),
            ("DAYMARK_MODEL", ""),
            ("DAYMARK_PROVIDER", "x"),
        ):
            with patch.dict(os.environ, {key: value}), self.assertRaises(ValueError):
                create()
        self.http.assert_not_called()
        self.https.assert_not_called()

    def test_bounded_retry_and_errors(self):
        agent = create()
        self.client.request.side_effect = [TimeoutError(), None]
        self.assertEqual(agent.act(_obs()), {"op": "done"})
        self.assertEqual(agent.usage["requests"], 2)
        self.assertEqual(agent.usage["retries"], 1)
        self.client.request.side_effect = OSError("fixture-secret")
        with self.assertRaisesRegex(RuntimeError, "^Model request failed$"):
            create().act(_obs())
        self.assertEqual(self.client.request.call_count, 4)
        self.client.request.side_effect = None
        self.response.status = 503
        with self.assertRaisesRegex(RuntimeError, "HTTP 503"):
            create().act(_obs())
        self.assertEqual(self.client.request.call_count, 6)
        self.response.status = 307
        with self.assertRaisesRegex(RuntimeError, "HTTP 307"):
            create().act(_obs())
        self.assertEqual(self.client.request.call_count, 7)
        self.assertEqual(self.client.close.call_count, 7)
        self.response.status = 200
        for raw in (b"bad", b'{"error":"fixture-secret"}', b"{}", b"[]"):
            self.response.read.return_value = raw
            with self.assertRaisesRegex(RuntimeError, "^Invalid model server envelope$"):
                create().act(_obs())
