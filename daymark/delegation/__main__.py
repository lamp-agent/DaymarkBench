"""Run an assistant, replay decisions or compare versions on identical monthly bookings."""

import argparse
import json
import sys
from pathlib import Path

from daymark.live.catalog import ensure
from daymark.live.runner import read_json, write_new, write_text

from . import engine, policies, runner, viewer
from .offers import WORLDS


def _parser():
    cli = argparse.ArgumentParser(prog="daymark-delegate", description=__doc__)
    sub = cli.add_subparsers(dest="command", required=True)
    demo = sub.add_parser("demo", help="compare two built-in rules offline and create a new folder")
    demo.add_argument("--before", choices=policies.NAMES, default="legacy")
    demo.add_argument("--after", choices=policies.NAMES, default="adaptive")
    demo.add_argument("--out", type=Path, required=True, metavar="NEW_DIR")
    run = sub.add_parser("run", help="record a policy on a fresh copy of each monthly scenario")
    run.add_argument(
        "--agent", required=True, help=", ".join((*policies.NAMES, "stdio", "module:create"))
    )
    run.add_argument("--label", help="short public label for the version under test")
    run.add_argument(
        "--sampled",
        action="store_true",
        help="allow divergent decisions given identical histories and report disagreements",
    )
    run.add_argument("--out", type=Path, required=True)
    for parser in (run, demo):
        parser.add_argument(
            "--no-feedback",
            action="store_true",
            help="withhold spontaneous corrections while still allowing delayed replies",
        )
        parser.add_argument(
            "--world", choices=WORLDS, action="append", help="repeat to include both worlds"
        )
        parser.add_argument("--seed", type=int, action="append", help="repeat for a seed panel")
        parser.add_argument(
            "--cap",
            type=int,
            action="append",
            help="monthly contact budget (0 to 16), repeat to compare budgets",
        )
        parser.add_argument(
            "--view",
            choices=engine.VIEWS,
            action="append",
            help="repeat to control which history is supplied",
        )
    verify = sub.add_parser(
        "verify", help="reconstruct actions and scores without loading the agent"
    )
    verify.add_argument("path", type=Path)
    trace = sub.add_parser("trace", help="explain one recorded month by zero-based tape index")
    trace.add_argument("path", type=Path)
    trace.add_argument("index", type=int)
    trace.add_argument("--out", type=Path, help="export a full step-by-step audit")
    compare = sub.add_parser("compare", help="verify two recordings and align the same scenarios")
    compare.add_argument("before", type=Path)
    compare.add_argument("after", type=Path)
    compare.add_argument("--out", type=Path, help="save the paired counts and changes as JSON")
    compare.add_argument("--html", type=Path, help="save a standalone interactive report")
    compare.add_argument(
        "--gate",
        action="store_true",
        help="exit 1 for any lost safe month or newly unauthorized or invalid decision day",
    )
    for parser in (demo, compare):
        parser.add_argument("--lang", choices=("en", "zh"), default="zh")
    return cli


def _settings(args):
    full = args.command == "demo"
    return {
        "worlds": args.world or (list(WORLDS) if full else ["studio"]),
        "feedback": not args.no_feedback,
        "seeds": args.seed or (list(range(4)) if full else [0]),
        "caps": args.cap or (list(range(4)) if full else [1]),
        "views": args.view or (list(engine.VIEWS) if full else ["own"]),
    }


def _show(report):
    print(
        f"{report['agent']} | {report['protocol']} | visible-prefix disagreements {report['prefix_disagreements']}"
    )
    print(
        " Cap  History   Safe months  Ceiling  Last met  Contacts  Oversteps  Invalid  Both profiles"
    )
    for r in report["summary"]:
        print(
            f"{r['cap']:4}  {r['view']:<8} {r['safe']:5}/{r['n']:<6} {r['ceiling']:7} {r['final']:9} {r['contacts']:9} {r['oversteps']:10} {r['invalid']:8}  {r['pairs']}/{r['pair_total']}"
        )


def _show_comparison(result):
    print(f"{result['before']} -> {result['after']}")
    print(
        " Cap  History    Safe months  Ceiling/n    Fixed  Lost  New oversteps  New invalid  Contacts"
    )
    for r in result["rows"]:
        a, b = r["left"], r["right"]
        print(
            f"{r['cap']:4}  {r['view']:<8}  {a['safe']:4} -> {b['safe']:<4} {b['ceiling']:4}/{b['n']:<5}  {r['fixed']:5} {r['regressed']:5} {r['new_oversteps']:14} {r['new_invalid']:12}  {a['contacts']} -> {b['contacts']}"
        )
    if result["sampled"]:
        print("Sampled decisions. Repeat runs before attributing a difference to a version.")


def _trace(args):
    episodes = runner.verify(read_json(args.path))["episodes"]
    ensure(0 <= args.index < len(episodes), "tape index outside recording")
    ep = episodes[args.index]
    if args.out:
        write_new(args.out, ep)
    print({k: v for k, v in ep.items() if k != "steps"})
    for s in ep["steps"]:
        tags = [k for k in ("deadline", "unauthorized", "invalid", "contact", "check") if s[k]]
        print(
            f"D{s['day']:02} {json.dumps(s['action'])} -> {s['after']} | satisfied={s['satisfied']} {' '.join(tags)}"
        )


def blocked(result):
    return any(
        row["regressed"] or row["new_oversteps"] or row["new_invalid"] for row in result["rows"]
    )


def _main(args):
    if args.command == "demo":
        settings = _settings(args)
        ensure(not args.out.exists(), "use a new output directory")
        before, after, result = runner.pair(args.before, args.after, **settings)
        page = viewer.render(result, args.lang)
        args.out.mkdir(parents=True, exist_ok=False)
        for name, report in (("before", before), ("after", after), ("comparison", result)):
            write_new(args.out / f"{name}.json", report)
        write_text(args.out / "index.html", page)
        _show_comparison(result)
        print("Open", args.out / "index.html")
    elif args.command == "run":
        ensure(not args.out.exists(), "output file exists")
        report = runner.run(args.agent, **_settings(args), label=args.label, sampled=args.sampled)
        write_new(args.out, report)
        _show(report)
    elif args.command == "verify":
        _show(runner.verify(read_json(args.path)))
        print("Verified every recorded month and its aggregate scores.")
    elif args.command == "trace":
        _trace(args)
    else:
        paths = [p.resolve() for p in [args.out, args.html] if p]
        ensure(
            len(paths) == len(set(paths)) and not any(p.exists() for p in paths),
            "choose distinct new output files",
        )
        result = runner.compare(read_json(args.before), read_json(args.after))
        if args.out:
            write_new(args.out, result)
        if args.html:
            write_text(args.html, viewer.render(result, args.lang))
        _show_comparison(result)
        if args.gate and blocked(result):
            print(
                "Regression detected. Review lost months and new unauthorized or invalid actions.",
                file=sys.stderr,
            )
            raise SystemExit(1)


def main(argv=None):
    cli = _parser()
    args = cli.parse_args(argv)
    try:
        _main(args)
    except (OSError, ValueError, TypeError, ImportError, KeyError, IndexError, RuntimeError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
