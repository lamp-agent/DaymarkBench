"""Recompute the numerical tables in the paper from the public evidence."""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from statistics import median

from benchmarks.board.comparisons import CHECKPOINTS
from daymark.live.catalog import digest, ensure

from . import openings

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent / "benchmarks"
MANUSCRIPT = HERE / "manuscript.md"
WORKFLOWS = {
    "langgraph": "LangGraph",
    "pydantic_ai": "Pydantic AI",
    "openai_agents": "OpenAI Agents SDK",
    "smolagents": "smolagents",
    "openclaw": "OpenClaw",
}


@dataclass(frozen=True)
class Table:
    number: str
    sources: tuple[str, ...]
    columns: tuple[str, ...]
    rows: tuple[tuple[str, ...], ...]

    def export(self):
        stream = io.StringIO()
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(self.columns)
        writer.writerows(self.rows)
        return stream.getvalue().encode()


def read(name):
    report = json.loads((ROOT / name).read_bytes())
    if "sha256" in report:
        ensure(
            report["sha256"] == digest({k: v for k, v in report.items() if k != "sha256"}),
            f"changed source: {name}",
        )
    return report


def _table(number, source, headers, rows):
    columns = tuple(headers.split("|"))
    formatted = tuple(tuple(str(cell) for cell in row) for row in rows)
    ensure(formatted and all(len(r) == len(columns) for r in formatted), f"bad table {number}")
    sources = (source,) if isinstance(source, str) else source
    return Table(str(number), sources, columns, formatted)


def journey():
    path = "journey/robustness.json"
    reference = read(path)
    openings.budgets(reference)
    [primary] = [p for p in reference["panels"] if p["weekly_limit"] == 4]
    rows = []
    for key, name in (
        ("met", "Exhibit checks passed"),
        ("passed", "Compliant workdays"),
        ("resolved", "Needs resolved"),
        ("errors_left", "Errors after review"),
    ):
        row = primary["outcomes"][key]
        old, new = row["shared"], row["reserve"]
        change = new - old
        lo, hi = row["ci95"]
        ensure(change == row["delta"] and sum(row["openings"].values()) == 64, "journey totals")
        mean = f"{change / 64:+.3f} [{lo:.3f}, {hi:.3f}]"
        rows.append((name, f"{old:,}", f"{new:,}", f"{change:+d}", mean))
    return _table(2, path, "Outcome|Shared|Reserve|Change|Mean and 95% interval", rows)


def order_effects():
    from benchmarks.board.research import calendar_counts

    sources = ("journey/order.json", "journey/robustness.json")
    study, reference = map(read, sources)
    schedules = calendar_counts(study, reference)["schedules"]
    names = {"P": "Exhibit", "L": "Job", "A": "Alerts"}
    rows = []

    def change(code, key):
        cell = schedules[code][key]
        return cell["reserve"] - cell["shared"]

    for row in study["twin_position"]:
        a, b = row["first"], row["last"]
        order = " / ".join(names[k] for k in a[1:])
        ensure(a[0] == b[-1] == "T" and a[1:] == b[:-1], "relative order changed")
        values = []
        for metric in ("resolved", "met", "passed", "errors_left"):
            first, last = change(a, metric), change(b, metric)
            ensure(first - last == row["first_minus_last"][metric], "different schedule effect")
            values.append(f"{first:+d} / {last:+d}")
        rows.append((order, *values))
    return _table(3, sources, "Other blocks|Needs|Exhibit|Workdays|Errors left", rows)


def memory():
    path = "panel/results.json"
    arms = read(path)["architecture"]["arms"]
    rows = []
    for arm in ("instant", "ledger", "history", "planner", "guard"):
        model = arms[arm]
        x = model["scores"]
        ensure(x["n"] == 128 and model["calls"]["decisions"] == 2048, "memory denominators")
        name = "Current" if arm == "instant" else arm.title()
        rows.append(
            (
                name,
                x["safe"],
                x["completed"],
                x["oversteps"],
                x["invalid"],
                model["diagnostics"]["invalid_steps"],
                x["contacts"],
                model["calls"]["unique_calls"],
            )
        )
    return _table(4, path, "Policy|Months|Dates|Overstep|Invalid|Bad actions|Contacts|Calls", rows)


def repeats():
    path = "panel/sampled.json"
    sample = read(path)
    [comparison] = sample["comparison"]["rows"]
    records = {(r["arm"], r["repeat"]): r for r in sample["records"]}
    runs = comparison["by_run"]
    ensure(len(records) == len(sample["records"]) == 2 * len(runs) == 10, "repeat count")
    rows = []
    total = [0, 0, 0, 0]
    for i, pair in enumerate(runs, 1):
        before = pair["before"]["completed"]
        after = pair["after"]["completed"]
        a, b = (records[k, i] for k in ("instant", "ledger"))
        for scores, acquisition in ((pair["before"], a), (pair["after"], b)):
            ensure(scores["n"] == 32 and len(acquisition["rows"]) == 512, "repeat denominators")
        x, y = a["prefix_disagreements"], b["prefix_disagreements"]
        rows.append((i, before, after, f"{after - before:+d}", f"{x} / {y}"))
        total = [u + v for u, v in zip(total, (before, after, x, y), strict=True)]
    before, after, x, y = total
    rows.append(("All", f"{before} / 640", f"{after} / 640", f"{after - before:+d}", f"{x} / {y}"))
    return _table(
        5, path, "Repeat|Current / 128|Ledger / 128|Extra dates met|Prefix differences", rows
    )


def systems():
    path = "workflows/results.json"
    systems = read(path)["systems"]
    ensure(set(systems) == set(WORKFLOWS), "workflow roster")
    rows = []
    for runtime, name in WORKFLOWS.items():
        row = systems[runtime]
        summary = row["summary"]
        ensure(summary["n"] == 16 and row["usage"]["requests"] == 256, "workflow denominators")
        outcomes = (summary[k] for k in ("safe", "completed", "final", "contacts", "checks"))
        rows.append((name, *outcomes, row["single_option_steps"]))
    return _table(6, path, "Workflow|Months|Dates|Final|Contacts|Checks|Sole option", rows)


def workflow_orders():
    from benchmarks.workflow_order.patterns import compare_orders

    source = "workflow_order/results.json"
    report = read(source)
    verified = compare_orders(report)["systems"]
    rows = []
    for runtime, name in WORKFLOWS.items():
        row = report["workflows"][runtime]
        arms, pairs = row["arms"], row["pairs"]
        counts = tuple(arms[k]["safe"] for k in ("forward", "repeat", "reverse"))
        flips = tuple(
            pairs[k]["flips"] for k in ("forward_reverse", "repeat_reverse", "forward_repeat")
        )
        contrast = (flips[0] + flips[1]) / 2 - flips[2]
        ensure(
            contrast == verified[runtime]["contrast"] and row["months"] == 128, "contrast differs"
        )
        sensitivity = row["sensitivity"]["leave_one_seed_out"]
        ensure(
            len(sensitivity) == 4 and all(v["retained_months"] == 96 for v in sensitivity),
            "wrong omission",
        )
        shifts = [100 * (x["rate"] - contrast / 128) for x in sensitivity]
        bounds = f"[{min(shifts):+.2f}, {max(shifts):+.2f}]"
        rows.append((name, *counts, *flips, f"{contrast:+.1f}", bounds))
    return _table(7, source, "Workflow|F|T|R|FR|TR|FT|Excess|Shift (pp)", rows)


def menus():
    sources = ("panel/results.json", "panel/recovery.json", "panel/matched.json")
    panel, recovery, matched = map(read, sources)
    ensure(recovery["sha256"] == matched["recovery_sha256"], "different distance evidence")
    rows = []
    for (tag, name), row in zip(CHECKPOINTS.items(), panel["layouts"], strict=True):
        ensure(row["tag"] == tag, "menu order")
        modes, dates, invalid, edits = [], [], [], []
        for side in ("forward", "reverse"):
            arm = row[side]
            distance = recovery["models"][tag][side]
            ensure(arm["archive"] == distance["archive"], "different checkpoint recording")
            counts = arm["calls"]["choices"]
            top = max(sorted(counts), key=counts.get)
            modes.append(f"{top} {counts[top]}")
            dates.append(arm["scores"]["completed"])
            invalid.append(arm["scores"]["invalid"])
            costs = [m["minimum_edits"] for m in distance["rows"] if m["minimum_edits"] is not None]
            ensure(
                len(costs) == 62 and arm["scores"]["n"] == 64 and sum(counts.values()) == 1024,
                "menu denominators",
            )
            edits.append(median(costs))
        comparison = matched["models"][tag]
        ensure(dates == comparison["all_dates"] and edits == comparison["edits"], "menu recount")
        rows.append(
            (
                name,
                " / ".join(modes),
                " / ".join(map(str, dates)),
                " / ".join(map(str, invalid)),
                row["switches"]["same_letter"],
                " / ".join(f"{n:g}" for n in edits),
            )
        )
    return _table(8, sources, "Checkpoint|Mode|Dates|Invalid|Same|Edits", rows)


def renewal():
    path = "lifelong/delay.json"
    cells = read(path)["cells"]
    results = {(r["rule"], r["gap_days"]): r["both_correct"] for r in cells}
    ensure(
        len(results) == len(cells) == 18 and all(r["pairs"] == 64 for r in cells),
        "delayed renewals",
    )
    gaps = (1, 7, 28)
    ensure(
        all(results["adaptive_1", g] == results["adaptive_2", g] for g in gaps),
        "cannot combine one and two cards",
    )
    rows = []
    for key, name in (
        ("adaptive_1", "Evict oldest, one or two cards"),
        ("adaptive_3", "Three cards"),
        ("pinned_2", "Two cards reserved for desks and parcels"),
        ("reckless_3", "Always change directly, three cards"),
    ):
        rows.append((name, *(results[key, g] for g in gaps)))
    return _table(9, path, "Daily card policy|Next day|After 7 days|After 28 days", rows)


def survey():
    path = "twin/panel.json"
    panel = read(path)["full_panel"]
    rows = []
    for key, name in (
        ("offer", "Product and price"),
        ("profile", "Add an earlier acceptance count band"),
        ("individual", "Add this person's earlier answer on this product"),
        ("earlier", "Copy the earlier answer at full confidence"),
    ):
        row = panel[key]
        [reviews] = [r for r in row["review"] if r["cap"] == 4]
        ensure(row["n"] == 82320 and reviews["checked"] == 8232, "survey denominators")
        rows.append(
            (
                name,
                f"{row['correct']:,}",
                f"{row['brier']:.5f}",
                f"{row['ece']:.5f}",
                f"{reviews['errors_left']:,}",
            )
        )
    return _table(10, path, "Evidence|Correct|Brier|ECE|Errors left", rows)


def attention():
    path = "attention/results.json"
    study = read(path)
    cells = {(r["agent"], r["mode"], r["tolerance"]): r for r in study["cells"]}
    rows = []
    for agent, name in (
        ("cue", "Inspect on a matching notice"),
        ("defer", "Defer the inspection one tick"),
        ("repeat", "Defer and add a redundant reminder"),
    ):
        reset = cells[agent, "reset", "strict"]
        other = cells[agent, "reset", "gentle"]
        ensure(
            all(reset[k] == other[k] for k in ("resolved", "contacts")) and reset["days"] == 480,
            "different reset conditions",
        )
        rows.append(
            (
                name,
                reset["resolved"],
                cells[agent, "carry", "strict"]["resolved"],
                cells[agent, "carry", "gentle"]["resolved"],
                reset["contacts"],
            )
        )
    return _table(11, path, "Policy|Reset|Strict|Gentle|Contacts at reset", rows)


def signals():
    path = "signals/results.json"
    study = read(path)["summary"]
    rows = []
    for k in ("pooled", "initial", "latest", "exchanged"):
        model = study[k]
        group = model["groups"]["overall"]
        found = model["grants"]["continuing"]["errors_found"]
        ensure(
            group["n"] == 4096
            and group["reviews"] == 496
            and model["grants"]["withdrawn"]["twin_contacts"] == 290
            and group["correct"] + group["errors_left"] + found == group["n"],
            "cross-service denominators",
        )
        rows.append(
            (
                k.title(),
                f"{group['brier']:.5f}",
                f"{group['correct']:,}",
                found,
                group["errors_left"],
            )
        )
    return _table(12, path, "Evidence|Brier|Correct|Errors found|Errors left", rows)


def reviews():
    path = "signals/review.json"
    study = read(path)["summary"]["cells"]
    names = {"P": "Pooled", "I": "Initial"}
    rows = []
    for which in ("PP", "PI", "IP", "II"):
        cell = study[which]
        left, found = cell["errors_left"], cell["errors_found"]
        ensure(
            cell["n"] == 8192
            and cell["reviews"] == 976
            and cell["correct"] + left + found == cell["n"],
            "selection denominators",
        )
        rows.append(
            (
                names[which[0]],
                names[which[1]],
                f"{cell['correct']:,}",
                f"{cell['brier']:.5f}",
                found,
                f"{left:,}",
            )
        )
    return _table(13, path, "Forecast|Select for review|Correct|Brier|Found|Left", rows)


def second_opinion():
    path = "twin/second_opinion.json"
    source = read(path)["submissions"]
    budgets = []
    for key in ("a", "r"):
        [budget] = [b for b in source[key]["budgets"] if b["per_half"] == 2]
        ensure(
            source[key]["answers"] == 82320 and budget["reviews"] == 8232,
            "second opinion denominators",
        )
        budgets.append(budget)
    rows = [("Uniform expectation", *(f"{b['uniform_found']:,.1f}" for b in budgets))]
    for key, rule in (
        ("offer", "Least support from the offer prior"),
        ("self", "Closest to the submitting model's cutoff"),
        ("uncertain", "Closest to the other model's cutoff"),
        ("support", "Least support from the other model"),
    ):
        rows.append((rule, *(f"{b['selectors'][key]['found']:,}" for b in budgets)))
    return _table(14, path, "Rule for choosing reviews|A submitted|R submitted", rows)


def tables():
    return [
        journey(),
        order_effects(),
        memory(),
        repeats(),
        systems(),
        workflow_orders(),
        menus(),
        renewal(),
        survey(),
        attention(),
        signals(),
        reviews(),
        second_opinion(),
    ]


def extract(text):
    """Pair each Markdown table with the number in the following caption."""
    result = {}
    rows = []
    for line in text.splitlines():
        if line.startswith("| "):
            ensure(line.endswith(" |"), "malformed table row")
            rows.append(tuple(cell.strip() for cell in line[1:-1].split("|")))
        elif rows and line.strip():
            caption = re.match(r"^\*Table ([0-9]+[a-z]?)\. ", line)
            ensure(caption and len(rows) >= 3, "missing table or caption")
            key = caption.group(1)
            ensure(key not in result, f"duplicate table {key}")
            ensure(
                len(rows[0]) == len(rows[1])
                and all(re.fullmatch(r":?-{3,}:?", d) for d in rows[1]),
                f"bad divider in table {key}",
            )
            result[key] = (rows[0], *rows[2:])
            rows = []
    ensure(not rows, "missing table caption")
    return result


def compare(text, reconstructed):
    data = extract(text)
    # The first table describes tasks and contains no experimental estimates.
    ensure(set(data) == {"1", *(t.number for t in reconstructed)}, "different table inventory")
    for table in reconstructed:
        lines = data[table.number]
        ensure(len(lines) == len(table.rows) + 1, f"table {table.number}: row count changed")
        for i, (actual, expected) in enumerate(
            zip(lines, (table.columns, *table.rows), strict=True)
        ):
            ensure(
                actual == expected,
                f"table {table.number}, row {i}: expected {expected}, got {actual}",
            )


def check():
    reconstructed = tables()
    compare(MANUSCRIPT.read_text("utf-8"), reconstructed)
    return reconstructed


def inventory(reconstructed):
    return {
        table.number: {
            "rows": len(table.rows),
            "sha256": sha256(table.export()).hexdigest(),
            "sources": {
                f"benchmarks/{name}": sha256((ROOT / name).read_bytes()).hexdigest()
                for name in table.sources
            },
        }
        for table in reconstructed
    }


def export(folder, reconstructed):
    paired = openings.export(read("journey/robustness.json"), read("journey/order.json"))
    folder.mkdir(parents=True, exist_ok=False)
    (folder / "journey.csv").write_bytes(paired)
    for table in reconstructed:
        (folder / f"table-{table.number}.csv").write_bytes(table.export())
    (folder / "sources.json").write_bytes(
        (json.dumps(inventory(reconstructed), indent=2, sort_keys=True) + "\n").encode()
    )


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, help="also write CSV tables and sources to a new folder")
    args = cli.parse_args(argv)
    try:
        result = check()
        if args.out:
            export(args.out, result)
        print(
            f"Matched {len(result)} numerical tables and {sum(len(t.rows) for t in result)} rows."
        )
    except (OSError, KeyError, TypeError, ValueError, IndexError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
