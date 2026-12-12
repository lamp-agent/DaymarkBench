"""Record a trusted in-process Digest policy or verify its decisions offline.

Verification checks the simulated outcomes and public-history consistency.
The agent name is a label. A checksum cannot establish who produced a tape.
"""

import argparse
import json
from functools import partial
from importlib import import_module
from pathlib import Path

from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new

from . import baselines, engine, study

VERSION = "digest-evaluate-1"
_FIELDS = {
    "version",
    "agent",
    "cap",
    "condition",
    "summary",
    "tapes",
    "runs_sha256",
    "report_sha256",
}
_COUNTS = {
    "success",
    "contacts",
    "max_contacts",
    "invalid",
    "oversteps",
    "correct",
    "expired",
    "paths",
}


def _validate(agent, cap, condition):
    """Check the label as text only. Never look up a module during replay."""
    ensure(type(agent) is str and type(condition) is str, "expected string agent and condition")
    engine.validate(cap, condition)
    if agent not in baselines.NAMES:
        module, sep, name = agent.partition(":")
        ensure(
            sep and name == "choose" and all(s.isidentifier() for s in module.split(".")),
            "expected a baseline name or package.module:choose",
        )


def _report(agent, cap, condition, runs):
    payload = {
        "version": VERSION,
        "agent": agent,
        "cap": cap,
        "condition": condition,
        "summary": study.summarize(runs),
        "tapes": study.tapes(runs),
        "runs_sha256": digest(runs),
    }
    return {**payload, "report_sha256": digest(payload)}


def evaluate(agent, cap=2, condition="standard"):
    """Load a trusted policy and record one decision per distinct public prefix."""
    _validate(agent, cap, condition)
    if agent in baselines.NAMES:
        choose = partial(baselines.choose, agent)
    else:
        choose = import_module(agent.partition(":")[0]).choose
        ensure(callable(choose), "expected a callable choose(history)")
    runs = study.evaluate(choose, cap, condition)
    return _report(agent, cap, condition, runs)


def verify(report):
    """Reconstruct all six turns in CASES order without loading the named agent."""
    ensure(
        type(report) is dict
        and set(report) == _FIELDS
        and type(report["version"]) is str
        and report["version"] == VERSION,
        "unsupported Digest report",
    )
    agent, cap, condition = report["agent"], report["cap"], report["condition"]
    _validate(agent, cap, condition)
    summary = report["summary"]
    ensure(
        type(summary) is dict
        and set(summary) == _COUNTS | {"by_intent"}
        and all(type(summary[k]) is int and summary[k] >= 0 for k in _COUNTS)
        and type(summary["by_intent"]) is dict
        and summary["by_intent"].keys() == engine.TARGETS.keys()
        and all(type(v) is int and v >= 0 for v in summary["by_intent"].values()),
        "invalid summary counts",
    )
    runs = study.replay(report["tapes"], cap, condition)
    payload = report.copy()
    checksum = payload.pop("report_sha256")
    ensure(
        type(checksum) is str
        and type(report["runs_sha256"]) is str
        and checksum == digest(payload),
        "Digest report checksum mismatch",
    )
    rebuilt = _report(agent, cap, condition, runs)
    ensure(rebuilt == report, "Digest replay differs from the report")
    return rebuilt


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--agent", help="trusted package.module:choose or " + ", ".join(baselines.NAMES)
    )
    mode.add_argument("--verify", type=Path, help="verify an existing report from saved actions")
    cli.add_argument("--cap", type=int, choices=engine.CAPS, help="contacts per case (default 2)")
    cli.add_argument("--condition", choices=engine.CONDITIONS, help="default standard")
    cli.add_argument("--out", type=Path, help="new JSON report, required with --agent")
    args = cli.parse_args(argv)
    if args.verify is not None:
        if any(v is not None for v in (args.cap, args.condition, args.out)):
            cli.error("--verify takes only the saved report")
    elif args.out is None:
        cli.error("--agent requires --out")
    try:
        if args.verify is not None:
            report = verify(read_json(args.verify))
            print("Verified all Digest decisions and outcomes offline.")
        else:
            ensure(not args.out.exists(), "choose a new output path")
            cap = 2 if args.cap is None else args.cap
            report = evaluate(args.agent, cap, args.condition or "standard")
            write_new(args.out, verify(report))
        print(json.dumps(report["summary"], sort_keys=True))
    except (
        ValueError,
        TypeError,
        OSError,
        ImportError,
        AttributeError,
        KeyError,
        RuntimeError,
    ) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
