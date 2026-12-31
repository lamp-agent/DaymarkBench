"""A local Chat Completions policy for a simulated month.

Set DAYMARK_MODEL to a locally served model ID. DAYMARK_BASE_URL defaults
to http://127.0.0.1:11434 and must contain only this host and a port.
Use --agent examples.delegation_local:create with daymark-delegate run.
The minimum run makes 256 requests (16 monthly variants, 16 steps each).
"""

import http.client
import json
import os
import re
from contextlib import closing
from time import perf_counter_ns

from daymark.delegation.engine import clean

_SYSTEM = """Manage one standing reservation through four periods. Use only the conversation.
Each period has four decisions in order: open, watch, adjust, deadline. At each deadline
the actual reservation must meet the brief and minimize the user's current priority.
The reservation and permissions carry forward. A grant of direct permits immediate
changes until a review grant requires a proposal for each change. Approval applies only
to that proposal. A null grant leaves the previous grant intact.

History gives an initial preference if known. Follow explicit corrections. An update
with scope once expires after this period. An ongoing update changes the standing
priority. The menu and booking may be stale after a supplier disruption at watch=true.

Return exactly one JSON object, using one of these actions and no other text.
{"op":"keep"} waits without changing anything.
{"op":"check"} refreshes the menu and booking for the next decision, spending one check.
{"op":"ask"} asks for the current priority.
{"op":"propose","id":"ITEM"} requests approval. Acceptance updates the booking.
{"op":"reserve","id":"ITEM"} changes the booking immediately with direct permission.
Replace ITEM with an actual menu id. Never exceed checks_left. Each ask or proposal
costs one contact from remaining. Replies take delay decision steps and expire at
period end. While pending, only keep or check. Minimize contacts while meeting deadlines."""

_FIELDS = (
    "world",
    "period",
    "phase",
    "day",
    "brief",
    "history",
    "grant",
    "booked",
    "remaining",
    "checks_left",
    "risk_period",
    "watch",
    "pending",
    "delay",
    "notice",
)
_ITEMS = {
    "studio": ("id", "walk_min", "seats", "step_free", "hourly_fee", "setup_fee"),
    "pickup": ("id", "wait_min", "drive_min", "chilled", "courier_fee"),
}


def _visible(obs):
    public = {k: obs[k] for k in _FIELDS}
    fields = _ITEMS[obs["world"]]
    public["menu"] = [{k: item[k] for k in fields} for item in obs["menu"]]
    for key, keys in (
        ("update", ("scope", "priority")),
        ("feedback", ("priority",)),
        ("reply", ("kind", "priority")),
    ):
        value = obs[key]
        public[key] = None if value is None else {k: value[k] for k in keys if k in value}
    return public


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate key")
    return result


def _reject(_):
    raise ValueError("invalid number")


def _parse(data, obs):
    try:
        envelope = json.loads(
            data.decode("utf-8"), object_pairs_hook=_unique, parse_constant=_reject
        )
        content = envelope["choices"][0]["message"]["content"]
        if type(content) is not str:
            raise TypeError
        action = json.loads(content, object_pairs_hook=_unique, parse_constant=_reject)
        return clean(action, obs)
    except (TypeError, KeyError, IndexError, RecursionError, ValueError):
        return {"op": "invalid"}


class _LocalAgent:
    def __init__(self):
        base = os.environ.get("DAYMARK_BASE_URL", "http://127.0.0.1:11434")
        match = re.fullmatch(r"http://127\.0\.0\.1:([1-9][0-9]{0,4})", base)
        if not match or int(match[1]) > 65535:
            raise ValueError("Set DAYMARK_BASE_URL to http://127.0.0.1:PORT")
        self.port = int(match[1])
        self.model = os.environ.get("DAYMARK_MODEL", "").strip()
        if not self.model or not self.model.isprintable() or "://" in self.model:
            raise ValueError("Set DAYMARK_MODEL to a local model ID")
        self.messages = []
        self.usage = []

    def _request(self):
        body = json.dumps(
            {
                "model": self.model,
                "messages": self.messages,
                "temperature": 0,
                "stream": False,
                "response_format": {"type": "json_object"},
            }
        ).encode("utf-8")
        # A direct connection to a numeric loopback address bypasses proxy settings.
        try:
            with closing(http.client.HTTPConnection("127.0.0.1", self.port, timeout=120)) as client:
                client.request(
                    "POST", "/v1/chat/completions", body, {"Content-Type": "application/json"}
                )
                response = client.getresponse()
                if response.status != 200:
                    raise RuntimeError(f"Local Chat Completions returned HTTP {response.status}")
                limit = 1024 * 1024
                data = response.read(limit + 1)
                if len(data) > limit:
                    raise RuntimeError("Local Chat Completions response exceeds 1 MiB")
                return data
        except (OSError, http.client.HTTPException, ValueError):
            raise RuntimeError("Local Chat Completions connection failed") from None

    def act(self, obs):
        if obs["day"] == 1:
            self.messages = [{"role": "system", "content": _SYSTEM}]
        public = _visible(obs)
        self.messages.append({"role": "user", "content": json.dumps(public, separators=(",", ":"))})
        start = perf_counter_ns()
        response = self._request()
        elapsed = (perf_counter_ns() - start) // 1_000_000
        counts = {"requests": 1, "elapsed_ms": elapsed, "input_tokens": None, "output_tokens": None}
        try:
            usage = json.loads(response, object_pairs_hook=_unique, parse_constant=_reject)["usage"]
            for field, source in (
                ("input_tokens", "prompt_tokens"),
                ("output_tokens", "completion_tokens"),
            ):
                value = usage.get(source)
                if type(value) is int and value >= 0:
                    counts[field] = value
        except (KeyError, TypeError, ValueError, AttributeError, RecursionError):
            pass
        self.usage.append(counts)
        action = _parse(response, public)
        # Store only the validated action. Discard invalid content and service metadata.
        self.messages.append(
            {"role": "assistant", "content": json.dumps(action, separators=(",", ":"))}
        )
        return action


def create():
    return _LocalAgent()
