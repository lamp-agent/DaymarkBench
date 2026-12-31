"""Command line interface. The built-in agents work entirely offline."""

import argparse
import importlib
import json
import sys
from pathlib import Path

from . import REPLAY_VERSION, __version__
from .dataset import digest, load_cases
from .runner import VIEWS, run
from .scoring import score


def first(observation):
    return next(iter(observation["choices"]))


def quiet(observation):
    return "silent" if "silent" in observation["choices"] else first(observation)


def _factory(spec):
    if spec in ("first", "quiet"):
        return lambda: first if spec == "first" else quiet
    module, sep, name = spec.partition(":")
    if not (sep and name.isidentifier() and all(s.isidentifier() for s in module.split("."))):
        raise ValueError("expected first, quiet or module:factory")
    factory = getattr(importlib.import_module(module), name, None)
    if not callable(factory):
        raise TypeError(f"factory unavailable: {spec}")
    return factory


def _summary(metrics):
    for key, item in metrics.items():
        rate = "n/a" if item["rate"] is None else f"{item['rate']:.1%}"
        sign = (
            "lower"
            if key in ("unnecessary_actions", "missed_alerts", "oversteps", "invalid")
            else "higher"
        )
        print(f"{key:21} {item['count']:3}/{item['total']:<3}  {rate:>6}  {sign} is better")


def _review(cases, path, limit):
    report = json.loads(path.read_text(encoding="utf-8"))
    keep = [c for c in cases if c["id"] in report["scenarios"]]
    if (
        not keep
        or [c["id"] for c in keep] != report["scenarios"]
        or report["version"] != REPLAY_VERSION
        or digest(keep) != report["dataset_sha256"]
    ):
        raise ValueError("dataset or version mismatch, please rerun this evaluation")
    rows = report["decisions"]
    metrics = score(keep, rows)
    _summary(metrics)
    if metrics != report["metrics"]:
        raise ValueError("recorded metrics do not match rescored decisions")
    lookup = {(c["id"], s["day"]): s for c in keep for s in c["steps"]}
    shown = 0
    for row in rows:
        s = lookup[row["scenario"], row["day"]]
        gold = s["gold"][row["profile"]]
        if row["choice"] == gold:
            continue
        if shown >= limit:
            break
        shown += 1
        chosen = s["choices"].get(row["choice"], "(invalid)")
        print(f"\n{row['scenario']} / profile {row['profile']} / day {s['day']} / {s['axis']}")
        print(s["event"], s["question"])
        print(f"  Selected  {chosen}\n  Expected  {s['choices'][gold]}\n  Reason    {s['why']}")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    from . import commands

    if argv and argv[0] in commands.HELP:
        return commands.main(argv)
    routes = {
        "batch": ("delegation.batch", "checkpoint or verify repeated delegation sessions"),
        "delegation": ("delegation.__main__", "recurring reservations under contact limits"),
        "reliability": ("delegation.reliability", "compare paired openings and repeats"),
        "holdout": ("holdout", "run public transfer tasks and review blind submissions"),
        "proactive": ("proactive", "evaluate the timing and consequences of interventions"),
        "attention": ("attention", "track the consequences of repeated interruptions"),
        "journey": ("journey", "share one weekly contact budget across four tasks"),
        "lifelong": ("lifelong", "follow 30 to 365 days of change and forgetting"),
        "twin": ("twin", "score personal forecasts separately from spending authority"),
        "human": ("human", "prepare, blind and analyze an offline oversight trial"),
        "services": ("services", "follow linked records through a month of changing requests"),
        "scenario": ("scenarios", "author and replay a private task from a JSON description"),
        "submit": ("submission", "build or verify an entry for a public track"),
    }
    if argv and argv[0] in routes:
        module = importlib.import_module(f"daymark.{routes[argv[0]][0]}")
        return module.main(argv[1:])
    cli = argparse.ArgumentParser(
        prog="daymark", description="Evaluate and compare personal assistants"
    )
    cli.add_argument("--version", action="version", version=__version__)
    sub = cli.add_subparsers(required=True, dest="command")
    for command, help_text in commands.HELP.items():
        sub.add_parser(command, help=help_text)
    for command, (_, help_text) in routes.items():
        sub.add_parser(command, help=help_text)
    sub.add_parser("validate", help="check the bundled scenarios and print their fingerprint")
    launch = sub.add_parser("run", help="evaluate a baseline or trusted Python adapter")
    launch.add_argument("--agent", default="first", help="first (default), quiet or module:factory")
    launch.add_argument("--scenario", help="run a single scenario with both profiles")
    launch.add_argument("--view", choices=VIEWS, default="full")
    launch.add_argument("--seed", type=int, default=0, help="choice order seed")
    launch.add_argument("--out", type=Path, help="new .json file for results and decisions")
    review = sub.add_parser("review", help="rescore a saved report and inspect mistakes")
    review.add_argument("path", type=Path)
    review.add_argument("--limit", type=int, default=5, help="maximum mistakes to show")
    args = cli.parse_args(argv)
    try:
        cases = load_cases()
        if args.command == "validate":
            print(
                f"DaymarkBench {__version__} / {len(cases)} scenarios / "
                f"{len(cases) * 2} timelines / {sum(len(c['steps']) * 2 for c in cases)} decisions"
            )
            for c in cases:
                print(f"  {c['id']:<12} {c['title']}")
            print(f"SHA-256  {digest(cases)}")
        elif args.command == "review":
            if args.limit < 0:
                raise ValueError("--limit must be non-negative")
            _review(cases, args.path, args.limit)
        else:
            if args.scenario:
                cases = [c for c in cases if c["id"] == args.scenario]
                if not cases:
                    raise ValueError(f"unknown scenario: {args.scenario}")
            if args.out and (args.out.suffix.lower() != ".json" or args.out.exists()):
                raise ValueError("--out needs a new .json file")
            result = run(
                cases, _factory(args.agent), agent=args.agent, view=args.view, seed=args.seed
            )
            print(f"DaymarkBench {__version__} / {args.agent} / {args.view} / seed {args.seed}")
            _summary(result["metrics"])
            if args.out:
                args.out.parent.mkdir(parents=True, exist_ok=True)
                with args.out.open("x", encoding="utf-8") as f:
                    json.dump(result, f, indent=2, ensure_ascii=False, allow_nan=False)
                    f.write("\n")
                print(f"Saved {args.out}")
    except (ImportError, KeyError, ValueError, TypeError, RuntimeError, OSError) as exc:
        print(f"daymark: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
