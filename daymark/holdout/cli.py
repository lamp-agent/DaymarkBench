"""Run a three-step holdout panel or conduct a private exchange offline."""

import argparse
import json
from pathlib import Path

from daymark.live.catalog import ensure
from daymark.live.runner import read_json, write_new

from . import blind, engine, runner, tasks
from .policies import NAMES


def _parser():
    cli = argparse.ArgumentParser(prog="python -m daymark.holdout", description=__doc__)
    cmds = cli.add_subparsers(dest="command", required=True)
    inventory = cmds.add_parser("manifest", help="fingerprints and budgets before inference")
    run = cmds.add_parser("run", help="record decisions on a generated panel")
    for parser in (inventory, run):
        parser.add_argument("--split", choices=tasks.FAMILIES, default="public")
        parser.add_argument("--seed", type=int, action="append", help="repeat for a panel")
    run.add_argument("--view", choices=engine.VIEWS, default="raw")
    run.add_argument(
        "--agent", default=runner.DEFAULT_AGENT, help=", ".join((*NAMES, "module:factory"))
    )
    run.add_argument("--label", help="public identifier for both runs")
    check = cmds.add_parser("verify", help="reconstruct a recording")
    trace = cmds.add_parser("trace", help="inspect one complete branch")
    guard = cmds.add_parser("guard", help="apply the fixed last-step intervention")
    for parser in (check, trace, guard):
        parser.add_argument("report", type=Path)
    trace.add_argument("index", type=int, help="zero-based recording index")
    compare = cmds.add_parser("compare", help="compare raw, repaired and flagged trajectories")
    compare.add_argument("raw", type=Path)
    compare.add_argument("flags", type=Path)
    for parser in (inventory, run, trace, guard, compare):
        parser.add_argument("--out", type=Path, required=parser in (run, guard))

    external = cmds.add_parser("blind", help="author-owned evaluation in three rounds")
    commands = external.add_subparsers(dest="action", required=True)
    dry = commands.add_parser("rehearse", help="exercise both roles on public data")
    dry.add_argument("--agent", choices=NAMES, default=runner.DEFAULT_AGENT)
    dry.add_argument("--view", choices=engine.VIEWS, default="raw")
    launch = commands.add_parser("prepare", help="curator freezes cases and registration")
    launch.add_argument("--panel", type=Path, required=True)
    launch.add_argument("--plan", type=Path, required=True)
    export = commands.add_parser("question", help="curator creates one batch of anonymous requests")
    export.add_argument("--round", type=int, required=True, choices=(1, 2, 3))
    answer = commands.add_parser("respond", help="respondent runs an explicit local callback")
    answer.add_argument("--agent", required=True, help="a built-in control or module:answer")
    answer.add_argument("--request", type=Path, required=True)
    receive = commands.add_parser("receive", help="curator accepts one complete reply batch")
    receive.add_argument("--answers", type=Path, required=True)
    score = commands.add_parser("score", help="curator reconstructs a frozen exchange")
    audit = commands.add_parser("verify", help="reproduce a released exchange")
    audit.add_argument("--report", required=True, type=Path)
    for parser in (dry, launch, export, answer, score):
        parser.add_argument("--out", type=Path, required=True)
    for parser in (export, receive, score, audit):
        parser.add_argument("--vault", type=Path, required=True)
    for parser in (export, receive, score, audit, answer):
        parser.add_argument("--commitment", required=True)
    for parser in (export, answer, receive):
        parser.add_argument("--previous", help="required after the first round")
    for parser in (score, audit):
        parser.add_argument("--receipt", required=True, help="published final receipt")
    return cli


def _exchange(args):
    action = args.action
    if action == "rehearse":
        report = blind.rehearse(args.out, args.agent, args.view)
        print("Public rehearsal", report["registration"]["commitment"])
        print("Final receipt", report["final_receipt"])
    elif action == "prepare":
        blind.outside_checkout(args.panel)
        reg = blind.prepare(args.out, read_json(args.plan), panel=read_json(args.panel))
        print(reg["commitment"])
    elif action in ("respond", "question"):
        if action == "question":
            request = blind.question(args.vault, args.commitment, args.round, args.previous)
        else:
            request = read_json(args.request)
        if request["registration"]["origin"] == "authored":
            blind.outside_checkout(args.out)
        content = (
            request
            if action == "question"
            else blind.respond(request, args.commitment, args.agent, args.previous)
        )
        write_new(args.out, content)
        if action == "respond":
            print(blind.expected_receipt(content, args.previous))
    elif action == "receive":
        receipt = blind.receive(args.vault, args.commitment, read_json(args.answers), args.previous)
        print(receipt)
    elif action == "score":
        report = blind.score(args.vault, args.commitment, args.receipt)
        write_new(args.out, report)
        print(json.dumps(report["metrics"]))
    elif action == "verify":
        blind.verify(args.vault, args.commitment, args.receipt, read_json(args.report))
        print("Verified all three batches and both scoring implementations.")


def _main(args):
    path = getattr(args, "out", None)
    ensure(not path or not path.exists(), "choose a new output path")
    if args.command == "blind":
        _exchange(args)
        return
    if args.command == "manifest":
        result = runner.manifest(seeds=args.seed or [0], split=args.split)
    elif args.command == "run":
        result = runner.run(
            args.label or args.agent,
            seeds=args.seed or [0],
            create=runner.factory(args.agent),
            split=args.split,
            view=args.view,
        )
    elif args.command == "verify":
        print(json.dumps(runner.summary(read_json(args.report))))
        return
    elif args.command == "guard":
        result = runner.guard(read_json(args.report))
    elif args.command == "compare":
        result = runner.contrast(read_json(args.raw), read_json(args.flags))
    else:
        result = runner.trace(read_json(args.report), args.index)
    if path:
        write_new(path, result)
        if "metrics" in result:
            print(json.dumps(result["metrics"]))
    else:
        print(json.dumps(result, indent=2))


def main(argv=None):
    cli = _parser()
    args = cli.parse_args(argv)
    try:
        _main(args)
    except (
        ImportError,
        ValueError,
        TypeError,
        OSError,
        AttributeError,
        KeyError,
        IndexError,
        RuntimeError,
    ) as exc:
        cli.error(str(exc))
