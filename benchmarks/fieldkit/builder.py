"""Build from an explicit source list. No working directories or user files are archived."""

import json
import subprocess
import sys
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_STORED, ZipFile, ZipInfo

from daymark.human.material import assignments
from daymark.human.sample import demo
from daymark.human.view import render
from daymark.live.catalog import digest

from . import host, pages
from .pilot import KIT, NAME, practice_roster, require, role

REPO = Path(__file__).resolve().parents[2]
ARCHIVE = f"{NAME}.zip"
CHECKSUM = f"{NAME}.sha256"

# Restrict the portable distribution to the study and the code it imports.
SOURCES = (
    "__init__.py",
    "delegation/__init__.py",
    "delegation/engine.py",
    "delegation/offers.py",
    "live/__init__.py",
    "live/catalog.py",
    "live/environment.py",
    "live/metrics.py",
    "live/runner.py",
    "human/__init__.py",
    "human/__main__.py",
    "human/material.py",
    "human/records.py",
    "human/analysis.py",
    "human/sample.py",
    "human/view.py",
    "human/cli.py",
    "human/workbook.html",
)


def _json(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2, sort_keys=True) + "\n"


def _text(path):
    file = REPO / path
    require(file.is_file() and file.resolve() == file, "expected a regular source file")
    return file.read_text(encoding="utf-8")


def content():
    """Return exactly the portable package, using UTF-8 and LF on every platform."""
    _, exercises, summary = demo()
    golden = json.loads(_text("benchmarks/human/results.json"))
    require(digest(golden) == digest(summary), "synthetic example no longer matches this protocol")
    packet = next(assignments(practice_roster()["settings"]))
    files = {
        "START.html": pages.cover(),
        "host/guide.html": host.guide(),
        "host/contact.html": host.contact_sheet(),
        "host/recruitment.html": host.recruitment(),
        "host/plan.html": host.plan(),
        "host/longitudinal.html": host.followup(),
        "handouts/participant.html": pages.participant(),
        "handouts/reviewer.html": pages.reviewer(),
        "practice/participant.html": render(packet),
        "practice/reviewer.html": render(exercises),
        "practice/report.html": pages.report(summary),
        "practice/summary.json": _json(summary),
        "plans/PLAN.md": _text("benchmarks/human/PLAN.md"),
        "plans/PLAN.zh-CN.md": _text("benchmarks/human/PLAN.zh-CN.md"),
        "pilot.py": _text("benchmarks/fieldkit/pilot.py"),
        "LICENSE": _text("LICENSE"),
        **{
            f"source/fieldkit/{name}": _text(f"benchmarks/fieldkit/{name}")
            for name in ("__init__.py", "drill.py", "pages.py", "shell.html")
        },
        **{f"source/daymark/{source}": _text("daymark/" + source) for source in SOURCES},
    }
    result = {file: text.encode("utf-8") for file, text in files.items()}
    inventory = {
        path: {"sha256": sha256(data).hexdigest(), "bytes": len(data), "role": role(path)}
        for path, data in result.items()
    }
    result["MANIFEST.json"] = _json({"kit": KIT, "files": inventory}).encode("utf-8")
    return result


def _zip(files):
    stream = BytesIO()
    # Fixed headers and stored entries keep bytes independent of zlib versions.
    with ZipFile(stream, "w", compression=ZIP_STORED) as output:
        for name, data in sorted(files.items()):
            entry = ZipInfo(f"{NAME}/{name}", date_time=(1980, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            output.writestr(entry, data)
    return stream.getvalue()


def _checksum(blob):
    return f"{sha256(blob).hexdigest()}  {ARCHIVE}\n".encode("ascii")


def build(destination):
    target = Path(destination)
    require(not target.exists(), "choose a new folder for this kit")
    blob = _zip(content())
    target.mkdir(parents=True, exist_ok=False)
    for name, bytes_ in ((ARCHIVE, blob), (CHECKSUM, _checksum(blob))):
        with (target / name).open("xb") as f:
            f.write(bytes_)


def verify(destination):
    """Check the whole ZIP before exercising its code, including headers and duplicate names."""
    target = Path(destination)
    require(target.is_dir(), "expected a folder containing the ZIP and checksum")
    require(
        {p.name for p in target.iterdir()} == {ARCHIVE, CHECKSUM},
        "keep only the ZIP and checksum in this folder",
    )
    expected = content()
    blob = _zip(expected)
    for name, data in ((ARCHIVE, blob), (CHECKSUM, _checksum(blob))):
        file = target / name
        require(
            file.is_file()
            and not file.is_symlink()
            and file.stat().st_size == len(data)
            and file.read_bytes() == data,
            f"{name} differs from this source revision",
        )
    # Extract only the known canonical bytes. No user-provided code or search path is used.
    with TemporaryDirectory() as temp:
        with ZipFile(BytesIO(blob)) as z:
            z.extractall(temp)
        result = subprocess.run(
            [sys.executable, "-I", "-S", "-B", "pilot.py", "check"],
            cwd=Path(temp) / NAME,
            capture_output=True,
            timeout=60,
            check=False,
        )
        require(
            result.returncode == 0 and b"Synthetic rehearsal replayed" in result.stdout,
            "standalone replay did not reproduce the synthetic example",
        )
    return _checksum(blob).decode("ascii").strip()
