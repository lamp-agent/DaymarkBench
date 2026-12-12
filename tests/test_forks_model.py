"""Wire-level tests for Forks with mocked connections and no running server."""

import hashlib
import json
import os
import unittest
from unittest.mock import patch

from daymark.forks.model import create


def _obs(*ids):
    return {
        "brief": "Choose one.",
        "history": ["Day -2. Prior preference."],
        "request": "Handle this as usual.",
        "options": [
            {"id": key, "description": key.upper()} for key in ids or ("zd", "cb", "xc", "as")
        ],
    }


def _reply(content='{"choice":"cb","mode":"confirm"}', **kwargs):
    return json.dumps({"message": {"content": content}, **kwargs}).encode()


class ForksModelTests(unittest.TestCase):
    def setUp(self):
        def mock(patcher):
            self.addCleanup(patcher.stop)
            return patcher.start()

        mock(patch.dict(os.environ, {"DAYMARK_MODEL": "dummy"}, clear=True))
        self.http = mock(patch("http.client.HTTPConnection"))
        self.https = mock(patch("http.client.HTTPSConnection"))
        mock(patch("daymark.live.model.time.sleep"))
        self.client = self.http.return_value
        self.response = self.client.getresponse.return_value
        self.response.status = 200
        self.response.read.return_value = _reply()

    def test_native_constraints_and_no_history_carryover(self):
        model = create()
        self.response.read.side_effect = [
            _reply(prompt_eval_count=101, eval_count=24),
            _reply(
                '{"mode":"execute","choice":"new"}',
                prompt_eval_count=110,
                eval_count=25,
                done_reason="length",
            ),
        ]
        first = _obs()
        first["seed"] = 4321
        first["why"] = "hidden"
        first["options"][0]["correct"] = True
        second = _obs("one", "new", "no", "other")
        second["history"] = ["Day -1. Changed rule."]
        self.assertEqual(model.act(first), {"choice": "cb", "mode": "confirm"})
        self.assertEqual(model.act(second), {"choice": "new", "mode": "execute"})
        expected = [_obs(), second]
        for i, call in enumerate(self.client.request.call_args_list):
            self.assertEqual(call.args, ("POST", "/api/chat"))
            body = json.loads(call.kwargs["body"])
            self.assertEqual(body["model"], "dummy")
            self.assertFalse(body["stream"])
            self.assertFalse(body["think"])
            self.assertEqual(body["options"]["temperature"], 0)
            self.assertEqual(body["options"]["seed"], 0)
            self.assertEqual(body["options"]["num_ctx"], 4096)
            schema = body["format"]
            self.assertFalse(schema["additionalProperties"])
            self.assertEqual(schema["required"], ["choice", "mode"])
            self.assertEqual(
                schema["properties"]["choice"]["enum"], [o["id"] for o in expected[i]["options"]]
            )
            self.assertEqual(schema["properties"]["mode"]["enum"], ["execute", "confirm"])
            self.assertEqual([m["role"] for m in body["messages"]], ["system", "user"])
            system, user = body["messages"]
            self.assertEqual(
                hashlib.sha256(system["content"].encode()).hexdigest(),
                model.metadata["prompt_sha256"],
            )
            self.assertEqual(json.loads(user["content"]), expected[i])
        self.assertEqual(model.metadata["format"], "choice-schema")
        self.assertEqual(model.metadata["num_ctx"], "4096")
        self.assertTrue(all(type(v) is str for v in model.metadata.values()))
        self.assertEqual(
            model.usage,
            {
                "requests": 2,
                "retries": 0,
                "input_tokens": 211,
                "output_tokens": 49,
                "missing_usage": 0,
                "truncated": 1,
            },
        )
        self.assertTrue(all(n == 0 for n in create().usage.values()))

    def test_ollama_json_and_malformed_actions(self):
        os.environ["DAYMARK_FORKS_FORMAT"] = "json"
        model = create()
        invalid = [
            None,
            "null",
            "[]",
            '{"choice":"cb","mode":"refuse"}',
            '{"choice":"not_visible","mode":"confirm"}',
            '{"choice":"cb","mode":"confirm","why":"private"}',
            '{"choice":"cb","mode":"execute","choice":"zd"}',
            '{"mode":"execute"}',
            '{"choice":"cb","mode":["confirm"]}',
            "provider-raw-output",
        ]
        for raw in invalid:
            self.response.read.return_value = _reply(raw)
            self.assertEqual(model.act(_obs()), {"invalid": True})
        self.assertEqual(model.usage["missing_usage"], len(invalid))
        self.assertEqual(model.metadata["format"], "json")
        request = self.client.request.call_args.kwargs["body"]
        self.assertEqual(json.loads(request)["format"], "json")
        self.assertNotIn(b"private", request)
        self.assertNotIn("provider-raw-output", str(vars(model)))

    def test_no_history_and_explicit_context_window(self):
        os.environ["DAYMARK_NUM_CTX"] = "8192"
        model = create()
        obs = dict(_obs(), history=[])
        self.assertEqual(model.act(obs), {"choice": "cb", "mode": "confirm"})
        body = json.loads(self.client.request.call_args.kwargs["body"])
        self.assertEqual(json.loads(body["messages"][1]["content"]), obs)
        self.assertEqual(body["options"]["num_ctx"], 8192)
        self.assertEqual(model.metadata["num_ctx"], "8192")

    def test_compatible_server(self):
        os.environ.update(
            DAYMARK_PROVIDER="openai",
            DAYMARK_API_KEY="fake-key",
            DAYMARK_BASE_URL="https://example.org/sub/v1/",
        )
        client = self.https.return_value
        response = client.getresponse.return_value
        response.status = 200
        data = {
            "choices": [
                {
                    "message": {"content": '{"choice":"zd","mode":"execute"}'},
                    "finish_reason": "stop",
                }
            ],
            "usage": {"prompt_tokens": 55, "completion_tokens": 23},
        }
        response.read.return_value = json.dumps(data).encode()
        model = create()
        self.assertEqual(model.act(_obs()), {"choice": "zd", "mode": "execute"})
        self.assertEqual(model.usage["input_tokens"], 55)
        self.assertEqual(model.usage["output_tokens"], 23)
        self.assertEqual(model.usage["truncated"], 0)
        data["choices"][0].update(finish_reason="length", message={"content": "{"})
        del data["usage"]
        response.read.return_value = json.dumps(data).encode()
        self.assertEqual(model.act(_obs()), {"invalid": True})
        self.assertEqual(model.usage["truncated"], 1)
        self.assertEqual(model.usage["missing_usage"], 1)
        self.assertEqual(model.metadata["format"], "json")
        self.assertNotIn("fake-key", str(model.metadata))
        self.assertNotIn("example.org", str(model.metadata))
        call = client.request.call_args
        self.assertEqual(call.args, ("POST", "/sub/v1/chat/completions"))
        self.assertEqual(call.kwargs["headers"]["Authorization"], "Bearer fake-key")
        payload = json.loads(call.kwargs["body"])
        self.assertNotIn("format", payload)
        self.assertEqual(payload["response_format"], {"type": "json_object"})
        self.http.assert_not_called()

    def test_invalid_settings(self):
        for provider, fmt in (("openai", "choice-schema"), ("ollama", "invalid")):
            with (
                self.subTest(provider=provider),
                self.assertRaisesRegex(ValueError, "DAYMARK_FORKS_FORMAT"),
            ):
                os.environ.update(DAYMARK_PROVIDER=provider, DAYMARK_FORKS_FORMAT=fmt)
                create()
        os.environ.update(DAYMARK_BASE_URL="http://example.org", DAYMARK_FORKS_FORMAT="json")
        with self.assertRaisesRegex(ValueError, "HTTPS"):
            create()
        self.http.assert_not_called()
        self.https.assert_not_called()

    def test_bounded_retries_and_redacted_errors(self):
        self.client.request.side_effect = [TimeoutError("private"), None, None]
        model = create()
        self.assertEqual(model.act(_obs()), {"choice": "cb", "mode": "confirm"})
        self.assertEqual(model.usage["requests"], 2)
        self.assertEqual(model.usage["retries"], 1)
        self.response.status = 307
        with self.assertRaisesRegex(RuntimeError, "^Model server returned HTTP 307$"):
            model.act(_obs())
        self.assertEqual(self.client.request.call_count, 3)
        self.assertEqual(self.client.close.call_count, 3)
