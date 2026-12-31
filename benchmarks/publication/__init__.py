"""Pinned GitHub release and Pages receipts for the stable edition."""

from __future__ import annotations

import json
import re
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

from daymark.live.catalog import digest, ensure

ROOT = Path(__file__).resolve().parent
REPO = "https://github.com/lamp-agent/DaymarkBench"
VERSION = "1.9.0"
SDK = f"{REPO}/releases/tag/v{VERSION}"
DOWNLOAD = f"{REPO}/releases/download/v{VERSION}"
SITE = "https://lamp-agent.github.io/DaymarkBench/#leaderboard"
BUILD = "844043f30f2aa7ef253ba8e586b9c7262eca4c82"
PAGES = "70b7b91e0516e5f48be34db2abe9cc2366f05ede"
WHEEL = f"daymarkbench-{VERSION}-py3-none-any.whl"
RESULTS = "DaymarkBench-Results.zip"
RELEASE_SUMS = f"DaymarkBench-{VERSION}-SHA256SUMS.txt"
SITE_SUMS = "SHA256SUMS.txt"
RELEASE_HASH = "710b99930d75a2b78c1323b95f976a5ca47048894d8e0eb5b45a0d0b479390a8"
SITE_HASH = "2236a5d3b146173573d6f575f9db7bc8c28dcc589be0f3f3bba3b2390be4161d"


def _sums(data, expected):
    ensure(sha256(data).hexdigest() == expected, "different published checksum file")
    entries = {}
    for line in data.decode("ascii").splitlines():
        match = re.fullmatch(r"([\da-f]{64})  ((?:review/)?[A-Za-z0-9._-]+)", line)
        ensure(
            match and match[2].split("/")[-1] not in (".", "..") and match[2] not in entries,
            "unexpected published file name",
        )
        entries[match[2]] = match[1]
    return entries


def receipts():
    """Check archived release records. Does not attempt to contact the live site."""
    assets = _sums((ROOT / "release.txt").read_bytes(), RELEASE_HASH)
    site = _sums((ROOT / "site.txt").read_bytes(), SITE_HASH)
    ensure(
        {WHEEL, RESULTS} <= set(assets) and {"scores.json", "index.html"} <= set(site),
        "publication incomplete",
    )
    return {
        "sdk": {
            "release": SDK,
            "revision": BUILD,
            "version": VERSION,
            "checksums": f"{DOWNLOAD}/{RELEASE_SUMS}",
            "checksums_sha256": RELEASE_HASH,
            "wheel": f"{DOWNLOAD}/{WHEEL}",
            "wheel_sha256": assets[WHEEL],
        },
        "board": {
            "url": SITE,
            "archived_revision": PAGES,
            "archived_release": SDK,
            "archive": f"{DOWNLOAD}/{RESULTS}",
            "archive_sha256": assets[RESULTS],
            "checksums_sha256": SITE_HASH,
            "index_sha256": site["index.html"],
            "scores_sha256": site["scores.json"],
        },
    }


def _check(path, expected):
    ensure(
        path.is_file() and sha256(path.read_bytes()).hexdigest() == expected,
        f"missing or different file {path.name}",
    )


def verify_downloads(folder, pages=None):
    """Inspect downloaded files as data, without installing or running the wheel."""
    evidence = receipts()
    folder = Path(folder)
    _check(folder / RELEASE_SUMS, RELEASE_HASH)
    _check(folder / WHEEL, evidence["sdk"]["wheel_sha256"])
    _check(folder / RESULTS, evidence["board"]["archive_sha256"])
    with ZipFile(folder / WHEEL) as bundle:
        meta = f"daymarkbench-{VERSION}.dist-info/"
        header = bundle.read(meta + "METADATA").decode().splitlines()
        entry = bundle.read(meta + "entry_points.txt").decode().splitlines()
        ensure(
            "Name: daymarkbench" in header
            and f"Version: {VERSION}" in header
            and "daymark = daymark.__main__:main" in entry
            and "daymark/sdk.py" in bundle.namelist(),
            "SDK metadata differs",
        )
    with ZipFile(folder / RESULTS) as archive:
        entries = _sums(archive.read(SITE_SUMS), SITE_HASH)
        ensure(sorted(archive.namelist()) == sorted([*entries, SITE_SUMS]), "different site files")
        if pages is not None:
            _check(Path(pages) / SITE_SUMS, SITE_HASH)
        for name, fingerprint in entries.items():
            ensure(sha256(archive.read(name)).hexdigest() == fingerprint, "different archived site")
            if pages is not None:
                _check(Path(pages) / name, fingerprint)
        scores = json.loads(archive.read("scores.json"))
        ensure(
            scores["sha256"] == digest({k: v for k, v in scores.items() if k != "sha256"})
            and scores["protocol"] == "daymark-board-1"
            and len(scores["rows"]) == 71,
            "different stable scoreboard",
        )
    return {"release": VERSION, "rows": len(scores["rows"]), "scores": scores["sha256"]}
