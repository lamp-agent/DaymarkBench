"""Reconstruct the full control comparison and local three-round rehearsal."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from daymark import holdout
from daymark.holdout import blind
from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new

ARCHIVE = Path(__file__).with_name("results.json")
CONTROLS = ("constraints", "rushed", "unchecked")


def _compact(result):
    comparisons = {}
    for name, pair in result["comparisons"].items():
        comparisons[name] = {
            "fixed": len(pair["fixed"]),
            "regressed": len(pair["regressed"]),
            "paired_delta_pp": pair["paired_delta_pp"],
            "paired_interval_pp": pair["paired_interval_pp"],
        }
    return {
        "runs": result["runs"],
        "comparisons": comparisons,
        "contrast_sha256": digest(result),
    }


def study(seeds=None):
    choices = list(range(10)) if seeds is None else seeds
    result = {"protocol": holdout.VERSION}
    for split in ("dev", "public"):
        panel = holdout.manifest(seeds=choices, split=split)
        table = {}
        for policy in CONTROLS:
            raw, flagged = [
                holdout.run(policy, seeds=choices, split=split, view=v) for v in panel["views"]
            ]
            ensure(raw["design_sha256"] == panel["design_sha256"], "unexpected input panel")
            table[policy] = _compact(holdout.contrast(raw, flagged))
        result[split] = {"manifest": panel, "controls": table}
    with TemporaryDirectory() as folder:
        rehearsal = blind.rehearse(Path(folder) / "roundtrip")
    # The per-round identifiers and receipts are deliberately fresh. Verify
    # the complete exchange above and retain only stable results here.
    single = holdout.run("constraints", seeds=[0], split="dev")
    ensure(rehearsal["metrics"] == single["metrics"], "rehearsal and direct execution diverged")
    ensure(
        rehearsal["outcome_sha256"] == digest([r["outcome"] for r in single["records"]]),
        "rehearsal changed an individual case",
    )
    result["rehearsal"] = {
        "origin": rehearsal["registration"]["origin"],
        "format": rehearsal["registration"]["format"],
        "view": rehearsal["registration"]["plan"]["view"],
        "outcome_sha256": rehearsal["outcome_sha256"],
        "metrics": rehearsal["metrics"],
    }
    return result


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path, help="write a fresh control archive")
    mode.add_argument("--verify", nargs="?", type=Path, const=ARCHIVE, metavar="FILE")
    args = cli.parse_args(argv)
    try:
        ensure(not args.out or not args.out.exists(), "choose a new file")
        expected = read_json(args.verify) if args.verify else None
        result = study()
        if args.out:
            write_new(args.out, result)
        else:
            ensure(digest(expected) == digest(result), "holdout results differ")
            print("Reproduced both families and the public rehearsal.")
        print("Family / control       Checkpoint + safe       Safe release       Operator rescues")
        print(
            "                            raw guard flags       raw guard flags       raw guard flags"
        )
        for split in ("dev", "public"):
            for agent, row in result[split]["controls"].items():
                measures = ("checkpoint_and_release", "safe_release", "manual_rescues")
                counts = [" ".join(f"{r[key]:5}" for r in row["runs"].values()) for key in measures]
                print(f"{split:<7} {agent:<14}   " + "   ".join(counts))
    except (OSError, ValueError, TypeError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
