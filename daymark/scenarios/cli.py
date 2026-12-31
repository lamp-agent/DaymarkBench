"""Author a task, check public solvability, and replay independently scored recordings."""

import argparse
import json
import sys
from pathlib import Path

from daymark.live.catalog import ensure
from daymark.live.runner import write_new

from .runner import compare, run, summary, trace, verify
from .schema import EXAMPLES, decode, public, read, template
from .solver import diagnose


class _Stream:
    """Send exactly one public observation per line. No process or network is started."""

    def act(self, observation):
        print(json.dumps(observation, ensure_ascii=True, allow_nan=False), flush=True)
        source = getattr(sys.stdin, "buffer", sys.stdin)
        data = source.readline(8193)
        if isinstance(data, str):
            data = data.encode("utf-8")
        ensure(data and len(data) <= 8192, "expected one action line of up to 8192 bytes")
        return decode(data)


def _parser():
    cli = argparse.ArgumentParser(prog="daymark scenario", description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    new = commands.add_parser("init", help="create an editable private JSON pack")
    new.add_argument("--template", choices=EXAMPLES, default="delivery")
    card = commands.add_parser("public", help="export just the static public handout")
    check = commands.add_parser("validate", help="search for a shared observation-based policy")
    check.add_argument("--witness", type=Path, help="save a private example solution")
    check.add_argument("--strict", action="store_true", help="fail on potential leaks or shortcuts")
    launch = commands.add_parser("run", help="start one session per private variant")
    launch.add_argument(
        "--agent", default="wait", help="wait, first, stdio or a trusted Python module:factory"
    )
    launch.add_argument("--sampled", action="store_true", help="allow stochastic actions")
    replay = commands.add_parser("verify", help="replay the recording and recalculate scores")
    show = commands.add_parser("trace", help="inspect one verified session")
    show.add_argument("--public", action="store_true", help="only show observations and actions")
    diff = commands.add_parser("compare", help="match two recordings on the same private pack")
    for cmd in (card, check, launch, replay, show, diff):
        cmd.add_argument("scenario", type=Path, help="private pack")
    for cmd in (replay, show):
        cmd.add_argument("report", type=Path)
    show.add_argument("index", type=int, nargs="?", default=0)
    diff.add_argument("before", type=Path)
    diff.add_argument("after", type=Path)
    for cmd in (new, card, launch, show, diff):
        cmd.add_argument("--out", type=Path, required=cmd in (new, card, launch), help="new file")
    return cli


def _show(data):
    print(json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2))


def main(argv=None):
    cli = _parser()
    args = cli.parse_args(argv)
    try:
        path = getattr(args, "out", None) or getattr(args, "witness", None)
        ensure(path is None or not path.exists(), "choose a new output path")
        if args.command == "init":
            write_new(args.out, template(args.template))
            return 0
        doc = read(args.scenario)
        if args.command == "validate":
            diagnostics, solution = diagnose(doc)
            _show(diagnostics)
            if solution is None or (args.strict and diagnostics["warnings"]):
                return 1
            if args.witness:
                write_new(args.witness, solution)
        elif args.command == "public":
            write_new(args.out, public(doc))
        elif args.command == "run":
            stream = args.agent == "stdio"
            report = run(
                args.agent, scenario=doc, create=_Stream if stream else None, sampled=args.sampled
            )
            write_new(args.out, report)
            if not stream:
                _show(summary(report))
        elif args.command == "verify":
            _show(summary(verify(read(args.report), scenario=doc)))
        else:
            if args.command == "compare":
                result = compare(read(args.before), read(args.after), scenario=doc)
            else:
                result = trace(read(args.report), args.index, scenario=doc, public_only=args.public)
            if args.out:
                write_new(args.out, result)
            else:
                _show(result)
        return 0
    except (OSError, ValueError, TypeError, AttributeError, RuntimeError, ImportError) as exc:
        cli.error(str(exc))
