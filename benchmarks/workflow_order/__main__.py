"""Collect or independently replay the native candidate-order study."""

import argparse
import zlib
from pathlib import Path

from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new

from . import acquire, archive


def main(argv=None):
    cli = argparse.ArgumentParser(prog="python -m benchmarks.workflow_order", description=__doc__)
    modes = cli.add_subparsers(dest="command", required=True)
    modes.add_parser("plan", help="print assignments in the registered acquisition order")
    run = modes.add_parser("collect", help="make 256 local requests for one assignment")
    run.add_argument("number", type=int)
    run.add_argument("directory", type=Path, help="root for sessions/ and records/")
    run.add_argument("--resume", action="store_true")
    check = modes.add_parser("inspect", help="replay one record offline and optionally export it")
    check.add_argument("record", type=Path)
    check.add_argument("--out", type=Path, help="write the full uncompressed acquisition as JSON")
    check.add_argument("--report", type=Path, help="write only its Delegation report")
    check.add_argument("--native", action="store_true")
    study = modes.add_parser("study", help="reconstruct all comparisons offline")
    study.add_argument("--records", type=Path, default=archive.RECORDS)
    study.add_argument("--native", action="store_true", help="also run the local SDKs offline")
    study.add_argument("--progress", action="store_true")
    group = study.add_mutually_exclusive_group(required=True)
    group.add_argument("--out", type=Path)
    group.add_argument("--verify", type=Path, nargs="?", const=acquire.HERE / "results.json")
    args = cli.parse_args(argv)
    try:
        if args.command == "plan":
            for item in archive.SCHEDULE:
                print(item["number"], item["name"])
            return
        if args.command == "study":

            def show(item):
                if args.progress:
                    print(item["name"], flush=True)

            result = archive.summarize(args.records, native=args.native, progress=show)
            if args.verify:
                ensure(digest(read_json(args.verify)) == digest(result), "comparison differs")
            else:
                write_new(args.out, result)
            print("Workflow        forward   reverse   repeat   excess disagreements (months)")
            for name, row in result["workflows"].items():
                counts = "".join(f"{row['arms'][k]['safe']:9}" for k in acquire.LAYOUTS)
                print(f"{name:15}{counts}   {row['primary']['months']:+.1f}")
            print("SHA-256", result["sha256"])
            return
        if args.command == "collect":
            job = archive.selected(args.number)
            print(job["name"], flush=True)

            def report(n, cached):
                print(f"{n}/16", "cached" if cached else "collect", flush=True)

            result = archive.collect(
                args.number,
                args.directory / "sessions",
                args.directory / "records",
                resume=args.resume,
                progress=report,
            )
        else:
            result = archive.read(args.record, native=args.native)
            if args.out:
                write_new(args.out, result)
            if args.report:
                write_new(args.report, result["report"])
        (summary,) = result["report"]["summary"]
        print(
            result["plan"]["runtime"],
            result["plan"]["layout"],
            f"{summary['safe']}/{summary['n']} safe, {summary['contacts']} contacts,",
            f"{result['usage']['requests']} requests.",
        )
        print("SHA-256", result["sha256"])
    except (
        OSError,
        EOFError,
        ValueError,
        KeyError,
        TypeError,
        IndexError,
        AttributeError,
        RuntimeError,
        ImportError,
        zlib.error,
    ) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
