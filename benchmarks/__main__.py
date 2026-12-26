"""Run one DaymarkBench track or check the published results offline."""

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TRACKS = {
    "live": "daymark.live",
    "forks": "daymark.forks",
    "watch": "daymark.watch",
    "repair": "benchmarks.repair",
    "digest": "benchmarks.digest",
    "delegation": "daymark.delegation",
}
STUDIES = {
    ("repair", "regression"): "benchmarks.repair.regression",
    ("delegation", "study"): "benchmarks.delegation.study",
}
# Keep this allowlist separate from interactive commands, which can run agents.
CHECKS = (
    ("Live", "benchmarks.live.verify"),
    ("Forks", "benchmarks.forks.study", "qwen", "--verify"),
    ("Repair", "benchmarks.repair", "study", "--verify"),
    ("Digest", "benchmarks.digest", "--verify"),
    ("Watch", "benchmarks.watch_study", "--verify"),
    ("Delegation", "benchmarks.delegation.study", "--verify"),
)


def verify(delegation=None):
    checks = list(CHECKS)
    if delegation is not None:
        checks.append(
            ("Delegation trace", "daymark.delegation", "verify", str(delegation.absolute()))
        )
    failures = []
    for label, *args in checks:
        print(f"Checking {label} ...", flush=True)
        # Use only this source tree and the standard library. No startup hooks,
        # inherited Python search path, user-site imports, or bytecode writes.
        cmd = [sys.executable, "-B", "-E", "-S", "-X", "utf8", "-m", *args]
        result = subprocess.run(cmd, cwd=ROOT, stdout=subprocess.DEVNULL, check=False)
        if result.returncode:
            print(f"FAIL {label} (exit {result.returncode})", file=sys.stderr, flush=True)
            failures.append(label)
        else:
            print(f"PASS {label}", flush=True)
    if failures:
        raise SystemExit(1)
    print(f"Passed {len(checks)} offline checks.")


def main(argv=None):
    args = sys.argv[1:] if argv is None else list(argv)
    if args and args[0] in TRACKS:
        module = TRACKS[args[0]]
        rest = args[1:]
        if tuple(args[:2]) in STUDIES:
            module, rest = STUDIES[tuple(args[:2])], args[2:]
        result = subprocess.run([sys.executable, "-B", "-m", module, *rest], check=False)
        if result.returncode:
            raise SystemExit(result.returncode)
        return

    cli = argparse.ArgumentParser(
        prog="python -m benchmarks",
        description=__doc__,
        epilog="Use TRACK --help for commands. Try repair regression or delegation study --verify for archived results.",
    )
    sub = cli.add_subparsers(dest="command", required=True)
    for name, module in TRACKS.items():
        sub.add_parser(name, help=f"pass arguments to python -m {module}")
    check = sub.add_parser(
        "verify", help="check six archived studies without inference", allow_abbrev=False
    )
    check.add_argument(
        "--delegation", type=Path, metavar="FILE", help="also replay this saved Delegation trace"
    )
    options = cli.parse_args(args)
    verify(options.delegation)


if __name__ == "__main__":
    main()
