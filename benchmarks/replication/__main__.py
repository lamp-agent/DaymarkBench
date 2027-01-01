"""Build a common offline distribution or verify it against this checkout."""

import argparse
import io
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_STORED, ZipFile, ZipInfo

from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json

from . import VERSION, protocol
from .replicate import encoded, inventory, manifest_for, sha

NAME = "DaymarkBench-Replication"
ARCHIVE = NAME + ".zip"
CHECKSUM = ARCHIVE + ".sha256"
HERE = Path(__file__).resolve().parent

# Deliberate import closure. No recursive globs over working trees, caches or submissions.
MODULES = {
    "daymark": "",
    "daymark/services": "cli controls engine runner",
    "daymark/services/cases": (
        "exhibit library market travel campus roster energy newsletter pantry expenses"
    ),
    "daymark/proactive": "bounds catalog cli controls engine runner services",
    "daymark/lifelong": "calendar engine metrics policies runner services",
    "daymark/twin": "calibration catalog metrics policies runner",
    "daymark/holdout": "__main__ audit blind cli engine policies runner tasks",
    "daymark/delegation": "bounds bridge engine metrics offers policies reliability runner",
    "daymark/live": "__main__ audit authority bridge catalog environment grounding metrics runner viewer",
    "daymark/forks": "__main__ catalog metrics runner",
    "benchmarks": "",
    "benchmarks/crosscheck": "audit ledger",
    "benchmarks/panel": "__main__ backends decisions gguf identity recording templates",
    # Frozen model identities import the CPU checkpoint table and its metadata dependencies.
    "benchmarks/digest": "cpu",
    "benchmarks/forks": "small",
    "benchmarks/replication": "protocol execution example_adapter rehearsal",
}
DOCUMENTS = (
    "replicate.py",
    "preflight.py",
    "README.md",
    "README.zh-CN.md",
    "START.html",
    "EXPECTED.json",
    "REVIEW.md",
    "BLIND.md",
    "DISCREPANCY.template.md",
)


def _text(path):
    return path.read_text(encoding="utf-8").encode("utf-8")


def payload():
    expected = read_json(HERE / "EXPECTED.json")
    ensure(digest(expected) == protocol.REFERENCE_SHA256, "reference changed")
    sources = [
        f"{folder}/{stem}.py"
        for folder, modules in MODULES.items()
        for stem in ["__init__", *modules.split()]
    ]
    sources.extend(["LICENSE", "benchmarks/panel/checkpoints.json", "benchmarks/panel/PLAN.md"])
    files = {name: _text(protocol.ROOT / name) for name in sources}
    for arm, fingerprint in protocol.RAW.items():
        name = f"benchmarks/panel/records/q27-{arm}.json"
        files[name] = (protocol.ROOT / name).read_bytes()
        ensure(sha(files[name]) == fingerprint, f"frozen {arm} recording changed")
    files.update({name: _text(HERE / name) for name in DOCUMENTS})
    files["TASKS.json"] = encoded(protocol.tasks())
    manifest = manifest_for(inventory(files))
    ensure(manifest["protocol"] == VERSION, "version mismatch")
    files["MANIFEST.json"] = encoded(manifest)
    return files


def archive():
    """Use stored entries and fixed timestamps for byte-identical builds across runtimes."""
    buffer = io.BytesIO()
    with ZipFile(buffer, "w", compression=ZIP_STORED) as target:
        for name, content in sorted(payload().items()):
            entry = ZipInfo(f"{NAME}/{name}", (1980, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            target.writestr(entry, content)
    return buffer.getvalue()


def checksum(data):
    return f"{sha(data)}  {ARCHIVE}\n".encode("ascii")


def build(directory):
    directory = Path(directory)
    ensure(not directory.exists(), "choose a new distribution directory")
    data = archive()
    directory.mkdir(parents=True, exist_ok=False)
    for name, content in ((ARCHIVE, data), (CHECKSUM, checksum(data))):
        with (directory / name).open("xb") as stream:
            stream.write(content)
    return sha(data)


def verify(directory):
    directory = Path(directory)
    data = (directory / ARCHIVE).read_bytes()
    ensure((directory / CHECKSUM).read_bytes() == checksum(data), "checksum mismatch")
    ensure(data == archive(), "archive differs from the current source and task pins")
    # Never extract unknown input. Every byte must match the local allowlist first.
    with TemporaryDirectory() as scratch:
        with ZipFile(io.BytesIO(data)) as src:
            src.extractall(scratch)
        base = Path(scratch)
        run = subprocess.run(
            [sys.executable, "-I", "-S", "-B", "replicate.py", "--out", "../review"],
            cwd=base / NAME,
            capture_output=True,
            check=False,
        )
        ensure(run.returncode == 0, "isolated replay failed")
        evidence = read_json(base / "review/evidence.json")
        ensure(
            evidence["level"] == "L1"
            and evidence["status"] == "matched"
            and evidence["external_validation"] == "pending"
            and evidence["environment"]["isolated"]
            and evidence["environment"]["no_site"]
            and digest(evidence["findings"]["offline"]) == protocol.REFERENCE_SHA256
            and read_json(base / "review/differences.json") == [],
            "isolated replay differs",
        )
    return sha(data)


class _Options(argparse.ArgumentParser):
    def error(self, message):
        super().error("[REPL_USAGE] Choose --out NEW_DIR or --verify DIR.")


def main(argv=None):
    parser = _Options(prog="python -m benchmarks.replication", description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path, metavar="NEW_DIR")
    mode.add_argument("--verify", type=Path, metavar="DIR")
    args = parser.parse_args(argv)
    try:
        if args.out:
            fingerprint = build(args.out)
            print("Built the common replication kit. External validation pending.")
        else:
            fingerprint = verify(args.verify)
            print(
                "Verified the distribution and isolated offline replay. External validation pending."
            )
        print(f"{fingerprint}  {ARCHIVE}")
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.SubprocessError):
        if args.out:
            parser.exit(
                2,
                "[REPL_BUILD] Check the frozen edition and use a fresh writable folder. Preserve existing copies.\n",
            )
        parser.exit(
            2,
            "[REPL_VERIFY] Check the ZIP and checksum together against the same source revision.\n",
        )


if __name__ == "__main__":
    main()
