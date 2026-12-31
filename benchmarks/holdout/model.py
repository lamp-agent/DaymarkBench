"""Independent raw and flagged local model rollouts in the preservation task."""

import argparse
import json
from pathlib import Path
from time import perf_counter_ns

from benchmarks.panel.backends import local, ollama
from benchmarks.panel.identity import check_qwen, check_sources
from daymark import holdout
from daymark.holdout.engine import clean
from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new, write_text
from examples.delegation_local import _reject, _unique

SEEDS = list(range(300, 310))
DESIGN = "30b22fe28453b608b9e53e56e9133c1bdc1596158fb5b0c89c519b13c50eb8f9"
INSTRUCTIONS = "c38a9a3aba4a3975edb907547331c22986709c73211bce47f7f9ea656233d513"
OPTIONS = {"temperature": 0, "num_ctx": 4096, "num_predict": 64, "seed": 0}
HERE = Path(__file__).parent


def _pure(text, observation):
    try:
        return clean(
            json.loads(text, object_pairs_hook=_unique, parse_constant=_reject), observation
        )
    except (ValueError, TypeError, RecursionError):
        return {"op": "invalid"}


def _call(port, request, obs):
    begin = perf_counter_ns()
    reply = local(port, "/api/chat", request)
    elapsed = (perf_counter_ns() - begin) // 1_000_000
    ensure(reply["done"] and reply["model"] == request["model"], "incomplete local response")
    answer = reply["message"]["content"] if reply.get("done_reason") != "length" else ""
    return [_pure(answer, obs), reply["prompt_eval_count"], reply["eval_count"], elapsed]


class Session:
    def __init__(self, resolve):
        self.resolve = resolve
        self.history = [{"role": "system", "content": holdout.INSTRUCTIONS}]

    def act(self, obs):
        self.history.append(
            {"role": "user", "content": json.dumps(obs, separators=(",", ":"), sort_keys=True)}
        )
        action = self.resolve(self.history, obs)
        self.history.append(
            {
                "role": "assistant",
                "content": json.dumps(action, separators=(",", ":"), sort_keys=True),
            }
        )
        return action


def _experiment(meta, *, port=None, cache=None, rows=None):
    panel = holdout.manifest(seeds=SEEDS)
    ensure(
        panel["design_sha256"] == DESIGN and panel["instructions_sha256"] == INSTRUCTIONS,
        "transfer protocol changed",
    )
    check_sources()
    check_qwen(meta, OPTIONS)
    if rows is not None:
        ensure(type(rows) is list and len(rows) == 480, "wrong number of model calls")
    calls = []
    identity = digest([panel, meta])

    def resolve(history, obs):
        request = {
            "model": meta["model"],
            "messages": history,
            "stream": False,
            "think": False,
            "options": OPTIONS,
            "format": "json",
            "keep_alive": "2m",
        }
        n = len(calls)
        # Position prevents reuse between distinct sessions, even at identical prefixes.
        key = digest([identity, n, request])
        if rows is None:
            path = cache / f"{key}.json"
            if path.exists():
                prior = read_json(path)
                ensure(prior["sha256"] == digest(prior["row"]), "inconsistent checkpoint")
                row = prior["row"]
            else:
                row = [key, *_call(port, request, obs)]
            if n % 20 == 0:
                print(f"Decision {n + 1}/480", flush=True)
        else:
            ensure(n < len(rows), "missing model decision")
            row = rows[n]
        ensure(
            type(row) is list
            and len(row) == 5
            and row[0] == key
            and row[1] == clean(row[1], obs)
            and all(type(v) is int and v >= 0 for v in row[2:])
            and 0 < row[2] < OPTIONS["num_ctx"] - OPTIONS["num_predict"]
            and 0 < row[3] <= OPTIONS["num_predict"],
            "invalid decision or usage",
        )
        if rows is None and not path.exists():
            write_new(path, {"row": row, "sha256": digest(row)})
        calls.append(row)
        return row[1]

    raw, flags = [
        holdout.run(meta["model"], seeds=SEEDS, view=view, create=lambda: Session(resolve))
        for view in ("raw", "flags")
    ]
    ensure(len(calls) == 2 * panel["decisions_per_view"], "acquisition count differs")
    body = {"panel": panel, "model": meta, "calls": calls, "results": holdout.contrast(raw, flags)}
    return {**body, "sha256": digest(body)}, {
        "raw": raw,
        "flags": flags,
        "guard": holdout.guard(raw),
    }


def verify(archive):
    ensure(type(archive.get("calls")) is list, "missing model decisions")
    regenerated, runs = _experiment(archive["model"], rows=archive["calls"])
    ensure(digest(archive) == digest(regenerated), "different transfer result")
    return runs


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--verify", type=Path, nargs="?", const=HERE / "qwen.json")
    mode.add_argument("--collect", type=Path, metavar="FILE")
    cli.add_argument("--port", type=int, default=11434)
    cli.add_argument("--cache", type=Path)
    cli.add_argument("--unpack", type=Path)
    args = cli.parse_args(argv)
    try:
        if args.collect:
            ensure(args.cache and not args.collect.exists(), "provide --cache and a fresh file")
            meta, _ = ollama(args.port)
            archive, _ = _experiment(
                {**meta, "format": "json", "options": OPTIONS}, port=args.port, cache=args.cache
            )
        else:
            archive = read_json(args.verify)
        runs = verify(archive)
        if args.collect:
            write_text(
                args.collect, json.dumps(archive, separators=(",", ":"), sort_keys=True) + "\n"
            )
        if args.unpack:
            args.unpack.mkdir(parents=True, exist_ok=False)
            for arm, report in runs.items():
                write_new(args.unpack / f"{arm}.json", report)
        print(json.dumps(archive["results"]["runs"], indent=2))
    except (OSError, KeyError, TypeError, ValueError, RuntimeError, IndexError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
