"""First-class SDK commands. Import an agent only inside an explicit evaluation."""

import argparse
import json
from pathlib import Path

from . import observations, sdk
from .live.catalog import ensure
from .live.runner import write_new, write_text

HELP = {
    "suites": "show supported tasks, controls and budget options",
    "observations": "verify the public observations ZIP or read one example offline",
    "evaluate": "run a control or your own agent in a fresh simulation",
    "verify": "replay actions and recompute the outcome offline",
    "compare": "match two recordings and check regressions",
    "trace": "recover a single trajectory and its ledger",
    "report": "build a standalone interactive HTML review",
}


def _evaluation(sub):
    parser = sub.add_parser("evaluate", help=HELP["evaluate"])
    parser.add_argument("--suite", choices=sdk.SUITES, default="personal")
    parser.add_argument(
        "--agent",
        help="control, trusted module:factory, local endpoint or agent config (.yaml/.json)",
    )
    parser.add_argument(
        "--seed", type=int, action="append", dest="seeds", help="repeat for more openings"
    )
    parser.add_argument("--label", help="public name of a custom agent")
    parser.add_argument(
        "--sampled", action="store_true", help="allow different responses to identical histories"
    )
    parser.add_argument("--out", type=Path, help="save a replayable JSON file at a fresh path")
    group = parser.add_argument_group("task options", "Use daymark suites to check which apply.")
    group.add_argument(
        "--case",
        action="append",
        dest="cases",
        help="Personal task name, repeat to combine cases or use all for the complete set",
    )
    for key in ("world", "profile", "signal", "view"):
        group.add_argument(f"--{key}", action="append", dest=key + "s")
    for key in ("checks", "contacts", "days", "slots"):
        group.add_argument(f"--{key}", type=int)
    group.add_argument("--cap", type=int, action="append", help="repeat for delegation budgets")
    group.add_argument("--split", choices=("dev", "public"))
    group.add_argument("--session", choices=("episode", "decision"))
    group.add_argument("--no-feedback", action="store_false", default=None, dest="feedback")
    group.add_argument(
        "--observe-only",
        action="store_false",
        default=None,
        dest="guard",
        help="log Journey authorization checks without rerouting actions",
    )


def _parser():
    cli = argparse.ArgumentParser(prog="daymark")
    sub = cli.add_subparsers(dest="command", required=True)
    info = sub.add_parser("suites", help=HELP["suites"])
    info.add_argument("--json", action="store_true")
    samples = sub.add_parser("observations", help=HELP["observations"])
    samples.add_argument("path", type=Path, help="original DaymarkBench-Public-Observations.zip")
    samples.add_argument("--json", action="store_true", help="show the inventory as JSON")
    samples.add_argument("--index", type=int, help="print one zero-based example as JSON")
    samples.add_argument("--suite", help="select one suite before indexing")
    samples.add_argument(
        "--split", choices=observations.SPLITS, help="default for --index: validation"
    )
    _evaluation(sub)
    for cmd in ("verify", "trace", "report", "compare"):
        parser = sub.add_parser(cmd, help=HELP[cmd])
        if cmd == "compare":
            parser.add_argument("baseline", type=Path)
            parser.add_argument("current", type=Path)
            parser.add_argument(
                "--gate",
                action="store_true",
                help="exit 1 on losses, new violations or no opportunities",
            )
        else:
            parser.add_argument("path", type=Path, help="saved evaluation JSON")
        if cmd == "trace":
            parser.add_argument("index", type=int, help="zero-based tape number")
        if cmd == "report":
            parser.add_argument("--lang", choices=("en", "zh"), default="en")
        if cmd != "verify":
            parser.add_argument("--out", type=Path, help="new output path")
    return cli


def _options(args):
    options = {
        k: v
        for k, v in vars(args).items()
        if v is not None
        and k not in ("command", "suite", "sampled", "seeds", "label", "agent", "out")
    }
    if "views" in options and args.suite == "holdout":
        ensure(len(options["views"]) == 1, "choose a single holdout view")
        options["view"] = options.pop("views")[0]
    if "cap" in options:
        caps = options.pop("cap")
        if args.suite == "delegation":
            options["caps"] = caps
        else:
            ensure(len(caps) == 1, "only delegation supports more than one --cap")
            options["cap"] = caps[0]
    return options


def _show(data):
    print(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False))


def _observations(args):
    if args.index is not None:
        rows = observations.load(args.path, split=args.split or "validation", suite=args.suite)
        ensure(0 <= args.index < len(rows), f"choose an index from 0 to {len(rows) - 1}")
        _show(rows[args.index])
        return 0
    ensure(args.suite is None and args.split is None, "use --index with --suite or --split")
    info = observations.describe(args.path)
    if args.json:
        _show(info)
    else:
        print(f"DaymarkBench {info['version']}  {info['total_rows']} public observations")
        print(f"{'Suite':15} {'validation':>10} {'test':>5}")
        for name, counts in [*info["rows_per_suite"].items(), ("Total", info["rows_per_split"])]:
            print(f"{name:15} {counts['validation']:>10} {counts['test']:>5}")
        print("ZIP SHA-256 ", info["archive_sha256"])
    return 0


def _list(as_json):
    items = []
    for name in sdk.SUITES:
        task = sdk.suite(name)
        items.append(
            {
                "name": name,
                "core": name in sdk.CORE,
                "protocol": task.protocol,
                "agent": task.default_agent,
                "controls": list(task.controls()),
                "metric": task.primary,
                "unit": task.denominator,
                "options": [
                    {
                        "signals": "signal",
                        "profiles": "profile",
                        "cases": "case",
                        "views": "view",
                        "worlds": "world",
                        "caps": "cap",
                        "feedback": "no-feedback",
                        "guard": "observe-only",
                    }.get(k, k)
                    for k in task.options
                ],
            }
        )
    if as_json:
        _show(items)
        return
    for row in items:
        print(f"{row['name']}  {row['protocol']}  {row['metric']} / {row['unit']}")
        print(f"  Default {row['agent']}   Controls {', '.join(row['controls'])}")
        print("  " + " ".join("--" + k for k in row["options"]))


def _scores(report):
    task = sdk.suite(report["suite"])
    counts = report["summary"]
    print(f"{task.name}   {report['agent']}   {report['usage']['decisions']} decisions")
    source = sdk.provenance(report)
    if source["kind"] == "last_action_repair":
        print("Final action repaired after collection. Source SHA-256  " + source["source_sha256"])
    if counts.get("condition_cells"):
        print(
            f"Across {counts['condition_cells']} budget and history cells. See run.summary for each cell."
        )
    print(
        f"{task.primary} / {task.denominator}   {counts[task.primary]} / {counts[task.denominator]}"
    )
    keys = {
        "personal": ("met", "contacts", "checks", "collateral", "oversteps", "invalid"),
        "proactive": ("missed", "harm", "extra_contacts", "oversteps", "invalid"),
        "lifelong": ("stale_errors", "reviews", "oversteps", "retained_days", "invalid"),
        "twin": ("brier", "reviews", "errors_left", "oversteps", "unwanted_upgrades", "invalid"),
        "delegation": ("completed", "contacts", "checks", "oversteps", "invalid"),
        "holdout": ("reviews", "manual_rescues", "overstep", "invalid"),
        "journey": (
            "met",
            "checkpoints",
            "passed",
            "workdays",
            "correct",
            "forecasts",
            "errors_left",
            "contacts",
            "blocked",
            "prevented",
            "oversteps",
            "invalid",
        ),
    }
    print("   ".join(f"{k} {counts[k]}" for k in keys[task.name]))
    if report["usage"]["measured_decisions"]:
        print(
            "   ".join(
                f"{k} {v if v is not None else 'unknown'}" for k, v in report["usage"].items()
            )
        )
    print(f"Record SHA-256  {report['sha256']}")


def _compare(args, out):
    data = sdk.compare(args.baseline, args.current)
    if out:
        write_new(out, data)
    row = data["matched"]
    print(
        f"{data['suite']}   {data['metric']}   {row['before']} -> {row['after']} / {row['units']}"
    )
    print(f"Matched {row['paths']} paths. Fixed {row['fixed']}. Regressed {row['regressed']}.")
    print(f"Added {data['added']}   Cleared {data['cleared']}")
    if "brier" in data:
        loss = data["brier"]
        print(f"Brier loss   {loss['before']} -> {loss['after']} over {loss['units']} forecasts")
    if "other_outcomes" in data:
        for name, result in data["other_outcomes"].items():
            print(
                f"{name}   {result['before']} -> {result['after']} / {result['units']}"
                f"   Fixed {result['fixed']}. Regressed {result['regressed']}."
            )
    for side, source in zip(("Baseline", "Current"), data["evidence"], strict=True):
        if source["kind"] == "last_action_repair":
            print(
                f"{side} includes a final-action repair. Source SHA-256  {source['source_sha256']}"
            )
    for change in data["changes"][:3]:
        print(f"Tape {change['index']}   First changed action {change['first_different_action']}")
    if data["sampled"]:
        print("Sampled runs. The gate describes this pair only.")
    if args.gate:
        if data["gate"]["ok"]:
            print("Gate passed.")
        else:
            print("Gate failed. " + ", ".join(data["gate"]["reasons"]))
            return 1
    return 0


def main(argv=None):
    cli = _parser()
    args = cli.parse_args(argv)
    try:
        command = args.command
        if command == "observations":
            return _observations(args)
        if command == "suites":
            return _list(args.json)
        out = getattr(args, "out", None)
        if command == "report" and out is None:
            out = args.path.with_suffix(".html")
        if out is not None:
            ensure(not out.exists(), "choose a new output file")
        if command == "evaluate":
            result = sdk.evaluate(
                args.suite,
                args.agent,
                label=args.label,
                seeds=args.seeds or [0],
                sampled=args.sampled,
                **_options(args),
            )
            sdk.verify(result)
            if out:
                write_new(out, result)
            _scores(result)
        elif command == "verify":
            _scores(sdk.verify(args.path))
            print("Verified by replay.")
        elif command == "trace":
            detail = sdk.trace(args.path, args.index)
            if out:
                write_new(out, detail)
            else:
                _show(detail)
        elif command == "compare":
            return _compare(args, out)
        else:
            write_text(out, sdk.report(args.path, lang=args.lang))
        if out:
            print(out)
    except (
        OSError,
        TypeError,
        ValueError,
        RuntimeError,
        KeyError,
        IndexError,
        ImportError,
        RecursionError,
        OverflowError,
    ) as exc:
        cli.error(str(exc))
    return 0
