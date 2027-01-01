"""Reproduce every candidate attachment from a trusted Git checkout, offline."""

from __future__ import annotations

import argparse
import subprocess
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from daymark.live.catalog import ensure

from .. import bundle, distribution, readiness
from . import wheel

CHECKSUMS = bundle.NAME + "-SHA256SUMS.txt"


def _compare(source, path: Path) -> str:
    message = f"file differs: {path.name}"
    ensure(path.is_file() and not path.is_symlink() and not path.parent.is_symlink(), message)
    digest = sha256()
    with path.open("rb") as given:
        while block := source.read(1024 * 1024):
            ensure(given.read(len(block)) == block, message)
            digest.update(block)
        ensure(not given.read(1), message)
    return digest.hexdigest()


def _check(downloads: Path, built: Path) -> list[str]:
    """Only local filenames determine what to read. Never parse a downloaded archive."""
    paths = sorted(built.iterdir(), key=lambda p: p.name)
    names = [p.name for p in paths]
    ensure(CHECKSUMS not in names, "unexpected checksum file in build")
    actual = {path.name for path in downloads.iterdir()}
    expected = {*names, CHECKSUMS}
    ensure(not expected - actual, "missing attachments: " + ", ".join(sorted(expected - actual)))
    ensure(not actual - expected, "use a folder with only the release attachments")
    rows = []
    for path in paths:
        with path.open("rb") as source:
            fingerprint = _compare(source, downloads / path.name)
        rows.append(f"{fingerprint}  {path.name}\n")
    checksum = downloads / CHECKSUMS
    content = "".join(rows).encode("ascii")
    ensure(
        checksum.is_file()
        and not checksum.is_symlink()
        and checksum.stat().st_size == len(content)
        and checksum.read_bytes() == content,
        "release checksum list differs",
    )
    return [*names, CHECKSUMS]


def _pages(pages: Path, archive: Path) -> int:
    """Compare published files with the local offline site. Permit Git metadata."""
    ensure(pages.is_dir() and not pages.is_symlink(), "expected a website directory")
    with ZipFile(archive) as site:
        for name in site.namelist():
            with site.open(name) as source:
                _compare(source, pages / name)
        return len(site.namelist())


def verify(downloads: Path, pages: Path | None = None) -> dict:
    ensure(downloads.is_dir() and not downloads.is_symlink(), "expected a downloads directory")
    ensure((downloads / CHECKSUMS).is_file(), f"include {CHECKSUMS} with the attachments")
    ensure((bundle.ROOT / ".git").exists(), "run from a Git checkout of the release tag")
    with TemporaryDirectory() as tmp:
        built = Path(tmp) / "dist"
        sdk = wheel.build()
        bundle.release(built)
        (built / wheel.WHEEL).write_bytes(sdk)
        assets = Path(tmp) / "materials"
        index = distribution.materials(assets, complete=True)
        for path in assets.iterdir():
            ensure(not (built / path.name).exists(), "duplicate attachment")
            path.rename(built / path.name)
        names = _check(downloads, built)
        count = _pages(pages, built / distribution.RESULTS) if pages is not None else None
        return {"attachments": len(names), "site": count, "rows": index["results"]["rows"]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("downloads", type=Path, help="folder containing all named release assets")
    parser.add_argument("--pages", type=Path, help="also compare the files in a copy of the site")
    args = parser.parse_args(argv)
    try:
        result = verify(args.downloads, args.pages)
    except (
        subprocess.CalledProcessError,
        *readiness.ARCHIVE_ERRORS,
        *readiness.INPUT_ERRORS,
    ) as exc:
        parser.error(str(exc) or type(exc).__name__)
    print(f"Matched {result['attachments']} attachments and {result['rows']} leaderboard entries.")
    if result["site"] is not None:
        print(f"Matched all {result['site']} files listed in the archived site.")


if __name__ == "__main__":
    main()
