"""Short-lived local bridge for the frozen agent runtime experiment.

The only accepted input at each step is the exact public transcript the simulator just issued.
There is no cloud fallback, provider key, file access, model-selected tool or user conversation.
"""

import json
import os
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread

from benchmarks.panel.backends import local, ollama
from daymark.delegation.engine import clean
from daymark.live.catalog import digest, ensure
from examples.delegation_local import _SYSTEM, _parse, _visible

MODEL = "qwen3.8:27b"
CONFIG = {"temperature": 0, "num_ctx": 16384, "num_predict": 64, "seed": 0}
MAXIMUM = 1 << 20


def metadata(port):
    model, _ = ollama(port)
    return {**model, "format": "json", "options": CONFIG, "system_sha256": digest(_SYSTEM)}


def completion(port, payload):
    reply = local(
        port,
        "/api/chat",
        {
            "model": MODEL,
            "stream": False,
            "think": False,
            "options": CONFIG,
            "format": "json",
            "messages": payload["messages"],
            "keep_alive": "2m",
        },
        timeout=110,
    )
    ensure(
        reply.get("done") and reply["model"] == MODEL, "wrong local model or incomplete response"
    )
    tokens = reply["prompt_eval_count"]
    output = reply["eval_count"]
    ensure(0 < tokens < CONFIG["num_ctx"] - CONFIG["num_predict"], "possible context truncation")
    ensure(type(output) is int and 0 < output <= CONFIG["num_predict"], "invalid output count")
    text = reply["message"]["content"] if reply.get("done_reason") != "length" else ""
    return {
        "id": "local",
        "object": "chat.completion",
        "model": MODEL,
        "created": 0,
        "choices": [
            {"index": 0, "message": {"role": "assistant", "content": text}, "finish_reason": "stop"}
        ],
        "usage": {
            "prompt_tokens": tokens,
            "completion_tokens": output,
            "total_tokens": tokens + output,
        },
    }


def turn(role, obj):
    return {"role": role, "content": json.dumps(obj, separators=(",", ":"), allow_nan=False)}


def payload(messages):
    return {
        "model": MODEL,
        "messages": messages,
        "temperature": 0,
        "stream": False,
        "response_format": {"type": "json_object"},
    }


class _Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(120)

    def log_message(self, *args):
        pass

    def do_POST(self):
        try:
            size = int(self.headers.get("Content-Length", "-1"))
            if self.path != "/v1/chat/completions" or not 0 < size < MAXIMUM:
                self.send_error(400)
                return
            body = json.loads(self.rfile.read(size))
            if self.server.expected is None or digest(body) != self.server.expected:
                self.send_error(409)
                return
            self.server.expected = None
            result = self.server.complete(body)
            data = json.dumps(result, allow_nan=False).encode()
            self.server.answer = data
        except (OSError, KeyError, TypeError, ValueError, RuntimeError, RecursionError) as exc:
            self.server.error = exc
            self.send_error(502)
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


@contextmanager
def server(complete):
    with HTTPServer(("127.0.0.1", 0), _Handler) as srv:
        srv.complete = complete
        srv.expected = srv.answer = srv.error = None
        worker = Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        keys = {"DAYMARK_MODEL": MODEL, "DAYMARK_BASE_URL": f"http://127.0.0.1:{srv.server_port}"}
        previous = {k: os.getenv(k) for k in keys}
        os.environ.update(keys)
        worker.start()
        try:
            yield srv
        finally:
            srv.shutdown()
            worker.join()
            for k, v in previous.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v


class CheckedSession:
    """Validate the wire input and require that the recorded action came from this response."""

    def __init__(self, factory, srv):
        self.agent = factory()
        self.usage = self.agent.usage
        self.server = srv
        self.messages = [{"role": "system", "content": _SYSTEM}]

    def act(self, obs):
        public = _visible(obs)
        self.messages.append(turn("user", public))
        self.server.expected = digest(payload(self.messages))
        self.server.answer = self.server.error = None
        try:
            action = clean(self.agent.act(obs), public)
        except Exception:
            if self.server.error:
                raise self.server.error from None
            raise
        ensure(
            self.server.expected is None and self.server.answer is not None, "runtime skipped model"
        )
        ensure(action == _parse(self.server.answer, public), "runtime changed model action")
        usage = json.loads(self.server.answer)["usage"]
        measured = self.usage[-1]
        ensure(
            measured["requests"] == 1
            and measured["input_tokens"] == usage["prompt_tokens"]
            and measured["output_tokens"] == usage["completion_tokens"],
            "wrong runtime usage",
        )
        self.messages.append(turn("assistant", action))
        return action

    def close(self):
        if hasattr(self.agent, "close"):
            self.agent.close()
