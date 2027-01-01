"""Load the public observation ZIPs directly, using only the standard library."""

from __future__ import annotations

import json
from contextlib import contextmanager
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

# Pin the complete official downloads, including their data cards. Read the same
# bytes we checked, without fetching a manifest or extracting into a directory.
_EDITIONS = {
    "58fb4a182ffe0f2c1de3fbb45931cb330884ffd65ccfc98caa576ab18036dcdf": "1.9.0",
    "3942b54452320bbeb941fa8b60d28db124c054a48e5baf3887c410d751e31677": "2.0.0rc1",
}
_MAX_BYTES = 2 * 1024 * 1024
SPLITS = ("validation", "test")


@contextmanager
def _checked(path):
    with Path(path).open("rb") as stream:
        content = stream.read(_MAX_BYTES + 1)
    fingerprint = sha256(content).hexdigest()
    if len(content) > _MAX_BYTES or fingerprint not in _EDITIONS:
        raise ValueError(
            "unknown or altered observations ZIP. Use the original "
            "DaymarkBench-Public-Observations.zip from release " + " or ".join(_EDITIONS.values())
        )
    with ZipFile(BytesIO(content)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        if manifest["version"] != _EDITIONS[fingerprint]:
            raise ValueError("observations version differs")
        yield archive, manifest, fingerprint


def describe(path: str | Path) -> dict:
    """Verify the ZIP and report counts by suite and split in both supported editions."""
    with _checked(path) as (_, manifest, fingerprint):
        counts = manifest["rows_per_suite"]
        if manifest["version"] == "1.9.0":
            # The first release used the same two counts for every suite.
            counts = {suite: dict(counts) for suite in manifest["protocols"]}
        return {
            "version": manifest["version"],
            "schema": manifest["schema"],
            "archive_sha256": fingerprint,
            "data_sha256": manifest["data_sha256"],
            "rows_per_suite": counts,
            "rows_per_split": {s: sum(c[s] for c in counts.values()) for s in SPLITS},
            "total_rows": manifest["total_rows"],
        }


def load(path: str | Path, *, split: str = "validation", suite: str | None = None) -> list[dict]:
    """Read independent examples in suite and file order, with decoded context and observation.

    Context consists of earlier public observations and the actions taken at
    those steps. The current observation has no answer. Begin a new session
    for each example, and use the simulator to score actual decisions.
    """
    if split not in SPLITS:
        raise ValueError("choose the validation or test split")
    with _checked(path) as (archive, manifest, _):
        suites = sorted(manifest["protocols"])
        if suite is not None:
            if suite not in suites:
                raise ValueError("unknown suite in this ZIP. Choose " + ", ".join(suites))
            suites = [suite]
        rows = []
        for name in suites:
            with archive.open(f"data/{name}/{split}.jsonl") as stream:
                for line in stream:
                    row = json.loads(line)
                    row["context"] = json.loads(row.pop("context_json"))
                    row["observation"] = json.loads(row.pop("observation_json"))
                    rows.append(row)
        return rows
