"""Export the registered contrasts and diagnostics as small, joinable CSV tables.

The study verifier reconstructs an acquisition from its receipts. This exporter
starts one step later. It checks the signed comparison, branch identities, paired
outcomes and the arithmetic of the published totals before projecting the rows.
"""

from __future__ import annotations

import argparse
import csv
from io import StringIO
from pathlib import Path

from daymark.delegation import batch, engine
from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json

from . import acquire, analysis, patterns

HERE = acquire.HERE
TABLES = HERE / "tables"
FILES = ("comparisons", "arms", "pairs", "omissions", "branches")


def _branch_rows(keys, panel):
    """Preserve branch order and both stages of the first observable difference."""
    for i, item in enumerate(panel["branches"]):
        row = {
            **keys,
            "index": i,
            **{k: item[k] for k in engine.BITS},
            "minimum_contacts": item["minimum_contacts"],
            **{a: int(item["outcomes"][a]["safe"]) for a in patterns.ARMS},
        }
        for label in analysis.PAIRS:
            path = panel["pairs"][label]["paths"][i]
            ensure(path["index"] == i, "misaligned branch diagnostics")
            for stage in ("proposal", "action"):
                first = path[f"first_{stage}"]
                row[f"{label}_{stage}_day"] = None if first is None else first["day"]
        yield row


def _panel(tables, row, keys):
    pairs = row["pairs"]
    tables["comparisons"].append(
        {
            **keys,
            "months": row["months"],
            "ceiling": row["ceiling"],
            **{a + "_passes": row["arms"][a]["safe"] for a in patterns.ARMS},
            **{label + "_flips": pairs[label]["flips"] for label in analysis.PAIRS},
            "forward_only": pairs["forward_reverse"]["left_only"],
            "reverse_only": pairs["forward_reverse"]["right_only"],
            "excess_months": row["primary"]["months"],
            "excess_rate": row["primary"]["rate"],
        }
    )
    for name in patterns.ARMS:
        arm = row["arms"][name]
        tables["arms"].append({**keys, "arm": name, **{k: arm[k] for k in sorted(arm)}})
    for label in analysis.PAIRS:
        pair = pairs[label]
        tables["pairs"].append(
            {
                **keys,
                "left": pair["left"],
                "right": pair["right"],
                **{k: pair[k] for k in analysis._PAIR_COUNTS},
            }
        )


def project(report):
    batch._checked(report, ("protocol", "assignments_sha256", "model", "acquisitions", "workflows"))
    patterns.compare_orders(report)
    tables = {k: [] for k in FILES}
    for name in acquire.RUNTIMES:
        group = report["workflows"][name]
        panels = {(r["world"], r["seed"]): r for r in group["openings"]}
        ensure(digest(analysis.aggregate(panels)) == digest(group), "workflow totals differ")
        _panel(tables, group, {"workflow": name, "world": "all", "seed": None})
        for (world, seed), row in panels.items():
            keys = {"workflow": name, "world": world, "seed": seed}
            _panel(tables, row, keys)
            tables["branches"].extend(_branch_rows(keys, row))
        for omitted in group["sensitivity"]["leave_one_seed_out"]:
            tables["omissions"].append(
                {
                    "workflow": name,
                    "omitted_seed": omitted["seed"],
                    "months": omitted["retained_months"],
                    **{k + "_flips": omitted["flips"][k] for k in analysis.PAIRS},
                    "excess_months": omitted["months"],
                    "excess_rate": omitted["rate"],
                    "rate_change": omitted["change"],
                }
            )
    return tables


def _csv(rows):
    stream = StringIO(newline="")
    header = list(rows[0])
    writer = csv.DictWriter(stream, fieldnames=header, lineterminator="\n")
    writer.writeheader()
    for row in rows:
        ensure(list(row) == header, "inconsistent columns")
        writer.writerow(row)
    return stream.getvalue().encode("utf-8")


def export(report, directory, *, verify=False):
    tables = project(report)
    payload = {k + ".csv": _csv(rows) for k, rows in tables.items()}
    directory = Path(directory)
    if verify:
        ensure(not directory.is_symlink() and directory.is_dir(), "missing table directory")
        ensure({p.name for p in directory.iterdir()} == set(payload), "different table list")
        for name, expected in payload.items():
            path = directory / name
            ensure(
                path.is_file() and not path.is_symlink() and path.read_bytes() == expected,
                f"table differs: {name}",
            )
    else:
        directory.mkdir(parents=True, exist_ok=False)
        for name, data in payload.items():
            with (directory / name).open("xb") as f:
                f.write(data)
    return {k: len(v) for k, v in tables.items()}


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--source", type=Path, default=HERE / "results.json")
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path, help="choose a new directory")
    mode.add_argument("--verify", type=Path, nargs="?", const=TABLES)
    args = cli.parse_args(argv)
    try:
        result = export(read_json(args.source), args.out or args.verify, verify=bool(args.verify))
        print(", ".join(f"{k} {n}" for k, n in result.items()))
    except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
