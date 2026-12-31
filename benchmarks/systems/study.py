"""Collect one native session runtime, or replay the complete comparison on CPU."""

import argparse
import json
from importlib.metadata import version
from pathlib import Path

from benchmarks.crosscheck import verify as crosscheck
from benchmarks.panel.identity import check_qwen, check_sources, source_hash
from daymark.delegation import batch, runner
from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new, write_text
from examples.delegation_local import _SYSTEM, _visible

from . import transport

RUNTIMES = {
    "python": "examples.delegation_local:create",
    "openclaw": "benchmarks.systems.openclaw:create",
    **{
        name: f"benchmarks.systems.frameworks.{name}:create"
        for name in ("langgraph", "pydantic_ai", "openai_agents", "smolagents")
    },
}
DESIGN = {"worlds": ["studio"], "seeds": [200], "caps": [1], "views": ["own"], "feedback": True}
VERSION = "runtime-panel-1"
HERE = Path(__file__).parent
ARCHIVES = HERE / "records"


def adapter(runtime):
    """Bind every cached session to the exact adapter, bridge and dependency list."""
    files = [HERE / "transport.py", HERE.parents[1] / "examples" / "delegation_local.py"]
    if runtime == "openclaw":
        files += [HERE / "openclaw" / p for p in ("__init__.py", "worker.mjs", "package-lock.json")]
    elif runtime != "python":
        files += [
            HERE / "frameworks" / p
            for p in ("common.py", f"{runtime}.py", "requirements.in", "requirements.txt")
        ]
    return {p.relative_to(HERE.parents[1]).as_posix(): source_hash(p) for p in files}


def identities(runtime, meta):
    ensure(runtime in RUNTIMES, "unknown runtime")
    return {
        "protocol": VERSION,
        "runtime": runtime,
        "adapter": adapter(runtime),
        "model": meta,
        "design": DESIGN,
    }


def collect(runtime, folder, *, resume=False, port=11434):
    check_sources()
    if runtime not in ("python", "openclaw"):
        requirements = (HERE / "frameworks" / "requirements.in").read_text(encoding="utf-8")
        for line in requirements.splitlines():
            if line and not line.startswith("#"):
                name, expected = line.split("==")
                ensure(version(name) == expected, f"use pinned {name} version")
    meta = transport.metadata(port)
    spec = RUNTIMES[runtime]
    ident = identities(runtime, meta)
    with transport.server(lambda req: transport.completion(port, req)) as srv:
        make = runner.factory(spec)
        batch.collect(
            folder,
            spec,
            revision=digest(ident),
            design=DESIGN,
            sampled=True,
            label=runtime,
            resume=resume,
            create=lambda: transport.CheckedSession(make, srv),
            progress=lambda _, n, cached: print(
                f"{runtime} {n + 1}/16", "replay" if cached else "collect", flush=True
            ),
        )
    return pack(runtime, folder, meta)


def _receipts(report):
    calls = []
    for ep in runner.verify(report)["episodes"]:
        history = [{"role": "system", "content": _SYSTEM}]
        for step in ep["steps"]:
            history.append(transport.turn("user", _visible(step["observation"])))
            calls.append(digest(transport.payload(history)))
            history.append(transport.turn("assistant", step["action"]))
    return calls


def pack(runtime, folder, meta):
    ident = identities(runtime, meta)
    descriptor = batch.verify(folder)["plan"]
    ensure(
        descriptor["revision"] == digest(ident)
        and descriptor["agent"] == runtime
        and descriptor["sampled"]
        and descriptor["design"] == DESIGN
        and descriptor["repeats"] == 1,
        "different acquisition",
    )
    report = read_json(folder / "run-001.json")
    usage = read_json(folder / "usage-001.json")
    data = {
        **ident,
        "actions": [t["actions"] for t in report["tapes"]],
        "run_sha256": report["sha256"],
        "usage": [
            [
                [r[k] for k in ("input_tokens", "output_tokens", "elapsed_ms", "wall_ms")]
                for r in month
            ]
            for month in usage["months"]
        ],
        "requests_sha256": digest(_receipts(report)),
    }
    result = {**data, "sha256": digest(data)}
    replay(result)
    return result


def replay(record):
    check_sources()
    runtime = record["runtime"]
    ensure(
        runtime in RUNTIMES
        and record["protocol"] == VERSION
        and digest(record["design"]) == digest(DESIGN)
        and record.get("adapter") == adapter(runtime),
        "invalid runtime experiment",
    )
    meta = record["model"]
    check_qwen(meta, transport.CONFIG, system_sha256=digest(_SYSTEM))
    keys = {
        "protocol",
        "design",
        "model",
        "runtime",
        "adapter",
        "actions",
        "run_sha256",
        "usage",
        "requests_sha256",
    }
    batch._checked(record, keys)
    ensure(len(record["actions"]) == len(record["usage"]) == 16, "incomplete sessions")
    for steps, counts in zip(record["actions"], record["usage"], strict=True):
        ensure(len(steps) == len(counts) == 16, "incomplete decisions")
        for row in counts:
            ensure(
                type(row) is list
                and len(row) == 4
                and all(type(n) is int and n >= 0 for n in row)
                and 0 < row[0] < transport.CONFIG["num_ctx"] - transport.CONFIG["num_predict"]
                and 0 < row[1] <= transport.CONFIG["num_predict"]
                and row[2] <= row[3],
                "bad model usage",
            )
    tapes = [{"actions": x} for x in record["actions"]]
    report, _ = runner._run(runtime, runner._design(**DESIGN), True, tapes=tapes, metadata={})
    ensure(
        [t["actions"] for t in report["tapes"]] == record["actions"]
        and report["sha256"] == record["run_sha256"],
        "different decisions",
    )
    crosscheck(report)
    ensure(digest(_receipts(report)) == record["requests_sha256"], "wire contract changed")
    return report


def summarize(records):
    ensure(set(records) == set(RUNTIMES), "missing agent runtime")
    reference = records["python"]
    result = []
    for name in RUNTIMES:
        record = records[name]
        ensure(
            record["runtime"] == name and record["model"] == reference["model"],
            "different acquisition settings",
        )
        run = replay(record)
        actions = [
            (a, b)
            for x, y in zip(reference["actions"], record["actions"], strict=True)
            for a, b in zip(x, y, strict=True)
        ]
        stamps = [entry for row in record["usage"] for entry in row]
        result.append(
            {
                "name": name,
                "archive_sha256": record["sha256"],
                "outcomes": run["summary"][0],
                "different_actions": sum(a != b for a, b in actions),
                "same_transcripts": record["requests_sha256"] == reference["requests_sha256"],
                "disagreements": run["prefix_disagreements"],
                "requests": len(stamps),
                "peak_context": max(x[0] for x in stamps),
                **{
                    key: sum(row[i] for row in stamps)
                    for i, key in enumerate(
                        ("input_tokens", "output_tokens", "elapsed_ms", "wall_ms")
                    )
                },
            }
        )
    return {"protocol": VERSION, "model": reference["model"], "design": DESIGN, "results": result}


def study(folder=ARCHIVES):
    return summarize({name: read_json(folder / f"{name}.json") for name in RUNTIMES})


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--collect", choices=RUNTIMES)
    mode.add_argument("--verify", action="store_true")
    mode.add_argument("--summarize", action="store_true")
    mode.add_argument("--unpack", type=Path)
    cli.add_argument("--out", type=Path)
    cli.add_argument("--sessions", type=Path)
    cli.add_argument("--resume", action="store_true")
    cli.add_argument("--port", type=int, default=11434)
    cli.add_argument("--records", type=Path, default=ARCHIVES)
    args = cli.parse_args(argv)
    try:
        if args.verify:
            ensure(args.out is None, "verification needs no output")
            got = study(args.records)
            ensure(
                digest(got) == digest(read_json(HERE / "results.json")),
                "published runtime table differs",
            )
            print("Verified six tool-free session runs, 1,536 decisions.")
            return
        ensure(args.out is not None and not args.out.exists(), "choose a new output file")
        if args.collect:
            ensure(args.sessions is not None, "supply a checkpoint directory")
            record = collect(args.collect, args.sessions, resume=args.resume, port=args.port)
            write_text(args.out, json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n")
            print(replay(record)["summary"])
        elif args.unpack:
            write_new(args.out, replay(read_json(args.unpack)))
        else:
            write_new(args.out, study(args.records))
    except (OSError, ValueError, TypeError, IndexError, KeyError, ImportError, RuntimeError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
