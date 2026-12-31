"""Acquire a frozen local model condition, or rebuild its ordinary delegation recording."""

import argparse
import sys
from pathlib import Path

from daymark.live.catalog import ensure
from daymark.live.runner import read_json, write_new

from . import recording
from .decisions import ARMS, LAYOUTS


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run")
    run.add_argument("--backend", choices=("onnx", "ollama", "gguf"), required=True)
    run.add_argument("--tag", help="local CPU checkpoint tag")
    run.add_argument("--root", type=Path, help="directory of local model files")
    run.add_argument("--port", type=int, default=11434)
    run.add_argument("--panel", choices=recording.PANELS, default="layout")
    run.add_argument("--arm", choices=ARMS, default="ledger")
    run.add_argument("--layout", choices=LAYOUTS, default="forward")
    run.add_argument("--cache", type=Path, required=True)
    run.add_argument("--out", type=Path, required=True)
    replay = sub.add_parser("replay")
    replay.add_argument("path", type=Path)
    replay.add_argument("--out", type=Path)
    for parser in (replay, run):
        parser.add_argument("--crosscheck", action="store_true")
    args = cli.parse_args(argv)
    try:
        if args.out:
            ensure(not args.out.exists(), "choose a new output path")
        if args.command == "replay":
            archive = read_json(args.path)
        else:
            from . import backends

            rules = recording.design(args.panel, args.arm, args.layout)
            if args.backend == "ollama":
                ensure(not args.root and not args.tag, "Ollama uses its own local model")
                meta, choose = backends.ollama(args.port)
            else:
                ensure(
                    args.root and args.tag and args.panel == "layout",
                    "CPU models use --root, --tag and layout",
                )
                if args.backend == "onnx":
                    meta, choose = backends.onnx(args.tag, args.root)
                else:
                    from .gguf import load

                    meta, choose = load(args.tag, args.root)
            print(meta["model"], rules, flush=True)
            archive, _ = recording.collect(meta, rules, choose, args.cache)
        report = recording.replay(archive)
        if args.crosscheck:
            from benchmarks.crosscheck import verify

            verify(report)
        if args.out:
            if args.command == "run":
                recording.save(args.out, archive)
            else:
                write_new(args.out, report)
        print(report["agent"], report["summary"], archive["usage"], flush=True)
    except (ValueError, OSError, KeyError, TypeError, IndexError, RuntimeError, ImportError) as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(2) from None


if __name__ == "__main__":
    main()
