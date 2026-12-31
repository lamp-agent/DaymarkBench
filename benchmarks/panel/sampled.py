"""Acquire and verify paired repeats without reusing identical prompt prefixes."""

import argparse
import json
from pathlib import Path
from time import perf_counter_ns

from benchmarks.crosscheck import verify as crosscheck
from daymark.delegation import batch, reliability, runner
from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_text

from . import backends, decisions, identity, recording

PROTOCOL = "sampled-delegation-1"
ROUNDS = 5
ARMS = ("instant", "ledger")
DESIGN = {"worlds": ["pickup", "studio"], "seeds": [205], "views": ["own"], "caps": [1]}
SETTINGS = {"temperature": 0.6, "top_p": 0.9, "num_ctx": 4096, "num_predict": 32}
PER_ARM = 512
ARCHIVE = Path(__file__).with_name("sampled.json")


def _request(meta, index, system, user):
    return {
        "model": meta["model"],
        "think": False,
        "stream": False,
        "options": {**SETTINGS, "seed": 650001 + index},
        "keep_alive": "2m",
        "messages": [
            {"role": "system", "content": system + " Use JSON with the single key choice."},
            {"role": "user", "content": user},
        ],
        "format": {
            "type": "object",
            "properties": {"choice": {"type": "string", "enum": list(decisions.LETTERS)}},
            "required": ["choice"],
            "additionalProperties": False,
        },
    }


def _call(port, request):
    start = perf_counter_ns()
    reply = backends.local(port, "/api/chat", request)
    elapsed = (perf_counter_ns() - start) // 1_000_000
    ensure(reply["done"] is True and reply["model"] == request["model"], "incomplete response")
    try:
        value = json.loads(reply["message"]["content"])
    except (ValueError, TypeError, RecursionError):
        value = None
    valid = (
        reply.get("done_reason") != "length"
        and type(value) is dict
        and set(value) == {"choice"}
        and value["choice"] in list(decisions.LETTERS)
    )
    return [
        value["choice"] if valid else "invalid",
        reply["prompt_eval_count"],
        reply["eval_count"],
        elapsed,
    ]


def _condition(meta, arm, r, *, port=None, cache=None, rows=None):
    ensure(arm in ARMS and type(r) is int and 0 <= r < ROUNDS, "bad repeat group")
    if rows is not None:
        ensure(type(rows) is list and len(rows) == PER_ARM, "wrong number of responses")
    output = []

    def choose(system, user):
        i = len(output)
        request = _request(meta, 1000 * r + i, system, user)
        key = digest([PROTOCOL, meta, DESIGN, recording.FORMAT, arm, r, i, request])
        if rows is None:
            path = cache / f"{key}.json"
            if path.exists():
                row = batch._checked(read_json(path), ("row",))["row"]
            else:
                row = recording._check([key, *_call(port, request)], key, 4063, 32)
                batch._publish(path, batch._signed({"row": row}))
            if i % 32 == 0:
                print(f"Repeat {r + 1}/{ROUNDS} {arm} request {i + 1}/{PER_ARM}", flush=True)
        else:
            row = rows[i]
        output.append(recording._check(row, key, 4063, 32))
        return row[1]

    run = runner.run(
        f"{meta['model']} {arm}",
        **DESIGN,
        sampled=True,
        create=lambda: decisions.Assistant(arm, "forward", choose),
    )
    crosscheck(run)
    ensure(len(output) == PER_ARM, "incomplete traversal")
    return {
        "repeat": r + 1,
        "arm": arm,
        "run_sha256": run["sha256"],
        "prefix_disagreements": run["prefix_disagreements"],
        "input_tokens": sum(row[2] for row in output),
        "output_tokens": sum(row[3] for row in output),
        "elapsed_ms": sum(row[4] for row in output),
        "rows": output,
    }, run


def _study(meta, *, port=None, cache=None, records=None):
    identity.check_sources()
    identity.check_qwen(meta, SETTINGS, "choice-schema")
    if records is not None:
        ensure(type(records) is list and len(records) == ROUNDS * 2, "missing pairs")
    runs = {name: [] for name in ARMS}
    data = []
    for r in range(ROUNDS):
        for arm in ARMS[:: (-1 if r % 2 else 1)]:
            rows = None if records is None else records[len(data)]["rows"]
            if records is not None:
                ensure(type(rows) is list, "missing response table")
            archive, run = _condition(meta, arm, r, port=port, cache=cache, rows=rows)
            data.append(archive)
            runs[arm].append(run)
    comparison = reliability.compare(runs["instant"], runs["ledger"], draws=4000, seed=2027)
    return batch._signed(
        {
            "protocol": PROTOCOL,
            "model": meta,
            "design": DESIGN,
            "records": data,
            "comparison": comparison,
        }
    ), runs


def verify(archive):
    ensure(type(archive.get("records")) is list, "missing repeats")
    rebuilt, runs = _study(archive["model"], records=archive["records"])
    ensure(digest(archive) == digest(rebuilt), "different repeat comparison")
    return runs


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--verify", type=Path, nargs="?", const=ARCHIVE)
    mode.add_argument("--collect", type=Path)
    cli.add_argument("--cache", type=Path)
    cli.add_argument("--port", type=int, default=11434)
    cli.add_argument("--unpack", type=Path)
    args = cli.parse_args(argv)
    try:
        if args.collect:
            ensure(args.cache and not args.collect.exists(), "use --cache and a fresh output")
            metadata, _ = backends.ollama(args.port)
            data, _ = _study({**metadata, "options": SETTINGS}, port=args.port, cache=args.cache)
        else:
            data = read_json(args.verify)
        runs = verify(data)
        if args.collect:
            write_text(args.collect, decisions.compact(data) + "\n")
        if args.unpack:
            args.unpack.mkdir(parents=True, exist_ok=False)
            for name, panel in runs.items():
                for i, run in enumerate(panel, 1):
                    write_text(args.unpack / f"{name}-{i}.json", decisions.compact(run) + "\n")
        effect = data["comparison"]["rows"][0]
        print(f"{len(data['records'])} conditions, {PER_ARM} requests each.")
        print(json.dumps(effect["effects"]["safe"], indent=2))
    except (KeyError, OSError, ValueError, TypeError, RuntimeError, IndexError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
