"""Prepare an offline human crossover, blind submitted decisions, then check paired times."""

import argparse
import secrets
from hashlib import sha256
from pathlib import Path

from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new, write_text

from . import PROTOCOL
from .analysis import analyze, interpretation
from .material import FIELD, PRIOR_TEMPLATES, assignments, manifest, restore
from .records import blind
from .sample import demo
from .view import render

STOP_FILE = "WITHDRAWN"


def _stopped(folder):
    """Fail closed for any marker, including an empty file or a dangling link."""
    try:
        (folder / STOP_FILE).lstat()
    except FileNotFoundError:
        return False
    return True


def _active(folder):
    ensure(not _stopped(folder), "cohort withdrawn")


def _private(path):
    """Keep field files out of source checkouts, including when a symlink points inside."""
    path = Path(path).expanduser().resolve()
    for root in (path, *path.parents):
        ensure(
            not (root / ".git").exists()
            and not ((root / "pyproject.toml").is_file() and (root / "daymark").is_dir()),
            "keep study files outside source repositories",
        )
    return path


def _new(path):
    path = _private(path)
    ensure(not path.exists(), "choose a new output path")
    return path


def _withdraw(folder, origin):
    """Stop this folder without reading any returns or recording the person's identity."""
    folder = _private(folder)
    if not _stopped(folder):
        path = folder / "roster.json"
        ensure(path == _private(path) and path.is_file(), "missing local roster")
        roster = read_json(path)
        ensure(roster["protocol"] == PROTOCOL, "invalid roster")
        ensure(roster["settings"]["origin"] == origin, "data origin mismatch")
        try:
            with (folder / STOP_FILE).open("xb"):
                pass
        except FileExistsError:
            pass
        ensure(_stopped(folder), "marker not confirmed")
    print("Cohort stopped in this folder. No files deleted. Handle all copies separately.")


def _confirm_allocation(args, folder):
    """Check the plan and separately retained assignment before opening any returns."""
    for name in ("roster.json", "results"):
        ensure(_private(folder / name) == folder / name, "unexpected study folder link")
    roster = read_json(folder / "roster.json")
    restore(roster, FIELD)
    historical = args.action == "verify" and roster["template_sha256"] in PRIOR_TEMPLATES
    if args.plan is not None:
        ensure(
            sha256(_private(args.plan).read_bytes()).hexdigest()
            == roster["settings"]["plan_sha256"],
            "study plan differs from original",
        )
    else:
        ensure(historical, "supply the original --plan")
    if args.roster_sha256 is not None:
        ensure(args.roster_sha256.lower() == roster["sha256"], "roster pin mismatch")
    else:
        ensure(historical, "supply --roster-sha256 from the original allocation")
    if historical and (args.plan is None or args.roster_sha256 is None):
        print("Historical replay only. The original plan and roster were not both supplied.")
    return roster["sha256"]


def _prepare(args):
    dest = _new(args.out)
    plan = _private(args.plan).read_bytes()
    ensure(plan.strip(), "expected a completed private plan")
    roster = manifest(
        study=args.study,
        agent=args.agent,
        seed=args.seed,
        blocks=args.blocks,
        nonce=secrets.token_hex(16),
        plan_sha256=sha256(plan).hexdigest(),
    )
    dest.mkdir(exist_ok=False, parents=True)
    (dest / "results").mkdir()
    write_new(dest / "roster.json", roster)
    for index, page in enumerate(assignments(roster["settings"]), 1):
        name = f"{index:04}-{page['slot']}.html"
        write_text(dest / "pages" / name, render(page, args.lang))
    print(
        f"Prepared {len(roster['slots'])} private worksheets. Keep roster.json with the operator."
    )
    print("Roster SHA-256", roster["sha256"])


def _read(run):
    folder = _private(run)
    _active(folder)
    roster = read_json(_private(folder / "roster.json"))
    path = _private(folder / "results")
    files = [p for p in path.iterdir() if p.suffix.lower() == ".json"]
    ensure(0 < len(files) <= 400, "expected one JSON file per assigned slot")
    receipts = []
    for f in sorted(files):
        ensure(
            not f.is_symlink() and f.is_file() and f.stat().st_size <= 1_000_000,
            "invalid participant file",
        )
        receipts.append(read_json(f))
    _active(folder)
    return roster, receipts


def _show(result):
    row = result["overall"]
    print(f"{result['origin']} | {row['n']} slots | {row['paired_tasks']} paired tasks")
    print(
        "Two task families share four menus across people. Intervals resample people "
        "on these fixed tasks only. More participants do not add independent tasks."
    )
    if "timing_corrections" in result:
        changes = result["timing_corrections"]
        print(
            f"Confirmed timing corrections in {changes['trials']} trials | "
            f"+{changes['added_active_ms']} active ms | "
            f"{changes['additional_timeouts']} additional timeouts"
        )
    for name, data in row["arms"].items():
        print(
            f"{name} | passed {data['outcomes']['pass']}/{data['n']} | "
            f"mean human minutes {data['human_min']:.3f}"
        )
    print(f"Budget difference, minutes per task {row['budget_delta_min']:.3f}")
    guidance = interpretation(result)
    if guidance["status"] == "rehearsal":
        print("Synthetic times for rehearsal only. No human effect estimated.")
    elif guidance["status"] == "incomplete_quality":
        print("At least one delivery missed the quality gate. Net savings are withheld.")
    else:
        print(
            "Observed paired difference in active minutes (manual minus assisted)",
            row["net_saved_min"],
        )
        if guidance["status"] == "insufficient_people":
            print(
                "Exploratory estimate only. An interval requires at least",
                guidance["minimum_people_for_interval"],
                "people. No positive gain can be concluded.",
            )
        else:
            lo, hi = row["net_saved_ci95"]
            print(f"Exploratory 95% interval in active minutes [{lo}, {hi}]")
            if guidance["status"] == "interval_not_positive":
                print("The lower endpoint is zero or below. No positive gain can be concluded.")
            else:
                print(
                    "The lower endpoint is positive. The study's decision still requires site review."
                )
        print(
            "Check the registered minimum meaningful difference, quality and risk limits "
            "and any departures from the study plan."
        )


def _run(args):
    if args.action == "demo":
        page, review, summary = demo()
        if args.out is not None:
            args.out.mkdir(exist_ok=False, parents=True)
            write_text(args.out / "participant.html", render(page, args.lang))
            write_text(args.out / "reviewer.html", render(review, args.lang))
            write_new(args.out / "summary.json", summary)
        _show(summary)
        return
    if args.action == "prepare":
        _prepare(args)
        return
    if args.action == "withdraw":
        _withdraw(args.run, FIELD)
        return
    if args.action == "verify" and args.run is None:
        ensure(
            args.review is None and args.plan is None and args.roster_sha256 is None,
            "field verification needs a roster and review",
        )
        summary = demo()[2]
        if args.path:
            ensure(digest(read_json(args.path)) == digest(summary), "synthetic summary differs")
        else:
            row = summary["overall"]
            ensure(
                row["n"] == 8
                and row["paired_tasks"] == 16
                and row["net_saved_min"] is None
                and sum(a["outcomes"]["timeout"] for a in row["arms"].values()) == 2
                and sum(a["any_disagreement"] for a in row["arms"].values()) == 1,
                "synthetic checks failed",
            )
        print("Verified synthetic rehearsal.")
        return

    folder = _private(args.run)
    _active(folder)
    if args.action in ("blind", "analyze"):
        out = _new(args.out)
        ensure(
            not any(out.is_relative_to(folder / name) for name in ("results", "pages", STOP_FILE)),
            "reserved folders for worksheets and returns",
        )
    expected = _confirm_allocation(args, folder)
    roster, receipts = _read(args.run)
    ensure(roster["sha256"] == expected, "allocation changed while reading returns")
    if args.action == "blind":
        packet = blind(roster, receipts, FIELD)
        page = render(packet, args.lang)
        _active(folder)
        write_text(out, page)
        print(f"Prepared {len(packet['items'])} cases for independent review.")
        return

    ensure(args.review, "supply the independent review file")
    review = read_json(_private(args.review))
    summary = analyze(roster, receipts, review, FIELD)
    if args.action == "analyze":
        _active(folder)
        write_new(out, summary)
        _show(summary)
    else:
        ensure(args.path is not None, "expected a field summary to verify")
        ensure(digest(read_json(_private(args.path))) == digest(summary), "field report differs")
        _active(folder)
        print("Verified the field report against its private roster, decisions and blind review.")


def main(argv=None):
    cli = argparse.ArgumentParser(prog="daymark human", description=__doc__)
    sub = cli.add_subparsers(dest="action", required=True)
    sample = sub.add_parser("demo", help="rehearse with synthetic timings and simulated votes")
    sample.add_argument(
        "--out", type=Path, help="write sample worksheets and report to a new folder"
    )
    prep = sub.add_parser("prepare", help="assign a complete paired study outside the repository")
    prep.add_argument("--study", required=True, help="neutral study code")
    prep.add_argument("--agent", required=True, help="public tool code, no identifying details")
    prep.add_argument("--seed", required=True, type=int, help="predeclared randomization seed")
    prep.add_argument("--blocks", required=True, type=int, help="number of four-person blocks")
    prep.add_argument("--plan", required=True, type=Path, help="completed private study plan")
    review = sub.add_parser("blind", help="build a private, arm-blind grading worksheet")
    report = sub.add_parser("analyze", help="analyze all slots and require independent grading")
    verify = sub.add_parser("verify", help="replay a synthetic or private summary")
    verify.add_argument("path", nargs="?", type=Path, help="saved summary to recompute")
    verify.add_argument("--run", type=Path, help="private field folder")
    stop = sub.add_parser(
        "withdraw", help="stop processing a cohort in this folder without deleting files"
    )
    stop.add_argument("run", type=Path, help="private field folder")
    for p in (review, report, verify):
        p.add_argument("--plan", type=Path, help="original field plan, required for a new cohort")
        p.add_argument("--roster-sha256", help="digest recorded separately at allocation time")
    for p in (sample, prep, review):
        p.add_argument("--lang", choices=("zh", "en"), default="zh")
    for p in (prep, review, report):
        p.add_argument("--out", type=Path, required=True, help="new private destination")
    for p in (review, report):
        p.add_argument("run", type=Path, help="private field folder")
    for p in (report, verify):
        p.add_argument("--review", type=Path, required=p is report, help="independent votes JSON")
    try:
        _run(cli.parse_args(argv))
    except (OSError, ValueError, KeyError, TypeError, RecursionError) as exc:
        # Invalid exports can contain private data. Never echo JSON, paths, or field values.
        if type(exc) is ValueError:
            cli.error(str(exc))
        cli.error("check private file locations, names and data formats")
