"""Create and verify the offline DaymarkBench public observation dataset."""

import json
from hashlib import sha256
from pathlib import Path

from .samples import COUNTS, LEGACY, PROTOCOLS, SCHEMA, canonical, examples

VERSION = "2.0.0rc1"
# Pin the reviewed inputs, including every nested field and string in each public turn.
LEGACY_DATA_SHA256 = "740b8045ddbad68599f286b4af355db4147e362ff47cc56a69c3bc8056483984"
DATA_SHA256 = "737b269bee3459ed84bdd394a351a6363d7cb1076332d634d4b9c20db748e473"


def _data():
    files = {}
    seen = set()
    for suite in PROTOCOLS:
        for split in COUNTS[suite]:
            lines = []
            for row in examples(suite, split):
                if row["example_id"] in seen:
                    raise ValueError("duplicate public observation history")
                seen.add(row["example_id"])
                lines.append(canonical(row) + "\n")
            files[f"data/{suite}/{split}.jsonl"] = "".join(lines).encode("utf-8")
    return files


def _hashes(files):
    return {name: sha256(content).hexdigest() for name, content in sorted(files.items())}


def _fingerprint(data):
    return sha256(canonical(_hashes(data)).encode("utf-8")).hexdigest()


def _release():
    files = _data()
    legacy = {name: content for name, content in files.items() if name.split("/")[1] in LEGACY}
    if _fingerprint(legacy) != LEGACY_DATA_SHA256:
        raise ValueError("public inputs changed in the 1.9.0 subset")
    if _fingerprint(files) != DATA_SHA256:
        raise ValueError("public inputs changed since the reviewed release")
    totals = {
        split: sum(counts[split] for counts in COUNTS.values()) for split in ("validation", "test")
    }
    source = Path(__file__).resolve().parent
    for name, path in {
        "README.md": source / "card.md",
        "LICENSE": source.parents[1] / "LICENSE",
    }.items():
        files[name] = path.read_text(encoding="utf-8").encode("utf-8")
    manifest = {
        "name": "DaymarkBench Public Observations",
        "version": VERSION,
        "schema": SCHEMA,
        "license": "MIT",
        "protocols": dict(PROTOCOLS),
        "rows_per_suite": {suite: dict(counts) for suite, counts in COUNTS.items()},
        "rows_per_split": totals,
        "total_rows": sum(totals.values()),
        "data_sha256": DATA_SHA256,
        "legacy": {
            "version": "1.9.0",
            "suites": list(LEGACY),
            "total_rows": sum(content.count(b"\n") for content in legacy.values()),
            "data_sha256": LEGACY_DATA_SHA256,
        },
        "sha256": _hashes(files),
    }
    files["manifest.json"] = (json.dumps(manifest, sort_keys=True, indent=2) + "\n").encode("utf-8")
    return files, manifest


def export(folder):
    """Write a clean dataset directory. Existing files and directories are never replaced."""
    files, manifest = _release()
    root = Path(folder)
    root.mkdir(exist_ok=False, parents=True)
    for name, data in files.items():
        path = root / name
        path.parent.mkdir(exist_ok=True, parents=True)
        with path.open("xb") as out:
            out.write(data)
    return manifest


def verify(folder):
    """Regenerate from the public simulators instead of trusting a supplied manifest."""
    files, manifest = _release()
    root = Path(folder)
    if not root.is_dir() or root.is_symlink():
        raise ValueError("expected a standalone dataset directory")
    expected = set(files)
    for name in files:
        expected.update(p.as_posix() for p in Path(name).parents if p != Path("."))
    paths = list(root.rglob("*"))
    if {p.relative_to(root).as_posix() for p in paths} != expected or any(
        p.is_symlink() for p in paths
    ):
        raise ValueError("missing, extra or linked paths in the dataset")
    for name, data in files.items():
        path = root / name
        if not path.is_file() or path.stat().st_size != len(data) or path.read_bytes() != data:
            raise ValueError(f"dataset mismatch in {name}")
    return manifest
