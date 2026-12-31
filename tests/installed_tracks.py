"""Run a no-model client against every public track in an installed wheel.

Start with python -I tests/installed_tracks.py --out NEW_DIRECTORY. To check an
upgrade, retain the old output and add --previous OLD_DIRECTORY to the next run.
No client code is imported while reading an old entry.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from importlib import metadata
from pathlib import Path
from shutil import copyfile

import daymark
from daymark import sdk, submission

ROOT = Path(__file__).resolve().parents[1]
DECISIONS = {
    "personal": 960,
    "personal-limited": 960,
    "proactive": 1152,
    "proactive-limited": 1152,
    "lifelong": 1440,
    "lifelong-limited": 1440,
    "lifelong-year": 5840,
    "twin": 448,
    "twin-unassisted": 448,
    "delegation": 2048,
    "studio": 256,
    "transfer": 240,
    "transfer-flags": 240,
    "personal-ten": 2400,
    "journey": 1664,
}
LEGACY = set(DECISIONS) - {"personal-ten", "journey"}


def check(ok, message):
    if not ok:
        raise ValueError(message)


def command(directory, *args, isolated=True):
    flags = ["-I"] if isolated else ["-E", "-s"]
    result = subprocess.run(
        [sys.executable, *flags, "-B", "-m", "daymark", *args],
        cwd=directory,
        stdout=subprocess.PIPE,
        check=True,
    )
    return result.stdout


def exercise(directory, track, previous):
    folder = directory / track
    folder.mkdir()
    copyfile(ROOT / "examples" / "sdk_agent.py", folder / "observer.py")
    command(
        folder,
        "submit",
        "run",
        "--track",
        track,
        "--agent",
        "observer:create",
        "--label",
        "Observer",
        "--team",
        "Example",
        "--revision",
        "demo1",
        "--model",
        "No model",
        "--runtime",
        "Python",
        "--architecture",
        "rules",
        "--out",
        "entry.json",
        isolated=False,
    )
    # The verification process has no policy module on its import path.
    command(folder, "submit", "verify", "entry.json", "--unpack", "record.json")
    record = json.loads((folder / "record.json").read_bytes())
    costs = record["usage"]
    check(
        costs["decisions"] == costs["measured_decisions"] == DECISIONS[track]
        and costs["requests"] == costs["input_tokens"] == costs["output_tokens"] == 0,
        f"{track} exposure or usage changed",
    )
    # A daily Lifelong session restarts within the same long path.
    paths = record["run"]["records" if record["suite"] == "holdout" else "tapes"]
    trace = sdk.trace(record, len(paths) - 1)
    check(trace, f"{track} missing final trace")
    page = sdk.report(record, lang="zh")
    check(
        all(field not in page for field in ("__HASH__", "__LANG__", "__DATA__"))
        and "sha256-" in page
        and "</html>" in page,
        f"{track} incomplete report",
    )
    old = None
    if previous is not None and track in LEGACY:
        old = submission.verify(previous / track / "entry.json")["evaluation"]
        check(old["summary"] == record["summary"], f"{track} outcome changed across versions")
    compared = sdk.compare(old or record, record)
    check(compared["gate"]["ok"] and not compared["changes"], f"{track} paths changed")
    print(track, costs["decisions"], "same as 1.9" if old else "verified", flush=True)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--previous", type=Path)
    args = cli.parse_args()
    version = metadata.version("daymarkbench")
    package = Path(daymark.__file__).resolve()
    check(sys.flags.isolated and package.parent != ROOT / "daymark", "use -I with an installed SDK")
    check(daymark.__version__ == version, "package version differs")
    expected = LEGACY if version == "1.9.0" else set(DECISIONS)
    args.out.mkdir(parents=True, exist_ok=False)
    tracks = json.loads(command(args.out, "submit", "tracks"))
    check(set(tracks) == expected, "unexpected set of public tracks")
    print(version, len(tracks), "tracks", flush=True)
    for key in tracks:
        exercise(args.out, key, args.previous)
    print(sum(DECISIONS[k] for k in tracks), "decisions verified")


if __name__ == "__main__":
    main()
