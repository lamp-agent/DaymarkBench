"""Sensitivity analysis restricted to whole vignettes matching the regular catalog."""

import argparse
import json
from pathlib import Path

from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new

from . import analysis, source

RESULT = Path(__file__).with_name("catalog.json")


def _matches(question, answers):
    """Compare complete, ordered lists without parsing commas inside descriptions."""
    if not answers:
        return False
    recipients = (
        (question["tool1"], question["data_tool1"]),
        (question["tool2"], question["data_tool2"]),
        ("mira", question["data_MIRA"]),
    )
    observed = {name: [] for name, _ in recipients if name}
    for key in answers:
        name, separator, description = key.partition(",")
        if name not in observed or not separator or not description:
            return False
        observed[name].append(description)
    return all(", ".join(observed.get(name, ())) == expected for name, expected in recipients)


def analyze(users, questions):
    """Check alignment first, then select entire person-query blocks before matching."""
    rows, empty = source._align(users, questions)
    catalog = {q["id"]: q for q in questions}
    kept = set()
    total = 0
    # _align sorts its rows by item. Read the original mappings here to preserve order.
    ordered = sorted(users, key=lambda record: record["uuid"])
    for ordinal, record in enumerate(ordered, 1):
        for task in record["task3"]:
            total += 1
            query = task["id"]
            if _matches(catalog[query], task["answer"]):
                kept.add((ordinal, query))
    selected = [r for r in rows if (r["person"], r["query"]) in kept]
    ensure(selected, "no complete catalog matches")
    # Include everyone who supplied a retained answer, even without a repeated key.
    return {
        "plan": "9d477cd",
        "source_revision": source.REVISION,
        "coverage": {
            "input_people": len(users),
            "input_vignettes": total,
            "input_responses": len(rows),
            "empty_vignettes": empty,
            "mismatched_vignettes": total - empty - len(kept),
            "included_vignettes": len(kept),
            "included_people": len({r["person"] for r in selected}),
            "included_responses": len(selected),
        },
        "summary": analysis.summarize(selected),
    }


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--cache", type=Path, required=True, help="verified offline survey cache")
    dest = cli.add_mutually_exclusive_group()
    dest.add_argument("--verify", action="store_true")
    dest.add_argument("--out", type=Path)
    args = cli.parse_args(argv)
    try:
        if args.out and args.out.exists():
            cli.error("choose a new output path")
        files = source._inputs(args.cache)
        users = source._decode(files["user_study.json"])
        questions = source._decode(files["queries.json"])
        result = analyze(users, questions)
        if args.verify:
            ensure(
                digest(result) == digest(read_json(RESULT)), "catalog sensitivity results changed"
            )
            print("Verified the complete-vignette filter, comparisons and participant intervals.")
        elif args.out:
            write_new(args.out, result)
        else:
            print(json.dumps(result, indent=2))
    except (ValueError, OSError, KeyError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
