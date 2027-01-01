"""Build portable study materials and verify each byte from a source checkout."""

from __future__ import annotations

import argparse
import json
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_STORED, ZipFile, ZipInfo

from daymark import __version__
from daymark.live.catalog import digest, ensure

from . import dataset, handoff, readiness
from .board.site import site

ROOT = Path(__file__).resolve().parents[1]
INDEX = "DaymarkBench-Materials.json"
PUBLIC = "DaymarkBench-Public-Observations.zip"
RESULTS = "DaymarkBench-Results.zip"
PAPER = "DaymarkBench.pdf"
TABLES = "DaymarkBench-Tables.zip"
READINESS = "DaymarkBench-Readiness.json"


def _evidence(target: Path) -> dict:
    report = readiness.inventory()
    ensure(report["engineering_complete"], "candidate results are incomplete")
    content = readiness.CHECKLIST.read_bytes()
    ensure(digest(json.loads(content)) == digest(report), "candidate readiness checklist differs")
    document = (ROOT / "paper" / PAPER).read_bytes()
    ensure(
        sha256(document).hexdigest() == report["evidence"]["paper"]["pdf_sha256"],
        "different paper",
    )
    (target / PAPER).write_bytes(document)
    (target / READINESS).write_bytes(content)
    return report


def _archive(folder: Path, destination: Path) -> None:
    """Archive a previously verified public folder, never the local working tree."""
    paths = sorted(folder.rglob("*"), key=lambda p: p.relative_to(folder).as_posix())
    ensure(not folder.is_symlink() and not any(p.is_symlink() for p in paths), "linked input")
    with ZipFile(destination, "x") as out:
        for path in paths:
            if path.is_dir():
                continue
            ensure(path.is_file(), "unexpected archive entry")
            name = path.relative_to(folder).as_posix()
            item = ZipInfo(name)
            item.create_system = 3
            item.external_attr = 0o100644 << 16
            item.compress_type = ZIP_STORED
            out.writestr(item, path.read_bytes())


def _inventory(folder: Path) -> dict:
    ensure(folder.is_dir() and not folder.is_symlink(), "expected a distribution directory")
    files = {}
    for path in sorted(folder.iterdir()):
        ensure(path.is_file() and not path.is_symlink(), "expected ordinary files only")
        files[path.name] = {
            "bytes": path.stat().st_size,
            "sha256": sha256(path.read_bytes()).hexdigest(),
        }
    return files


def _external(criteria):
    study, teams = (criteria[k] for k in ("human_studies", "replication_teams"))

    def status(row, key):
        met = row["observed"] >= row["minimum"]
        return {
            "status": "completed" if met else "pending",
            key: row["observed"],
            "target": row["minimum"],
        }

    return {
        "human_trial": status(study, "completed_studies"),
        "external_replication": status(teams, "accepted_teams"),
    }


def _render(base: Path, *, complete: bool) -> Path:
    target = base / "assets"
    kits = handoff.build(target)

    folder = base / "public"
    dataset.export(folder)
    public = dataset.verify(folder)
    _archive(folder, target / PUBLIC)

    folder = base / "web"
    site(folder, complete=complete)
    board = site(folder, verify=True, complete=complete)
    _archive(folder, target / RESULTS)
    report = _evidence(target) if complete else None
    if report:
        from paper import tables

        from .workflow_order import tables as order_tables

        materials = report["evidence"]["handoff"]
        for key, built in kits.items():
            item = materials[key]
            ensure(
                built == item
                and item["sha256"] == sha256((target / item["archive"]).read_bytes()).hexdigest(),
                "study kit differs from the evidence inventory",
            )
        ensure(
            all(public[k] == v for k, v in materials["observations"].items()),
            "public observations differ from the evidence inventory",
        )

        folder = base / "tables"
        tables.export(folder, tables.check())
        (folder / "README.md").write_bytes((ROOT / "paper" / "TABLES.md").read_bytes())
        ensure(
            json.loads((folder / "sources.json").read_bytes())
            == report["evidence"]["paper"]["tables"],
            "table sources differ from the paper",
        )
        comparison = json.loads((order_tables.HERE / "results.json").read_bytes())
        counts = order_tables.export(comparison, folder / "workflow_order")
        ensure(
            counts == report["evidence"]["workflow_order"]["csv_rows"],
            "workflow table counts differ",
        )
        _archive(folder, target / TABLES)

    if report:
        criteria = report["criteria"]
    else:
        criteria = {
            k: {"observed": n, "minimum": readiness.TARGETS[k]}
            for k, n in readiness.EXTERNAL.items()
        }

    index = {
        "format": "daymark-materials-1",
        "version": __version__,
        "publication": "candidate" if complete else "sdk",
        "observations": {
            "rows": public["total_rows"],
            "release": public["version"],
            "data_sha256": public["data_sha256"],
        },
        "results": {
            "rows": len(board["rows"]),
            "checkpoint_pairs": board["checkpoints"],
            "registered": board["registered"],
            "board_sha256": board["sha256"],
        },
        **_external(criteria),
        "files": _inventory(target),
    }
    if report:
        index["readiness"] = {
            "sha256": report["sha256"],
            "final_ready": report["final_ready"],
            "pending": report["pending"],
        }
    payload = json.dumps(index, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    (target / INDEX).write_bytes(payload.encode("utf-8"))
    return target


def materials(folder: Path, *, verify: bool = False, complete: bool = False) -> dict:
    """Rebuild independently for verification. Never execute or extract a submitted archive."""
    folder = Path(folder)
    if verify:
        given = _inventory(folder)
    else:
        ensure(not folder.exists() and not folder.is_symlink(), "choose a new output directory")
        folder.parent.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=None if verify else folder.parent) as tmp:
        built = _render(Path(tmp), complete=complete)
        if verify:
            expected = _inventory(built)
            ensure(given.keys() == expected.keys(), "material file list differs")
            for key, value in expected.items():
                ensure(given[key] == value, f"material differs: {key}")
        index = json.loads((built / INDEX).read_bytes())
        ensure(type(index) is dict, "expected a JSON object in the materials index")
        results = index.get("results")
        ensure(
            type(index.get("files")) is dict
            and type(results) is dict
            and type(results.get("rows")) is int
            and type(results.get("board_sha256")) is str,
            "invalid files or results in the materials index",
        )
        if not verify:
            built.rename(folder)
    return index


def main(argv=None) -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", metavar="NEW_DIR", type=Path)
    mode.add_argument("--verify", metavar="DIR", type=Path)
    cli.add_argument("--complete", action="store_true", help="require the full panel and paper")
    args = cli.parse_args(argv)
    try:
        index = materials(
            args.out or args.verify, verify=args.verify is not None, complete=args.complete
        )
    except readiness.ARCHIVE_ERRORS as exc:
        cli.error(f"invalid archive: {str(exc) or type(exc).__name__}")
    except readiness.INPUT_ERRORS as exc:
        cli.error(str(exc) or type(exc).__name__)
    print(f"{len(index['files'])} assets, {index['results']['rows']} replayed rows")
    print(index["results"]["board_sha256"])


if __name__ == "__main__":
    main()
