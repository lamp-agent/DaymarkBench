"""Build or verify the self-contained reports from a DaymarkBench source checkout."""

import argparse
import subprocess
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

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


def release(directory):
    """Archive only tracked sources at HEAD and append the same HTML files as the release."""

    def git(*args):
        return subprocess.check_output(["git", *args], cwd=ROOT)

    ensure(not git("status", "--porcelain", "--untracked-files=no"), "tracked files changed")
    ensure(not git("ls-tree", "--name-only", "HEAD", "reports"), "reports already tracked")
    directory.mkdir(parents=True, exist_ok=False)
    archive = (directory / f"{NAME}.zip").resolve()
    git("archive", "--format=zip", f"--prefix={NAME}/", f"--output={archive}", "HEAD")
    with ZipFile(archive, "a", compression=ZIP_DEFLATED) as out:
        for name, content in reports():
            (directory / name).write_bytes(content)
            out.writestr(f"{NAME}/reports/{name}", content)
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
