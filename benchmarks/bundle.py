"""Build or verify the self-contained reports from a DaymarkBench source checkout."""

import argparse
import os
import stat
import subprocess
from pathlib import Path
from shutil import copyfileobj
from tempfile import TemporaryDirectory
from time import gmtime
from zipfile import ZIP_STORED, ZipFile, ZipInfo

from daymark import __version__
from daymark.delegation import engine, runner, viewer
from daymark.delegation.offers import WORLDS
from daymark.live.catalog import ensure

from .digest import layout_viewer
from .joint import viewer as writing
from .review import forecast_viewer
from .review import viewer as review
from .withdraw import viewer as withdrawal

ROOT = Path(__file__).resolve().parents[1]
NAME = f"DaymarkBench-{__version__}"


def _delegation():
    _, _, result = runner.pair(
        "legacy",
        "adaptive",
        worlds=list(WORLDS),
        seeds=list(range(4)),
        caps=list(range(4)),
        views=list(engine.VIEWS),
    )
    return viewer.render(result)


RENDERERS = {
    "Delegation": _delegation,
    "Layout": layout_viewer.render,
    "Review": review.render,
    "Forecast": forecast_viewer.render,
    "Writing": writing.render,
    "Withdrawal": withdrawal.render,
}


def reports():
    for label, render in RENDERERS.items():
        yield f"DaymarkBench-{label}-{__version__}.html", render().encode("utf-8")


def verify(directory):
    for name, expected in reports():
        ensure((directory / name).read_bytes() == expected, f"report differs: {name}")
        print(f"Verified {name}")
    print(f"All {len(RENDERERS)} reports reproduced offline. No model or external data required.")


def _entry(name, stamp, mode=0o100644):
    """Use one UTC clock and Unix metadata, independent of the host and compressor."""
    ensure("\0" not in name, "invalid archive path")
    item = ZipInfo(name, stamp)
    item.create_system = 3
    item.external_attr = (mode << 16) | (0x10 if stat.S_ISDIR(mode) else 0)
    item.compress_type = ZIP_STORED
    return item


def _copy_sources(source, out, stamp):
    for item in source.infolist():
        mode = item.external_attr >> 16
        if item.is_dir():
            mode = 0o40755
        elif stat.S_ISLNK(mode):
            mode = 0o120777
        else:
            mode = 0o100755 if mode & 0o111 else 0o100644
        target = _entry(item.orig_filename, stamp, mode)
        # Copy the stored bytes, including link targets, without extracting the tree.
        with source.open(item) as reader, out.open(target, "w") as writer:
            copyfileobj(reader, writer)


def release(directory):
    """Archive only tracked sources at HEAD and append the same HTML files as the release."""

    def git(*args, env=None):
        return subprocess.check_output(["git", *args], cwd=ROOT, env=env)

    ensure(not git("status", "--porcelain", "--untracked-files=no"), "tracked files changed")
    ensure(not git("ls-tree", "--name-only", "HEAD", "reports"), "reports already tracked")
    directory.mkdir(parents=True, exist_ok=False)
    archive = (directory / f"{NAME}.zip").resolve()
    revision, seconds = git("log", "-1", "--format=%H %ct", "HEAD").decode("ascii").split()
    stamp = gmtime(int(seconds))[:6]
    with TemporaryDirectory(dir=directory) as tmp:
        # Git applies the committed .gitattributes (including export-ignore and
        # export-subst). Its ZIP headers and platform defaults are not portable.
        raw = (Path(tmp) / "source.zip").resolve()
        git(
            "-c",
            "core.autocrlf=false",
            "-c",
            "core.eol=lf",
            "-c",
            f"core.attributesFile={os.devnull}",
            "archive",
            "--format=zip",
            "-0",
            f"--prefix={NAME}/",
            f"--output={raw}",
            revision,
            env={**os.environ, "TZ": "UTC0", "GIT_ATTR_NOSYSTEM": "1"},
        )
        with ZipFile(raw) as source, ZipFile(archive, "x") as out:
            out.comment = revision.encode("ascii")
            _copy_sources(source, out, stamp)
            for name, content in reports():
                (directory / name).write_bytes(content)
                out.writestr(_entry(f"{NAME}/reports/{name}", stamp), content)
    with ZipFile(archive) as check:
        ensure(check.testzip() is None, "corrupt release archive")
    print(f"Created {archive}")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--verify", type=Path, metavar="REPORTS", help="compare all reports byte for byte"
    )
    mode.add_argument(
        "--release",
        type=Path,
        metavar="NEW_DIR",
        help="build source and HTML assets from a clean Git checkout",
    )
    args = p.parse_args(argv)
    try:
        if args.verify:
            verify(args.verify)
        else:
            release(args.release)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
