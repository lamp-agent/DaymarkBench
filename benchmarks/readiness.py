"""Build or verify the candidate's evidence inventory without network access."""

from __future__ import annotations

import argparse
import zlib
from gzip import BadGzipFile
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import BadZipFile

from daymark import __version__, sdk, submission
from daymark.journey.engine import SUITES as SHARED_SUITES
from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new
from daymark.services.runner import AVAILABLE_CASES

from . import dataset, handoff
from .board.comparisons import menu
from .board.research import calendar_counts, service_cases
from .coverage import study as coverage
from .panel import identity, matched, recording, recovery
from .panel import study as panel
from .publication import receipts
from .workflow_order import archive as order
from .workflow_order import tables as order_tables

ROOT = Path(__file__).resolve().parent.parent
FOLDER = ROOT / "benchmarks"
CHECKLIST = FOLDER / "readiness.json"

# Both release commands rebuild the same evidence. A damaged input must never
# share exit status 1 with a valid inventory that still needs external results.
ARCHIVE_ERRORS = (BadGzipFile, BadZipFile, EOFError, zlib.error)
INPUT_ERRORS = (OSError, RuntimeError, ValueError, LookupError, TypeError, AttributeError)

# Accepted returns for this edition. The survey, internal rehearsals, CI runners and
# software environments are deliberately absent. Publishing a kit never adds a return.
EXTERNAL = {"human_studies": 0, "replication_teams": 0}

TARGETS = {
    "core_suites": 4,
    "personal_domains": 10,
    "services": 20,
    "months": 10000,
    "horizon_days": 365,
    "checkpoints": 15,
    "workflows": 5,
    "research_paper": 1,
    "stable_sdk": 1,
    "public_board": 1,
    "human_studies": 1,
    "replication_teams": 3,
}


def _sha(record):
    return digest({k: v for k, v in record.items() if k != "sha256"})


def _signed(path):
    data = read_json(path)
    ensure(type(data) is dict, f"expected a JSON object in {path.name}")
    ensure(data.get("sha256") == _sha(data), f"changed evidence: {path.name}")
    return data


def _paired(folder, tags):
    identities = {}
    for tag in tags:
        paths = [folder / f"{tag}-{layout}.json" for layout in ("forward", "reverse")]
        if not all(p.is_file() for p in paths):
            continue
        records = []
        for layout, path in zip(("forward", "reverse"), paths, strict=True):
            data = _signed(path)
            ensure(
                identity.identify(data["model"])[0] == tag
                and data["design"] == recording.design("layout", "ledger", layout)
                and data["usage"]["decisions"] == 1024
                and data["usage"]["unique_calls"] == len(data["responses"]) > 0
                and sum(data["usage"]["choices"].values()) == 1024
                and len(data["summary"]) == 1
                and data["summary"][0]["n"] == 64,
                "unexpected model comparison",
            )
            records.append(data)
        ensure(records[0]["model"] == records[1]["model"], "different checkpoint pair")
        name = records[0]["model"]["model"]
        ensure(name and name not in identities, "duplicate checkpoint")
        identities[name] = {
            "tag": tag,
            "forward": records[0]["sha256"],
            "reverse": records[1]["sha256"],
        }
    return identities


def _panel_table(pairs):
    if not panel.RESULTS.is_file():
        return None
    report = read_json(panel.RESULTS)
    rows = report["layouts"]
    ensure(
        len(rows) == len(pairs) == len(panel.TAGS)
        and [row["tag"] for row in rows] == panel.TAGS
        and all(
            pairs[row["model"]["model"]]
            == {
                "tag": row["tag"],
                "forward": row["forward"]["archive"],
                "reverse": row["reverse"]["archive"],
            }
            for row in rows
        ),
        "panel summary does not match the paired records",
    )
    return digest(report)


def _workflows():
    table = _signed(FOLDER / "workflows/results.json")
    systems = table["systems"]
    ensure(set(systems) == {a["runtime"] for a in order.SCHEDULE}, "workflow roster differs")
    for key, row in systems.items():
        record = _signed(FOLDER / f"workflows/records/{key}.json")
        ensure(
            record["sha256"] == row["record_sha256"]
            and record["usage"]["requests"] == 256
            and record["plan"]["runtime"] == key,
            "incomplete native workflow",
        )
    return {k: v["record_sha256"] for k, v in systems.items()}


def _recovery():
    if not all(p.is_file() for p in (panel.RESULTS, recovery.REPORT, matched.REPORT)):
        return None
    distances = _signed(recovery.REPORT)
    recount = _signed(matched.REPORT)
    models = menu(read_json(panel.RESULTS), distances, recount)["checkpoints"]
    return {
        "recovery_sha256": distances["sha256"],
        "matched_sha256": recount["sha256"],
        "recorded_months": sum(
            len(arm["rows"]) for model in distances["models"].values() for arm in model.values()
        ),
        "pairs": len(models),
        "distinct_pairs": recount["distinct_order_pairs"],
        "distinct_months": distances["unique_assignment_and_action_sequences"],
    }


def _order(workflows):
    path = FOLDER / "workflow_order/results.json"
    if not path.is_file():
        return None
    table = _signed(path)
    expected = {item["name"] + ".json.gz": item for item in order.SCHEDULE}
    ensure(
        table["assignments_sha256"] == digest(order.SCHEDULE)
        and set(table["workflows"]) == set(workflows)
        and set(table["acquisitions"]) == set(expected)
        and {p.name for p in order.RECORDS.iterdir()} == set(expected),
        "missing workflow comparison",
    )
    for name, assignment in expected.items():
        try:
            receipt = order._record(order.RECORDS / name)
        except ARCHIVE_ERRORS as exc:
            raise ValueError(
                f"invalid workflow archive {name}: {str(exc) or type(exc).__name__}"
            ) from exc
        order.check_assignment(receipt, assignment)
        ensure(
            table["acquisitions"][name] == receipt["sha256"] == _sha(receipt),
            "different workflow acquisition",
        )
    rows = order_tables.export(table, order_tables.TABLES, verify=True)
    return {"acquisitions": len(expected), "sha256": table["sha256"], "csv_rows": rows}


def _handoff():
    """Rebuild both kits, replay the enclosed examples in isolation and check public inputs."""
    with TemporaryDirectory() as tmp:
        result = handoff.build(Path(tmp) / "kits")
        public = Path(tmp) / "observations"
        dataset.export(public)
        manifest = dataset.verify(public)
        result["observations"] = {
            k: manifest[k]
            for k in ("version", "data_sha256", "total_rows", "rows_per_suite", "rows_per_split")
        }
    return result


def _horizon(rows):
    years = [
        row
        for row in rows
        if row["agent"] == "adaptive" and row["session"] == "decision" and row["slots"] == 3
    ]
    for row in years:
        out = row["summary"]
        ensure(
            out["timelines"] > 0 and out["decisions"] == row["days"] * out["timelines"],
            "calendar definition has no matching run",
        )
    return sorted({row["days"] for row in years})


def _paper():
    pdf = ROOT / "paper/DaymarkBench.pdf"
    if not pdf.is_file():
        return None
    from paper import tables

    manuscript = (pdf.parent / "manuscript.md").read_text(encoding="utf-8")
    data = pdf.read_bytes()
    ensure(
        data.startswith(b"%PDF-")
        and data.rstrip().endswith(b"%%EOF")
        and manuscript.startswith("# DaymarkBench")
        and "### Abstract" in manuscript
        and "### Research questions" in manuscript
        and "### Selected references" in manuscript,
        "missing manuscript or invalid PDF",
    )
    return {
        "file": "paper/DaymarkBench.pdf",
        "pdf_sha256": sha256(data).hexdigest(),
        "text_sha256": sha256(manuscript.encode()).hexdigest(),
        "tables": tables.inventory(tables.check()),
    }


def _priorities():
    path = FOLDER / "journey/order.json"
    if not path.is_file():
        return None
    report = _signed(path)
    checked = calendar_counts(report, _signed(FOLDER / "journey/robustness.json"))
    return {
        "schedules": len(checked["schedules"]),
        "decisions": report["decisions"],
        "sha256": checked["sha256"],
        "reference": report["reference"],
        "renewal_sha256": report["renewal_sha256"],
    }


def _status(observed, *, missing_reports=()):
    ensure(
        set(observed) == set(TARGETS) and all(type(v) is int and v >= 0 for v in observed.values()),
        "invalid criterion set",
    )
    pending = [k for k, v in TARGETS.items() if observed[k] < v]
    return {
        "criteria": {k: {"observed": observed[k], "minimum": v} for k, v in TARGETS.items()},
        "pending": pending,
        "missing_reports": list(missing_reports),
        "engineering_complete": not (set(pending) - set(EXTERNAL) or missing_reports),
        "final_ready": not (pending or missing_reports),
    }


def inventory():
    cases = service_cases(_signed(FOLDER / "dependencies/results.json"))
    tasks = cases["cases"]
    ensure(set(tasks) == set(AVAILABLE_CASES), "different ten-domain roster")
    services = [x for c in tasks.values() for x in c["services"]]
    ensure(len(services) == len(set(services)), "repeated service in personal tasks")
    lifelong = read_json(FOLDER / "lifelong/results.json")
    days = _horizon(lifelong["cells"])
    ensure(set(sdk.CORE) == set(SHARED_SUITES), "SDK differs from Journey")
    months = coverage.verify(smoke=True)
    pairs = _paired(panel.RECORDS, panel.TAGS)
    workflows = _workflows()
    runs = _order(workflows)
    research = _paper()
    public = _signed(FOLDER / "board/controls.json")
    tracks = {r["track"] for r in public["rows"]}
    ensure(
        tracks == set(submission.TRACKS) and {r["suite"] for r in public["rows"]} >= set(sdk.CORE),
        "published controls differ from public tracks",
    )
    published = receipts()
    counts = {
        "core_suites": len(sdk.CORE),
        "personal_domains": len(tasks),
        "services": sum(cases["services"].values()),
        "months": months["counts"]["paths"],
        "horizon_days": max(days, default=0),
        "checkpoints": len(pairs),
        "workflows": len(workflows),
        "research_paper": int(research is not None),
        "stable_sdk": int(bool(published["sdk"]["wheel_sha256"])),
        "public_board": int(bool(published["board"]["scores_sha256"])),
        **EXTERNAL,
    }
    evidence = {
        "core_suites": list(sdk.CORE),
        "personal": {k: v["services"] for k, v in tasks.items()},
        "services_by_suite": cases["services"],
        "horizons": days,
        "lifelong_sha256": digest(lifelong),
        "catalog": {
            **{
                k: months["counts"][k]
                for k in ("openings", "paths", "decisions", "attribute_and_grant_sequences")
            },
            "paths_sha256": months["paths_sha256"],
        },
        "checkpoint_pairs": pairs,
        "model_panel_sha256": _panel_table(pairs),
        "recovery": _recovery(),
        "workflow_records": workflows,
        "workflow_order": runs,
        "service_order": _priorities(),
        "paper": research,
        "sdk": published["sdk"],
        "board": published["board"],
        "candidate": {
            "eligible_tracks": sorted(tracks),
            "controls_sha256": public["sha256"],
        },
        "handoff": _handoff(),
    }
    missing = [
        k
        for k in ("model_panel_sha256", "recovery", "workflow_order", "service_order")
        if evidence[k] is None
    ]
    body = {
        "format": "daymark-readiness-1",
        "version": __version__,
        **_status(counts, missing_reports=missing),
        "evidence": evidence,
    }
    return {**body, "sha256": digest(body)}


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    operation = cli.add_mutually_exclusive_group()
    operation.add_argument(
        "--verify", type=Path, nargs="?", const=CHECKLIST, help="match the published inventory"
    )
    operation.add_argument("--out", type=Path, help="write a new inventory")
    require = cli.add_mutually_exclusive_group()
    require.add_argument(
        "--require-local", action="store_true", help="exit 1 if any local criterion remains open"
    )
    require.add_argument(
        "--require-final", action="store_true", help="exit 1 when any criterion remains open"
    )
    args = cli.parse_args(argv)
    try:
        summary = inventory()
        if args.verify:
            ensure(digest(read_json(args.verify)) == digest(summary), "readiness snapshot differs")
        if args.out:
            write_new(args.out, summary)
    except ARCHIVE_ERRORS as exc:
        cli.error(f"invalid archive: {str(exc) or type(exc).__name__}")
    except INPUT_ERRORS as exc:
        cli.error(str(exc) or type(exc).__name__)
    for key, row in summary["criteria"].items():
        status = "open" if key in summary["pending"] else "met"
        print(f"{key:20} {row['observed']:6,d} / {row['minimum']:6,d}  {status}")
    for report in summary["missing_reports"]:
        print("Waiting for", report)
    print("Final criteria", "met" if summary["final_ready"] else "pending")
    return int(
        (args.require_final and not summary["final_ready"])
        or (args.require_local and not summary["engineering_complete"])
    )


if __name__ == "__main__":
    raise SystemExit(main())
