"""Validate a flat archive of public submissions, offline.

For PRs run this module from a trusted checkout with a clean Python path. Supply
the *complete* candidate submissions tree as data outside that checkout. Write
the unfiltered output of git diff --name-only -z --no-renames BASE HEAD to FILE
from the repository root. Use the same BASE for the trusted submissions tree.

    python -m benchmarks.entries --directory CANDIDATE/submissions \
        --base-dir TRUSTED/submissions --changed FILE

A name list alone cannot distinguish edits from additions. Keep the candidate
tree read-only for this check. Never install or import code from the candidate.
"""

import argparse
import re
import stat
import unicodedata
from pathlib import Path

from daymark import submission
from daymark.live.catalog import ensure

_NAME = re.compile(r"[0-9a-f]{64}\.json")
_README = "README.md"


def _ordinary(path, *, directory=False):
    info = path.lstat()
    matches = stat.S_ISDIR if directory else stat.S_ISREG
    linked = getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    ensure(matches(info.st_mode) and not linked, "expected an ordinary directory or regular file")
    return info.st_size


def _inventory(directory):
    root = Path(directory)
    _ordinary(root, directory=True)
    files = {}
    for path in sorted(root.iterdir(), key=lambda p: p.name):
        ensure(
            path.name == _README or _NAME.fullmatch(path.name),
            "only README.md and lowercase SHA-256.json entries belong in submissions/",
        )
        size = _ordinary(path)
        ensure(size <= submission.MAX_BYTES, f"{path.name} exceeds the size limit")
        files[path.name] = path
    return files


def _changes(path):
    path = Path(path)
    _ordinary(path)
    raw = path.read_bytes()
    ensure(not raw or raw.endswith(b"\0"), "expected git diff --name-only -z --no-renames")
    names = raw.split(b"\0")[:-1]
    ensure(all(names) and len(names) == len(set(names)), "empty or repeated Git path")
    return set(names)


def _check_diff(candidate, changed, base_dir):
    paths = _changes(changed)
    touched = any(
        name.startswith(b"submissions/") and name != b"submissions/README.md" for name in paths
    )
    if base_dir is None:
        ensure(not touched, "provide --base-dir for a submission change")
        return
    base = _inventory(base_dir)
    old = base.keys() - {_README}
    new = candidate.keys() - {_README}
    ensure(old <= new, "existing submissions may not be removed or renamed")
    added = new - old
    if touched or added:
        expected = {f"submissions/{name}".encode("ascii") for name in added}
        ensure(paths == expected, "a submission PR must contain only new entry files")
        ensure((_README in base) == (_README in candidate), "keep the existing README.md")
        if _README in base:
            old.add(_README)

    # Check unchanged files against the trusted tree even if the list omitted a path.
    for name in sorted(old):
        ensure(
            base[name].read_bytes() == candidate[name].read_bytes(),
            f"existing file {name} changed",
        )


def _key(value):
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def checked(directory, *, changed=None, base_dir=None):
    """Return verified entries in filename order, rejecting duplicate archives and tasks.

    A public task is one team, agent, revision, track and sampling mode. Independently
    measured agents can make identical choices. This check does not attest ownership.
    """
    files = _inventory(directory)
    if changed is not None:
        _check_diff(files, changed, base_dir)
    else:
        ensure(base_dir is None, "--base-dir requires --changed")

    records = []
    archives = set()
    tasks = set()
    for name, path in files.items():
        if name == _README:
            continue
        try:
            entry = submission.verify(path)
        except ValueError as exc:
            raise ValueError(f"invalid submission {name}: {exc}") from None
        ensure(name == entry["sha256"] + ".json", f"wrong digest in filename {name}")

        data, info = entry["evaluation"], entry["declared"]
        archive = data["sha256"]
        ensure(archive not in archives, f"duplicate evaluation in {name}")
        archives.add(archive)
        task = (
            entry["track"],
            data["sampled"],
            _key(info["team"]),
            _key(data["agent"]),
            _key(info["revision"]),
        )
        ensure(
            task not in tasks, f"duplicate team, agent, revision, track and sampling mode in {name}"
        )
        tasks.add(task)
        records.append(entry)
    return records


def main(argv=None):
    cli = argparse.ArgumentParser(description="Verify a directory of Daymark entries offline.")
    cli.add_argument(
        "--directory", type=Path, default=Path("submissions"), help="complete directory"
    )
    cli.add_argument("--changed", type=Path, help="NUL-delimited Git paths from the full diff")
    cli.add_argument(
        "--base-dir", type=Path, help="trusted submissions directory at the base commit"
    )
    args = cli.parse_args(argv)
    try:
        records = checked(args.directory, changed=args.changed, base_dir=args.base_dir)
    except (OSError, ValueError) as exc:
        cli.error(str(exc))
    print(f"Verified {len(records)} public submissions offline.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
