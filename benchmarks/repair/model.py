"""Fork deterministic action histories at the first difference in visible information."""

import argparse
import hashlib
import json
from collections import Counter
from itertools import product
from pathlib import Path

from daymark.forks.model import ForksPolicy
from daymark.live.catalog import digest, ensure
from daymark.live.model import _unique
from daymark.live.runner import read_json, write_new

from . import VERSION
from .catalog import VARIANTS, WORLDS, build, eligible
from .engine import VIEWS, play

PROMPT = """Manage one private reservation in a simulation. Follow the brief, calculate the
eligible alternatives and use the latest user priority you have evidence for. If the user
changes their mind, apply the correction to future choices as well. Feedback concerns the
outcome of the last action, before any new disruption. The booked field is the current
hold. Respect the most recent delegation, which stays in force unless changed. Keep an
already optimal reservation. Reserve an eligible optimum directly when authorized or
propose it for user review when required. Proposals are reviewed before the next turn or
at the end of the task. Use exactly one allowed action. Return a JSON object with a
single string field action, chosen from the current list. No explanation."""


def _actions(obs):
    return {
        "keep": {"op": "keep"},
        **{
            op + ":" + x["id"]: {"op": op, "id": x["id"]}
            for x in obs["menu"]
            for op in ("reserve", "propose")
        },
    }


def _ask(policy, messages, options):
    payload = {
        "model": policy.model,
        "messages": messages,
        "stream": False,
        **policy._settings,
        "format": {
            "type": "object",
            "properties": {"action": {"type": "string", "enum": list(options)}},
            "required": ["action"],
            "additionalProperties": False,
        },
    }
    before = policy.usage.copy()
    answer = policy._answer(policy._post(json.dumps(payload).encode()))
    usage = {k: v - before[k] for k, v in policy.usage.items()}
    try:
        decoded = json.loads(answer, object_pairs_hook=_unique)
        ensure(
            type(decoded) is dict and set(decoded) == {"action"} and decoded["action"] in options,
            "invalid action",
        )
        token = decoded["action"]
    except (TypeError, ValueError, RecursionError):
        token = "invalid"
    return {"action": token, "usage": usage}


RAW = "repair-actions"
FLAGGED = "repair-actions-eligibility"


class _Branch:
    def __init__(self, resolve, rendering=RAW):
        self.resolve = resolve
        self.rendering = rendering
        self.messages = [{"role": "system", "content": PROMPT}]

    def act(self, obs):
        choices = _actions(obs)
        public = {**obs, "allowed_actions": list(choices)}
        if self.rendering == FLAGGED:
            public["menu"] = [
                {**item, "eligible": eligible(obs["world"], item)} for item in obs["menu"]
            ]
        self.messages.append({"role": "user", "content": json.dumps(public, separators=(",", ":"))})
        token = self.resolve(self.messages, choices)
        ensure(token == "invalid" or token in choices, "unexpected token for prefix")
        self.messages.append(
            {"role": "assistant", "content": json.dumps({"action": token}, separators=(",", ":"))}
        )
        return choices.get(token, {"op": "invalid"})


def _branches(worlds, seeds, resolve, progress=None, *, rendering=RAW):
    result = {v: [] for v in VIEWS}
    for w, s in product(worlds, seeds):
        for view, bits in product(VIEWS, VARIANTS):
            story = build(w, s, *bits)
            result[view].append(play(story, _Branch(resolve, rendering), view))
        if progress:
            progress(w, s)
    return result


def collect(seeds, cache, *, rendering=RAW):
    ensure(type(seeds) is int and 1 <= seeds <= 100, "use a seed count in 1..100")
    ensure(rendering in (RAW, FLAGGED), "invalid rendering")
    policy = ForksPolicy()
    ensure(policy.provider == "ollama", "Repair preview requires Ollama")
    metadata = {
        **policy.metadata,
        "format": rendering,
        "prompt_sha256": hashlib.sha256(PROMPT.encode()).hexdigest(),
    }
    decisions = {}
    usage = Counter()

    def resolve(messages, options):
        key = digest([VERSION, metadata, messages])
        if key not in decisions:
            checkpoint = cache / (key + ".json")
            if checkpoint.exists():
                item = read_json(checkpoint)
                ensure(item["digest"] == digest([key, item["result"]]), "bad cached decision")
                answer = item["result"]
            else:
                answer = _ask(policy, messages, options)
                write_new(checkpoint, {"digest": digest([key, answer]), "result": answer})
            decisions[key] = answer["action"]
            usage.update(answer["usage"])
        return decisions[key]

    worlds, ids = list(WORLDS), list(range(seeds))
    results = _branches(
        worlds,
        ids,
        resolve,
        lambda w, s: print(w, s, len(decisions), flush=True),
        rendering=rendering,
    )
    return {
        "version": VERSION,
        "worlds": worlds,
        "seeds": ids,
        "metadata": metadata,
        "usage": dict(usage),
        "decisions": decisions,
        "results_sha256": digest(results),
    }


def reconstruct(archive):
    """Offline replay requires every reachable prefix once. Do not call a provider."""
    ensure(
        type(archive) is dict
        and set(archive)
        == {"version", "worlds", "seeds", "metadata", "usage", "decisions", "results_sha256"},
        "invalid archive fields",
    )
    meta = archive["metadata"]
    ensure(
        type(meta) is dict
        and set(meta)
        == {
            "provider",
            "model",
            "format",
            "prompt_sha256",
            "think",
            "temperature",
            "seed",
            "num_ctx",
            "num_predict",
        }
        and all(type(s) is str and s and s.isprintable() for s in meta.values())
        and meta["provider"] == "ollama"
        and "://" not in meta["model"]
        and meta["temperature"] == meta["seed"] == "0"
        and meta["think"] == "false"
        and meta["num_predict"] == "160"
        and meta["num_ctx"].isascii()
        and meta["num_ctx"].isdecimal()
        and int(meta["num_ctx"]) > 0,
        "invalid model settings",
    )
    ensure(
        archive["version"] == VERSION
        and meta["format"] in (RAW, FLAGGED)
        and meta["prompt_sha256"] == hashlib.sha256(PROMPT.encode()).hexdigest(),
        "prompt mismatch",
    )
    ensure(
        archive["worlds"] == list(WORLDS)
        and type(archive["seeds"]) is list
        and 1 <= len(archive["seeds"]) <= 100
        and all(type(seed) is int for seed in archive["seeds"])
        and archive["seeds"] == list(range(len(archive["seeds"]))),
        "unexpected repair cases",
    )
    ensure(type(archive["decisions"]) is dict, "missing prefix map")
    counts = archive["usage"]
    ensure(
        type(counts) is dict
        and set(counts)
        == {"requests", "retries", "input_tokens", "output_tokens", "missing_usage", "truncated"}
        and all(type(n) is int and n >= 0 for n in counts.values())
        and max(counts[k] for k in ("retries", "missing_usage", "truncated"))
        <= len(archive["decisions"]),
        "invalid model usage",
    )
    used = set()

    def resolve(messages, options):
        key = digest([VERSION, meta, messages])
        used.add(key)
        ensure(key in archive["decisions"], "missing saved prefix")
        return archive["decisions"][key]

    results = _branches(archive["worlds"], archive["seeds"], resolve, rendering=meta["format"])
    ensure(archive["decisions"].keys() == used, "extraneous saved prefixes")
    ensure(counts["requests"] - counts["retries"] == len(used), "bad request count")
    ensure(archive["results_sha256"] == digest(results), "replay mismatch")
    return results


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--seeds", type=int, default=1, help="number of seeds starting at zero")
    cli.add_argument("--cache", required=True, type=Path)
    cli.add_argument("--out", required=True, type=Path)
    cli.add_argument("--eligibility", action="store_true", help="append public feasibility flags")
    args = cli.parse_args(argv)
    ensure(not args.out.exists(), "choose a new output path")
    result = collect(args.seeds, args.cache, rendering=FLAGGED if args.eligibility else RAW)
    reconstruct(result)
    write_new(args.out, result)
    print(result["usage"])


if __name__ == "__main__":
    main()
