"""One bounded loopback choice. A model cannot name an executable tool."""

import json
from copy import deepcopy
from time import perf_counter_ns

from benchmarks.panel import backends, identity
from benchmarks.panel.decisions import LETTERS, PROMPT
from daymark.delegation.engine import clean
from daymark.live.catalog import digest, ensure
from examples.delegation_local import _reject, _unique

PORT = 11434
OPTIONS = {"temperature": 0, "num_ctx": 8192, "num_predict": 32, "seed": 0}
MODE = "workflow-choice-enum"
SYSTEM = PROMPT.removesuffix("Return only the letter of one action.").strip()
INVALID = {"op": "invalid"}


def metadata():
    model, _ = backends.ollama(PORT)
    return {**model, "format": MODE, "options": OPTIONS}


def _json(value):
    return json.dumps(value, separators=(",", ":"), sort_keys=True, allow_nan=False)


def request(obs, task):
    ensure(type(task) is dict and set(task) == {"instructions", "context", "actions"}, "bad task")
    instructions, context, actions = task["instructions"], task["context"], task["actions"]
    ensure(type(instructions) is str and 0 < len(instructions) <= 1800, "bad instructions")
    ensure(type(context) is dict and len(_json(context)) <= 6400, "bad workflow context")
    ensure(type(actions) is list and 1 <= len(actions) <= len(LETTERS), "bad menu length")
    ensure(
        all(clean(a, obs) != INVALID for a in actions)
        and len({digest(a) for a in actions}) == len(actions),
        "invalid or repeated choices",
    )
    choices = dict(zip(LETTERS[: len(actions)], actions, strict=True))
    message = {"observation": obs, "working_memory": context, "actions": choices}
    return {
        "model": identity.OLLAMA["model"],
        "think": False,
        "stream": False,
        "options": OPTIONS,
        "keep_alive": "2m",
        "messages": [
            {
                "role": "system",
                "content": SYSTEM + "\n" + instructions + '\nReturn only {"choice":"LETTER"}.',
            },
            {"role": "user", "content": _json(message)},
        ],
        "format": {
            "type": "object",
            "properties": {"choice": {"type": "string", "enum": list(choices)}},
            "required": ["choice"],
            "additionalProperties": False,
        },
    }


def _choice(response, letters):
    if response.get("done_reason") == "length":
        return "length"
    try:
        value = json.loads(
            response["message"]["content"], object_pairs_hook=_unique, parse_constant=_reject
        )
        if type(value) is dict and set(value) == {"choice"} and value["choice"] in letters:
            return value["choice"]
    except (ValueError, KeyError, TypeError, RecursionError):
        pass
    return "invalid"


def _ask(body):
    start = perf_counter_ns()
    response = backends.local(PORT, "/api/chat", body)
    elapsed = (perf_counter_ns() - start) // 1_000_000
    ensure(response.get("done") is True and response["model"] == body["model"], "wrong model")
    return {
        "choice": _choice(response, body["format"]["properties"]["choice"]["enum"]),
        "input_tokens": response["prompt_eval_count"],
        "output_tokens": response["eval_count"],
        "elapsed_ms": elapsed,
        "requests": 1,
    }


def receipt(obs, task, answer):
    """Bind the exact request and normalized reply to the observation, without free text."""
    req = request(obs, task)
    ensure(
        type(answer) is dict
        and set(answer) == {"choice", "input_tokens", "output_tokens", "elapsed_ms", "requests"}
        and all(type(v) is int and v >= 0 for k, v in answer.items() if k != "choice")
        and answer["requests"] == 1
        and 0 < answer["input_tokens"] < OPTIONS["num_ctx"] - OPTIONS["num_predict"]
        and 0 < answer["output_tokens"] <= OPTIONS["num_predict"],
        "bad usage or possible context truncation",
    )
    letter = answer["choice"]
    choices = req["format"]["properties"]["choice"]["enum"]
    ensure(letter in [*choices, "length", "invalid"], "invalid model choice")
    proposal = task["actions"][choices.index(letter)] if letter in choices else INVALID
    return {
        "observation_sha256": digest(obs),
        "request_sha256": digest(req),
        "response_sha256": digest(answer),
        "task": task,
        "reply": answer,
        "proposal": proposal,
    }


class Turn:
    """An adapter can request one choice and receives only a canonical simulator intent."""

    def __init__(self):
        self.current = None

    def start(self, observation, saved=None):
        self.current = observation
        self.saved = saved
        self.result = None

    def __call__(self, instructions, context, actions):
        ensure(self.current is not None, "choose exactly once per decision")
        obs, self.current = self.current, None
        task = deepcopy({"instructions": instructions, "context": context, "actions": actions})
        if self.saved is None:
            answer = _ask(request(obs, task))
        else:
            answer = self.saved["reply"]
        result = receipt(obs, task, answer)
        if self.saved is not None:
            ensure(digest(result) == digest(self.saved), "native prompt or proposal changed")
        self.result = result
        return deepcopy(result["proposal"])
