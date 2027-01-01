"""Build a repeatable SDK wheel or check a download against the source tree."""

from __future__ import annotations

import argparse
import csv
import os
import subprocess
import sys
from base64 import urlsafe_b64encode
from hashlib import sha256
from io import BytesIO, StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_STORED, ZipFile, ZipInfo

from daymark import __version__
from daymark.live.catalog import ensure

ROOT = Path(__file__).resolve().parents[2]
NAME = f"daymarkbench-{__version__}"
WHEEL = NAME + "-py3-none-any.whl"
INFO = NAME + ".dist-info/"
RECORD = INFO + "RECORD"
BACKEND = """
import sys
from importlib.metadata import PackageNotFoundError, version

try:
    installed = "setuptools==" + version("setuptools")
except PackageNotFoundError:
    installed = None
if installed != sys.argv[1]:
    raise SystemExit(f"Install {sys.argv[1]} in a virtual environment before building.")
from setuptools.build_meta import build_wheel
build_wheel("dist")
"""


def _record(entries):
    lines = StringIO(newline="")
    write = csv.writer(lines, lineterminator="\n").writerow
    for path, payload in entries.items():
        value = urlsafe_b64encode(sha256(payload).digest()).rstrip(b"=").decode("ascii")
        write([path, "sha256=" + value, len(payload)])
    write([RECORD, "", ""])
    return lines.getvalue().encode("utf-8")


def _canonical(wheel, sources):
    """Use the local backend's files, with fixed ZIP headers and LF metadata."""
    expected = {
        INFO + name
        for name in ("entry_points.txt", "licenses/LICENSE", "METADATA", "WHEEL", "top_level.txt")
    }
    with ZipFile(wheel) as original:
        inventory = expected | set(sources) | {RECORD}
        ensure(sorted(original.namelist()) == sorted(inventory), "different wheel inventory")
        for path, payload in sources.items():
            ensure(original.read(path) == payload, f"packaged source differs: {path}")
        entries = {name: sources[name] for name in sorted(sources)}
        for name in sorted(expected):
            entries[name] = original.read(name).replace(b"\r\n", b"\n")
    ensure(
        f"Version: {__version__}".encode() in entries[INFO + "METADATA"].splitlines()
        and b"Tag: py3-none-any" in entries[INFO + "WHEEL"].splitlines()
        and b"daymark = daymark.__main__:main" in entries[INFO + "entry_points.txt"].splitlines(),
        "wheel metadata differs",
    )
    entries[RECORD] = _record(entries)
    result = BytesIO()
    with ZipFile(result, "w") as out:
        for name, payload in entries.items():
            item = ZipInfo(name)
            item.create_system = 3
            item.external_attr = 0o100644 << 16
            item.compress_type = ZIP_STORED
            out.writestr(item, payload)
    return result.getvalue()


def build():
    """Use a trusted checkout. Only the temporary build copy runs setuptools."""
    pin = Path(__file__).with_name("build.txt").read_text("ascii").split()[0]
    sources = {}
    with TemporaryDirectory() as tmp:
        base = Path(tmp)
        paths = [ROOT / name for name in ("pyproject.toml", "README.md", "LICENSE")]
        for path in (ROOT / "daymark").rglob("*"):
            if path.suffix in (".py", ".html", ".json"):
                paths.append(path)
        for path in paths:
            ensure(path.is_file() and not path.is_symlink(), "expected ordinary package source")
            name = path.relative_to(ROOT).as_posix()
            target = base / name
            target.parent.mkdir(exist_ok=True, parents=True)
            content = path.read_bytes()
            target.write_bytes(content)
            if name.startswith("daymark/"):
                sources[name] = content
        # Check the pin where the backend actually runs. The isolated interpreter
        # ignores user-site packages that may be visible to the parent.
        backend = subprocess.run(
            [sys.executable, "-I", "-B", "-c", BACKEND, pin],
            cwd=base,
            env={**os.environ, "SOURCE_DATE_EPOCH": "946684800"},
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        if backend.returncode:
            raise RuntimeError(backend.stdout.decode("utf-8", "replace"))
        return _canonical(base / "dist" / WHEEL, sources)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path, metavar="FOLDER", help="create the wheel in this folder")
    mode.add_argument("--verify", type=Path, metavar="WHEEL", help="compare without installing it")
    args = parser.parse_args(argv)
    try:
        content = build()
        if args.verify:
            path = args.verify
            ensure(
                path.is_file()
                and not path.is_symlink()
                and path.stat().st_size == len(content)
                and path.read_bytes() == content,
                "the downloaded wheel differs from the local build",
            )
        else:
            args.out.mkdir(parents=True, exist_ok=True)
            path = args.out / WHEEL
            with path.open("xb") as stream:
                stream.write(content)
    except (OSError, ValueError, RuntimeError) as exc:
        parser.error(str(exc))
    print(f"{sha256(content).hexdigest()}  {path.name}")


if __name__ == "__main__":
    main()
