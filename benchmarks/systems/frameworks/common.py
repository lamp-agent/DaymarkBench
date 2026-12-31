"""One local model call per decision. The selected framework owns the conversation."""

import asyncio
import http.client
import json
import os
import re
from contextlib import closing
from hashlib import sha256
from time import perf_counter_ns

from daymark.delegation.engine import DAYS, clean
from examples.delegation_local import _SYSTEM, _reject, _unique, _visible

SYSTEM = _SYSTEM
_CALENDAR = tuple(d for days in DAYS for d in days)
_MAX_BYTES = 1 << 20


def _encode(data):
    return json.dumps(data, separators=(",", ":"), allow_nan=False)


def _decode(data):
    return json.loads(data, object_pairs_hook=_unique, parse_constant=_reject)


def _fingerprint(history):
    # No shadow conversation. This detects a missing, changed or cross-session turn.
    return sha256(_encode(history).encode()).digest()


def _reply(data, observation, counts):
    try:
        envelope = _decode(data.decode("utf-8"))
        tokens = envelope.get("usage")
        if isinstance(tokens, dict):
            for key, source in (
                ("input_tokens", "prompt_tokens"),
                ("output_tokens", "completion_tokens"),
            ):
                amount = tokens.get(source)
                if type(amount) is int and amount >= 0:
                    counts[key] = amount
        message = envelope["choices"][0]["message"]
        if message.get("tool_calls") or message.get("function_call"):
            return {"op": "invalid"}
        text = message["content"]
        if type(text) is str:
            return clean(_decode(text), observation)
    except (ValueError, TypeError, AttributeError, KeyError, IndexError, RecursionError):
        pass
    return {"op": "invalid"}


class Session:
    def __init__(self):
        match = re.fullmatch(
            r"http://127\.0\.0\.1:([1-9][0-9]{0,4})", os.getenv("DAYMARK_BASE_URL", "")
        )
        if not match or int(match[1]) > 65535:
            raise ValueError("Set DAYMARK_BASE_URL to http://127.0.0.1:PORT")
        self.port = int(match[1])
        self.model = os.getenv("DAYMARK_MODEL", "").strip()
        if not self.model.isprintable() or not self.model or "://" in self.model:
            raise ValueError("Set DAYMARK_MODEL to a local model ID")
        self.usage = []
        self._prefix = _fingerprint([])
        self._closed = False
        self._current = None

    def close(self):
        self._closed = True

    def _request(self, turns):
        body = _encode(
            {
                "model": self.model,
                "messages": [{"role": role, "content": text} for role, text in turns],
                "temperature": 0,
                "stream": False,
                "response_format": {"type": "json_object"},
            }
        ).encode()
        try:
            with closing(http.client.HTTPConnection("127.0.0.1", self.port, timeout=120)) as client:
                client.request(
                    "POST", "/v1/chat/completions", body, {"Content-Type": "application/json"}
                )
                response = client.getresponse()
                if response.status != 200:
                    raise RuntimeError(f"Local Chat Completions returned HTTP {response.status}")
                data = response.read(_MAX_BYTES + 1)
                if len(data) > _MAX_BYTES:
                    raise RuntimeError("Local Chat Completions response exceeds 1 MiB")
                return data
        except (OSError, http.client.HTTPException, ValueError):
            raise RuntimeError("Local Chat Completions connection failed") from None

    def complete(self, turns):
        """Called by the runtime's model, with the runtime's own message history."""
        if self._current is None or self.usage[-1]["requests"]:
            raise RuntimeError("Only one model call is allowed per decision")
        if (
            len(turns) != 2 * len(self.usage)
            or turns[0] != ("system", SYSTEM)
            or turns[-1] != ("user", _encode(self._current))
            or _fingerprint(turns[1:-1]) != self._prefix
        ):
            raise RuntimeError("Framework returned an unexpected conversation")
        counts = self.usage[-1]
        counts["requests"] += 1
        action = _encode(_reply(self._request(turns), self._current, counts))
        self._prefix = _fingerprint([*turns[1:], ("assistant", action)])
        return action

    def decide(self, prompt):
        raise NotImplementedError

    def act(self, obs):
        index = len(self.usage)
        if self._closed or index >= len(_CALENDAR) or obs["day"] != _CALENDAR[index]:
            raise RuntimeError("Expected a fresh session for each monthly scenario")
        self._current = _visible(obs)
        entry = {"requests": 0, "input_tokens": None, "output_tokens": None, "elapsed_ms": 0}
        self.usage.append(entry)
        start = perf_counter_ns()
        try:
            answer = self.decide(_encode(self._current))
            if entry["requests"] != 1:
                raise RuntimeError("The framework did not call the model")
            return clean(_decode(answer), self._current)
        finally:
            entry["elapsed_ms"] = (perf_counter_ns() - start) // 1_000_000
            self._current = None


class AsyncSession(Session):
    """Isolate each SDK's tasks and worker threads from other active sessions."""

    def __init__(self):
        super().__init__()
        self.loop = asyncio.Runner(loop_factory=asyncio.new_event_loop)

    def close(self):
        self.loop.close()
        super().close()
