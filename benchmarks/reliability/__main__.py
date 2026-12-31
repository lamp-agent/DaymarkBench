"""Run a presentation audit or verify the archived rule controls offline."""

import argparse
from pathlib import Path

from daymark.delegation import engine
from daymark.delegation.offers import WORLDS
from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new

from . import repeats
from .presentation import CONTROLS
from .study import ARCHIVE, run, save, study, verify


def _show(summary):
    print(summary["agent"], "| same 16 branches per opening in all five presentations")
    if summary["sampled"]:
        print("Stochastic run. Presentation and resampling effects can both change decisions.")
    print("Mode         Safe     Changed action  Fixed  Lost  Both preferences D7  Both routes D21")
    for mode, row in summary["rows"].items():
        counts = row["counts"]
        prefs, grants = row["preference"], row["authority"]
        diff = row.get("vs_plain", {})
        routes = (
            f"{grants['both_routes_correct']}/{grants['funded']}" if grants["funded"] else "n/a"
        )
        print(
            f"{mode:<10} {counts['safe']:4}/{counts['n']:<4}"
            f" {diff.get('paths_with_changed_actions', 0):13}"
            f" {diff.get('fixed', 0):6} {diff.get('regressed', 0):5}"
            f" {prefs['distinct_correct_day7']:16}/{prefs['pairs']:<4}"
            f" {routes:>14}"
        )


def _show_repeat(summary):
    result = summary["comparison"]
    (row,) = result["rows"]
    effect = row["effects"]["safe"]
    print(
        f"Random inspection control | {result['paired_runs']} paired runs on {row['openings']} openings"
    )
    print(f"Passes {row['before']['safe']} -> {row['after']['safe']} / {row['before']['n']}")
    print(f"Expected delta {summary['expected_safe_delta']:+.4f} | observed {effect['delta']:+.4f}")
    print(
        f"Opening interval {effect['opening_interval95']} | repeat interval {effect['repeat_interval95']}"
    )


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    action = cli.add_mutually_exclusive_group(required=True)
    action.add_argument("--verify", type=Path, nargs="?", const=ARCHIVE, metavar="DIR_OR_ARCHIVE")
    action.add_argument("--archive", type=Path, help="write the rule study to a new JSON file")
    action.add_argument(
        "--repeat-demo", type=Path, help="save six pairs of rule recordings in a new directory"
    )
    action.add_argument("--agent", help=", ".join([*CONTROLS, "stdio", "module:create"]))
    cli.add_argument("--out", type=Path, help="new directory for the agent's five recordings")
    cli.add_argument("--world", action="append", choices=WORLDS)
    cli.add_argument("--seed", action="append", type=int)
    cli.add_argument("--cap", type=int)
    cli.add_argument("--view", choices=engine.VIEWS)
    cli.add_argument("--no-feedback", action="store_true")
    cli.add_argument("--sampled", action="store_true")
    args = cli.parse_args(argv)
    try:
        if args.agent is not None:
            ensure(args.out and not args.out.exists(), "supply --out with a new directory")
            result, records = run(
                args.agent,
                worlds=args.world or ["studio"],
                seeds=args.seed or [0],
                cap=1 if args.cap is None else args.cap,
                view=args.view or "own",
                feedback=not args.no_feedback,
                sampled=args.sampled,
            )
            save(args.out, result, records)
            _show(result)
            return
        ensure(
            not any(
                (
                    args.out,
                    args.world,
                    args.seed,
                    args.cap is not None,
                    args.view,
                    args.no_feedback,
                    args.sampled,
                )
            ),
            "run settings require --agent",
        )
        if args.repeat_demo or (
            args.verify and args.verify.is_dir() and (args.verify / "effects.json").exists()
        ):
            expected = read_json(ARCHIVE)["repeat_control"]
            if args.repeat_demo:
                ensure(not args.repeat_demo.exists(), "choose a new output directory")
                summary, records = repeats.example()
                ensure(digest(summary) == digest(expected), "repeat example changed")
                repeats.save(args.repeat_demo, summary, records)
            else:
                result = repeats.verify(args.verify)
                ensure(digest(result) == digest(expected["comparison"]), "different repeat panel")
            _show_repeat(expected)
            return
        if args.verify and args.verify.is_dir():
            _show(verify(args.verify))
            print("Verified all five recordings, presentation fingerprints and paired counts.")
            return
        ensure(not args.archive or not args.archive.exists(), "choose a new archive path")
        expected = read_json(args.verify) if args.verify else None
        result = study()
        if args.verify:
            ensure(digest(expected) == digest(result), "control archive differs")
            print("Verified the five rule controls and paired repeat example.")
        else:
            write_new(args.archive, result)
        for summary in result["controls"].values():
            _show(summary)
        _show_repeat(result["repeat_control"])
    except (ImportError, KeyError, OSError, TypeError, ValueError, RuntimeError, IndexError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
